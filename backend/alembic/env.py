"""Alembic environment. The database URL comes from VERIGLYPH_DATABASE_URL, or from a connection that
a caller (the tests) puts in config.attributes["connection"]."""

import os

import pgvector.sqlalchemy  # noqa: F401  registers the vector type for autogenerate
from alembic import context
from sqlalchemy import create_engine

from app.db import models  # noqa: F401  populates Base.metadata
from app.db.base import Base

config = context.config
target_metadata = Base.metadata


def run_migrations() -> None:
    connection = config.attributes.get("connection")
    if connection is None:
        url = os.environ["VERIGLYPH_DATABASE_URL"]
        with create_engine(url).connect() as connection:
            _run(connection)
    else:
        _run(connection)


def _run(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations()
