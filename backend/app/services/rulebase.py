"""Rule selection and the rule-base fingerprint a check run is stamped with."""
from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.db.models import Rule, RuleVersion
from app.rules.catalog import CODE_PREFIX, RULES
from app.services import audit

EPOCH = datetime(2026, 10, 1, tzinfo=UTC)
SYMBOL_CHECK_TYPE = "symbol_presence"


def sync_hard_rules(session: Session, actor_id: uuid.UUID | None = None) -> int:
    """Create a rule and a version 1 for every hard check that has none yet. Safe to run again. Returns how many."""
    created = 0
    for r in RULES.values():
        code = CODE_PREFIX + r.rule_id
        if r.rule_id == "missing_symbol" or session.scalar(sa.select(Rule.id).where(Rule.code == code)):
            continue  # the symbol rule is per market and comes from the rule base data
        rule = Rule(code=code, title=r.title, kind="hard", check_type=r.rule_id)
        session.add(rule)
        session.flush()
        version = RuleVersion(
            rule_id=rule.id, version_no=1, params={}, applies_to={}, severity=r.severity,
            citation_doc="Internal hard check", citation_clause="TODO(verify)", citation_version="TODO(verify)",
            source_url="", effective_from=EPOCH)
        session.add(version)
        session.flush()
        audit.append(session, actor_type="user" if actor_id else "system", actor_id=actor_id,
                     action="rule.created", object_type="rule_version", object_id=version.id,
                     after={"code": code, "version_no": 1, "severity": r.severity})
        created += 1
    return created


def _in_force(at: datetime) -> sa.ColumnElement[bool]:
    return sa.and_(RuleVersion.effective_from <= at,
                   sa.or_(RuleVersion.effective_to.is_(None), RuleVersion.effective_to > at))


def hard_rule_versions(session: Session, at: datetime) -> dict[str, RuleVersion]:
    """The version in force for each catalog check, by rule id (highest if two overlap). Raises if one is missing."""
    found: dict[str, RuleVersion] = {}
    rows = session.execute(
        sa.select(Rule.code, RuleVersion).join(RuleVersion, RuleVersion.rule_id == Rule.id)
        .where(Rule.code.like(CODE_PREFIX + "%"), _in_force(at)).order_by(RuleVersion.version_no.desc())).all()
    for code, version in rows:
        found.setdefault(code.removeprefix(CODE_PREFIX), version)
    missing = [r for r in RULES if r != "missing_symbol" and r not in found]
    if missing:
        raise Conflict(f"rule base has no rule in force for: {', '.join(missing)} (run: python -m app.cli sync-rules)")
    return found


def symbol_rule_versions(session: Session, market: str, at: datetime) -> list[RuleVersion]:
    return list(session.scalars(
        sa.select(RuleVersion).join(Rule, Rule.id == RuleVersion.rule_id)
        .where(Rule.check_type == SYMBOL_CHECK_TYPE, RuleVersion.applies_to["markets"].contains([market]),
               _in_force(at))))


def symbol_rule_version(session: Session, market: str, at: datetime) -> RuleVersion | None:
    """The required-symbol rule version for a market, or None. Two in force at once is an error in the rule base."""
    versions = symbol_rule_versions(session, market, at)
    if len(versions) > 1:
        raise Conflict(f"{len(versions)} symbol rule versions are in force for market {market}")
    return versions[0] if versions else None


def soft_rule_versions(session: Session, at: datetime) -> list[RuleVersion]:
    """Soft (wording) rule versions in force. They are part of the rule base even when no judge is configured."""
    return list(session.scalars(sa.select(RuleVersion).join(Rule, Rule.id == RuleVersion.rule_id)
                                .where(Rule.kind == "soft", _in_force(at)).order_by(RuleVersion.id)))


def rule_base_hash(versions: list[RuleVersion]) -> str:
    """Fingerprint of exactly the rule versions a check used. If it changes, the old check is out of date."""
    return hashlib.sha256("\n".join(sorted(str(v.id) for v in versions)).encode()).hexdigest()


def versions_in_force(session: Session, market: str, at: datetime) -> list[RuleVersion]:
    """Every rule version a check of a label in this market would use right now."""
    versions = list(hard_rule_versions(session, at).values())
    symbol = symbol_rule_version(session, market, at)
    return versions + ([symbol] if symbol else []) + soft_rule_versions(session, at)


def current_rule_base_hash(session: Session, market: str) -> str:
    return rule_base_hash(versions_in_force(session, market, datetime.now(UTC)))
