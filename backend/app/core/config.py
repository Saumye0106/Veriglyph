"""Settings from environment variables. Nothing secret has a default."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_key: str
    access_token_minutes: int = 15
    reauth_window_minutes: int = 5
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    signing_key: str = ""      # shared HMAC key for release packages (older packages, or when no private key is set)
    signing_private_key: str = ""   # Ed25519 private key, base64; when set, new releases are signed with it
    signing_public_key: str = ""    # Ed25519 public key, base64; lets a deployment verify without being able to sign

    @classmethod
    def from_env(cls) -> Settings:
        key = os.environ.get("VERIGLYPH_JWT_KEY", "")
        if len(key) < 32:
            raise RuntimeError("VERIGLYPH_JWT_KEY must be set to a random string of at least 32 characters")
        signing = os.environ.get("VERIGLYPH_SIGNING_KEY", "")
        private = os.environ.get("VERIGLYPH_SIGNING_PRIVATE_KEY", "")
        if len(signing) < 32 and not private:
            raise RuntimeError("set VERIGLYPH_SIGNING_PRIVATE_KEY (Ed25519, see `python -m app.cli gen-signing-key`) "
                               "or VERIGLYPH_SIGNING_KEY (a random string of at least 32 characters); "
                               "release packages are signed with it")
        return cls(
            database_url=os.environ["VERIGLYPH_DATABASE_URL"],
            jwt_key=key,
            access_token_minutes=int(os.environ.get("VERIGLYPH_ACCESS_TOKEN_MINUTES", "15")),
            reauth_window_minutes=int(os.environ.get("VERIGLYPH_REAUTH_WINDOW_MINUTES", "5")),
            signing_key=signing,
            signing_private_key=private,
            signing_public_key=os.environ.get("VERIGLYPH_SIGNING_PUBLIC_KEY", ""),
        )
