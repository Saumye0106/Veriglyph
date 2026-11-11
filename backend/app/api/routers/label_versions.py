from __future__ import annotations

import uuid

import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents import compliance
from app.api.deps import Principal, get_session, require_roles
from app.api.schemas import CheckRunOut, CheckSummary, FindingList, FindingOut
from app.core.errors import NotFound
from app.db.models import CheckRun, Finding, LabelElement, LabelVersion, Rule, RuleVersion
from app.rules.catalog import BLOCKING_SEVERITIES

router = APIRouter(prefix="/label-versions", tags=["checks"])
RUN = ("admin", "regulatory", "labeling_engineer", "qa_reviewer")
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")


def _version(session: Session, version_id: uuid.UUID) -> LabelVersion:
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    return lv


@router.post("/{version_id}/check", response_model=CheckSummary, status_code=201)
def run_check(version_id: uuid.UUID, principal: Principal = Depends(require_roles(*RUN)),
              session: Session = Depends(get_session)) -> CheckSummary:
    """Run Agent 2 (hard checks). Each call stores a new check run; the latest one is the current result."""
    _version(session, version_id)
    run = compliance.run(session, version_id, actor_id=principal.user.id)
    findings = list(session.scalars(sa.select(Finding).where(Finding.check_run_id == run.id)))
    return CheckSummary(check_run_id=run.id, findings=len(findings), rule_base_hash=run.rule_base_hash,
                        blocking=sum(f.severity in BLOCKING_SEVERITIES for f in findings))


@router.get("/{version_id}/findings", response_model=FindingList)
def list_findings(version_id: uuid.UUID, run_id: uuid.UUID | None = None,
                  _: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> FindingList:
    """Findings of the latest check run, or of the run given."""
    _version(session, version_id)
    stmt = sa.select(CheckRun).where(CheckRun.label_version_id == version_id)
    stmt = stmt.where(CheckRun.id == run_id) if run_id else stmt.order_by(CheckRun.started_at.desc()).limit(1)
    run = session.scalars(stmt).first()
    if run is None:
        if run_id:
            raise NotFound("check run not found for this label version")
        return FindingList(check_run=None, findings=[])
    rows = session.execute(
        sa.select(Finding, Rule.code, RuleVersion.citation_doc, RuleVersion.citation_clause, LabelElement.element_key)
        .join(RuleVersion, RuleVersion.id == Finding.rule_version_id)
        .join(Rule, Rule.id == RuleVersion.rule_id)
        .outerjoin(LabelElement, LabelElement.id == Finding.label_element_id)
        .where(Finding.check_run_id == run.id).order_by(Finding.severity, Rule.code, Finding.id)).all()
    return FindingList(
        check_run=CheckRunOut.model_validate(run),
        findings=[FindingOut(
            id=f.id, rule_version_id=f.rule_version_id, rule_code=code, citation_doc=doc, citation_clause=clause,
            kind=f.kind, severity=f.severity, blocking=f.severity in BLOCKING_SEVERITIES, element_key=key,
            expected=f.expected, found=f.found, message=f.message, suggested_fix=f.suggested_fix, status=f.status)
            for f, code, doc, clause, key in rows])
