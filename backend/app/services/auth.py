"""Login, lockout and signature re-authentication. Every outcome is written to the audit trail."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthFailed, TooManyAttempts
from app.core.security import DUMMY_HASH, create_access_token, verify_password
from app.db.models import AppUser
from app.services import audit


def _fail(session: Session, settings: Settings, user: AppUser | None, action: str) -> None:
    """Record a failed attempt, lock the account after too many, and commit so the record survives the 401."""
    if user is not None:
        user.failed_logins += 1
        if user.failed_logins >= settings.max_failed_logins:
            user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.lockout_minutes)
            user.failed_logins = 0
            audit.append(session, actor_type="system", action="auth.locked", object_type="app_user",
                         object_id=user.id, reason=f"{settings.max_failed_logins} failed attempts")
    audit.append(session, actor_type="user" if user else "system", actor_id=user.id if user else None,
                 action=action, object_type="app_user", object_id=user.id if user else "unknown")
    session.commit()
    raise AuthFailed("wrong email or password")


def _check(session: Session, settings: Settings, user: AppUser | None, password: str, action: str) -> AppUser:
    if user is not None and user.locked_until and user.locked_until > datetime.now(UTC):
        raise TooManyAttempts("account is locked, try again later")
    ok = verify_password(user.password_hash if user else DUMMY_HASH, password)
    if user is None or not user.is_active or not ok:
        _fail(session, settings, user, action)
    assert user is not None
    user.failed_logins = 0
    user.locked_until = None
    return user


def login(session: Session, settings: Settings, email: str, password: str) -> str:
    user = session.scalar(sa.select(AppUser).where(sa.func.lower(AppUser.email) == email.strip().lower()))
    user = _check(session, settings, user, password, "auth.login_failed")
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
