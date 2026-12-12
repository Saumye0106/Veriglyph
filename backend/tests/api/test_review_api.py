import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.conftest import change_body
from tests.db.builders import build_clean_label

API = "/api/v1"


@pytest.fixture()
def flow(client, engine, world, as_role):
    """An approved baseline label (storage wrong in the master's eyes), a linked product field, an analysed change."""
    with Session(engine) as s:
        ids = build_clean_label(s, world["labeling_engineer"], state="approved")
        s.execute(sa.text("update label_element set value='2-8 C' where label_version_id=:v and element_key='storage_c'"),
                  {"v": ids["lv"]})
        field = s.scalar(sa.text("select id from product_field where key like '%.storage_c' and product_id=:p"),
                         {"p": ids["product"]})
        element = s.scalar(sa.text("select id from label_element where label_version_id=:v and element_key='storage_c'"),
                           {"v": ids["lv"]})
        s.execute(sa.text("insert into element_source_link(label_element_id,link_type,product_field_id) "
                          "values (:e,'product_field',:f)"), {"e": element, "f": field})
        s.commit()
    body = change_body({"field": str(field)}, record="CHG-R")
    change = client.post(f"{API}/changes", json=body, headers=as_role("regulatory")).json()["id"]
    assert client.post(f"{API}/changes/{change}/impact", headers=as_role("regulatory")).json()["labels"] == 1
    return {**ids, "change": change}


def new_version(client, as_role, flow, value="5-40 C", base=None):
    body = {"edits": [{"element_key": "storage_c", "value": value}]}
    if base:
        body["from_version_id"] = base
    r = client.post(f"{API}/labels/{flow['label']}/versions", json=body, headers=as_role("labeling_engineer"))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def check(client, as_role, version):
    return client.post(f"{API}/label-versions/{version}/check", headers=as_role("labeling_engineer")).json()


def blocked_draft(client, as_role, flow):
    """Prepare the drafts (which arrive corrected), then put the baseline's wrong storage range back so it is blocked."""
    made = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer"))
    assert made.status_code == 201, made.text
    r = client.post(f"{API}/label-versions/{made.json()['version_ids'][0]}/fix", headers=as_role("labeling_engineer"),
                    json={"edits": [{"element_key": "storage_c", "value": "2-8 C"}]})     # the fix endpoint keeps the change tag
    assert r.status_code == 201 and r.json()["check"]["blocking"] == 1, r.text
    return r.json()["version_id"]


def open_review(client, as_role, flow, versions):
    return client.post(f"{API}/reviews", json={"change_event_id": flow["change"], "label_version_ids": versions},
                       headers=as_role("labeling_engineer"))


def decide(client, as_role, review, item, outcome="approved", role="qa_reviewer", signed=1, comment=None):
    return client.post(f"{API}/reviews/{review}/items/{item}/decision", headers=as_role(role, signed),
                       json={"outcome": outcome, "comment": comment, "signature_meaning": "reviewed and approved"})


def first_item(client, as_role, review):
    return client.get(f"{API}/reviews/{review}", headers=as_role("auditor")).json()["items"][0]["id"]


def test_new_version_copies_elements_and_links_and_applies_edits(client, engine, flow, as_role):
    v2 = new_version(client, as_role, flow)
    with Session(engine) as s:
        rows = dict(s.execute(sa.text("select element_key, value from label_element where label_version_id=:v"),
                              {"v": v2}).all())
        links = s.scalar(sa.text("select count(*) from element_source_link l join label_element e on e.id=l.label_element_id "
                                 "where e.label_version_id=:v"), {"v": v2})
        meta = s.execute(sa.text("select version_no, state, file_hash from label_version where id=:v"), {"v": v2}).one()
    assert rows["storage_c"] == "5-40 C" and len(rows) == 10 and links == 1
    assert meta.version_no == 2 and meta.state == "draft" and len(meta.file_hash) == 64


def test_version_edits_are_validated_and_only_engineers_can_create(client, flow, as_role):
    url = f"{API}/labels/{flow['label']}/versions"
    assert client.post(url, json={"edits": [{"element_key": "nope", "value": "x"}]},
                       headers=as_role("labeling_engineer")).status_code == 422
    assert client.post(url, json={"edits": []}, headers=as_role("admin")).status_code == 403
    assert client.post(f"{API}/labels/{uuid.uuid4()}/versions", json={}, headers=as_role("labeling_engineer")
                       ).status_code == 404
    added = client.post(url, json={"edits": [{"element_key": "note", "value": "x", "element_type": "text"}]},
                        headers=as_role("labeling_engineer"))
    assert added.status_code == 201


def test_happy_path_check_review_approve(client, flow, as_role):
    v2 = new_version(client, as_role, flow)
    assert check(client, as_role, v2)["findings"] == 0
    r = open_review(client, as_role, flow, [v2])
    assert r.status_code == 201 and r.json()["status"] == "open" and r.json()["counts"] == {"pending": 1}
    review, item = r.json()["id"], r.json()["items"][0]["id"]

    detail = client.get(f"{API}/reviews/{review}/items/{item}", headers=as_role("qa_reviewer")).json()
    assert detail["diff"]["changes"] == [{"element_key": "storage_c", "change": "changed",
                                          "before": "2-8 C", "after": "5-40 C"}]
    assert detail["check"]["current"] is True and detail["check"]["blocking"] == 0
    assert "storage_c" in detail["reasons"][0] and detail["version"]["state"] == "in_review"

    d = decide(client, as_role, review, item)
    assert d.status_code == 201 and d.json()["request_status"] == "approved"
    done = client.get(f"{API}/reviews/{review}/items/{item}", headers=as_role("auditor")).json()
    assert done["version"]["state"] == "approved" and done["decision"]["outcome"] == "approved"
    assert client.get(f"{API}/audit/verify", headers=as_role("auditor")).json()["ok"] is True


def test_decision_needs_role_and_fresh_signature(client, flow, as_role):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    item = r["items"][0]["id"]
    assert decide(client, as_role, r["id"], item, role="labeling_engineer").status_code == 403
    assert decide(client, as_role, r["id"], item, signed=None).status_code == 403          # never re-entered password
    assert decide(client, as_role, r["id"], item, signed=6).status_code == 403             # older than 5 minutes
    assert decide(client, as_role, r["id"], item, signed=4).status_code == 201


def test_author_cannot_approve_their_own_version(client, engine, flow, as_role, world):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    with Session(engine) as s:     # make a reviewer the author, as if a regulatory user had written the draft
        s.execute(sa.text("alter table label_version disable trigger label_version_freeze"))
        s.execute(sa.text("update label_version set created_by=:u where id=:v"), {"u": world["qa_reviewer"], "v": v2})
        s.execute(sa.text("alter table label_version enable trigger label_version_freeze"))
        s.commit()
    res = decide(client, as_role, r["id"], r["items"][0]["id"])
    assert res.status_code == 403 and "author" in res.json()["error"]["message"]


def test_decision_cannot_be_made_twice(client, flow, as_role):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    item = r["items"][0]["id"]
    assert decide(client, as_role, r["id"], item).status_code == 201
    assert decide(client, as_role, r["id"], item, role="regulatory").status_code == 409


def test_open_review_guards(client, flow, as_role):
    v2 = new_version(client, as_role, flow)
    assert open_review(client, as_role, flow, [v2]).status_code == 409                    # not checked yet
    check(client, as_role, v2)
    assert open_review(client, as_role, flow, [v2, v2]).status_code == 422                # listed twice
    assert open_review(client, as_role, flow, [str(uuid.uuid4())]).status_code == 422     # unknown version
    assert open_review(client, as_role, flow, [v2]).status_code == 201
    assert open_review(client, as_role, flow, [v2]).status_code == 409                    # already in review
    other = client.post(f"{API}/reviews", json={"change_event_id": str(uuid.uuid4()), "label_version_ids": [v2]},
                        headers=as_role("labeling_engineer"))
    assert other.status_code == 404
    assert client.post(f"{API}/reviews", json={"change_event_id": flow["change"], "label_version_ids": [v2]},
                       headers=as_role("auditor")).status_code == 403


def test_change_without_impact_analysis_cannot_open_a_review(client, flow, engine, as_role):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    with Session(engine) as s:
        s.execute(sa.text("update change_event set status='received'"))
        s.commit()
    assert open_review(client, as_role, flow, [v2]).status_code == 409


def test_label_outside_the_impact_set_is_refused(client, engine, flow, as_role, world):
    with Session(engine) as s:
        other = build_clean_label(s, world["labeling_engineer"], state="draft")
        s.commit()
    check(client, as_role, other["lv"])
    r = open_review(client, as_role, flow, [other["lv"]])
    assert r.status_code == 422 and "impact set" in r.json()["error"]["message"]


def test_rejection_needs_a_comment_then_a_fixed_version_replaces_the_item(client, flow, as_role):
    bad = new_version(client, as_role, flow, value="15-30 C")           # still wrong against the master
    assert check(client, as_role, bad)["blocking"] == 1
    r = open_review(client, as_role, flow, [bad]).json()
    item = r["items"][0]["id"]
    assert decide(client, as_role, r["id"], item).status_code == 409                       # cannot approve with a blocking finding
    assert decide(client, as_role, r["id"], item, outcome="rejected").status_code == 422   # reject needs a comment
    rejected = decide(client, as_role, r["id"], item, outcome="rejected", comment="storage range is wrong")
    assert rejected.status_code == 201 and rejected.json()["request_status"] == "changes_requested"

    fixed = new_version(client, as_role, flow, value="5-40 C", base=bad)
    assert fixed != bad
    assert client.post(f"{API}/reviews/{r['id']}/items", json={"label_version_id": fixed},
                       headers=as_role("labeling_engineer")).status_code == 409           # not checked yet
    check(client, as_role, fixed)
    swap = client.post(f"{API}/reviews/{r['id']}/items", json={"label_version_id": fixed},
                       headers=as_role("labeling_engineer"))
    assert swap.status_code == 201
    page = client.get(f"{API}/reviews/{r['id']}", headers=as_role("auditor")).json()
    assert page["status"] == "open" and page["counts"] == {"superseded": 1, "pending": 1}
    assert decide(client, as_role, r["id"], swap.json()["id"]).json()["request_status"] == "approved"


def test_approval_is_refused_when_the_rule_base_changed_after_the_check(client, engine, flow, as_role):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    with Session(engine) as s:
        s.execute(sa.text("update rule_version set effective_to=now() - interval '1 second' "
                          "where id=:i"), {"i": flow["rv"]})
        s.commit()
    res = decide(client, as_role, r["id"], r["items"][0]["id"])
    assert res.status_code == 409 and "rule base changed" in res.json()["error"]["message"]
    check(client, as_role, v2)       # re-check against the new rule base (no market rule now, so it cannot pass)
    again = decide(client, as_role, r["id"], r["items"][0]["id"])
    assert again.status_code == 409 and "blocking" in again.json()["error"]["message"]


def test_replacing_is_only_possible_for_a_rejected_item(client, flow, as_role):
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    v3 = new_version(client, as_role, flow, base=v2)
    check(client, as_role, v3)
    res = client.post(f"{API}/reviews/{r['id']}/items", json={"label_version_id": v3},
                      headers=as_role("labeling_engineer"))
    assert res.status_code == 409


def test_two_decisions_on_the_last_two_items_wait_for_the_request_and_both_count(client, engine, flow, as_role, world):
    """Deciding locks the request row. Without that, two reviewers finishing the last two items at once each see the
    other as still pending, neither changes the status, and the request stays open for good."""
    import threading
    import time
    with Session(engine) as s:
        other = build_clean_label(s, world["labeling_engineer"], with_symbol_rule=False)
        s.execute(sa.text("insert into impact_item(change_event_id,label_id,origin,required_action,reason,path) "
                          "values (:c,:l,'deterministic','x','y',cast('[]' as jsonb))"),
                  {"c": flow["change"], "l": other["label"]})
        s.commit()
    v2 = new_version(client, as_role, flow)
    for v in (v2, other["lv"]):
        assert check(client, as_role, v)["findings"] == 0
    r = open_review(client, as_role, flow, [v2, other["lv"]]).json()
    assert r["counts"] == {"pending": 2}
    results: list = []
    with Session(engine) as holder:
        holder.execute(sa.text("select 1 from review_request where id=:i for update"), {"i": r["id"]})
        threads = [threading.Thread(target=lambda i=i: results.append(decide(client, as_role, r["id"], i["id"])))
                   for i in r["items"]]
        for t in threads:
            t.start()
        time.sleep(1.0)
        assert all(t.is_alive() for t in threads), "a decision went ahead without the request lock"
        holder.rollback()
    for t in threads:
        t.join(timeout=30)
    assert sorted(x.status_code for x in results) == [201, 201]
    assert client.get(f"{API}/reviews/{r['id']}", headers=as_role("auditor")).json()["status"] == "approved"
