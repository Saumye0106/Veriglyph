import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

API = "/api/v1"


def check(client, headers, version):
    return client.post(f"{API}/label-versions/{version}/check", headers=headers)


def test_clean_label_checks_clean(client, clean, as_role):
    r = check(client, as_role("labeling_engineer"), clean["lv"])
    assert r.status_code == 201
    assert r.json()["findings"] == 0 and r.json()["blocking"] == 0 and len(r.json()["rule_base_hash"]) == 64
    listed = client.get(f"{API}/label-versions/{clean['lv']}/findings", headers=as_role("auditor")).json()
    assert listed["findings"] == [] and listed["check_run"]["status"] == "completed"


def test_findings_show_citation_status_element_and_fix(client, engine, clean, as_role):
    with Session(engine) as s:
        s.execute(sa.text("update label_element set value='15-30 C' where label_version_id=:v and element_key='storage_c'"),
                  {"v": clean["lv"]})
        s.execute(sa.text("delete from label_element where label_version_id=:v and element_key='symbol:do_not_reuse'"),
                  {"v": clean["lv"]})
        s.commit()
    summary = check(client, as_role("qa_reviewer"), clean["lv"]).json()
    assert summary["findings"] == 2 and summary["blocking"] == 2
    got = client.get(f"{API}/label-versions/{clean['lv']}/findings", headers=as_role("auditor")).json()["findings"]
    by_code = {f["rule_code"]: f for f in got}
    storage = by_code["HARD.storage_range_mismatch"]
    assert storage["element_key"] == "storage_c" and storage["blocking"] and storage["status"] == "open"
    assert storage["citation_clause"] == "TODO(verify)" and "5, 40" in storage["suggested_fix"]
    assert by_code["SYM.US"]["element_key"] is None and "do_not_reuse" in by_code["SYM.US"]["found"]


def test_latest_run_is_shown_and_an_older_run_can_be_asked_for(client, engine, clean, as_role):
    first = check(client, as_role("admin"), clean["lv"]).json()["check_run_id"]
    with Session(engine) as s:
        s.execute(sa.text("update label_element set value='15-30 C' where label_version_id=:v and element_key='storage_c'"),
                  {"v": clean["lv"]})
        s.commit()
    second = check(client, as_role("admin"), clean["lv"]).json()["check_run_id"]
    latest = client.get(f"{API}/label-versions/{clean['lv']}/findings", headers=as_role("admin")).json()
    assert latest["check_run"]["id"] == second and len(latest["findings"]) == 1
    old = client.get(f"{API}/label-versions/{clean['lv']}/findings", params={"run_id": first},
                     headers=as_role("admin")).json()
    assert old["findings"] == []
    other = client.get(f"{API}/label-versions/{clean['lv']}/findings", params={"run_id": str(uuid.uuid4())},
                       headers=as_role("admin"))
    assert other.status_code == 404


def test_findings_before_any_check_is_an_empty_result(client, clean, as_role):
    got = client.get(f"{API}/label-versions/{clean['lv']}/findings", headers=as_role("admin")).json()
    assert got == {"check_run": None, "findings": []}


def test_roles_and_unknown_ids(client, clean, as_role):
    assert check(client, as_role("auditor"), clean["lv"]).status_code == 403
    assert check(client, as_role("admin"), str(uuid.uuid4())).status_code == 404
    assert client.get(f"{API}/label-versions/{uuid.uuid4()}/findings", headers=as_role("admin")).status_code == 404


def test_the_audit_trail_records_the_run_and_still_verifies(client, engine, clean, as_role):
    with Session(engine) as s:
        s.execute(sa.text("update label_element set value='15-30 C' where label_version_id=:v and element_key='storage_c'"),
                  {"v": clean["lv"]})
        s.commit()
    run = check(client, as_role("qa_reviewer"), clean["lv"]).json()["check_run_id"]
    events = client.get(f"{API}/audit", params={"object_type": "check_run", "object_id": run},
                        headers=as_role("auditor")).json()["items"]
    assert events[0]["action"] == "check.completed" and events[0]["actor_id"] == world_id(engine, "qa_reviewer")
    assert client.get(f"{API}/audit/verify", headers=as_role("auditor")).json()["ok"] is True


def world_id(engine, role):
    with Session(engine) as s:
        return str(s.scalar(sa.text("select id from app_user where role=:r"), {"r": role}))
