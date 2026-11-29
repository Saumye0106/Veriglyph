"""Proposed corrections for a label version's findings.

Only deterministic ones: the correct value must follow from the product master, the approved text or the barcode
itself. Nothing here writes new wording. Anything that needs a person's decision (a date, a barcode structure, a missing
input) is returned as `manual` with the rule's fix text, so the engineer sees it but is not offered a guess.
The server builds the edits itself when a fix is applied; the client never sends proposed values back.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, replace

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import compliance
from app.core.errors import NotFound
from app.db.lookup import get_required
from app.db.models import Finding, Label, LabelElement, LabelVersion, Rule, RuleVersion, Variant
from app.rules.hard_checks import _AI, gtin_check_ok, parse_gs1
from app.services import review
from app.services.versions import Edit


@dataclass(frozen=True)
class Fix:
    finding_id: uuid.UUID
    rule: str                    # catalog rule id, e.g. "storage_range_mismatch"
    action: str                  # "set", "add", "remove" or "manual"
    element_key: str | None
    value: str | None
    summary: str                 # one plain sentence for the engineer
    current: str | None = None   # what the element says now, so the screen can show before and after

    def edit(self) -> Edit | None:
        if self.element_key is None:
            return None
        if self.action == "set":
            return Edit(self.element_key, self.value or "")
        if self.action == "add":
            return Edit(self.element_key, self.value or "", element_type="symbol")
        if self.action == "remove":
            return Edit(self.element_key, "", remove=True)
        return None


def _hri(barcode_text: str) -> str:
    return " ".join(f"({ai}) {val.strip()}" for ai, val in _AI.findall(barcode_text))


def _with_gtin(text: str, gtin: str) -> str:
    return re.sub(r"\(01\)(\s*)\d*", lambda m: f"(01){m.group(1)}{gtin}", text, count=1)


def propose(session: Session, version_id: uuid.UUID) -> list[Fix]:
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    run = review.latest_check(session, lv.id)
    if run is None:
        return []
    label = get_required(session, Label, lv.label_id)
    variant = get_required(session, Variant, label.variant_id)
    elements = {e.element_key: e for e in session.scalars(sa.select(LabelElement).where(
        LabelElement.label_version_id == lv.id).order_by(LabelElement.position))}
    master = compliance.variant_dict(session, variant)
    rows = session.execute(sa.select(Finding, Rule.check_type)
                           .join(RuleVersion, RuleVersion.id == Finding.rule_version_id)
                           .join(Rule, Rule.id == RuleVersion.rule_id)
                           .where(Finding.check_run_id == run.id).order_by(review.SEVERITY_ORDER, Finding.id)).all()
    out: list[Fix] = []
    for f, rule in rows:
        out.extend(_fix_for(session, f, rule, label, elements, master))
    # The printed text must follow the barcode as it will be after the fixes, not as it is now.
    barcode = next((x.value for x in out if x.action == "set" and x.element_key == "udi_barcode"), None)
    if barcode is not None:
        out = [replace(x, value=_hri(barcode)) if x.rule == "barcode_hri_mismatch" and x.action == "set"
               else x for x in out]
    return [replace(x, current=elements[x.element_key].value) if x.element_key in elements else x for x in out]


def _fix_for(session: Session, f: Finding, rule: str, label: Label, elements: dict[str, LabelElement],
             master: dict) -> list[Fix]:
    def manual() -> list[Fix]:
        key = element.element_key if element is not None else None
        return [Fix(f.id, rule, "manual", key, None, f.suggested_fix or f.message)]

    element = session.get(LabelElement, f.label_element_id) if f.label_element_id else None
    if rule == "storage_range_mismatch" and master.get("storage_c"):
        lo, hi = master["storage_c"]
        return [Fix(f.id, rule, "set", "storage_c", f"{lo}-{hi} C",
                    f"Set the storage range to {lo}-{hi} C, as in the product master.")]
    if rule == "stale_approved_text" and element is not None and f.expected:
        return [Fix(f.id, rule, "set", element.element_key, f.expected, "Use the current approved wording.")]
    if rule == "claim_contradicts_master" and "text_nrl_claim" in elements:
        return [Fix(f.id, rule, "remove", "text_nrl_claim", None,
                    "Remove the latex-free claim. The product master says the product contains natural rubber latex.")]
    if rule == "barcode_hri_mismatch" and "udi_barcode" in elements:
        return [Fix(f.id, rule, "set", "udi_hri", _hri(elements["udi_barcode"].value),
                    "Rebuild the printed UDI text from the barcode data.")]
    if rule in ("gtin_wrong_variant", "gtin_check_digit") and "udi_barcode" in elements:
        gtin = (master.get("gtin_by_level") or {}).get(label.packaging_level)
        current = parse_gs1(elements["udi_barcode"].value).get("01")
        if gtin and len(gtin) == 14 and gtin_check_ok(gtin) and current != gtin:
            fixes = [Fix(f.id, rule, "set", "udi_barcode", _with_gtin(elements["udi_barcode"].value, gtin),
                         f"Use the GTIN from the product master for this packaging level ({gtin}).")]
            if "udi_hri" in elements:
                fixes.append(Fix(f.id, rule, "set", "udi_hri", _with_gtin(elements["udi_hri"].value, gtin),
                                 "Keep the printed UDI text in step with the barcode."))
            return fixes
        return manual()
    if rule in ("missing_symbol", "symbol_presence") and f.found.startswith("missing:"):
        missing = [s.strip() for s in f.found.removeprefix("missing:").split(",") if s.strip()]
        return [Fix(f.id, rule, "add", f"symbol:{s}", s, f"Add the {s.replace('_', ' ')} symbol.") for s in missing]
    return manual()


def edits_for(session: Session, version_id: uuid.UUID, finding_ids: list[uuid.UUID]) -> list[Edit]:
    """The edits that fix the given findings, built here from the current proposals."""
    wanted = set(finding_ids)
    seen: dict[tuple[str, str], Edit] = {}
    for fx in propose(session, version_id):
        edit = fx.edit()
        if fx.finding_id in wanted and edit is not None:
            seen[(edit.element_key, str(edit.remove))] = edit     # one edit per element even if two findings agree
    return list(seen.values())

