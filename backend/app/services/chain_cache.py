"""Cheap chain verification for exports.

audit.walk checks every event, which costs about 43 microseconds each. An export used to pay that on every request.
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

from app.db.models import AuditEvent
from app.services import audit

FULL_EVERY = 300.0
_lock = threading.Lock()
_state: dict = {}


def reset() -> None:
    with _lock:
        _state.clear()


def verified_count(session: Session, full_every: float | None = None) -> int:
    """Number of events in a chain that verifies; raises AuditChainBroken otherwise."""
    limit = FULL_EVERY if full_every is None else full_every
    with _lock:
        now = time.monotonic()
        s = _state
        if s and now - s["full_at"] < limit:
            anchor = session.scalar(sa.select(AuditEvent.hash).where(AuditEvent.id == s["id"]))
            if anchor == s["hash"]:
                last_id, last_hash, added = audit.walk(session, s["id"], s["hash"])
                s.update(id=last_id, hash=last_hash, count=s["count"] + added)
                return s["count"]
        last_id, last_hash, total = audit.walk(session)
        _state.clear()
        if total:
            _state.update(id=last_id, hash=last_hash, count=total, full_at=now)
        return total
