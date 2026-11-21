"""Rule base through the API: list, add, version. Earlier versions are kept and old check runs go out of date."""
from tests.api.test_review_api import check, flow, new_version, open_review  # noqa: F401

API = "/api/v1"
NEW = {"severity": "critical", "effective_from": "2026-10-15T00:00:00+00:00", "reason": "tightened after review"}


def test_versioning_keeps_history_and_marks_old_checks_out_of_date(client, flow, as_role):  # noqa: F811
    assert client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=NEW,
                       headers=as_role("labeling_engineer")).status_code == 403
    v = new_version(client, as_role, flow, value="5-40 C", base=flow["lv"])
    assert check(client, as_role, v)["blocking"] == 0
    rv = open_review(client, as_role, flow, [v]).json()
    item = f"{API}/reviews/{rv['id']}/items/{rv['items'][0]['id']}"
    assert client.get(item, headers=as_role("auditor")).json()["check"]["current"] is True
    listing = {r["code"]: r for r in client.get(f"{API}/rules", headers=as_role("auditor")).json()}
    assert listing["HARD.storage_range_mismatch"]["versions"] == 1
    r = client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=NEW, headers=as_role("regulatory"))
    assert r.status_code == 201 and r.json()["version_no"] == 2 and r.json()["supersedes_id"]
    assert client.get(item, headers=as_role("auditor")).json()["check"]["current"] is False
    h = client.get(f"{API}/rules/HARD.storage_range_mismatch", headers=as_role("auditor")).json()
    assert [x["version_no"] for x in h["versions"]] == [2, 1] and h["versions"][1]["effective_to"]
    assert client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=NEW,
                       headers=as_role("regulatory")).status_code == 409       # same start date again
    audit = client.get(f"{API}/audit?action=rule.versioned", headers=as_role("auditor")).json()["items"]
    assert audit and audit[0]["reason"] == "tightened after review"


def test_new_rules_are_limited_to_check_types_that_can_run(client, as_role):
    body = {**NEW, "code": "EU.test_rule", "title": "Test soft rule", "check_type": "text_semantic"}
    ok = client.post(f"{API}/rules", json=body, headers=as_role("regulatory"))
    assert ok.status_code == 201 and ok.json()["kind"] == "soft"
    assert client.post(f"{API}/rules", json=body, headers=as_role("regulatory")).status_code == 409
    bad = client.post(f"{API}/rules", json={**body, "code": "EU.other", "check_type": "gtin_check_digit"},
                      headers=as_role("regulatory"))
    assert bad.status_code == 422 and "hard checks are code" in bad.json()["error"]["message"]
    assert client.post(f"{API}/rules", json={**body, "code": "EU.sev", "severity": "bad"},
                       headers=as_role("regulatory")).status_code == 422
    assert client.get(f"{API}/rules/NOPE", headers=as_role("auditor")).status_code == 404


def test_a_new_version_inherits_scope_and_params_it_does_not_mention(client, flow, as_role, engine):  # noqa: F811
    """Regression: a version posted without applies_to/params used to drop the symbol rule from every market."""
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    from app.services import rulebase

    before = client.get(f"{API}/rules/SYM.US", headers=as_role("auditor")).json()["versions"][0]
    body = {"severity": "major", "effective_from": datetime.now(UTC).isoformat(), "reason": "severity only"}
    r = client.post(f"{API}/rules/SYM.US/versions", json=body, headers=as_role("regulatory"))
    assert r.status_code == 201
    assert r.json()["applies_to"] == before["applies_to"] and r.json()["params"] == before["params"]
    with Session(engine) as s:
        assert rulebase.symbol_rule_version(s, "US", datetime.now(UTC)) is not None


def test_symbol_rule_versions_must_name_markets_and_required_symbols(client, flow, as_role):  # noqa: F811
    from datetime import UTC, datetime
    now = datetime.now(UTC).isoformat()
    base = {"severity": "major", "effective_from": now, "reason": "bad scope"}
    for bad in ({"applies_to": {}}, {"applies_to": {"markets": []}}, {"applies_to": {"markets": "US"}},
                {"params": {"required": []}}, {"params": {"required": "manufacturer"}}, {"params": {}}):
        r = client.post(f"{API}/rules/SYM.US/versions", json={**base, **bad}, headers=as_role("regulatory"))
        assert r.status_code == 422, bad
    new = {"code": "EU.sym", "title": "Symbols", "check_type": "symbol_presence", "severity": "major",
           "effective_from": now, "reason": "new", "applies_to": {}, "params": {}}
    assert client.post(f"{API}/rules", json=new, headers=as_role("regulatory")).status_code == 422


def test_rule_creation_records_the_reason_in_the_audit_trail(client, as_role):
    body = {**NEW, "code": "EU.audited", "title": "Audited rule", "check_type": "text_semantic",
            "reason": "added for the soft checks"}
    assert client.post(f"{API}/rules", json=body, headers=as_role("regulatory")).status_code == 201
    items = client.get(f"{API}/audit?action=rule.created", headers=as_role("auditor")).json()["items"]
    assert items and items[0]["reason"] == "added for the soft checks"
