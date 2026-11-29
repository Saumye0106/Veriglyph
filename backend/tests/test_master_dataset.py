import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUILD = ROOT / "scripts/data/build_master_dataset.py"

PMN = {"product_codes": {"AAA": {"count": 9, "panel": "GU", "types": {}}, "BBB": {"count": 2, "panel": "SU", "types": {}}},
       "keyword_hits": {"catheter": {"AAA": 9, "BBB": 2}, "syringe": {"BBB": 5}}}
RECALLS = {"records": [{"recall_number": f"Z-{i}", "categories": ["expiry_or_date"]} for i in range(30)]
           + [{"recall_number": "Z-x", "categories": ["udi_or_barcode"]}]}
GUDID = {"distributions": {"contains_nrl": {"true": 50, "false": 50}}}

def build(tmp, *extra, families=4):
    (tmp / "data/rules").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "data/rules/symbols.yaml", tmp / "data/rules/symbols.yaml")
    subprocess.run([sys.executable, "-I", str(BUILD), str(tmp), "--families", str(families), *extra],
                   check=True, capture_output=True)
    return tmp / "data/synthetic/master"

@pytest.fixture(scope="module")
def plain(tmp_path_factory):
    out = build(tmp_path_factory.mktemp("plain"))
    return out, json.load(open(out / "veriglyph_master_dataset.json", encoding="utf-8"))

@pytest.fixture(scope="module")
def real(tmp_path_factory):
    t = tmp_path_factory.mktemp("real")
    for n, o in (("pmn", PMN), ("rec", RECALLS), ("gud", GUDID)):
        (t / f"{n}.json").write_text(json.dumps(o))
    out = build(t, "--pmn", str(t / "pmn.json"), "--recalls", str(t / "rec.json"), "--gudid", str(t / "gud.json"), families=12)
    return t, json.load(open(out / "veriglyph_master_dataset.json", encoding="utf-8")), json.load(open(t / "data/synthetic/large/manifest.json"))

def test_counts_match_tables(plain):
    out, m = plain
    c = m["dataset"]["counts"]
    labels = [l for p in m["products"] for v in p["variants"] for l in v["labels"]]
    assert c["labels"] == len(labels) and len(labels) >= 400
    assert c["label_elements"] == sum(len(l["version"]["elements"]) for l in labels)
    assert c["products"] == 4 and c["symbols"] == 74

def test_every_link_resolves_to_real_object(plain):
    _, m = plain
    pf = {f["id"] for p in m["products"] for f in p["fields"]}
    at = {a["id"] for a in m["reference"]["approved_texts"]}
    rv = {r["id"] for r in m["reference"]["rule_versions"]}
    n = 0
    for p in m["products"]:
        for v in p["variants"]:
            for l in v["labels"]:
                for e in l["version"]["elements"]:
                    for k in e["source_links"]:
                        n += 1
                        assert k["id"] in {"product_field": pf, "approved_text": at, "rule_version": rv}[k["type"]]
    assert n > 5000

def test_master_contains_no_answers(plain):
    out, _ = plain
    text = (out / "veriglyph_master_dataset.json").read_text(encoding="utf-8")
    for banned in ["defect_type", "seeded_defects", "ground_truth", "expected_label_ids", "impact_truth"]:
        assert banned not in text, banned
    keys = json.load(open(out / "veriglyph_answer_keys.json", encoding="utf-8"))
    assert keys["seeded_defects"]["defects"] and keys["impact_truth"]

def test_sources_block_is_honest_when_nothing_supplied(plain):
    _, m = plain
    status = {s["name"].split(" (")[0]: s["status"] for s in m["sources"]}
    assert status["openFDA device enforcement"] == "not supplied"
    assert status["FDA 510(k) list"] == "not supplied" and status["FDA AccessGUDID"] == "not supplied"
    codes = {f["value"] for p in m["products"] for f in p["fields"] if f["key"] == "product_code"}
    assert codes == {"TODO(verify)"}

def test_real_inputs_change_the_data(real):
    _, m, manifest = real
    status = {s["name"].split(" (")[0]: s["status"] for s in m["sources"]}
    assert set(status[k] for k in ("openFDA device enforcement", "FDA 510(k) list", "FDA AccessGUDID")) == {"used"}
    # catheter families take the code with the most catheter clearances; other types without a hit stay TODO
    by_name = {p["name"]: {f["key"]: f["value"] for f in p["fields"]} for p in m["products"]}
    cath = [v for n, v in by_name.items() if "catheter" in n]
    assert cath and all(v["product_code"] == "AAA" and "9 510(k) clearances" in v["product_code_evidence"] for v in cath)
    # GUDID said 50% contain latex (default is 12%)
    variants = [(v["attributes"]["contains_nrl"]) for p in m["products"] for v in p["variants"]]
    assert sum(variants) / len(variants) > 0.3
    # recalls dominated by expiry problems -> expiry defects weighted up
    assert manifest["real_sources_applied"]["recalls"]["matching_recalls_by_defect"]["expiry_invalid_date"] == 30
