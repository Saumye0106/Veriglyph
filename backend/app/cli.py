"""Small admin commands.

    python -m app.cli set-password reviewer@example.invalid     (prompts, or reads VERIGLYPH_NEW_PASSWORD)
    python -m app.cli gen-signing-key                           (prints an Ed25519 key pair for release signing)
    python -m app.cli sync-rules                                (adds the hard-check rules that are missing)
    python -m app.cli seed-passages [file.yaml]                 (loads placeholder rule passages for retrieval)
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


def seed_passages(path: str) -> None:
    from pathlib import Path

    import yaml

    from app.db.models import Rule, RulePassage, RuleVersion
    from app.services import passages

    rows = yaml.safe_load(Path(path).read_text())
    added = 0
    with Session(make_engine(os.environ["VERIGLYPH_DATABASE_URL"])) as session:
        for r in rows:
            rv = session.scalars(sa.select(RuleVersion).join(Rule, Rule.id == RuleVersion.rule_id)
                                 .where(Rule.code == r["rule"]).order_by(RuleVersion.version_no.desc())).first()
            if rv is None:
                raise SystemExit(f"no rule {r['rule']} (run sync-rules first)")
            if session.scalar(sa.select(RulePassage.id).where(RulePassage.rule_version_id == rv.id,
                                                              RulePassage.text == r["text"])):
                continue
            passages.add_passage(session, rv.id, r["text"])
            added += 1
        session.commit()
    print(f"{added} passage(s) added")


def main(argv: list[str]) -> None:
    if len(argv) == 3 and argv[1] == "set-password":
        set_password(argv[2], os.environ.get("VERIGLYPH_NEW_PASSWORD") or getpass.getpass("new password: "))
    elif argv[1:] == ["gen-signing-key"]:
        from app.services import signing
        private, public = signing.generate_keypair()
        print(f"VERIGLYPH_SIGNING_PRIVATE_KEY={private}\nVERIGLYPH_SIGNING_PUBLIC_KEY={public}")
    elif argv[1:] == ["sync-rules"]:
        sync_rules()
    elif argv[1:2] == ["seed-passages"] and len(argv) <= 3:
        seed_passages(argv[2] if len(argv) == 3 else "data/rules/passages.yaml")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
