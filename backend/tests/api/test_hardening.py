"""Regression tests from the code review: commit timing, conflict mapping, locking, ordering, filters, limits."""
import uuid

import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api import errors
from app.api.deps import get_session
from app.main import create_app
from tests.api.conftest import change_body
from tests.api.test_review_api import API, check, decide, flow, new_version, open_review  # noqa: F401, F811


def _calls(dependant):
    for sub in dependant.dependencies:
        yield sub
        yield from _calls(sub)


def _routes(routes):
    for r in routes:
        if hasattr(r, "original_router"):      # an included router
            yield from _routes(r.original_router.routes)
        elif hasattr(r, "dependant"):
            yield r


def test_every_route_commits_before_the_response_is_sent(settings, engine):
    """With the default dependency scope the COMMIT runs after the response goes out: a client could be told
    "created" and read nothing back, and a failed commit would never reach it. Function scope fixes both."""
    app = create_app(settings)
    checked = 0
    for route in _routes(app.routes):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        for sub in _calls(dependant):
            if sub.call is get_session:
                assert sub.scope == "function", f"{route.path} commits after responding"
                checked += 1
    assert checked >= 20


class _Orig(Exception):
    def __init__(self, sqlstate, message=""):
        self.sqlstate = sqlstate
        self.diag = type("D", (), {"message_primary": message})()


def test_database_conflicts_are_409_not_500():
    app = FastAPI()
    errors.install(app)

    @app.get("/unique")
    def unique():
        raise IntegrityError("insert", {}, _Orig("23505"))

    @app.get("/guard")
    def guard():
        raise IntegrityError("insert", {}, _Orig("P0001", "release gate: nothing approved"))

    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/unique")
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict" and "retry" in r.json()["error"]["message"]
    r = c.get("/guard")
    assert r.status_code == 409 and r.json()["error"]["message"] == "release gate: nothing approved"


def test_deciding_locks_the_item_row(client, engine, flow, as_role):  # noqa: F811
    """Two signers on one item must queue: the second one waits and then sees the item already decided."""
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    seen: list[str] = []
    listener = lambda conn, cur, stmt, *a: seen.append(stmt)  # noqa: E731
    sa.event.listen(engine, "before_cursor_execute", listener)
    try:
        assert decide(client, as_role, r["id"], r["items"][0]["id"]).status_code == 201
    finally:
        sa.event.remove(engine, "before_cursor_execute", listener)
    assert any("FROM review_item" in s and "FOR UPDATE" in s for s in seen)
    # and a second decision is refused cleanly
    assert decide(client, as_role, r["id"], r["items"][0]["id"], role="regulatory").status_code == 409


def test_findings_list_blocking_first(client, flow, as_role):  # noqa: F811
    body = {"edits": [{"element_key": "storage_c", "value": "1-2 C"}, {"element_key": "udi_hri", "value": "(01)00000000000000"}]}
    v2 = client.post(f"{API}/labels/{flow['label']}/versions", json=body, headers=as_role("labeling_engineer")).json()["id"]
    run = check(client, as_role, v2)
    assert run["findings"] >= 2
    rows = client.get(f"{API}/label-versions/{v2}/findings", headers=as_role("auditor")).json()["findings"]
    rank = {"critical": 0, "major": 1, "minor": 2, "info": 3}
    assert [rank[f["severity"]] for f in rows] == sorted(rank[f["severity"]] for f in rows)
    assert {f["severity"] for f in rows} >= {"critical", "major"}


def test_change_list_filters_by_status_on_the_server(client, engine, world, as_role):
    for n in range(3):
        client.post(f"{API}/changes", json=change_body(world, record=f"CHG-S{n}"), headers=as_role("regulatory"))
    first = client.get(f"{API}/changes", headers=as_role("auditor")).json()["items"][0]["id"]
    client.post(f"{API}/changes/{first}/impact", headers=as_role("regulatory"))
    got = client.get(f"{API}/changes?status=analyzed&limit=1", headers=as_role("auditor")).json()
    assert [c["id"] for c in got["items"]] == [first] and got["next_cursor"] is None
    assert len(client.get(f"{API}/changes?status=received", headers=as_role("auditor")).json()["items"]) == 2
    assert client.get(f"{API}/changes?status=bogus", headers=as_role("auditor")).status_code == 422


def test_a_review_may_hold_more_than_a_thousand_labels(client, world, as_role):
    ids = [str(uuid.uuid4()) for _ in range(1001)]
    r = client.post(f"{API}/reviews", json={"change_event_id": str(uuid.uuid4()), "label_version_ids": ids},
                    headers=as_role("labeling_engineer"))
    assert r.status_code == 404          # reaches the service (change not found); no longer a size rejection
    too_many = client.post(f"{API}/reviews", json={"change_event_id": str(uuid.uuid4()),
                           "label_version_ids": [str(uuid.uuid4()) for _ in range(5001)]}, headers=as_role("labeling_engineer"))
    assert too_many.status_code == 422
