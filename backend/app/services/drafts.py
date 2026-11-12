"""Prepare corrected drafts for a change in bulk: one draft per impacted label, each checked by Agent 2."""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import compliance
from app.core.errors import Conflict, NotFound
from app.db.models import ChangeEvent, ImpactItem, LabelVersion
from app.services import review, versions


def prepare(session: Session, change_id: uuid.UUID, author_id: uuid.UUID, limit: int) -> dict[str, int | list[str]]:
    """Copy the latest version of each impacted label that has no draft for this change yet, then check it.

    Works through at most `limit` labels per call so a change that reaches thousands of labels can be done in
    batches. Returns how many were created and how many are still waiting.
    """
    event = session.get(ChangeEvent, change_id)
    if event is None:
        raise NotFound("change not found")
    if event.status != "analyzed":
        raise Conflict("run the impact analysis for this change first")
    answered = sa.select(LabelVersion.label_id).where(
        LabelVersion.content["created_for_change"].astext == str(change_id))
    waiting = list(session.scalars(
        sa.select(ImpactItem.label_id)
        .where(ImpactItem.change_event_id == change_id, ImpactItem.accepted.is_not(False),
               ImpactItem.label_id.not_in(answered))
        .order_by(ImpactItem.label_id)))
    batch, remaining = waiting[:limit], max(len(waiting) - limit, 0)
    approved = compliance.approved_dict(session)     # the same for every label in the batch
    created: list[str] = []
    blocking = 0
    for label_id in batch:
        version = versions.create_version(session, label_id, author_id, [], change_event_id=change_id)
        run = compliance.run(session, version.id, actor_id=author_id, approved=approved)
        blocking += 1 if review.blocking_findings(session, run) else 0
        created.append(str(version.id))
    return {"created": len(created), "with_blocking": blocking, "remaining": remaining, "version_ids": created}
