from __future__ import annotations

import base64
import uuid
from datetime import datetime

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import change_impact
from app.api.deps import Principal, get_session, require_roles
from app.api.schemas import ChangeIn, ChangeOut, ChangePage, ImpactItemOut, ImpactPage
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import ApprovedText, ChangeEvent, ImpactItem, ProductField, RuleVersion
from app.services import audit

router = APIRouter(prefix="/changes", tags=["changes"])
SUBMIT = ("admin", "regulatory", "labeling_engineer")
RUN = ("admin", "regulatory", "labeling_engineer", "qa_reviewer")
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")
TABLES = {"product_field": ProductField, "rule_version": RuleVersion, "approved_text": ApprovedText}


def _encode(received_at: datetime, event_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{received_at.isoformat()}|{event_id}".encode()).decode()


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        stamp, ident = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(stamp), uuid.UUID(ident)
    except Exception as exc:
        raise ValidationFailed("bad cursor") from exc


def _event(session: Session, change_id: uuid.UUID) -> ChangeEvent:
    event = session.get(ChangeEvent, change_id)
    if event is None:
        raise NotFound("change not found")
    return event


@router.post("", response_model=ChangeOut, status_code=201)
def submit(body: ChangeIn, response: Response, principal: Principal = Depends(require_roles(*SUBMIT)),
           session: Session = Depends(get_session)) -> ChangeEvent:
    """Idempotent on (source_system, source_record_id): the same record again returns the stored change."""
    payload = body.payload.model_dump(mode="json")
    existing = session.scalar(sa.select(ChangeEvent).where(
        ChangeEvent.source_system == body.source_system, ChangeEvent.source_record_id == body.source_record_id))
    if existing is not None:
        if existing.type != body.type or existing.payload != payload:
            raise Conflict("this source record was already received with different content")
        response.status_code = 200
        return existing
    for item in body.payload.changed:
        if session.get(TABLES[item.object_type], item.id) is None:
            raise ValidationFailed(f"{item.object_type} {item.id} does not exist")
    event = ChangeEvent(type=body.type, source_system=body.source_system,
                        source_record_id=body.source_record_id, payload=payload)
    try:
        with session.begin_nested():
            session.add(event)
            session.flush()
    except IntegrityError as exc:  # two requests raced; the other one won
        raise Conflict("this source record was just received by another request") from exc
    audit.append(session, actor_type="user", actor_id=principal.user.id, action="change.received",
                 object_type="change_event", object_id=event.id,
                 after={"type": event.type, "source_system": event.source_system,
                        "source_record_id": event.source_record_id, "objects": len(body.payload.changed)})
    return event


@router.get("", response_model=ChangePage)
def list_changes(limit: int = Query(50, ge=1, le=200), cursor: str | None = None,
                 _: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> ChangePage:
    stmt = sa.select(ChangeEvent).order_by(ChangeEvent.received_at.desc(), ChangeEvent.id.desc()).limit(limit + 1)
    if cursor:
        at, ident = _decode(cursor)
        stmt = stmt.where(sa.tuple_(ChangeEvent.received_at, ChangeEvent.id) < sa.tuple_(at, ident))
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    return ChangePage(items=[ChangeOut.model_validate(r) for r in rows],
                      next_cursor=_encode(rows[-1].received_at, rows[-1].id) if more else None)


@router.get("/{change_id}", response_model=ChangeOut)
def get_change(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
               session: Session = Depends(get_session)) -> ChangeEvent:
    return _event(session, change_id)


@router.post("/{change_id}/impact", status_code=201)
def run_impact(change_id: uuid.UUID, response: Response, principal: Principal = Depends(require_roles(*RUN)),
               session: Session = Depends(get_session)) -> dict[str, int | str]:
    """Run Agent 1. Running it again returns the stored result instead of duplicating it."""
    event = _event(session, change_id)
    if event.status != "received":
        response.status_code = 200
        n = session.scalar(sa.select(sa.func.count()).select_from(ImpactItem)
                           .where(ImpactItem.change_event_id == event.id)) or 0
        return {"status": event.status, "labels": n}
    items = change_impact.run(session, event.id, actor_id=principal.user.id)
    return {"status": event.status, "labels": len(items)}


@router.get("/{change_id}/impact", response_model=ImpactPage)
def get_impact(change_id: uuid.UUID, limit: int = Query(100, ge=1, le=1000), cursor: uuid.UUID | None = None,
               _: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> ImpactPage:
    _event(session, change_id)
    base = sa.select(ImpactItem).where(ImpactItem.change_event_id == change_id)
    total = session.scalar(sa.select(sa.func.count()).select_from(base.subquery())) or 0
    stmt = base.order_by(ImpactItem.id).limit(limit + 1)
    if cursor:
        stmt = stmt.where(ImpactItem.id > cursor)
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    return ImpactPage(total=total, items=[ImpactItemOut.model_validate(r) for r in rows],
                      next_cursor=str(rows[-1].id) if more else None)
