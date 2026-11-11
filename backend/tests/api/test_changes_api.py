import uuid

import pytest

from app.agents import change_impact  # noqa: F401
from tests.api.conftest import change_body

API = "/api/v1"


def submit(client, headers, body):
    return client.post(f"{API}/changes", json=body, headers=headers)


def test_submit_change_and_read_it_back(client, world, as_role):
    r = submit(client, as_role("regulatory"), change_body(world))
    assert r.status_code == 201 and r.json()["status"] == "received"
    cid = r.json()["id"]
    got = client.get(f"{API}/changes/{cid}", headers=as_role("auditor"))
    assert got.status_code == 200 and got.json()["source_record_id"] == "CHG-1"
    assert [c["id"] for c in client.get(f"{API}/changes", headers=as_role("auditor")).json()["items"]] == [cid]


def test_same_source_record_is_idempotent_and_conflicting_content_is_refused(client, world, as_role):
    h = as_role("regulatory")
    first = submit(client, h, change_body(world))
    again = submit(client, h, change_body(world))
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    different = change_body(world, object_type="approved_text", key="text")
    assert submit(client, h, different).status_code == 409


def test_roles_decide_who_can_submit(client, world, as_role):
    for role, code in (("auditor", 403), ("qa_reviewer", 403), ("labeling_engineer", 201)):
        assert submit(client, as_role(role), change_body(world, record=f"R-{role}")).status_code == code


@pytest.mark.parametrize("mutate", [
    lambda b: b["payload"]["changed"][0].update(id=str(uuid.uuid4())),   # object does not exist
    lambda b: b["payload"]["changed"][0].update(object_type="label"),    # not a changeable type
    lambda b: b["payload"].update(changed=[]),
    lambda b: b.pop("source_record_id"),
])
def test_bad_changes_get_422_in_the_standard_error_shape(client, world, as_role, mutate):
    body = change_body(world)
    mutate(body)
    r = submit(client, as_role("regulatory"), body)
    assert r.status_code == 422
    assert set(r.json()["error"]) == {"code", "message", "request_id"}


def test_impact_finds_the_linked_label_and_is_idempotent(client, world, as_role):
    cid = submit(client, as_role("regulatory"), change_body(world)).json()["id"]
    first = client.post(f"{API}/changes/{cid}/impact", headers=as_role("labeling_engineer"))
    assert first.status_code == 201 and first.json()["labels"] == 1
    again = client.post(f"{API}/changes/{cid}/impact", headers=as_role("labeling_engineer"))
    assert again.status_code == 200 and again.json()["labels"] == 1
    page = client.get(f"{API}/changes/{cid}/impact", headers=as_role("auditor")).json()
    assert page["total"] == 1 and page["items"][0]["label_id"] == world["label"]
    assert page["items"][0]["origin"] == "deterministic"


def test_change_with_no_links_gives_an_empty_impact_not_an_error(client, world, as_role):
    cid = submit(client, as_role("regulatory"), change_body(world, object_type="approved_text", key="unlinked")
                 ).json()["id"]
    r = client.post(f"{API}/changes/{cid}/impact", headers=as_role("regulatory"))
    assert r.status_code == 201 and r.json()["labels"] == 0


def test_auditor_cannot_run_impact_and_unknown_change_is_404(client, world, as_role):
    cid = submit(client, as_role("regulatory"), change_body(world)).json()["id"]
    assert client.post(f"{API}/changes/{cid}/impact", headers=as_role("auditor")).status_code == 403
    assert client.post(f"{API}/changes/{uuid.uuid4()}/impact", headers=as_role("admin")).status_code == 404
    assert client.get(f"{API}/changes/not-a-uuid", headers=as_role("admin")).status_code == 422


def test_change_list_pages_with_a_cursor(client, world, as_role):
    h = as_role("regulatory")
    ids = [submit(client, h, change_body(world, record=f"C{i}")).json()["id"] for i in range(5)]
    seen, cursor = [], None
    while True:
        r = client.get(f"{API}/changes", params={"limit": 2, **({"cursor": cursor} if cursor else {})}, headers=h).json()
        seen += [c["id"] for c in r["items"]]
        cursor = r["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == sorted(ids) and len(seen) == 5


def test_audit_lists_events_for_an_object_and_verifies(client, world, as_role):
    cid = submit(client, as_role("regulatory"), change_body(world)).json()["id"]
    client.post(f"{API}/changes/{cid}/impact", headers=as_role("regulatory"))
    r = client.get(f"{API}/audit", params={"object_type": "change_event", "object_id": cid}, headers=as_role("auditor"))
    assert [e["action"] for e in r.json()["items"]] == ["impact.computed", "change.received"]
    assert r.json()["items"][0]["actor_id"] == world["regulatory"]
    v = client.get(f"{API}/audit/verify", headers=as_role("auditor")).json()
    assert v == {"ok": True, "checked": 2, "broken_at": None, "reason": None}


def test_audit_verify_reports_tampering_over_the_api(client, engine, world, as_role):
    import sqlalchemy as sa
    submit(client, as_role("regulatory"), change_body(world))
    with engine.begin() as conn:
        conn.execute(sa.text("alter table audit_event disable trigger audit_event_append_only"))
        conn.execute(sa.text("update audit_event set action='forged'"))
        conn.execute(sa.text("alter table audit_event enable trigger audit_event_append_only"))
    v = client.get(f"{API}/audit/verify", headers=as_role("auditor")).json()
    assert v["ok"] is False and v["broken_at"] and "hash" in v["reason"]


def test_unexpected_errors_do_not_leak_details(client, engine, world, as_role, monkeypatch):
    import app.api.routers.changes as mod
    monkeypatch.setattr(mod, "_event", lambda *a, **k: 1 / 0)
    r = client.get(f"{API}/changes/{uuid.uuid4()}", headers=as_role("admin"))
    assert r.status_code == 500 and r.json()["error"]["message"] == "internal error"
