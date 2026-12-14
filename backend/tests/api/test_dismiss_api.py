import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.test_review_api import check, flow, new_version, open_review  # noqa: F401

API = "/api/v1"
REASON = "Printed in a market this supplier does not ship to"


def _impact_id(client, as_role, flow):  # noqa: F811
    return client.get(f"{API}/changes/{flow['change']}/impact", headers=as_role("auditor")).json()["items"][0]["id"]


def _dismiss(client, as_role, flow, role="regulatory", reason=REASON, iid=None):  # noqa: F811
    iid = iid or _impact_id(client, as_role, flow)
    return client.post(f"{API}/changes/{flow['change']}/impact/{iid}/dismiss",
                       json={"reason": reason}, headers=as_role(role))


def _impacted(client, as_role, flow):  # noqa: F811
    return client.get(f"{API}/changes/{flow['change']}/progress", headers=as_role("auditor")).json()["impacted"]


def test_dismiss_removes_the_label_records_why_and_can_be_undone(client, as_role, flow, engine):  # noqa: F811
    iid = _impact_id(client, as_role, flow)
    assert _dismiss(client, as_role, flow).status_code == 200
    assert _impacted(client, as_role, flow) == 0
    gone = client.get(f"{API}/changes/{flow['change']}/impact/dismissed", headers=as_role("auditor")).json()
    assert [(g["id"], g["reason"]) for g in gone] == [(iid, REASON)] and gone[0]["by"]
    with Session(engine) as s:
        row = s.execute(sa.text("select actor_id, reason from audit_event where action='impact_item.dismissed' "
                                "and object_id=:i"), {"i": iid}).one()
    assert row.actor_id is not None and REASON in (row.reason or "")
    assert _dismiss(client, as_role, flow, iid=iid).status_code == 409   # already dismissed
    assert client.post(f"{API}/changes/{flow['change']}/impact/{iid}/restore", headers=as_role("regulatory")).status_code == 200
    assert _impacted(client, as_role, flow) == 1
    assert client.post(f"{API}/changes/{flow['change']}/impact/{iid}/restore", headers=as_role("regulatory")).status_code == 409


def test_a_reason_is_required_and_only_regulatory_or_admin_may_dismiss(client, as_role, flow):  # noqa: F811
    assert _dismiss(client, as_role, flow, reason="too short").status_code == 422
    for role in ("labeling_engineer", "qa_reviewer", "auditor"):
        assert _dismiss(client, as_role, flow, role=role).status_code == 403
    assert _dismiss(client, as_role, flow, role="admin").status_code == 200
    assert _impacted(client, as_role, flow) == 0


def test_no_dismissing_or_restoring_once_a_review_exists(client, as_role, flow):  # noqa: F811
    iid = _impact_id(client, as_role, flow)
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    assert open_review(client, as_role, flow, [v2]).status_code == 201
    res = _dismiss(client, as_role, flow, iid=iid)
    assert res.status_code == 409 and "review is already open" in res.json()["error"]["message"]
    assert client.post(f"{API}/changes/{flow['change']}/impact/{iid}/restore", headers=as_role("regulatory")).status_code == 409


def test_unknown_impact_item_is_not_found(client, as_role, flow):  # noqa: F811
    res = client.post(f"{API}/changes/{flow['change']}/impact/00000000-0000-0000-0000-000000000000/dismiss",
                      json={"reason": REASON}, headers=as_role("regulatory"))
    assert res.status_code == 404


def test_a_dismissed_label_cannot_be_put_into_a_review(client, as_role, flow):  # noqa: F811
    assert _dismiss(client, as_role, flow).status_code == 200
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    res = open_review(client, as_role, flow, [v2])
    assert res.status_code == 422 and "not in the impact set" in res.json()["error"]["message"]
