"""Soft checks: wording problems the hard rules cannot catch (PRD FR-12).

A judge (an LLM in production, a stand-in in tests) is asked one narrow question at a time: does this piece of label
text break this passage of a rule? Every finding must cite a retrieved passage; a verdict without one is dropped
(`passages.supported`). Soft findings are advisory: their severity is capped at SOFT_MAX_SEVERITY so they never
block a review, because there is no waiver path yet for a judge's false alarm. With no judge configured nothing runs.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from app.db.models import CheckRun, Finding, LabelElement, RuleVersion
from app.services import passages

SOFT_MAX_SEVERITY = "minor"
SEVERITY_ORDER = ("critical", "major", "minor", "info")
TEXT_TYPES = ("text", "warning", "claim")


@dataclass(frozen=True)
class Verdict:
    violates: bool
    found: str = ""
    explanation: str = ""
    suggested_fix: str | None = None


class Judge(Protocol):
    def __call__(self, text: str, passage: str) -> Verdict: ...


def capped(severity: str) -> str:
    """The rule's severity, but no stronger than SOFT_MAX_SEVERITY."""
    i = max(SEVERITY_ORDER.index(severity), SEVERITY_ORDER.index(SOFT_MAX_SEVERITY))
    return SEVERITY_ORDER[i]


def run(session: Session, run_: CheckRun, elements: list[LabelElement], judge: Judge | None,
        in_force: list[RuleVersion]) -> list[Finding]:
    """Judge each text element against the closest soft-rule passages and store the supported findings."""
    if judge is None or not in_force:
        return []
    soft_ids = {v.id for v in in_force}
    out: list[Finding] = []
    for el in elements:
        if el.element_type not in TEXT_TYPES or not (el.value or "").strip():
            continue
        for hit in passages.search(session, el.value, k=5):
            if hit.rule_version_id not in soft_ids or passages.supported([hit]) is None:
                continue
            verdict = judge(el.value, hit.text)
            if not verdict.violates:
                continue
            rv = next(v for v in in_force if v.id == hit.rule_version_id)
            f = Finding(check_run_id=run_.id, label_element_id=el.id, rule_version_id=rv.id, passage_id=hit.passage_id,
                        severity=capped(rv.severity), kind="soft", expected=hit.text[:500],
                        found=(verdict.found or el.value)[:500],
                        message=f"Wording ({hit.rule_code}): "
                                f"{verdict.explanation or 'conflicts with the cited passage'}",
                        suggested_fix=verdict.suggested_fix)
            session.add(f)
            out.append(f)
    session.flush()
    return out

