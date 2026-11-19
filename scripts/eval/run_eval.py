"""Score Agent 1 and Agent 2 against the seeded answer keys in data/eval, using the PRD section 9 metrics.

An evaluator, not app code: it reads the answer keys that the app must never read. It writes nothing to the database
(check runs are rolled back; the impact search is read-only).

    export VERIGLYPH_DATABASE_URL=postgresql+psycopg://...        # a database loaded with data/synthetic/large
    python3 scripts/eval/run_eval.py [--clean-sample 1500] [--events 200] [--out data/eval/results.json]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import sqlalchemy as sa  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.agents import change_impact, compliance  # noqa: E402
from app.db.models import ChangeEvent, Finding, Rule, RuleVersion  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.services.agentwork import CHECK_TYPE_TO_ID  # noqa: E402

BATCH = 100


def first_versions(session: Session, label_ids: list[str]) -> dict[str, str]:
    rows = session.execute(sa.text(
        "SELECT DISTINCT ON (label_id) label_id::text, id::text FROM label_version "
        "WHERE label_id = ANY(CAST(:ids AS uuid[])) AND content ->> 'created_for_change' IS NULL "
        "ORDER BY label_id, version_no"), {"ids": label_ids}).all()
    return dict(rows)


def rule_ids_found(session: Session, run_id) -> set[str]:
    rows = session.execute(sa.select(Rule.check_type).join(RuleVersion, RuleVersion.rule_id == Rule.id)
                           .join(Finding, Finding.rule_version_id == RuleVersion.id)
                           .where(Finding.check_run_id == run_id)).scalars()
    return {CHECK_TYPE_TO_ID.get(t, t) for t in rows}


def check_labels(engine, label_ids: list[str]) -> dict[str, set[str]]:
    """Rule ids Agent 2 raises for each label's first version. Rolled back after every batch."""
    out: dict[str, set[str]] = {}
    for i in range(0, len(label_ids), BATCH):
        with Session(engine) as s:
            vmap = first_versions(s, label_ids[i:i + BATCH])
            approved = compliance.approved_dict(s)
            for lid, vid in vmap.items():
                run = compliance.run(s, vid, actor_id=None, approved=approved)
                out[lid] = rule_ids_found(s, run.id)
            s.rollback()
        print(f"  checked {min(i + BATCH, len(label_ids))}/{len(label_ids)}", file=sys.stderr, end="\r")
    return out


def evaluate_defects(engine, key: dict, clean_sample: int, seed: int) -> dict:
    defects = key["defects"]
    seeded_labels = sorted({d["label_id"] for d in defects})
    with Session(engine) as s:
        clean_pool = [r for (r,) in s.execute(sa.text("SELECT id::text FROM label ORDER BY id"))
                      if r not in set(seeded_labels)]
    clean = random.Random(seed).sample(clean_pool, min(clean_sample, len(clean_pool)))
    t0 = time.perf_counter()
    found = check_labels(engine, seeded_labels + clean)
    elapsed = time.perf_counter() - t0
    by_type: dict[str, dict] = defaultdict(lambda: {"seeded": 0, "caught": 0})
    expected_by_label: dict[str, set[str]] = defaultdict(set)
    for d in defects:
        expected_by_label[d["label_id"]].add(d["rule_id"])
        by_type[d["rule_id"]]["seeded"] += 1
        by_type[d["rule_id"]]["caught"] += d["rule_id"] in found.get(d["label_id"], set())
    findings = Counter()
    false_by_rule = Counter()
    for lid, rules in found.items():
        for r in rules:
            findings["all"] += 1
            if r not in expected_by_label.get(lid, set()):
                findings["false"] += 1
                false_by_rule[r] += 1
    seeded = sum(v["seeded"] for v in by_type.values())
    caught = sum(v["caught"] for v in by_type.values())
    return {
        "labels_checked": len(found), "seeded_labels": len(seeded_labels), "clean_labels_sampled": len(clean),
        "seeded": seeded, "caught": caught, "recall": caught / seeded,
        "by_type": {k: {**v, "recall": v["caught"] / v["seeded"]} for k, v in sorted(by_type.items())},
        "findings": findings["all"], "false_findings": findings["false"],
        "false_alarm_rate": findings["false"] / findings["all"] if findings["all"] else 0.0,
        "false_by_rule": dict(false_by_rule), "seconds": round(elapsed, 1),
        "ms_per_label": round(1000 * elapsed / len(found), 1)}


def evaluate_impact(engine, path: Path, n_events: int, seed: int) -> dict:
    events = json.loads(path.read_text())["events"]
    events = random.Random(seed).sample(events, min(n_events, len(events)))
    tp = fn = fp = tp_reach = fn_reach = 0
    seconds = 0.0
    by_type: dict[str, list[float]] = defaultdict(list)
    with Session(engine) as s:
        for e in events:
            ev = s.get(ChangeEvent, e["change_event_id"])
            t0 = time.perf_counter()
            got = {str(k) for k in change_impact.find_impacts(s, ev.payload, ev.type)}
            seconds += time.perf_counter() - t0
            exp, reach = set(e["expected_label_ids"]), set(e["reachable_via_links_label_ids"])
            tp += len(got & exp)
            fn += len(exp - got)
            fp += len(got - exp)
            tp_reach += len(got & reach)
            fn_reach += len(reach - got)
            by_type[e["type"]].append(len(got & exp) / len(exp) if exp else 1.0)
    return {
        "events": len(events), "recall_vs_truth": tp / (tp + fn), "precision": tp / (tp + fp) if tp + fp else 1.0,
        "recall_vs_link_reachable": tp_reach / (tp_reach + fn_reach),
        "seconds_per_event": round(seconds / len(events), 3),
        "recall_by_event_type": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_type.items())}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean-sample", type=int, default=1500)
    ap.add_argument("--events", type=int, default=200)
    ap.add_argument("--seed", type=int, default=777)
    ap.add_argument("--out", default=str(ROOT / "data/eval/results.json"))
    a = ap.parse_args()
    engine = make_engine(os.environ["VERIGLYPH_DATABASE_URL"])
    d = evaluate_defects(engine, json.loads((ROOT / "data/eval/ground_truth_large.json").read_text()),
                         a.clean_sample, a.seed)
    i = evaluate_impact(engine, ROOT / "data/eval/impact_truth_large.json", a.events, a.seed)
    Path(a.out).write_text(json.dumps({"defects": d, "impact": i}, indent=1))
    print(json.dumps({"defects": {k: v for k, v in d.items() if k != "by_type"}, "impact": i}, indent=1))
    for k, v in d["by_type"].items():
        print(f"  {k:28s} {v['caught']:>4}/{v['seeded']:<4} {v['recall']:.1%}")


if __name__ == "__main__":
    main()
