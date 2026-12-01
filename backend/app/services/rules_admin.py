"""Rule base through the API (PRD FR-23, FR-24): list, add a rule, add a version. Prior versions are kept.

A version is never edited. Adding one closes the version in force at the new version's start date. Any change to the
rules in force changes the rule-base hash, so earlier check runs show as out of date (review.check_is_current).
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from app.db.lookup import get_required
from app.db.models import Rule, RuleChangeProposal, RuleVersion
from app.services import audit, rulebase

SEVERITIES = ("critical", "major", "minor", "info")      # strongest first
# the hard catalog checks are code, so they can only be versioned, not created
NEW_RULE_CHECK_TYPES = (rulebase.SYMBOL_CHECK_TYPE, "text_semantic")


def _version_out(v: RuleVersion, now: datetime) -> dict[str, Any]:
    return {"id": v.id, "version_no": v.version_no, "severity": v.severity, "params": v.params,
            "applies_to": v.applies_to, "citation_doc": v.citation_doc, "citation_clause": v.citation_clause,
            "citation_version": v.citation_version, "source_url": v.source_url,
            "effective_from": v.effective_from, "effective_to": v.effective_to, "supersedes_id": v.supersedes_id,
            "in_force": v.effective_from <= now and (v.effective_to is None or v.effective_to > now)}


def _rule(session: Session, code: str) -> Rule:
    rule = session.scalar(sa.select(Rule).where(Rule.code == code))
    if rule is None:
        raise NotFound("rule not found")
    return rule


def list_rules(session: Session) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    out = []
    for rule in session.scalars(sa.select(Rule).order_by(Rule.code)):
        versions = list(session.scalars(sa.select(RuleVersion).where(RuleVersion.rule_id == rule.id)
                                        .order_by(RuleVersion.version_no.desc())))
        current = next((v for v in versions if _version_out(v, now)["in_force"]), None)
        out.append({"code": rule.code, "title": rule.title, "kind": rule.kind, "check_type": rule.check_type,
                    "versions": len(versions), "current": current and _version_out(current, now)})
    return out


def history(session: Session, code: str) -> dict[str, Any]:
    rule = _rule(session, code)
    now = datetime.now(UTC)
    versions = session.scalars(sa.select(RuleVersion).where(RuleVersion.rule_id == rule.id)
                               .order_by(RuleVersion.version_no.desc()))
    return {"code": rule.code, "title": rule.title, "kind": rule.kind, "check_type": rule.check_type,
            "versions": [_version_out(v, now) for v in versions]}


def _check_symbol_scope(applies_to: dict, params: dict) -> None:
    """A symbol rule that names no market, or no required symbols, would enforce nothing and say so to nobody."""
    markets, required = applies_to.get("markets"), params.get("required")
    if not isinstance(markets, list) or not markets or not all(isinstance(m, str) and m for m in markets):
        raise ValidationFailed("a symbol rule needs applies_to.markets: a non-empty list of market codes")
    if not isinstance(required, list) or not required or not all(isinstance(r, str) and r for r in required):
        raise ValidationFailed("a symbol rule needs params.required: a non-empty list of symbol ids")


def _check_markets_free(session: Session, markets: list[str], at: datetime, rule_id: uuid.UUID | None) -> None:
    """Two symbol rules for one market make every check, decision and release for that market fail with a 409."""
    for market in markets:
        if any(v.rule_id != rule_id for v in rulebase.symbol_rule_versions(session, market, at)):
            raise Conflict(f"market {market} already has a symbol rule in force; give it a new version instead")


def _check(severity: str, effective_from: datetime) -> None:
    if severity not in SEVERITIES:
        raise ValidationFailed(f"severity must be one of {', '.join(SEVERITIES)}")
    if effective_from.tzinfo is None:
        raise ValidationFailed("effective_from needs a time zone")
    if effective_from > datetime.now(UTC) + timedelta(days=365):    # a far-future version locks the rule against edits
        raise ValidationFailed("effective_from can be at most one year ahead")


def _latest(session: Session, rule: Rule) -> RuleVersion:
    latest = session.scalars(sa.select(RuleVersion).where(RuleVersion.rule_id == rule.id)
                             .order_by(RuleVersion.version_no.desc())).first()
    if latest is None:
        raise NotFound("this rule has no versions")
    return latest


def _drops(old: dict | None, new: dict | None, key: str) -> bool:
    """True when `new` leaves out something `old` listed under `key` (a symbol or a market the rule used to cover)."""
    return new is not None and bool(set((old or {}).get(key) or []) - set(new.get(key) or []))


def _weakens(latest: RuleVersion, severity: str, params: dict | None, applies_to: dict | None) -> bool:
    """Lower severity, a required symbol dropped, or a market dropped: each makes the rule catch less."""
    return (SEVERITIES.index(severity) > SEVERITIES.index(latest.severity)
            or _drops(latest.params, params, "required") or _drops(latest.applies_to, applies_to, "markets"))


def add_version(session: Session, code: str, actor_id: uuid.UUID, *, severity: str, effective_from: datetime,
                params: dict | None, applies_to: dict | None, citation_doc: str | None, citation_clause: str | None,
                citation_version: str | None, source_url: str | None, reason: str) -> dict[str, Any]:
    """Make a new version now, or, when the rule would catch less (lower severity, a symbol or market dropped),
    file a proposal for a second person to approve."""
    _check(severity, effective_from)
    rule = _rule(session, code)
    latest = _latest(session, rule)
    if effective_from < datetime.now(UTC) - timedelta(minutes=5):    # skew allowance; a past start rewrites history
        raise ValidationFailed("effective_from cannot be in the past: decisions already made used the old version")
    if rule.check_type == rulebase.SYMBOL_CHECK_TYPE:     # refuse a malformed scope outright, not as a proposal
        _check_symbol_scope(latest.applies_to if applies_to is None else applies_to,
                            latest.params if params is None else params)
    if _weakens(latest, severity, params, applies_to):
        payload = {"severity": severity, "effective_from": effective_from.isoformat(), "params": params,
                   "applies_to": applies_to, "citation_doc": citation_doc, "citation_clause": citation_clause,
                   "citation_version": citation_version, "source_url": source_url}
        proposal = RuleChangeProposal(rule_id=rule.id, payload=payload, reason=reason, proposed_by=actor_id)
        session.add(proposal)
        session.flush()
        audit.append(session, actor_type="user", actor_id=actor_id, action="rule.change_proposed",
                     object_type="rule_change_proposal", object_id=proposal.id,
                     before={"code": code, "severity": latest.severity}, after={"severity": severity}, reason=reason)
        return {"proposal_id": proposal.id, "status": "pending", "needs": "approval by a second person"}
    return _create_version(session, rule, latest, actor_id, severity=severity, effective_from=effective_from,
                           params=params, applies_to=applies_to, citation_doc=citation_doc,
                           citation_clause=citation_clause, citation_version=citation_version,
                           source_url=source_url, reason=reason)


def _create_version(session: Session, rule: Rule, latest: RuleVersion, actor_id: uuid.UUID, *, severity: str,
                    effective_from: datetime, params: dict | None, applies_to: dict | None,
                    citation_doc: str | None, citation_clause: str | None, citation_version: str | None,
                    source_url: str | None, reason: str) -> dict[str, Any]:
    code = rule.code
    if effective_from <= latest.effective_from:
        raise Conflict("effective_from must be after the latest version's start")
    # What the request leaves out carries over from the version it replaces, so a severity bump cannot drop the scope.
    params = latest.params if params is None else params
    applies_to = latest.applies_to if applies_to is None else applies_to
    if rule.check_type == rulebase.SYMBOL_CHECK_TYPE:
        _check_symbol_scope(applies_to, params)
        _check_markets_free(session, applies_to["markets"], effective_from, rule.id)
    if latest.effective_to is None:
        session.execute(sa.update(RuleVersion).where(RuleVersion.id == latest.id).values(effective_to=effective_from))
    elif latest.effective_to > effective_from:
        raise Conflict("the latest version already has an end date after this start")
    version = RuleVersion(rule_id=rule.id, version_no=latest.version_no + 1, params=params, applies_to=applies_to,
                          severity=severity, citation_doc=citation_doc, citation_clause=citation_clause,
                          citation_version=citation_version, source_url=source_url, effective_from=effective_from,
                          supersedes_id=latest.id)
    session.add(version)
    session.flush()
    audit.append(session, actor_type="user", actor_id=actor_id, action="rule.versioned", object_type="rule_version",
                 object_id=version.id, before={"version_no": latest.version_no, "severity": latest.severity},
                 after={"code": code, "version_no": version.version_no, "severity": severity,
                        "effective_from": effective_from.isoformat()}, reason=reason)
    return _version_out(version, datetime.now(UTC))


def add_rule(session: Session, actor_id: uuid.UUID, *, code: str, title: str, check_type: str, severity: str,
             effective_from: datetime, params: dict, applies_to: dict, citation_doc: str | None,
             citation_clause: str | None, citation_version: str | None, source_url: str | None,
             reason: str) -> dict[str, Any]:
    _check(severity, effective_from)
    if check_type not in NEW_RULE_CHECK_TYPES:
        raise ValidationFailed(f"new rules can use check types: {', '.join(NEW_RULE_CHECK_TYPES)}. "
                               "The hard checks are code and can only get new versions.")
    if code.startswith(rulebase.CODE_PREFIX):
        raise ValidationFailed(f"codes starting with {rulebase.CODE_PREFIX} are reserved for the built-in checks")
    if session.scalar(sa.select(Rule.id).where(Rule.code == code)):
        raise Conflict("a rule with this code already exists")
    if check_type == rulebase.SYMBOL_CHECK_TYPE:
        _check_symbol_scope(applies_to, params)
        _check_markets_free(session, applies_to["markets"], effective_from, None)
    rule = Rule(code=code, title=title, kind="soft" if check_type == "text_semantic" else "hard", check_type=check_type)
    session.add(rule)
    session.flush()
    version = RuleVersion(rule_id=rule.id, version_no=1, params=params, applies_to=applies_to, severity=severity,
                          citation_doc=citation_doc, citation_clause=citation_clause,
                          citation_version=citation_version, source_url=source_url, effective_from=effective_from)
    session.add(version)
    session.flush()
    audit.append(session, actor_type="user", actor_id=actor_id, action="rule.created", object_type="rule_version",
                 object_id=version.id, after={"code": code, "version_no": 1, "severity": severity}, reason=reason)
    return history(session, code)


def _proposal_out(p: RuleChangeProposal, code: str) -> dict[str, Any]:
    return {"id": p.id, "code": code, "status": p.status, "reason": p.reason, "proposed_by": p.proposed_by,
            "proposed_at": p.proposed_at, "severity": p.payload["severity"], "decided_by": p.decided_by,
            "decided_at": p.decided_at, "decision_comment": p.decision_comment}


def proposals(session: Session, status: str | None = None) -> list[dict[str, Any]]:
    q = sa.select(RuleChangeProposal, Rule.code).join(Rule, Rule.id == RuleChangeProposal.rule_id)
    if status:
        q = q.where(RuleChangeProposal.status == status)
    return [_proposal_out(p, code) for p, code in session.execute(q.order_by(RuleChangeProposal.proposed_at.desc()))]


def decide_proposal(session: Session, proposal_id: uuid.UUID, actor_id: uuid.UUID, outcome: str,
                    comment: str | None) -> dict[str, Any]:
    """Approve (which creates the version) or reject. The proposer cannot decide their own proposal."""
    p = session.get(RuleChangeProposal, proposal_id, with_for_update=True)
    if p is None:
        raise NotFound("proposal not found")
    if p.status != "pending":
        raise Conflict("this proposal was already decided")
    if p.proposed_by == actor_id:
        raise PermissionDenied("a proposal needs a second person: you cannot decide your own")
    if outcome == "rejected" and not comment:
        raise ValidationFailed("a rejection needs a comment")
    rule = get_required(session, Rule, p.rule_id)
    result: dict[str, Any] = {}
    if outcome == "approved":
        d = p.payload
        result = _create_version(session, rule, _latest(session, rule), p.proposed_by,
                                 severity=d["severity"],
                                 effective_from=max(datetime.fromisoformat(d["effective_from"]), datetime.now(UTC)),
                                 params=d["params"], applies_to=d["applies_to"], citation_doc=d["citation_doc"],
                                 citation_clause=d["citation_clause"], citation_version=d["citation_version"],
                                 source_url=d["source_url"], reason=p.reason)
    p.status, p.decided_by, p.decided_at, p.decision_comment = outcome, actor_id, datetime.now(UTC), comment
    audit.append(session, actor_type="user", actor_id=actor_id, action=f"rule.change_{outcome}",
                 object_type="rule_change_proposal", object_id=p.id, after={"code": rule.code}, reason=comment)
    return {**_proposal_out(p, rule.code), "version": result or None}
