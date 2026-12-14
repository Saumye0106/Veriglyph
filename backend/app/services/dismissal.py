"""A person can mark an affected label "not affected".

Everything downstream (progress, drafts, review, the release gate) already ignores impact items with accepted = false,
so this only sets the flag and records the reason in the audit trail. It is allowed only until a review exists for the
change, so nobody can remove a label from a review that is under way."""
from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import ChangeEvent, ImpactItem, ReviewRequest
from app.services import audit

MIN_REASON = 10


def _item(session: Session, change_id: uuid.UUID, impact_id: uuid.UUID) -> ImpactItem:
    event = session.get(ChangeEvent, change_id, with_for_update=True)   # see open_review: orders this against it
    item = session.get(ImpactItem, impact_id)
    if event is None or item is None or item.change_event_id != change_id:
        raise NotFound("affected label not found for this change")
    if session.scalar(sa.select(ReviewRequest.id).where(ReviewRequest.change_event_id == change_id).limit(1)):
        raise Conflict("a review is already open for this change, so labels can no longer be removed from it")
    return item


def dismiss(session: Session, change_id: uuid.UUID, impact_id: uuid.UUID, reason: str, actor: uuid.UUID) -> ImpactItem:
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise ValidationFailed(f"say why this label is not affected (at least {MIN_REASON} characters)")
    item = _item(session, change_id, impact_id)
    if item.accepted is False:
        raise Conflict("this label is already marked not affected")
    before = item.accepted
    item.accepted = False
    audit.append(session, actor_type="user", actor_id=actor, action="impact_item.dismissed", object_type="impact_item",
                 object_id=item.id, before={"accepted": before}, after={"accepted": False, "reason": reason,
                 "label_id": str(item.label_id), "change_event_id": str(change_id)}, reason=reason)
    return item


def restore(session: Session, change_id: uuid.UUID, impact_id: uuid.UUID, actor: uuid.UUID) -> ImpactItem:
    item = _item(session, change_id, impact_id)
    if item.accepted is not False:
        raise Conflict("this label is not marked not affected")
    item.accepted = None
    audit.append(session, actor_type="user", actor_id=actor, action="impact_item.restored", object_type="impact_item",
                 object_id=item.id, before={"accepted": False}, after={"accepted": None})
    return item


def dismissed(session: Session, change_id: uuid.UUID) -> list[dict[str, Any]]:
    """Labels marked not affected, with who said so and why (from the latest audit entry for each)."""
    rows = session.execute(sa.text(
        "SELECT i.id, i.label_id, l.market_code AS market, l.language_code AS language, l.packaging_level, "
        "       a.after ->> 'reason' AS reason, a.occurred_at, u.email AS by "
        "  FROM impact_item i JOIN label l ON l.id = i.label_id "
        "  LEFT JOIN LATERAL (SELECT * FROM audit_event e WHERE e.object_type = 'impact_item' "
        "        AND e.object_id = i.id::text AND e.action = 'impact_item.dismissed' "
        "        ORDER BY e.id DESC LIMIT 1) a ON true "
        "  LEFT JOIN app_user u ON u.id = a.actor_id "
        " WHERE i.change_event_id = :c AND i.accepted = false ORDER BY i.id"), {"c": change_id}).mappings().all()
    return [dict(r) for r in rows]
