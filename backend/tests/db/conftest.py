"""Database test fixtures.

Set VERIGLYPH_TEST_ADMIN_URL to a Postgres superuser URL (with the pgvector extension available), e.g.
postgresql+psycopg://postgres@127.0.0.1:5433/postgres. Without it these tests are skipped.
A template database is migrated once per run; each test gets a fresh copy of it.
"""
from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.config import Config
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

from alembic import command

ADMIN_URL = os.environ.get("VERIGLYPH_TEST_ADMIN_URL")
BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _admin_exec(url: URL, statement: str) -> None:
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(sa.text(statement))
    engine.dispose()


@pytest.fixture(scope="session")
def template_db() -> Iterator[str]:
    if not ADMIN_URL:
        pytest.skip("VERIGLYPH_TEST_ADMIN_URL is not set")
    admin = make_url(ADMIN_URL)
    name = f"veriglyph_tpl_{uuid.uuid4().hex[:8]}"
    _admin_exec(admin, f'CREATE DATABASE "{name}"')
    engine = sa.create_engine(admin.set(database=name))
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    engine.dispose()
    yield name
    _admin_exec(admin, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture()
def db_url(template_db: str) -> Iterator[URL]:
    admin = make_url(ADMIN_URL)  # type: ignore[arg-type]
    name = f"veriglyph_t_{uuid.uuid4().hex[:10]}"
    _admin_exec(admin, f'CREATE DATABASE "{name}" TEMPLATE "{template_db}"')
    yield admin.set(database=name)
    _admin_exec(admin, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture()
def engine(db_url: URL) -> Iterator[sa.Engine]:
    eng = sa.create_engine(db_url)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine: sa.Engine) -> Iterator[Session]:
    with Session(engine) as s:
        yield s


ROOT = os.path.dirname(BACKEND)
LARGE = os.path.join(ROOT, "data", "synthetic", "large")


@pytest.fixture(scope="session")
def loaded_db_url(template_db: str) -> Iterator[URL]:
    """The large synthetic set loaded once per run. Tests must roll back; they share this database."""
    if not os.path.exists(os.path.join(LARGE, "load.sql")):
        pytest.skip("large dataset not generated (scripts/data/generate_large.py)")
    from pathlib import Path

    from app.db import seed
    from app.services import rulebase

    admin = make_url(ADMIN_URL)  # type: ignore[arg-type]
    name = f"veriglyph_big_{uuid.uuid4().hex[:8]}"
    _admin_exec(admin, f'CREATE DATABASE "{name}" TEMPLATE "{template_db}"')
    url = admin.set(database=name)
    seed.load(url.render_as_string(hide_password=False).replace("postgresql+psycopg://", "postgresql://"), Path(LARGE))
    engine = sa.create_engine(url)
    with Session(engine) as s:
        rulebase.sync_hard_rules(s)
        s.commit()
    engine.dispose()
    yield url
    _admin_exec(admin, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture()
def loaded(loaded_db_url: URL) -> Iterator[Session]:
    engine = sa.create_engine(loaded_db_url)
    with Session(engine) as s:
        yield s
        s.rollback()
    engine.dispose()
