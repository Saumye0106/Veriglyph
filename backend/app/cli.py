"""Small admin commands.

    python -m app.cli set-password reviewer@example.invalid     (prompts, or reads VERIGLYPH_NEW_PASSWORD)
    python -m app.cli sync-rules                                (adds the hard-check rules that are missing)
"""
from __future__ import annotations

import getpass
import os
import sys

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import AppUser
from app.db.session import make_engine
from app.services import rulebase


def set_password(email: str, password: str) -> None:
    if len(password) < 10:
        raise SystemExit("password must be at least 10 characters")
    with Session(make_engine(os.environ["VERIGLYPH_DATABASE_URL"])) as session:
        user = session.scalar(sa.select(AppUser).where(sa.func.lower(AppUser.email) == email.lower()))
        if user is None:
            raise SystemExit(f"no user with email {email}")
        user.password_hash = hash_password(password)
        user.failed_logins, user.locked_until = 0, None
        session.commit()
    print(f"password set for {email}")


def sync_rules() -> None:
    with Session(make_engine(os.environ["VERIGLYPH_DATABASE_URL"])) as session:
        created = rulebase.sync_hard_rules(session)
        session.commit()
    print(f"{created} rule(s) added")


def main(argv: list[str]) -> None:
    if len(argv) == 3 and argv[1] == "set-password":
        set_password(argv[2], os.environ.get("VERIGLYPH_NEW_PASSWORD") or getpass.getpass("new password: "))
    elif argv[1:] == ["sync-rules"]:
        sync_rules()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
