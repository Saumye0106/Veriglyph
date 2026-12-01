"""Append-only, hash-chained audit trail.

hash = SHA-256(prev_hash || canonical_json(event)), with prev_hash = 64 zeros for the first row.
The database enforces the rest (see migration 0002): no UPDATE/DELETE/TRUNCATE, and every insert
must extend the current head. Deleting the newest rows cannot be detected from inside the table;
that needs the anchored head hashes planned in docs/SECURITY.md.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import AuditChainBroken, ValidationFailed
from app.db.models import AuditEvent

GENESIS_HASH = "0" * 64
HASH_VERSION = 1
# Must match the key in migration 0002.
AUDIT_LOCK_KEY = 7466001
ACTOR_TYPES = ("user", "agent", "system")


def _reject_floats(value: Any, path: str = "$") -> None:
    if isinstance(value, float):
        raise ValidationFailed(f"audit payloads cannot contain floats ({path}); use ints or strings")
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValidationFailed(f"audit payload keys must be strings ({path})")
            _reject_floats(v, f"{path}.{k}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _reject_floats(v, f"{path}[{i}]")
    elif value is not None and not isinstance(value, (str, int, bool)):
        raise ValidationFailed(f"unsupported type {type(value).__name__} in audit payload ({path})")


def canonical_json(data: dict[str, Any]) -> str:
    _reject_floats(data)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def iso_utc(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValidationFailed("occurred_at must be timezone-aware")
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def event_material(
    *, occurred_at: datetime, actor_id: uuid.UUID | str | None, actor_type: str, action: str,
    object_type: str, object_id: str, before: Any, after: Any, reason: str | None,
) -> dict[str, Any]:
    return {
        "v": HASH_VERSION,
        "occurred_at": iso_utc(occurred_at),
        "actor_id": str(actor_id) if actor_id is not None else None,
        "actor_type": actor_type,
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "before": before,
        "after": after,
        "reason": reason,
    }


def compute_hash(prev_hash: str, material: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical_json(material)).encode("utf-8")).hexdigest()


def append(
    session: Session,
    *,
    actor_type: str,
    action: str,
    object_type: str,
    object_id: str | uuid.UUID,
    actor_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditEvent:
    """Add one event inside the caller's transaction (it commits or rolls back with the business change)."""
    if actor_type not in ACTOR_TYPES:
        raise ValidationFailed(f"actor_type must be one of {ACTOR_TYPES}")
    if actor_type == "user" and actor_id is None:
        raise ValidationFailed("a user event needs actor_id")
    session.execute(sa.select(sa.func.pg_advisory_xact_lock(AUDIT_LOCK_KEY)))
    head = session.execute(sa.select(AuditEvent.hash).order_by(AuditEvent.id.desc()).limit(1)).scalar()
    prev_hash = head or GENESIS_HASH
    # Server time. datetime already has microsecond precision, the same as the timestamptz column.
    occurred_at = datetime.now(UTC)
    material = event_material(
        occurred_at=occurred_at, actor_id=actor_id, actor_type=actor_type, action=action,
        object_type=object_type, object_id=str(object_id), before=before, after=after, reason=reason,
    )
    event = AuditEvent(
        occurred_at=occurred_at, actor_id=actor_id, actor_type=actor_type, action=action,
        object_type=object_type, object_id=str(object_id), before=before, after=after, reason=reason,
        prev_hash=prev_hash, hash=compute_hash(prev_hash, material),
    )
    session.add(event)
    session.flush()
    return event


def walk(session: Session, last_id: int = 0, expected_prev: str = GENESIS_HASH,
         batch_size: int = 1000) -> tuple[int, str, int]:
    """Check every event after `last_id`, which must link to `expected_prev`.

    Returns (id of the last event, its hash, events checked); raises AuditChainBroken at the first bad one.
    The default start is the beginning of the chain. chain_cache resumes from a remembered point.
    """
    count = 0
    while True:
        rows = session.execute(
            sa.select(AuditEvent).where(AuditEvent.id > last_id).order_by(AuditEvent.id).limit(batch_size)
        ).scalars().all()
        if not rows:
            return last_id, expected_prev, count
        for ev in rows:
            if ev.prev_hash != expected_prev:
                raise AuditChainBroken(ev.id, "prev_hash does not match the previous event's hash")
            material = event_material(
                occurred_at=ev.occurred_at, actor_id=ev.actor_id, actor_type=ev.actor_type,
                action=ev.action, object_type=ev.object_type, object_id=ev.object_id,
                before=ev.before, after=ev.after, reason=ev.reason,
            )
            if compute_hash(ev.prev_hash, material) != ev.hash:
                raise AuditChainBroken(ev.id, "stored hash does not match the event contents")
            expected_prev, last_id, count = ev.hash, ev.id, count + 1


def verify(session: Session, batch_size: int = 1000) -> int:
    """Walk the whole chain. Returns the number of events checked; raises AuditChainBroken at the first bad one."""
    return walk(session, batch_size=batch_size)[2]
