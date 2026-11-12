"""Request dependencies: database session, current user, role checks, signature freshness."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthFailed, PermissionDenied
from app.core.security import Claims, decode_access_token
from app.db.models import AppUser

bearer = HTTPBearer(auto_error=False)

# Who may do what. One place, so a router cannot drift from the others.
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")
RUN = ("admin", "regulatory", "labeling_engineer", "qa_reviewer")
SUBMIT = OPEN = ("admin", "regulatory", "labeling_engineer")
DECIDE = ("regulatory", "qa_reviewer")
RELEASE = ("admin", "regulatory")


def get_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def get_session(request: Request) -> Iterator[Session]:
    """One transaction per request: commit when the handler returns, roll back on any error."""
    with request.app.state.session_factory() as session:
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise


# Function scope: the transaction commits before the response is sent. With the default (request) scope the commit
# would run after the client already has its answer, so "created" could be reported for a write that then fails.
DB = Depends(get_session, scope="function")


@dataclass(frozen=True)
class Principal:
    user: AppUser
    claims: Claims

    def signed_recently(self, settings: Settings) -> bool:
        at = self.claims.reauth_at
        return at is not None and datetime.now(UTC) - at <= timedelta(minutes=settings.reauth_window_minutes)


def current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = DB,
    settings: Settings = Depends(get_settings),
) -> Principal:
    if creds is None:
        raise AuthFailed("missing bearer token")
    claims = decode_access_token(settings.jwt_key, creds.credentials)
    user = session.get(AppUser, claims.user_id)
    if user is None or not user.is_active:
        raise AuthFailed("user not found or disabled")
    return Principal(user, claims)


def require_roles(*roles: str) -> Callable[..., Principal]:
    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.user.role not in roles:  # the database role is the truth, not the token's copy
            raise PermissionDenied(f"role {principal.user.role} cannot do this")
        return principal
    return dependency


def require_signature(
    principal: Principal = Depends(current_principal), settings: Settings = Depends(get_settings)
) -> Principal:
    if not principal.signed_recently(settings):
        raise PermissionDenied("re-enter your password to sign (POST /auth/reauth)")
    return principal
