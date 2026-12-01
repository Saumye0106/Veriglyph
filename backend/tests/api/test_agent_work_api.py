"""Agent activity, the per-label checklist, the bulk fix and the work queues."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.test_review_api import check, decide, flow, open_review  # noqa: F401

API = "/api/v1"


def kinds(client, as_role, role):
    return {t["kind"]: t for t in client.get(f"{API}/work", headers=as_role(role)).json()["tasks"]}


def test_activity_shows_what_each_agent_did(client, flow, as_role):  # noqa: F811
    url = f"{API}/changes/{flow['change']}/activity"
    a = client.get(url, headers=as_role("auditor")).json()
    assert a["agent1"]["labels"] == 1 and a["agent1"]["method"] == "deterministic" and a["agent2"] is None
    client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer"))
    a = client.get(url, headers=as_role("auditor")).json()
    assert a["agent2"]["runs"] == 1 and a["agent2"]["labels_checked"] == 1 and a["agent2"]["blocking"] == 1
    assert len(a["agent2"]["rule_base_hash"]) == 64 and a["blocked_drafts"] == 1
    assert a["fixable_drafts"] == 1
    assert client.get(f"{API}/changes/{flow['change']}/activity").status_code == 401


def test_checklist_lists_every_rule_with_its_outcome(client, flow, as_role):  # noqa: F811
    v = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()["version_ids"][0]
    c = client.get(f"{API}/label-versions/{v}/checklist", headers=as_role("auditor")).json()
    by = {i["rule_id"]: i for i in c["items"]}
    assert by["storage_range_mismatch"]["status"] == "found" and by["storage_range_mismatch"]["blocking"]
    assert by["gtin_check_digit"]["status"] == "passed"
    assert c["found"] == 1 and c["passed"] == len(c["items"]) - 1 and c["items"][0]["status"] == "found"
    assert "check_not_run" not in by
    assert c["current"] is True
    bare = client.post(f"{API}/labels/{flow['label']}/versions", json={"edits": []}, headers=as_role("labeling_engineer"))
    assert client.get(f"{API}/label-versions/{bare.json()['id']}/checklist",
                      headers=as_role("auditor")).json()["items"] == []     # not checked yet: nothing to claim


def test_bulk_fix_clears_fixable_drafts_and_leaves_the_rest(client, flow, as_role, engine):  # noqa: F811
    url = f"{API}/changes/{flow['change']}/fixes/apply"
    assert client.post(url, headers=as_role("qa_reviewer")).status_code == 403
    client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer"))
    r = client.post(url, headers=as_role("labeling_engineer"))
    assert r.status_code == 201 and r.json() == {"fixed": 1, "still_blocking": 0, "needs_person": 0, "remaining": 0}
    p = client.get(f"{API}/changes/{flow['change']}/progress", headers=as_role("auditor")).json()
    assert p["blocking"] == 0 and p["drafted"] == 1
    again = client.post(url, headers=as_role("labeling_engineer")).json()
    assert again["fixed"] == 0 and again["remaining"] == 0                        # idempotent: nothing left to do


def test_bulk_fix_leaves_date_problems_to_a_person(client, flow, as_role):  # noqa: F811
    v = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()["version_ids"][0]
    bad = "(01)02900000000001(11)260328(17)310232(10)L1"       # 31 Feb: a date cannot be fixed by guessing
    fixed = client.post(f"{API}/label-versions/{v}/fix", headers=as_role("labeling_engineer"), json={
        "edits": [{"element_key": "udi_barcode", "value": bad}]})
    assert fixed.status_code == 201 and fixed.json()["check"]["blocking"] >= 1
    out = client.post(f"{API}/changes/{flow['change']}/fixes/apply", headers=as_role("labeling_engineer")).json()
    # the storage range is fixable, the date is not: the draft is corrected as far as it can be and stays blocked
    assert out["fixed"] + out["still_blocking"] + out["needs_person"] == 1
    assert client.get(f"{API}/changes/{flow['change']}/progress", headers=as_role("auditor")).json()["blocking"] == 1


def test_work_queues_follow_the_role_and_the_stage(client, flow, as_role, engine):  # noqa: F811
    assert kinds(client, as_role, "labeling_engineer")["prepare_drafts"]["count"] == 1
    assert kinds(client, as_role, "qa_reviewer") == {} and kinds(client, as_role, "auditor") == {}
    v = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()["version_ids"][0]
    assert kinds(client, as_role, "labeling_engineer")["fix_blocking"]["fixable"] == 1
    fixed = client.post(f"{API}/label-versions/{v}/fix", headers=as_role("labeling_engineer"), json={
        "finding_ids": [f["finding_id"] for f in client.get(f"{API}/label-versions/{v}/fixes",
                                                            headers=as_role("labeling_engineer")).json()["fixes"]]})
    assert fixed.status_code == 201
    rv = open_review(client, as_role, flow, [fixed.json()["version_id"]]).json()
    assert "fix_blocking" not in kinds(client, as_role, "labeling_engineer")
    assert kinds(client, as_role, "qa_reviewer")["decide"]["review_id"] == rv["id"]
    assert "decide" not in kinds(client, as_role, "labeling_engineer")
    assert decide(client, as_role, rv["id"], rv["items"][0]["id"]).status_code == 201
    assert "decide" not in kinds(client, as_role, "qa_reviewer")
    assert kinds(client, as_role, "regulatory")["release"]["review_id"] == rv["id"]
    assert client.get(f"{API}/work").status_code == 401


def test_queue_is_not_limited_to_the_newest_changes(client, flow, as_role, engine):  # noqa: F811
    """Regression: the queue only looked at the 30 newest changes, so older waiting work vanished."""
    from tests.api.conftest import change_body
    with Session(engine) as s:
        field = str(s.scalar(sa.text("select id from product_field where key like '%.storage_c' limit 1")))
    for n in range(35):       # newer than the analyzed flow change; none of them analyzed
        body = change_body({"field": field}, record=f"CHG-N{n}")
        assert client.post(f"{API}/changes", json=body, headers=as_role("regulatory")).status_code == 201
    eng = client.get(f"{API}/work", headers=as_role("labeling_engineer")).json()
    assert "prepare_drafts" in {t["kind"] for t in eng["tasks"]}      # the older, analyzed change is still there
    reg = client.get(f"{API}/work", headers=as_role("regulatory")).json()
    assert reg["totals"]["run_impact"] == 35
    shown = [t for t in reg["tasks"] if t["kind"] == "run_impact"]
    assert 0 < len(shown) <= 20                                       # a page of them, with the true total beside it


def test_checklist_says_when_the_rules_changed_since_the_check(client, flow, as_role, engine):  # noqa: F811
    """After a rule change the old 'passed' ticks prove nothing about the new rules; the checklist must say so."""
    import sqlalchemy as sa
    from sqlalchemy.orm import Session
    v = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()["version_ids"][0]
    with Session(engine) as s:
        s.execute(sa.text("update rule_version set effective_to=now() - interval '1 second' where id=:i"), {"i": flow["rv"]})
        s.commit()
    c = client.get(f"{API}/label-versions/{v}/checklist", headers=as_role("auditor")).json()
    assert c["current"] is False
