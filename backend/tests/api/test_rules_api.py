"""Rule base through the API: list, add, version. Earlier versions are kept and old check runs go out of date."""
from tests.api.test_review_api import check, flow, new_version, open_review  # noqa: F401

API = "/api/v1"
def _in(hours: int) -> str:
    from datetime import UTC, datetime, timedelta  # computed when the module loads; an hour of slack covers a slow run
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


NEW = {"severity": "critical", "effective_from": _in(1), "reason": "tightened after review"}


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
    new = {**NEW, "effective_from": _in(0)}      # starts now, so it is in force and the old check is out of date
    r = client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=new, headers=as_role("regulatory"))
    assert r.status_code == 201 and r.json()["version_no"] == 2 and r.json()["supersedes_id"]
    assert client.get(item, headers=as_role("auditor")).json()["check"]["current"] is False
    h = client.get(f"{API}/rules/HARD.storage_range_mismatch", headers=as_role("auditor")).json()
    assert [x["version_no"] for x in h["versions"]] == [2, 1] and h["versions"][1]["effective_to"]
    assert client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=new,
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


LOWER = {"severity": "minor", "effective_from": _in(2), "reason": "wording is advisory in this market"}


def test_lowering_a_severity_waits_for_a_second_person(client, flow, as_role):  # noqa: F811
    """Regression for the audit point: one regulatory user could weaken a rule alone."""
    code = "HARD.storage_range_mismatch"
    r = client.post(f"{API}/rules/{code}/versions", json=LOWER, headers=as_role("regulatory"))
    assert r.status_code == 201 and r.json()["status"] == "pending"
    assert client.get(f"{API}/rules/{code}", headers=as_role("auditor")).json()["versions"][0]["version_no"] == 1
    pid = r.json()["proposal_id"]
    decide = f"{API}/rules/proposals/{pid}/decision"
    ok = {"outcome": "approved"}
    assert client.post(decide, json=ok, headers=as_role("regulatory", 1)).status_code == 403     # not their own
    assert client.post(decide, json=ok, headers=as_role("admin")).status_code == 403             # no fresh signature
    assert client.post(decide, json=ok, headers=as_role("auditor", 1)).status_code == 403        # wrong role
    done = client.post(decide, json=ok, headers=as_role("admin", 1))
    assert done.status_code == 200 and done.json()["version"]["severity"] == "minor"
    h = client.get(f"{API}/rules/{code}", headers=as_role("auditor")).json()
    assert h["versions"][0]["version_no"] == 2 and h["versions"][0]["severity"] == "minor"
    assert client.post(decide, json=ok, headers=as_role("admin", 1)).status_code == 409          # decided once
    actions = [a["action"] for a in client.get(f"{API}/audit", headers=as_role("auditor")).json()["items"]]
    assert "rule.change_proposed" in actions and "rule.change_approved" in actions


def test_a_rejected_proposal_changes_nothing_and_needs_a_comment(client, flow, as_role):  # noqa: F811
    code = "HARD.storage_range_mismatch"
    pid = client.post(f"{API}/rules/{code}/versions", json=LOWER, headers=as_role("regulatory")).json()["proposal_id"]
    decide = f"{API}/rules/proposals/{pid}/decision"
    assert client.post(decide, json={"outcome": "rejected"}, headers=as_role("admin", 1)).status_code == 422
    r = client.post(decide, json={"outcome": "rejected", "comment": "keep it blocking"}, headers=as_role("admin", 1))
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert len(client.get(f"{API}/rules/{code}", headers=as_role("auditor")).json()["versions"]) == 1
    listed = client.get(f"{API}/rules/proposals?status=rejected", headers=as_role("auditor")).json()
    assert [p["id"] for p in listed] == [pid]


def test_keeping_or_raising_a_severity_still_applies_at_once(client, flow, as_role):  # noqa: F811
    r = client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", json=NEW, headers=as_role("regulatory"))
    assert r.status_code == 201 and r.json()["version_no"] == 2


def test_a_new_rule_cannot_take_a_built_in_code_or_a_market_that_already_has_a_symbol_rule(client, flow, as_role):  # noqa: F811
    from datetime import UTC, datetime
    now = datetime.now(UTC).isoformat()
    body = {"code": "HARD.zzz", "title": "Looks built in", "check_type": "text_semantic", "severity": "major",
            "effective_from": now, "reason": "testing", "applies_to": {}, "params": {}}
    r = client.post(f"{API}/rules", json=body, headers=as_role("regulatory"))
    assert r.status_code == 422 and "reserved" in r.json()["error"]["message"]
    rules = client.get(f"{API}/rules", headers=as_role("auditor")).json()
    symbol = next(x for x in rules if x["code"].startswith("SYM."))
    market = client.get(f"{API}/rules/{symbol['code']}", headers=as_role("auditor")).json()["versions"][0]["applies_to"]["markets"][0]
    dup = {**body, "code": "EU.sym2", "check_type": "symbol_presence",
           "applies_to": {"markets": [market]}, "params": {"required": ["manufacturer"]}}
    r = client.post(f"{API}/rules", json=dup, headers=as_role("regulatory"))
    assert r.status_code == 409 and market in r.json()["error"]["message"]


def test_narrowing_a_rule_waits_for_a_second_person_even_at_the_same_severity(client, flow, as_role):  # noqa: F811
    """Dropping a required symbol or a market weakens a rule as much as lowering its severity does."""
    from datetime import UTC, datetime
    now = datetime.now(UTC).isoformat()
    h = as_role("regulatory")
    cur = client.get(f"{API}/rules/SYM.US", headers=h).json()["versions"][0]
    assert len(cur["params"]["required"]) >= 1
    for change in ({"params": {"required": ["__none__"]}}, {"applies_to": {"markets": ["ZZ"]}}):
        r = client.post(f"{API}/rules/SYM.US/versions", json={"severity": cur["severity"], "effective_from": now,
                                                              "reason": "narrowing", **change}, headers=h)
        assert r.status_code == 201 and r.json()["status"] == "pending", change
    same = client.post(f"{API}/rules/SYM.US/versions", json={"severity": cur["severity"], "effective_from": now,
                                                             "reason": "same scope"}, headers=h)
    assert "proposal_id" not in same.json()


def test_a_rule_cannot_start_years_ahead(client, flow, as_role):  # noqa: F811
    from datetime import UTC, datetime, timedelta
    r = client.post(f"{API}/rules/SYM.US/versions", headers=as_role("regulatory"),
                    json={"severity": "major", "effective_from": (datetime.now(UTC) + timedelta(days=400)).isoformat(),
                          "reason": "too far"})
    assert r.status_code == 422 and "effective_from" in r.json()["error"]["message"]


def test_a_new_version_cannot_start_in_the_past(client, flow, as_role):  # noqa: F811
    """A past start would change which version the earlier decisions are shown under."""
    r = client.post(f"{API}/rules/HARD.storage_range_mismatch/versions", headers=as_role("regulatory"),
                    json={**NEW, "effective_from": "2026-10-01T00:00:00+00:00"})
    assert r.status_code == 422 and "past" in r.json()["error"]["message"]
