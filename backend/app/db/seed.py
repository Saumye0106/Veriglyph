"""Load a synthetic dataset folder (CSV files plus load.sql from scripts/data/generate_large.py) into the database.

    VERIGLYPH_DATABASE_URL=postgresql+psycopg://... python -m app.db.seed data/synthetic/large

The tables must already exist (alembic upgrade head). Files load in foreign-key order using COPY.
Run once into an empty database; a second run fails on duplicate keys, on purpose.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg

COPY_LINE = re.compile(r"^\\copy\s+(\w+)\s*\(([^)]*)\)\s+FROM\s+'([^']+)'", re.IGNORECASE)


def plan(folder: Path) -> list[tuple[str, str, Path]]:
    """Read the load order and column lists from the folder's load.sql so the two never drift apart."""
    steps = []
    for line in (folder / "load.sql").read_text(encoding="utf-8").splitlines():
        m = COPY_LINE.match(line.strip())
        if m:
            steps.append((m.group(1), m.group(2).strip(), folder / m.group(3)))
    if not steps:
        raise SystemExit(f"no \\copy lines found in {folder / 'load.sql'}")
    return steps


def load(conninfo: str, folder: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for table, columns, path in plan(folder):
                with path.open("rb") as fh, cur.copy(
                    f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT csv, HEADER true)"
                ) as copy:
                    while chunk := fh.read(1 << 20):
                        copy.write(chunk)
                cur.execute(f"SELECT count(*) FROM {table}")
                row = cur.fetchone()
                counts[table] = row[0] if row else 0
        conn.commit()
    return counts


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit("usage: python -m app.db.seed <dataset folder>")
    url = os.environ["VERIGLYPH_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    for table, n in load(url, Path(argv[1])).items():
        print(f"{table:22s}{n:>9,d}")


if __name__ == "__main__":
    main(sys.argv)
