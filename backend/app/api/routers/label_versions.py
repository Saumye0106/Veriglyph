from __future__ import annotations

import uuid

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.agents import compliance
from app.api.deps import DB, READ, RUN, Principal, require_roles
from app.api.schemas import CheckRunOut, CheckSummary, FindingList, FindingOut, FixIn, FixList, FixOut, FixResult
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import CheckRun, Finding, LabelElement, LabelVersion, Rule, RuleVersion
from app.rules.catalog import BLOCKING_SEVERITIES
from app.services import agentwork, fixes, review, trace, trace_pdf, versions

router = APIRouter(prefix="/label-versions", tags=["checks"])


def _version(session: Session, version_id: uuid.UUID) -> LabelVersion:
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    return lv


@router.post("/{version_id}/check", response_model=CheckSummary, status_code=201)
def run_check(version_id: uuid.UUID, principal: Principal = Depends(require_roles(*RUN)),
              session: Session = DB) -> CheckSummary:
    """Run Agent 2 (hard checks). Each call stores a new check run; the latest one is the current result."""
    if _version(session, version_id).state == "released":
        raise Conflict("this version is released; its check results are part of a signed package")
    run = compliance.run(session, version_id, actor_id=principal.user.id)
    findings = list(session.scalars(sa.select(Finding).where(Finding.check_run_id == run.id)))
    return CheckSummary(check_run_id=run.id, findings=len(findings), rule_base_hash=run.rule_base_hash,
                        blocking=sum(f.severity in BLOCKING_SEVERITIES for f in findings))


@router.get("/{version_id}/findings", response_model=FindingList)
def list_findings(version_id: uuid.UUID, run_id: uuid.UUID | None = None,
                  _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> FindingList:
    """Findings of the latest check run, or of the run given."""
    _version(session, version_id)
    stmt = sa.select(CheckRun).where(CheckRun.label_version_id == version_id)
    if run_id:
        stmt = stmt.where(CheckRun.id == run_id)
    else:
        stmt = stmt.order_by(CheckRun.started_at.desc(), CheckRun.id.desc()).limit(1)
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
        .where(Finding.check_run_id == run.id).order_by(review.SEVERITY_ORDER, Rule.code, Finding.id)).all()
    return FindingList(
        check_run=CheckRunOut.model_validate(run),
        findings=[FindingOut(
            id=f.id, rule_version_id=f.rule_version_id, rule_code=code, citation_doc=doc, citation_clause=clause,
            kind=f.kind, severity=f.severity, blocking=f.severity in BLOCKING_SEVERITIES, element_key=key,
            expected=f.expected, found=f.found, message=f.message, suggested_fix=f.suggested_fix, status=f.status)
            for f, code, doc, clause, key in rows])


@router.get("/{version_id}/fixes", response_model=FixList)
def list_fixes(version_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> FixList:
    """What can be corrected for the latest check of this version, and what needs a person's decision."""
    _version(session, version_id)
    return FixList(version_id=version_id, fixes=[FixOut(**vars(f)) for f in fixes.propose(session, version_id)])


@router.post("/{version_id}/fix", response_model=FixResult, status_code=201)
def apply_fix(version_id: uuid.UUID, body: FixIn, principal: Principal = Depends(require_roles("labeling_engineer")),
              session: Session = DB) -> FixResult:
    """Make a new draft from this version with the chosen corrections, then check it again.

    The edits for `finding_ids` are built on the server from the current proposals, so a client cannot slip in other
    values. The new draft keeps the link to the change the old one answered, so the work board follows it.
    """
    base = _version(session, version_id)
    if base.state not in ("draft", "rejected"):
        raise Conflict(f"a {base.state} version cannot be fixed; only a draft or a rejected one")
    edits = fixes.edits_for(session, version_id, body.finding_ids)
    edits += [versions.Edit(e.element_key, e.value, e.element_type) for e in body.edits]
    if not edits:
        raise ValidationFailed("nothing to apply: pick findings that have a proposed fix, or give edits")
    tag = (base.content or {}).get("created_for_change")
    new = versions.create_version(session, base.label_id, principal.user.id, edits, from_version_id=base.id,
                                  change_event_id=uuid.UUID(tag) if tag else None)
    run = compliance.run(session, new.id, actor_id=principal.user.id)
    found = list(session.scalars(sa.select(Finding).where(Finding.check_run_id == run.id)))
    return FixResult(version_id=new.id, version_no=new.version_no, check=CheckSummary(
        check_run_id=run.id, findings=len(found), rule_base_hash=run.rule_base_hash,
        blocking=sum(f.severity in BLOCKING_SEVERITIES for f in found)))


@router.get("/{version_id}/checklist")
def get_checklist(version_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                  session: Session = DB) -> dict:
    """Every rule in force for this label, marked passed, found or could not run, from the latest check."""
    return agentwork.checklist(session, version_id)


@router.get("/{version_id}/trace")
def get_trace(version_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> dict:
    """Each element with its source and findings, plus the change, review and release."""
    return trace.trace(session, version_id)


@router.get("/{version_id}/export")
def get_export(version_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> dict:
    """The trace and the audit events for this version as JSON, with the whole chain re-verified."""
    return trace.export(session, version_id)


@router.get("/{version_id}/export.pdf")
def get_export_pdf(version_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                   session: Session = DB) -> Response:
    """The same trace and trail as a readable PDF."""
    pdf = trace_pdf.render(trace.export(session, version_id))
    return Response(pdf, media_type="application/pdf",
                    headers={"content-disposition": f'attachment; filename="label-version-{version_id}.pdf"'})
