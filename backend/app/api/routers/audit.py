from __future__ import annotations

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Principal, get_session, require_roles
from app.api.schemas import AuditEventOut, AuditPage, VerifyOut
from app.core.errors import AuditChainBroken
from app.db.models import AuditEvent
from app.services import audit

router = APIRouter(prefix="/audit", tags=["audit"])
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")


@router.get("", response_model=AuditPage)
def list_events(object_type: str | None = None, object_id: str | None = None, action: str | None = None,
                limit: int = Query(100, ge=1, le=500), cursor: int | None = Query(None, ge=1),
                _: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> AuditPage:
    """Newest first. Pass next_cursor back as cursor for the next page."""
    stmt = sa.select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit + 1)
    for column, value in ((AuditEvent.object_type, object_type), (AuditEvent.object_id, object_id),
                          (AuditEvent.action, action)):
        if value is not None:
            stmt = stmt.where(column == value)
    if cursor is not None:
        stmt = stmt.where(AuditEvent.id < cursor)
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    return AuditPage(items=[AuditEventOut.model_validate(r) for r in rows],
                     next_cursor=str(rows[-1].id) if more else None)


@router.get("/verify", response_model=VerifyOut)
def verify_chain(_: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> VerifyOut:
    try:
        return VerifyOut(ok=True, checked=audit.verify(session))
    except AuditChainBroken as exc:
        return VerifyOut(ok=False, checked=0, broken_at=exc.event_id, reason=exc.reason)
