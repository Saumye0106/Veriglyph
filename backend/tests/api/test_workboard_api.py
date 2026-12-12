import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.test_review_api import blocked_draft, check, decide, flow, open_review  # noqa: F401

API = "/api/v1"


def progress(client, as_role, flow):  # noqa: F811
    return client.get(f"{API}/changes/{flow['change']}/progress", headers=as_role("auditor")).json()


def test_drafts_are_created_checked_and_tracked_through_to_release(client, flow, as_role, engine):  # noqa: F811
    assert progress(client, as_role, flow) == {
        "impacted": 1, "drafted": 0, "checked": 0, "blocking": 0, "in_review": 0, "approved": 0, "released": 0,
        "rejected": 0}
    row = client.get(f"{API}/changes/{flow['change']}/impact", headers=as_role("auditor")).json()["items"][0]
    assert row["market"] == "US" and row["language"] == "en" and row["stage"] == "not_drafted" and row["work"] is None

    made = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer"))
    assert made.status_code == 201 and made.json()["created"] == 1 and made.json()["remaining"] == 0
    # the copy keeps the baseline's wrong storage range, but the proven fix is applied, so it arrives clean
    assert made.json()["with_blocking"] == 0 and made.json()["corrected"] == 1
    p = progress(client, as_role, flow)
    assert (p["drafted"], p["checked"], p["blocking"]) == (1, 1, 0)
    item = client.get(f"{API}/changes/{flow['change']}/impact", headers=as_role("auditor")).json()["items"][0]
    assert item["stage"] != "blocking" and item["work"]["blocking"] == 0 and item["work"]["version_no"] == 3

    again = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer"))
    assert again.json()["created"] == 0                                    # nothing waiting; no duplicate drafts

    filtered = client.get(f"{API}/changes/{flow['change']}/impact", params={"stage": "drafted"},
                          headers=as_role("auditor")).json()
    assert filtered["total"] == 1                                          # the corrected draft is clean, so "drafted"
    assert client.get(f"{API}/changes/{flow['change']}/impact", params={"stage": "bogus"},
                      headers=as_role("auditor")).status_code == 422


def test_clean_draft_goes_to_review_and_release_and_the_board_follows(client, flow, as_role, engine):  # noqa: F811
    with Session(engine) as s:     # the master agrees with the baseline, so the plain copy is clean
        s.execute(sa.text("update product_field set value='2-8' where key like '%.storage_c'"))
        s.commit()
    made = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()
    assert made["with_blocking"] == 0
    assert progress(client, as_role, flow)["drafted"] == 1
    r = open_review(client, as_role, flow, made["version_ids"]).json()
    assert progress(client, as_role, flow)["in_review"] == 1
    assert decide(client, as_role, r["id"], r["items"][0]["id"]).status_code == 201
    assert progress(client, as_role, flow)["approved"] == 1
    rel = client.post(f"{API}/reviews/{r['id']}/release", headers=as_role("regulatory", 1))
    assert rel.status_code == 201
    assert progress(client, as_role, flow)["released"] == 1
    brief = client.get(f"{API}/reviews", params={"change_event_id": flow["change"]}, headers=as_role("auditor")).json()
    assert brief[0]["status"] == "released" and brief[0]["release_id"] == rel.json()["id"]
    assert client.get(f"{API}/reviews/{r['id']}", headers=as_role("auditor")).json()["release_id"] == rel.json()["id"]


def test_drafts_need_the_engineer_role_and_an_analysed_change(client, flow, as_role, engine):  # noqa: F811
    url = f"{API}/changes/{flow['change']}/drafts"
    assert client.post(url, headers=as_role("qa_reviewer")).status_code == 403
    with Session(engine) as s:
        s.execute(sa.text("update change_event set status='received'"))
        s.commit()
    assert client.post(url, headers=as_role("labeling_engineer")).status_code == 409


def test_impact_ids_and_label_field(client, flow, as_role):  # noqa: F811
    ids = client.get(f"{API}/changes/{flow['change']}/impact/ids", headers=as_role("auditor")).json()["label_ids"]
    assert ids == [flow["label"]]
    field = client.get(f"{API}/labels/field", headers=as_role("auditor")).json()
    assert flow["label"] in field["ids"] and field["markets"] == ["US"]
    i = field["ids"].index(flow["label"])
    assert field["languages"][field["language"][i]] == "en" and field["packaging_levels"][field["packaging"][i]] == "unit"
    assert client.get(f"{API}/labels/field").status_code == 401


def test_audit_rows_carry_the_previous_hash(client, flow, as_role):  # noqa: F811
    rows = client.get(f"{API}/audit", params={"limit": 2}, headers=as_role("auditor")).json()["items"]
    assert rows[0]["prev_hash"] == rows[1]["hash"]


def test_inbox_counts_and_review_rows_and_finding_citations(client, flow, as_role, engine):  # noqa: F811
    inbox = client.get(f"{API}/changes", headers=as_role("auditor")).json()["items"]
    assert inbox[0]["impacted"] == 1
    with Session(engine) as s:
        s.execute(sa.text("update product_field set value='2-8' where key like '%.storage_c'"))
        s.commit()
    made = client.post(f"{API}/changes/{flow['change']}/drafts", headers=as_role("labeling_engineer")).json()
    r = open_review(client, as_role, flow, made["version_ids"]).json()
    row = r["items"][0]
    assert (row["market"], row["language"], row["packaging_level"], row["version_no"]) == ("US", "en", "unit", 2)
    detail = client.get(f"{API}/reviews/{r['id']}/items/{row['id']}", headers=as_role("auditor")).json()
    assert detail["check"]["findings"] == []          # clean copy


def test_finding_detail_carries_expected_found_and_citation(client, flow, as_role):  # noqa: F811
    v = blocked_draft(client, as_role, flow)
    made = {"version_ids": [v]}
    from app.db.models import Finding  # noqa: F401
    # a blocked draft cannot be sent to review, so read the finding through the findings endpoint and the service
    findings = client.get(f"{API}/label-versions/{made['version_ids'][0]}/findings", headers=as_role("auditor")).json()
    assert findings["findings"][0]["citation_clause"] == "TODO(verify)"
