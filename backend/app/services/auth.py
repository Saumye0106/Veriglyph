"""Login, lockout and signature re-authentication. Every outcome is written to the audit trail."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthFailed, NotFound, TooManyAttempts
from app.core.security import DUMMY_HASH, create_access_token, verify_password
from app.db.models import AppUser
from app.services import audit


def _unknown_failures(session: Session, source: str, since: datetime) -> int:
    return session.scalar(sa.text(
        "select count(*) from audit_event where action in ('auth.login_failed','auth.login_throttled') "
        "and object_id='unknown' and occurred_at >= :t and after->>'source' = :s"),
        {"t": since, "s": source}) or 0


def _fail(session: Session, settings: Settings, user: AppUser | None, action: str,
          source: str = "unknown", attempted: str | None = None) -> None:
    """Record a failed attempt, lock the account after too many, and commit so the record survives the 401.

    Failures for an email that does not exist cannot lock anything, so they are limited per source instead: the
    first few are recorded (with the email tried and where it came from), then one throttle event, then none.
    """
    if user is None:
        since = datetime.now(UTC) - timedelta(minutes=settings.lockout_minutes)
        seen = _unknown_failures(session, source, since)
        if seen > settings.max_failed_logins:
            raise TooManyAttempts("too many failed attempts, try again later")
        throttled = seen == settings.max_failed_logins
        audit.append(session, actor_type="system", action="auth.login_throttled" if throttled else action,
                     object_type="app_user", object_id="unknown",
                     after={"source": source, "email": (attempted or "")[:120]},
                     reason="further failures from this source are not recorded" if throttled else None)
        session.commit()
        raise (TooManyAttempts("too many failed attempts, try again later") if throttled
               else AuthFailed("wrong email or password"))
    if user is not None:
        user.failed_logins += 1
        if user.failed_logins >= settings.max_failed_logins:
            user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.lockout_minutes)
            user.failed_logins = 0
            audit.append(session, actor_type="system", action="auth.locked", object_type="app_user",
                         object_id=user.id, reason=f"{settings.max_failed_logins} failed attempts")
    audit.append(session, actor_type="user", actor_id=user.id, action=action, object_type="app_user",
                 object_id=user.id)
    session.commit()
    raise AuthFailed("wrong email or password")


def _check(session: Session, settings: Settings, user: AppUser | None, password: str, action: str,
           source: str = "unknown", attempted: str | None = None) -> AppUser:
    if user is not None and user.locked_until and user.locked_until > datetime.now(UTC):
        raise TooManyAttempts("account is locked, try again later")
    ok = verify_password(user.password_hash if user else DUMMY_HASH, password)
    if user is None or not user.is_active or not ok:
        _fail(session, settings, user, action, source, attempted)
    assert user is not None
    user.failed_logins = 0
    user.locked_until = None
    return user


def login(session: Session, settings: Settings, email: str, password: str, source: str = "unknown") -> str:
    user = session.scalar(sa.select(AppUser).where(sa.func.lower(AppUser.email) == email.strip().lower()))
    user = _check(session, settings, user, password, "auth.login_failed", source, email.strip().lower())
    audit.append(session, actor_type="user", actor_id=user.id, action="auth.login", object_type="app_user",
                 object_id=user.id)
    return create_access_token(settings.jwt_key, user.id, user.role, settings.access_token_minutes)


def reauthenticate(session: Session, settings: Settings, user_id, password: str) -> str:
    """Password re-entry for signing. The new token carries reauth_at, which decisions and releases check."""
    user = session.get(AppUser, user_id)
    user = _check(session, settings, user, password, "auth.reauth_failed")
    now = datetime.now(UTC)
    audit.append(session, actor_type="user", actor_id=user.id, action="auth.reauth", object_type="app_user",
                 object_id=user.id)
    return create_access_token(settings.jwt_key, user.id, user.role, settings.access_token_minutes, reauth_at=now)


def unlock(session: Session, admin_id, user_id) -> None:
    """An administrator clears a lockout early. The reset is recorded with who did it."""
    user = session.get(AppUser, user_id)
    if user is None:
        raise NotFound("no such user")
    user.failed_logins = 0
    user.locked_until = None
    audit.append(session, actor_type="user", actor_id=admin_id, action="auth.unlocked", object_type="app_user",
                 object_id=user.id)
