from __future__ import annotations

import base64
import uuid
from datetime import datetime

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import change_impact
from app.api.deps import DB, READ, RELEASE, RUN, SUBMIT, Principal, require_roles
from app.api.schemas import ChangeIn, ChangeOut, ChangePage, DraftSummary, ImpactItemOut, ImpactPage
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import ApprovedText, ChangeEvent, ImpactItem, ProductField, RuleVersion
from app.services import agentwork, audit, dismissal, drafts, workboard

router = APIRouter(prefix="/changes", tags=["changes"])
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
           session: Session = DB) -> ChangeEvent:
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
                 status: str | None = Query(None, pattern="^(received|analyzed)$"),
                 _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> ChangePage:
    stmt = sa.select(ChangeEvent).order_by(ChangeEvent.received_at.desc(), ChangeEvent.id.desc()).limit(limit + 1)
    if status:
        stmt = stmt.where(ChangeEvent.status == status)
    if cursor:
        at, ident = _decode(cursor)
        stmt = stmt.where(sa.tuple_(ChangeEvent.received_at, ChangeEvent.id) < sa.tuple_(at, ident))
    rows = list(session.scalars(stmt))
    more = len(rows) > limit
    rows = rows[:limit]
    counts = dict(session.execute(
        sa.select(ImpactItem.change_event_id, sa.func.count()).where(
            ImpactItem.change_event_id.in_([r.id for r in rows]), ImpactItem.accepted.is_not(False))
        .group_by(ImpactItem.change_event_id)).all())
    items = []
    for r in rows:
        out = ChangeOut.model_validate(r)
        out.impacted = counts.get(r.id, 0) if r.status != "received" else None
        items.append(out)
    return ChangePage(items=items,
                      next_cursor=_encode(rows[-1].received_at, rows[-1].id) if more else None)


@router.get("/{change_id}", response_model=ChangeOut)
def get_change(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
               session: Session = DB) -> ChangeEvent:
    return _event(session, change_id)


@router.post("/{change_id}/impact", status_code=201)
def run_impact(change_id: uuid.UUID, response: Response, principal: Principal = Depends(require_roles(*RUN)),
               session: Session = DB) -> dict[str, int | str]:
    """Run Agent 1. Running it again returns the stored result instead of duplicating it."""
    event = _event(session, change_id)
    if event.status != "received":
        response.status_code = 200
        n = session.scalar(sa.select(sa.func.count()).select_from(ImpactItem)
                           .where(ImpactItem.change_event_id == event.id, ImpactItem.accepted.is_not(False))) or 0
        return {"status": event.status, "labels": n}
    items = change_impact.run(session, event.id, actor_id=principal.user.id)
    return {"status": event.status, "labels": len(items)}


@router.get("/{change_id}/impact", response_model=ImpactPage)
def get_impact(change_id: uuid.UUID, limit: int = Query(100, ge=1, le=1000), cursor: uuid.UUID | None = None,
               market: str | None = None, language: str | None = None,
               stage: str | None = Query(None, pattern="^(" + "|".join(workboard.STAGES) + ")$"),
               _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> ImpactPage:
    """Impacted labels with market, language and how far each has got. Filter by market, language or stage."""
    _event(session, change_id)
    total, rows, nxt = workboard.page(session, change_id, limit, cursor, market, language, stage)
    return ImpactPage(total=total, items=[ImpactItemOut(**r) for r in rows], next_cursor=str(nxt) if nxt else None)


@router.get("/{change_id}/progress")
def get_progress(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                 session: Session = DB) -> dict[str, int]:
    """Counts for the pipeline: impacted, drafted, checked, blocking, in review, approved, released."""
    _event(session, change_id)
    return workboard.progress(session, change_id)


@router.get("/{change_id}/impact/ids")
def get_impact_ids(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                   session: Session = DB) -> dict[str, list[str]]:
    """Ids of every impacted label, for drawing the label field."""
    _event(session, change_id)
    return {"label_ids": [str(i) for i in workboard.impacted_label_ids(session, change_id)]}


@router.post("/{change_id}/drafts", response_model=DraftSummary, status_code=201)
def prepare_drafts(change_id: uuid.UUID, limit: int = Query(50, ge=1, le=200),
                   principal: Principal = Depends(require_roles("labeling_engineer")),
                   session: Session = DB) -> dict:
    """Create and check one draft per impacted label that has none yet, up to `limit` per call."""
    return drafts.prepare(session, change_id, principal.user.id, limit)


@router.get("/{change_id}/activity")
def get_activity(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> dict:
    """What Agent 1 and Agent 2 did for this change: when, how much, with which rule base."""
    return agentwork.activity(session, change_id)


@router.post("/{change_id}/fixes/apply", status_code=201)
def apply_fixes(change_id: uuid.UUID, limit: int = Query(50, ge=1, le=200),
                principal: Principal = Depends(require_roles("labeling_engineer")), session: Session = DB) -> dict:
    """Apply every deterministic fix Agent 2 proposes to the blocked drafts of this change, up to `limit` drafts."""
    return agentwork.fix_blocked(session, change_id, principal.user.id, limit)


class DismissIn(BaseModel):
    reason: str


@router.get("/{change_id}/impact/dismissed")
def list_dismissed(change_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                   session: Session = DB) -> list[dict]:
    """Labels a person marked not affected, with the reason given."""
    _event(session, change_id)
    return dismissal.dismissed(session, change_id)


@router.post("/{change_id}/impact/{impact_id}/dismiss")
def dismiss_impact(change_id: uuid.UUID, impact_id: uuid.UUID, body: DismissIn,
                   principal: Principal = Depends(require_roles(*RELEASE)), session: Session = DB) -> dict[str, str]:
    """Mark an affected label not affected, with a written reason. Only before a review exists for the change."""
    dismissal.dismiss(session, change_id, impact_id, body.reason, principal.user.id)
    return {"status": "dismissed"}


@router.post("/{change_id}/impact/{impact_id}/restore")
def restore_impact(change_id: uuid.UUID, impact_id: uuid.UUID,
                   principal: Principal = Depends(require_roles(*RELEASE)), session: Session = DB) -> dict[str, str]:
    """Undo a dismissal, as long as no review exists for the change."""
    dismissal.restore(session, change_id, impact_id, principal.user.id)
    return {"status": "restored"}
