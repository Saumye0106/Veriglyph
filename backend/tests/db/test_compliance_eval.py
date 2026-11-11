"""Agent 2 hard checks on the large set, read from the database, scored against the seeded defects.

The answer key is read by the test only; app code never sees it.
"""
import json
import random
from pathlib import Path

import sqlalchemy as sa

from app.agents import compliance
from app.db.models import LabelVersion

TRUTH = Path(__file__).resolve().parents[3] / "data" / "eval" / "ground_truth_large.json"
SYMBOL_PREFIX = "LABEL.SYM.REQUIRED_SET."


def rule_id(code: str) -> str:
    return "missing_symbol" if code.startswith(SYMBOL_PREFIX) else code.removeprefix("HARD.")


def test_hard_checks_from_the_database_match_the_seeded_defects(loaded):
    defects = {d["label_id"]: d["rule_id"] for d in json.loads(TRUTH.read_text())["defects"]}
    labels = [str(i) for (i,) in loaded.execute(sa.text("select id from label"))]
    rng = random.Random(1)
    clean = rng.sample([i for i in labels if i not in defects], 1500)   # every defect plus a sample of clean labels
    version_of = dict(loaded.execute(sa.text("select label_id::text, id from label_version")).all())
    approved = compliance.approved_dict(loaded)

    tp = fp = fn = 0
    wrong = []
    for label_id in list(defects) + clean:
        run = compliance.run(loaded, version_of[label_id], approved=approved)
        got = {rule_id(code) for (code,) in loaded.execute(sa.text(
            "select r.code from finding f join rule_version rv on rv.id=f.rule_version_id "
            "join rule r on r.id=rv.rule_id where f.check_run_id=:i"), {"i": run.id})}
        want = {defects[label_id]} if label_id in defects else set()
        tp += len(got & want); fp += len(got - want); fn += len(want - got)
        if got != want:
            wrong.append((label_id, got, want))
    assert not wrong[:5], wrong[:5]
    assert (tp, fp, fn) == (len(defects), 0, 0)
    assert "check_not_run" not in {rule_id(c) for (c,) in loaded.execute(sa.text(
        "select r.code from rule r join rule_version v on v.rule_id=r.id join finding f on f.rule_version_id=v.id"))}
    assert loaded.scalar(sa.select(sa.func.count()).select_from(LabelVersion)) == 13230
