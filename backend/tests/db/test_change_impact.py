"""Agent 1 on the large synthetic set, scored against the answer key (tests only; app code never reads it)."""
import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import change_impact
from app.db import seed
from app.db.models import AuditEvent, ChangeEvent, ImpactItem
from app.services import audit

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "synthetic" / "large"
TRUTH = ROOT / "data" / "eval" / "impact_truth_large.json"

pytestmark = pytest.mark.skipif(not (DATA / "load.sql").exists() or not TRUTH.exists(),
                                reason="large dataset not generated (scripts/data/generate_large.py)")


@pytest.fixture()
def loaded(db_url):
    seed.load(db_url.render_as_string(hide_password=False).replace("postgresql+psycopg://", "postgresql://"), DATA)
    engine = sa.create_engine(db_url)
    with Session(engine) as s:
        yield s
    engine.dispose()


def test_seed_counts(loaded):
    n = lambda t: loaded.execute(sa.text(f"select count(*) from {t}")).scalar()
    assert n("label") == 13230 and n("change_event") == 1000 and n("element_source_link") == 203175


def test_impact_matches_what_links_can_reach(loaded):
    truth = {e["change_event_id"]: e for e in json.loads(TRUTH.read_text())["events"]}
    tp = fp = fn = 0
    for ev in loaded.scalars(sa.select(ChangeEvent)):
        got = {str(k) for k in change_impact.find_impacts(loaded, ev.payload, ev.type)}
        t = truth[str(ev.id)]
        expected, reachable = set(t["expected_label_ids"]), set(t["reachable_via_links_label_ids"])
        assert got == reachable, ev.type
        tp += len(got & expected); fp += len(got - expected); fn += len(expected - got)
    assert fp == 0
    assert tp / (tp + fn) > 0.98   # the rest are unlinked elements and stale approved text, by design


def test_run_stores_items_and_extends_the_audit_chain(loaded):
    ev = loaded.scalars(sa.select(ChangeEvent).where(ChangeEvent.type == "gtin_changed")).first()
    items = change_impact.run(loaded, ev.id)
    loaded.commit()
    stored = loaded.scalars(sa.select(ImpactItem).where(ImpactItem.change_event_id == ev.id)).all()
    assert len(stored) == len(items) > 0
    assert all(i.origin == "deterministic" and i.path for i in stored)
    assert loaded.get(ChangeEvent, ev.id).status == "analyzed"
    assert loaded.scalars(sa.select(AuditEvent)).one().action == "impact.computed"
    assert audit.verify(loaded) == 1
