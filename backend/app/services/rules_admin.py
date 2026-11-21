"""Rule base through the API (PRD FR-23, FR-24): list, add a rule, add a version. Prior versions are kept.

A version is never edited. Adding one closes the version in force at the new version's start date. Any change to the
rules in force changes the rule-base hash, so earlier check runs show as out of date (review.check_is_current).
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import Rule, RuleVersion
from app.services import audit, rulebase

SEVERITIES = ("critical", "major", "minor", "info")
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


def _check(severity: str, effective_from: datetime) -> None:
    if severity not in SEVERITIES:
        raise ValidationFailed(f"severity must be one of {', '.join(SEVERITIES)}")
    if effective_from.tzinfo is None:
        raise ValidationFailed("effective_from needs a time zone")


def add_version(session: Session, code: str, actor_id: uuid.UUID, *, severity: str, effective_from: datetime,
                params: dict | None, applies_to: dict | None, citation_doc: str | None, citation_clause: str | None,
                citation_version: str | None, source_url: str | None, reason: str) -> dict[str, Any]:
    _check(severity, effective_from)
    rule = _rule(session, code)
    latest = session.scalars(sa.select(RuleVersion).where(RuleVersion.rule_id == rule.id)
                             .order_by(RuleVersion.version_no.desc())).first()
    if effective_from <= latest.effective_from:
        raise Conflict("effective_from must be after the latest version's start")
    # What the request leaves out carries over from the version it replaces, so a severity bump cannot drop the scope.
    params = latest.params if params is None else params
    applies_to = latest.applies_to if applies_to is None else applies_to
    if rule.check_type == rulebase.SYMBOL_CHECK_TYPE:
        _check_symbol_scope(applies_to, params)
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
    if session.scalar(sa.select(Rule.id).where(Rule.code == code)):
        raise Conflict("a rule with this code already exists")
    if check_type == rulebase.SYMBOL_CHECK_TYPE:
        _check_symbol_scope(applies_to, params)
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
