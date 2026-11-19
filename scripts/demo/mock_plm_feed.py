"""A mock PLM/ERP feed (PRD FR-1): posts change events to the API at an interval, like a source system would.

Each event reuses the payload shape of a row in data/synthetic/large/change_event.csv but is posted as a new record
from the source system "mock_plm_feed", so it shows up in Your work as a change waiting to be analyzed.

    python3 scripts/demo/mock_plm_feed.py --count 5 --every 3 \
        --api http://127.0.0.1:8000/api/v1 --email regulatory@example.invalid --password '...'
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def call(url: str, body: dict | None = None, token: str | None = None) -> dict:
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers={"content-type": "application/json",
                                          **({"authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{url}: {e.code} {e.read().decode()[:300]}") from None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--every", type=float, default=3.0, help="seconds between events")
    ap.add_argument("--seed", type=int, default=int(time.time()))
    ap.add_argument("--csv", default=str(ROOT / "data/synthetic/large/change_event.csv"))
    ap.add_argument("--analyze", action="store_true", help="also run the impact analysis for each event")
    a = ap.parse_args()
    with open(a.csv, newline="") as f:
        pool = [r for r in csv.DictReader(f) if r["source_system"] != "rule_base"]
    token = call(f"{a.api}/auth/login", {"email": a.email, "password": a.password})["access_token"]
    rng, stamp = random.Random(a.seed), time.strftime("%Y%m%d-%H%M%S")
    for n in range(1, a.count + 1):
        row = rng.choice(pool)
        body = {"type": row["type"], "source_system": "mock_plm_feed", "source_record_id": f"FEED-{stamp}-{n:03d}",
                "payload": json.loads(row["payload"])}
        ev = call(f"{a.api}/changes", body, token)
        line = f"{n}/{a.count} {ev['type']} {ev['source_record_id']} -> {ev['id']}"
        if a.analyze:
            line += f" ({call(f'{a.api}/changes/{ev['id']}/impact', {}, token)['labels']} labels)"
        print(line, flush=True)
        if n < a.count:
            time.sleep(a.every)


if __name__ == "__main__":
    main()
