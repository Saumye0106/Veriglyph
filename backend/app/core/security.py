"""Password hashing (Argon2id) and access tokens (HS256 JWT)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.errors import AuthFailed

_hasher = PasswordHasher()
# Verified against when the email is unknown, so the response time does not reveal which emails exist.
DUMMY_HASH = _hasher.hash("not-a-real-password")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class Claims:
    user_id: uuid.UUID
    role: str
    reauth_at: datetime | None


def create_access_token(key: str, user_id: uuid.UUID, role: str, minutes: int,
                        reauth_at: datetime | None = None, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    payload = {"sub": str(user_id), "role": role, "iat": int(now.timestamp()),
               "exp": int((now + timedelta(minutes=minutes)).timestamp())}
    if reauth_at is not None:
        payload["reauth_at"] = int(reauth_at.timestamp())
    return jwt.encode(payload, key, algorithm=ALGORITHM)


def decode_access_token(key: str, token: str) -> Claims:
    try:
        data = jwt.decode(token, key, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})
        reauth = data.get("reauth_at")
        return Claims(uuid.UUID(data["sub"]), data["role"],
                      datetime.fromtimestamp(reauth, UTC) if reauth else None)
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AuthFailed("invalid or expired token") from exc
