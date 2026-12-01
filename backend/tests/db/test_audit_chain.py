import threading

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import AuditChainBroken
from app.db.models import AuditEvent  # noqa: F401
from app.services import audit


def _add(session: Session, n: int, **kw):
    for i in range(n):
        audit.append(session, actor_type="system", action=f"a{i}", object_type="t", object_id=str(i),
                     after={"i": i}, **kw)
    session.commit()


def test_chain_links_and_verifies(session):
    _add(session, 5)
    assert audit.verify(session) == 5
    rows = session.execute(sa.text("select prev_hash, hash from audit_event order by id")).all()
    assert rows[0][0] == audit.GENESIS_HASH
    for prev, cur in zip(rows, rows[1:]):
        assert cur[0] == prev[1]


def test_empty_chain_verifies(session):
    assert audit.verify(session) == 0


@pytest.mark.parametrize("stmt", [
    "update audit_event set reason='x' where id=(select min(id) from audit_event)",
    "delete from audit_event",
    "truncate audit_event, llm_call_log",
])
def test_database_refuses_changes(session, stmt):
    _add(session, 2)
    with pytest.raises(DBAPIError, match="append-only"):
        session.execute(sa.text(stmt))
    session.rollback()


def test_database_refuses_forked_or_wrong_prev_hash(session):
    _add(session, 2)
    with pytest.raises(DBAPIError, match="prev_hash"):
        session.execute(sa.text(
            "insert into audit_event(occurred_at, actor_type, action, object_type, object_id, prev_hash, hash)"
            " values (now(), 'system', 'x', 't', '1', :p, :h)"), {"p": "f" * 64, "h": "e" * 64})
    session.rollback()


def _tamper(engine, column_sql):
    """Simulate someone with superuser rights switching the trigger off and editing a row."""
    with engine.begin() as conn:
        conn.execute(sa.text("alter table audit_event disable trigger audit_event_append_only"))
        conn.execute(sa.text(column_sql))
        conn.execute(sa.text("alter table audit_event enable trigger audit_event_append_only"))


def test_verify_finds_edited_content(session, engine):
    _add(session, 6)
    target = session.execute(sa.text("select id from audit_event order by id offset 3 limit 1")).scalar()
    _tamper(engine, f"update audit_event set after='{{\"i\": 99}}' where id={target}")
    with pytest.raises(AuditChainBroken) as exc:
        audit.verify(session)
    assert exc.value.event_id == target


def test_verify_finds_deleted_middle_row(session, engine):
    _add(session, 6)
    target = session.execute(sa.text("select id from audit_event order by id offset 2 limit 1")).scalar()
    after = session.execute(sa.text("select id from audit_event where id > :t order by id limit 1"), {"t": target}).scalar()
    _tamper(engine, f"delete from audit_event where id={target}")
    with pytest.raises(AuditChainBroken) as exc:
        audit.verify(session)
    assert exc.value.event_id == after


def test_verify_finds_recomputed_hash_with_broken_successor(session, engine):
    """Editing a row and fixing its own hash still breaks the next row's prev_hash."""
    _add(session, 4)
    ev = session.execute(sa.select(audit.AuditEvent).order_by(audit.AuditEvent.id).offset(1).limit(1)).scalar_one()
    session.expunge_all()
    material = audit.event_material(
        occurred_at=ev.occurred_at, actor_id=ev.actor_id, actor_type=ev.actor_type, action="forged",
        object_type=ev.object_type, object_id=ev.object_id, before=ev.before, after=ev.after, reason=ev.reason)
    new_hash = audit.compute_hash(ev.prev_hash, material)
    _tamper(engine, f"update audit_event set action='forged', hash='{new_hash}' where id={ev.id}")
    with pytest.raises(AuditChainBroken) as exc:
        audit.verify(session)
    assert exc.value.event_id > ev.id


def test_rollback_leaves_no_event(session):
    audit.append(session, actor_type="system", action="x", object_type="t", object_id="1")
    session.rollback()
    assert audit.verify(session) == 0


def test_concurrent_writers_keep_one_chain(engine):
    errors: list[Exception] = []

    def worker(k: int) -> None:
        try:
            for i in range(10):
                with Session(engine) as s:
                    audit.append(s, actor_type="system", action="w", object_type="t", object_id=f"{k}-{i}")
                    s.commit()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    with Session(engine) as s:
        assert audit.verify(s) == 60


@pytest.mark.parametrize("tamper", [
    "update audit_event set after='{{\"i\": 99}}' where id={t}",     # edited content
    "update audit_event set prev_hash=repeat('a', 64) where id={t}",    # relinked
    "delete from audit_event where id={t}",                           # removed row: the next event is the broken one
])
def test_the_cached_walk_and_the_full_verify_agree(session, engine, tamper):
    """Both walk the chain with the same rules, so they must report the same count and the same broken event."""
    from app.services import chain_cache
    _add(session, 8)
    chain_cache.reset()
    assert chain_cache.verified_count(session, full_every=0) == audit.verify(session) == 8
    target = session.execute(sa.text("select id from audit_event order by id offset 4 limit 1")).scalar()
    _tamper(engine, tamper.format(t=target))
    with pytest.raises(AuditChainBroken) as full:
        audit.verify(session)
    chain_cache.reset()
    with pytest.raises(AuditChainBroken) as cached:
        chain_cache.verified_count(session, full_every=0)
    assert cached.value.event_id == full.value.event_id
