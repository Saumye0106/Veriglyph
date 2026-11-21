"""Trace per element and the JSON export of one label version."""
from tests.api.test_review_api import check, decide, flow, new_version, open_review  # noqa: F401

API = "/api/v1"


def test_trace_shows_source_findings_change_and_approver(client, flow, as_role):  # noqa: F811
    t = client.get(f"{API}/label-versions/{flow['lv']}/trace", headers=as_role("auditor")).json()
    storage = next(e for e in t["elements"] if e["element_key"] == "storage_c")
    assert storage["sources"][0]["type"] == "product_field" and storage["sources"][0]["name"].endswith("storage_c")
    assert t["review"] is None and 0 < t["completeness"]["ratio"] <= 1
    assert t["completeness"]["with_source"] == sum(bool(e["sources"]) for e in t["elements"])

    v = new_version(client, as_role, flow, value="5-40 C", base=flow["lv"])
    check(client, as_role, v)
    rv = open_review(client, as_role, flow, [v]).json()
    assert decide(client, as_role, rv["id"], rv["items"][0]["id"]).status_code == 201
    t = client.get(f"{API}/label-versions/{v}/trace", headers=as_role("auditor")).json()
    assert t["change"]["id"] == flow["change"] and t["check"]["rule_base_hash"]
    assert t["review"]["status"] == "approved"
    d = t["review"]["decisions"][0]
    assert d["outcome"] == "approved" and d["meaning"] and d["reviewer"]
    assert client.get(f"{API}/label-versions/{v}/trace").status_code == 401


def test_export_carries_the_audit_events_and_reverifies_the_chain(client, flow, as_role):  # noqa: F811
    v = new_version(client, as_role, flow, value="5-40 C", base=flow["lv"])
    check(client, as_role, v)
    rv = open_review(client, as_role, flow, [v]).json()
    decide(client, as_role, rv["id"], rv["items"][0]["id"])
    out = client.get(f"{API}/label-versions/{v}/export", headers=as_role("auditor")).json()
    actions = {e["action"] for e in out["trail"]}
    assert {"label_version.created", "check.completed", "decision.made"} <= actions
    assert out["chain_verified_events"] >= len(out["trail"])
    assert all(len(e["hash"]) == 64 for e in out["trail"])


def test_changes_carry_their_prd_category(client, flow, as_role):  # noqa: F811
    c = client.get(f"{API}/changes/{flow['change']}", headers=as_role("auditor")).json()
    assert c["type"] == "storage_changed" and c["category"] == "product_parameter_change"
    from app.services.change_types import CATEGORY_OF, category_of
    assert category_of("approved_text_revised") == "regulation_update" and category_of("nope") is None
    assert set(CATEGORY_OF.values()) == {"product_parameter_change", "symbol_standard_update", "regulation_update"}


def test_pdf_export_is_a_pdf_with_the_trace(client, flow, as_role):  # noqa: F811
    v = new_version(client, as_role, flow, value="5-40 C", base=flow["lv"])
    check(client, as_role, v)
    r = client.get(f"{API}/label-versions/{v}/export.pdf", headers=as_role("auditor"))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 2000
    assert client.get(f"{API}/label-versions/{v}/export.pdf").status_code == 401


def test_export_does_not_walk_the_whole_chain_each_time(client, flow, as_role, engine, monkeypatch):  # noqa: F811
    """Regression: every export re-verified every audit event. Now it checks only what is new since the last walk."""
    import pytest
    import sqlalchemy as sa
    from sqlalchemy.orm import Session

    from app.core.errors import AuditChainBroken
    from app.services import audit, chain_cache
    chain_cache.reset()
    v = new_version(client, as_role, flow, value="5-40 C", base=flow["lv"])
    url = f"{API}/label-versions/{v}/export"
    first = client.get(url, headers=as_role("auditor")).json()["chain_verified_events"]
    walks = []
    real = audit.verify
    monkeypatch.setattr(audit, "verify", lambda *a, **k: walks.append(1) or real(*a, **k))
    second = client.get(url, headers=as_role("auditor")).json()["chain_verified_events"]
    assert not walks and second >= first
    check(client, as_role, v)                                          # new events are still verified and counted
    assert client.get(url, headers=as_role("auditor")).json()["chain_verified_events"] > second
    with Session(engine) as s, pytest.raises(AuditChainBroken):        # an edit to an old row is found on a full walk
        s.execute(sa.text("alter table audit_event disable trigger all"))
        s.execute(sa.text("update audit_event set reason='x' where id=(select min(id) from audit_event)"))
        chain_cache.verified_count(s, full_every=0)
