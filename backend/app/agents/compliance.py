"""Agent 2: compliance checker, hard checks only (soft checks come later).

Reads one label version and the product master from the database, runs the deterministic checks in
app/rules/hard_checks.py, and stores the findings. No model calls here.
"""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db.lookup import get_required
from app.db.models import (
    ApprovedText,
    CheckRun,
    Finding,
    Label,
    LabelElement,
    LabelVersion,
    ProductField,
    RuleVersion,
    Variant,
)
from app.rules import catalog
from app.rules.hard_checks import Finding as RawFinding
from app.rules.hard_checks import run_hard_checks
from app.services import audit, rulebase, soft_checks

_NUM = r"[+-]?\d+(?:\.\d+)?"
_RANGE = re.compile(rf"^({_NUM})\s*C?\s*(?:-|to)\s*({_NUM})\s*C?$", re.IGNORECASE)


def _num(text: str) -> int | float:
    x = float(text)
    return int(x) if x.is_integer() else x


def _parse_range(text: str) -> list[int | float] | None:
    """A Celsius range as [low, high], or None when it cannot be read (including Fahrenheit: not converted).

    Reads '2-8 C', '2 °C – 8 °C', '2 to 8 °C', '+2 to +8' and '-25 to -15'."""
    t = re.sub(r"[\u2010-\u2015\u2212]", "-", text)           # hyphen, en dash, em dash, minus sign
    t = re.sub(r"[\u00b0\u00ba\u02da]", "", t).strip()        # degree signs
    m = _RANGE.match(t)
    return [_num(m.group(1)), _num(m.group(2))] if m else None


def label_dict(label: Label, elements: list[LabelElement]) -> tuple[dict, dict[str, uuid.UUID]]:
    e: dict = {"symbols": []}
    ids: dict[str, uuid.UUID] = {}
    for el in elements:
        k, v = el.element_key, el.value
        ids.setdefault(k, el.id)
        if k == "udi_barcode":
            e["barcode_data"] = v
        elif k == "udi_hri":
            e["hri_text"] = v
        elif k.startswith("symbol:"):
            e["symbols"].append(v)
        elif k == "storage_c":
            e["storage_c"] = _parse_range(v)
        elif k in ("text_single_use", "text_nrl_claim"):
            e[k] = v
    return ({"id": str(label.id), "language": label.language_code, "packaging_level": label.packaging_level,
             "elements": e}, ids)


def variant_dict(session: Session, variant: Variant) -> dict:
    """Master data from current product_field rows. Mock-PLM key convention: '<variant code>.<name>'."""
    prefix = variant.code + "."
    pattern = prefix.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%") + "%"
    rows = session.execute(sa.select(ProductField.key, ProductField.value).where(
        ProductField.product_id == variant.product_id, ProductField.valid_to.is_(None),
        ProductField.key.like(pattern, escape="\\"))).all()
    f = {k.removeprefix(prefix): v for k, v in rows}
    out: dict = {"gtin_by_level": {k.removeprefix("gtin."): v for k, v in f.items() if k.startswith("gtin.")}}
    if "gtin.unit" in f:
        out["gtin"] = f["gtin.unit"]
    if f.get("shelf_life_months", "").isdigit():
        out["shelf_life_months"] = int(f["shelf_life_months"])
    if f.get("contains_nrl") in ("true", "false"):
        out["contains_nrl"] = f["contains_nrl"] == "true"
    if "storage_c" in f:
        out["storage_c"] = _parse_range(f["storage_c"])
    return out


def approved_dict(session: Session) -> dict:
    out: dict = {}
    for key, lang, text in session.execute(
            sa.select(ApprovedText.key, ApprovedText.language_code, ApprovedText.text)
            .where(ApprovedText.status == "current")):
        out.setdefault(key, {})[lang] = text
    return out


def run(session: Session, label_version_id: uuid.UUID, actor_id: uuid.UUID | None = None,
        approved: dict | None = None, judge: soft_checks.Judge | None = None) -> CheckRun:
    """Check one label version and store a CheckRun with its findings. The caller owns the transaction.

    The ten hard checks always run. Soft (wording) checks run only when a judge is given."""
    lv = session.get(LabelVersion, label_version_id)
    if lv is None:
        raise NotFound("label version not found")
    label = get_required(session, Label, lv.label_id)
    variant = get_required(session, Variant, label.variant_id)
    elements = list(session.scalars(sa.select(LabelElement).where(LabelElement.label_version_id == lv.id)
                                    .order_by(LabelElement.position)))
    now = datetime.now(UTC)

    hard = rulebase.hard_rule_versions(session, now)
    symbol_rv = rulebase.symbol_rule_version(session, label.market_code, now)
    soft = rulebase.soft_rule_versions(session, now)
    versions: list[RuleVersion] = list(hard.values()) + ([symbol_rv] if symbol_rv else []) + soft
    required = symbol_rv.params.get("required") if symbol_rv else None

    label_d, element_ids = label_dict(label, elements)
    raw = run_hard_checks(label_d, variant_dict(session, variant), approved if approved is not None
                          else approved_dict(session), required)

    run_ = CheckRun(label_version_id=lv.id, rule_base_hash=rulebase.rule_base_hash(versions), status="running",
                    started_at=now)
    session.add(run_)
    session.flush()
    stored = [_store(session, run_, f, hard, symbol_rv, element_ids) for f in raw]
    stored += soft_checks.run(session, run_, elements, judge, soft)
    run_.status, run_.finished_at = "completed", datetime.now(UTC)
    actor = {"actor_type": "user", "actor_id": actor_id} if actor_id else {"actor_type": "agent"}
    for f in stored:
        audit.append(session, **actor, action="finding.created", object_type="finding", object_id=f.id,
                     after={"check_run_id": str(run_.id), "label_version_id": str(lv.id), "severity": f.severity,
                            "expected": f.expected, "found": f.found})
    blocking = sum(1 for f in stored if f.severity in catalog.BLOCKING_SEVERITIES)
    audit.append(session, **actor, action="check.completed", object_type="check_run", object_id=run_.id,
                 after={"label_version_id": str(lv.id), "findings": len(stored), "blocking": blocking,
                        "rule_base_hash": run_.rule_base_hash})
    session.flush()
    return run_


def _store(session: Session, run_: CheckRun, f: RawFinding, hard: dict[str, RuleVersion],
           symbol_rv: RuleVersion | None, element_ids: dict[str, uuid.UUID]) -> Finding:
    rule = catalog.RULES[f.rule_id]
    rv = symbol_rv if f.rule_id == catalog.MARKET_RULE and symbol_rv else hard[f.rule_id]
    row = Finding(
        check_run_id=run_.id, label_element_id=element_ids.get(rule.element_key) if rule.element_key else None,
        rule_version_id=rv.id, severity=rv.severity, kind="hard", expected=f.expected, found=f.found,
        message=f"{rule.title}: expected {f.expected}, found {f.found} (element {f.element})",
        suggested_fix=rule.fix(f))
    session.add(row)
    session.flush()
    return row
