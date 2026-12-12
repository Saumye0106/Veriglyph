"""Prepare corrected drafts for a change in bulk: one draft per impacted label, each checked by Agent 2."""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import compliance
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.db.models import ChangeEvent, ImpactItem, LabelVersion
from app.services import fixes, review, versions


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
    blocking = corrected = needs_person = 0
    for label_id in batch:
        version = versions.create_version(session, label_id, author_id, [], change_event_id=change_id)
        run = compliance.run(session, version.id, actor_id=author_id, approved=approved)
        if review.blocking_findings(session, run):
            provable = [f.finding_id for f in fixes.propose(session, version.id) if f.action != "manual"]
            edits = fixes.edits_for(session, version.id, provable)
            if edits:
                try:
                    with session.begin_nested():     # one label that cannot be corrected must not stall the batch
                        fixed = versions.create_version(session, label_id, author_id, edits,
                                                        from_version_id=version.id, change_event_id=change_id)
                        fixed_run = compliance.run(session, fixed.id, actor_id=author_id, approved=approved)
                    version, run = fixed, fixed_run
                except ValidationFailed:
                    edits = []                       # leave the copy as is; a person edits it
            if review.blocking_findings(session, run):
                blocking += 1
                needs_person += 1
            elif edits:
                corrected += 1
        created.append(str(version.id))
    return {"created": len(created), "with_blocking": blocking, "remaining": remaining, "version_ids": created,
            "corrected": corrected, "needs_person": needs_person}
