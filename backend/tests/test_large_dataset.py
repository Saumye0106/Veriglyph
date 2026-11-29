"""Evaluates the large dataset using ONLY the database-shaped CSV tables (what the app would load).
Tests may read the answer keys; app code must not."""
import csv
import json
import pathlib
import re
import subprocess
import sys

import pytest

from app.rules.hard_checks import run_hard_checks

ROOT = pathlib.Path(__file__).resolve().parents[2]
GEN = ROOT / "scripts/data/generate_large.py"
FAMILIES = 6

def rows(d, name):
    return list(csv.DictReader(open(d / "data/synthetic/large" / f"{name}.csv", encoding="utf-8")))

def generate(tmp, seed=777):
    (tmp / "data/rules").mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-I", str(GEN), str(tmp), "--families", str(FAMILIES), "--seed", str(seed)],
                   check=True, capture_output=True)
    return tmp

@pytest.fixture(scope="module")
def ds(tmp_path_factory):
    d = generate(tmp_path_factory.mktemp("large"))
    truth = json.load(open(d / "data/eval/ground_truth_large.json"))
    impact = json.load(open(d / "data/eval/impact_truth_large.json"))
    return d, truth, impact

def build_labels(d):
    """Rebuild label dicts the way the app would, from tables only."""
    pf = {(r["product_id"], r["key"]): r["value"] for r in rows(d, "product_field")}
    variants = {}
    for v in rows(d, "variant"):
        c = v["code"]; g = lambda k: pf[(v["product_id"], f"{c}.{k}")]
        lo, hi = g("storage_c").split("-")
        variants[v["id"]] = {"id": v["id"], "shelf_life_months": int(g("shelf_life_months")),
            "contains_nrl": g("contains_nrl") == "true", "storage_c": [int(lo), int(hi)],
            "gtin_by_level": {l: g(f"gtin.{l}") for l in ("unit", "box", "shipper")}, "gtin": g("gtin.unit")}
    approved = {}
    for r in rows(d, "approved_text"):
        if r["status"] == "current": approved.setdefault(r["key"], {})[r["language_code"]] = r["text"]
    required = {}
    for r in rows(d, "rule_version"):
        required[json.loads(r["params"])["market"]] = json.loads(r["params"])["required"]
    vers = {r["id"]: r["label_id"] for r in rows(d, "label_version")}
    els = {}
    for r in rows(d, "label_element"):
        els.setdefault(vers[r["label_version_id"]], []).append(r)
    labels = []
    for l in rows(d, "label"):
        e = {"symbols": [], "text_nrl_claim": None}
        for r in els[l["id"]]:
            k, v = r["element_key"], r["value"]
            if k == "udi_barcode": e["barcode_data"] = v
            elif k == "udi_hri": e["hri_text"] = v
            elif k.startswith("symbol:"): e["symbols"].append(v)
            elif k == "storage_c": e["storage_c"] = [int(x) for x in re.match(r"(\d+)-(\d+) C", v).groups()]
            elif k in ("text_single_use", "text_nrl_claim"): e[k] = v
        labels.append({"id": l["id"], "variant": l["variant_id"], "market": l["market_code"],
                       "language": l["language_code"], "packaging_level": l["packaging_level"], "elements": e})
    return labels, variants, approved, required

def test_hard_checks_match_ground_truth_exactly(ds):
    d, truth, _ = ds
    labels, variants, approved, required = build_labels(d)
    want = {t["label_id"]: {t["rule_id"]} for t in truth["defects"]}
    tp = fp = fn = 0
    for l in labels:
        got = {f.rule_id for f in run_hard_checks(l, variants[l["variant"]], approved, required[l["market"]])}
        exp = want.get(l["id"], set())
        assert got == exp, (l["id"], got, exp)
        tp += len(got & exp); fp += len(got - exp); fn += len(exp - got)
    assert fp == 0 and fn == 0 and tp == len(truth["defects"])

def test_scale_and_rates(ds):
    d, truth, _ = ds
    n = len(rows(d, "label")); m = len(truth["defects"])
    assert n >= 500 and 0.07 <= m / n <= 0.13
    types = {t["defect_type"] for t in truth["defects"]}
    assert len(types) == 9, types
    assert len({t["label_id"] for t in truth["defects"]}) == m
    langs = {r["language_code"] for r in rows(d, "label")}
    assert len(langs) == 10
    els = len(rows(d, "label_element")); links = {r["label_element_id"] for r in rows(d, "element_source_link")}
    unlinked = 1 - len(links) / els
    assert 0.005 <= unlinked <= 0.04, unlinked

def test_foreign_keys_resolve(ds):
    d, _, _ = ds
    ids = {t: {r["id"] for r in rows(d, t)} for t in
           ["product", "variant", "label", "label_version", "label_element", "product_field", "rule_version",
            "approved_text", "app_user", "change_event", "rule"]}
    ids["market"] = {r["code"] for r in rows(d, "market")}; ids["language"] = {r["code"] for r in rows(d, "language")}
    checks = [("variant", "product_id", "product"), ("product_field", "product_id", "product"),
              ("label", "variant_id", "variant"), ("label", "market_code", "market"), ("label", "language_code", "language"),
              ("label_version", "label_id", "label"), ("label_version", "created_by", "app_user"),
              ("label_element", "label_version_id", "label_version"),
              ("element_source_link", "label_element_id", "label_element"),
              ("element_source_link", "product_field_id", "product_field"),
              ("element_source_link", "rule_version_id", "rule_version"),
              ("element_source_link", "approved_text_id", "approved_text"),
              ("rule_version", "rule_id", "rule"), ("approved_text", "source_text_id", "approved_text")]
    for table, col, target in checks:
        for r in rows(d, table):
            if r[col]: assert r[col] in ids[target], (table, col, r[col])
    for r in rows(d, "element_source_link"):
        assert sum(bool(r[c]) for c in ("product_field_id", "rule_version_id", "approved_text_id")) == 1
    keys = [(r["variant_id"], r["market_code"], r["language_code"], r["packaging_level"]) for r in rows(d, "label")]
    assert len(keys) == len(set(keys)), "label unique constraint"

def test_impact_truth_matches_link_traversal(ds):
    """Re-run Agent 1's core query on the CSVs and compare with the answer key."""
    d, _, impact = ds
    el_label = {}
    vers = {r["id"]: r["label_id"] for r in rows(d, "label_version")}
    for r in rows(d, "label_element"): el_label[r["id"]] = vers[r["label_version_id"]]
    by_target = {}
    for r in rows(d, "element_source_link"):
        t = r["product_field_id"] or r["rule_version_id"] or r["approved_text_id"]
        by_target.setdefault(t, set()).add(el_label[r["label_element_id"]])
    translations = {}
    for r in rows(d, "approved_text"):
        if r["source_text_id"]: translations.setdefault(r["source_text_id"], []).append(r["id"])
    payloads = {r["id"]: json.loads(r["payload"]) for r in rows(d, "change_event")}
    some_gap = False
    for ev in impact["events"]:
        got = set()
        for c in payloads[ev["change_event_id"]]["changed"]:
            got |= by_target.get(c["id"], set())
            for t in translations.get(c["id"], []): got |= by_target.get(t, set())
        assert got & set(ev["expected_label_ids"]) == set(ev["reachable_via_links_label_ids"]), ev["type"]
        assert set(ev["reachable_via_links_label_ids"]) <= set(ev["expected_label_ids"])
        some_gap |= ev["n_reachable"] < ev["n_expected"]
    assert len(impact["events"]) == 400
    assert some_gap, "dataset should contain impacts that links alone cannot find"

def test_deterministic(tmp_path_factory):
    a = generate(tmp_path_factory.mktemp("a"), 5); b = generate(tmp_path_factory.mktemp("b"), 5)
    ma = json.load(open(a / "data/synthetic/large/manifest.json")); mb = json.load(open(b / "data/synthetic/large/manifest.json"))
    assert ma["tables"] == mb["tables"]
    assert (a / "data/eval/ground_truth_large.json").read_bytes() == (b / "data/eval/ground_truth_large.json").read_bytes()
    assert (a / "data/eval/impact_truth_large.json").read_bytes() == (b / "data/eval/impact_truth_large.json").read_bytes()
