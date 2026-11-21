"""Cheap chain verification for exports.

audit.verify walks every event, which costs about 43 microseconds each. An export used to pay that on every request.
Here the last fully verified point (event id, its hash and the count) is remembered in memory. A later call checks
only the events added since, linking the first of them to the remembered hash, and does a full walk again once
FULL_EVERY seconds have passed. /audit/verify still always walks everything. Between full walks, an edit to an old,
already-verified row is not seen by an export; the next full walk or /audit/verify finds it.
"""
from __future__ import annotations

import threading
import time

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import AuditChainBroken
from app.db.models import AuditEvent
from app.services import audit

FULL_EVERY = 300.0
_lock = threading.Lock()
_state: dict = {}


def reset() -> None:
    with _lock:
        _state.clear()


def _walk(session: Session, last_id: int, expected_prev: str, batch: int = 1000) -> tuple[int, str, int]:
    count = 0
    while True:
        rows = session.execute(sa.select(AuditEvent).where(AuditEvent.id > last_id)
                               .order_by(AuditEvent.id).limit(batch)).scalars().all()
        if not rows:
            return last_id, expected_prev, count
        for ev in rows:
            if ev.prev_hash != expected_prev:
                raise AuditChainBroken(ev.id, "prev_hash does not match the previous event's hash")
            material = audit.event_material(
                occurred_at=ev.occurred_at, actor_id=ev.actor_id, actor_type=ev.actor_type, action=ev.action,
                object_type=ev.object_type, object_id=ev.object_id, before=ev.before, after=ev.after,
                reason=ev.reason)
            if audit.compute_hash(ev.prev_hash, material) != ev.hash:
                raise AuditChainBroken(ev.id, "stored hash does not match the event contents")
            expected_prev, last_id, count = ev.hash, ev.id, count + 1


def verified_count(session: Session, full_every: float | None = None) -> int:
    """Number of events in a chain that verifies; raises AuditChainBroken otherwise."""
    limit = FULL_EVERY if full_every is None else full_every
    with _lock:
        now = time.monotonic()
        s = _state
        if s and now - s["full_at"] < limit:
            anchor = session.scalar(sa.select(AuditEvent.hash).where(AuditEvent.id == s["id"]))
            if anchor == s["hash"]:
                last_id, last_hash, added = _walk(session, s["id"], s["hash"])
                s.update(id=last_id, hash=last_hash, count=s["count"] + added)
                return s["count"]
        last_id, last_hash, total = _walk(session, 0, audit.GENESIS_HASH)
        _state.clear()
        if total:
            _state.update(id=last_id, hash=last_hash, count=total, full_at=now)
        return total
