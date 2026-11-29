"""Evaluation of the hard checks against the seeded-defect ground truth.

Tests may read ground_truth.json (it is the evaluation set); app code must not.
Barcodes are decoded from the PNG files, not taken from the JSON.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import yaml
import zxingcpp
from PIL import Image

from app.rules.hard_checks import run_hard_checks

ROOT = pathlib.Path(__file__).resolve().parents[2]
FAMILY = json.load(open(ROOT / "data/synthetic/demo_family.json", encoding="utf-8"))
TRUTH = json.load(open(ROOT / "data/eval/ground_truth.json"))["defects"]
VARIANTS = {v["id"]: v for v in FAMILY["variants"]}

def decode(label):
    img = np.array(Image.open(ROOT / "data/synthetic" / label["elements"]["barcode_file"]).convert("L"))
    res = zxingcpp.read_barcodes(img)
    assert len(res) == 1, label["id"]
    assert res[0].format == zxingcpp.BarcodeFormat.DataMatrix
    assert res[0].symbology_identifier == "]d2", "must be GS1 DataMatrix"
    return res[0].text

def findings(label):
    return run_hard_checks(label, VARIANTS[label["variant"]], FAMILY["approved_text"],
                           FAMILY["required_symbols"], decode(label))

def test_counts_meet_prd():
    assert len(FAMILY["labels"]) >= 30
    assert len(TRUTH) >= 12 and len(FAMILY["labels"]) - len(TRUTH) >= 15
    types = [t["defect_type"] for t in TRUTH]
    assert all(types.count(t) >= 3 for t in set(types)), "need at least 3 per defect type"
    assert len({t["label_id"] for t in TRUTH}) == len(TRUTH), "one defect per label"

def test_every_label_matches_ground_truth_exactly():
    want = {t["label_id"]: {t["rule_id"]} for t in TRUTH}
    tp = fp = fn = 0
    for label in FAMILY["labels"]:
        got = {f.rule_id for f in findings(label)}
        exp = want.get(label["id"], set())
        assert got == exp, (label["id"], got, exp)
        tp += len(got & exp); fp += len(got - exp); fn += len(exp - got)
    assert (tp, fp, fn) == (len(TRUTH), 0, 0)

def test_gtins_use_restricted_prefix():
    for v in FAMILY["variants"]:
        assert v["gtin"][1:3] == "29", "restricted-circulation prefix keeps synthetic GTINs off real products"

def test_symbols_exist_in_registry_with_license_info():
    reg = {s["id"]: s for s in yaml.safe_load(open(ROOT / "data/rules/symbols.yaml", encoding="utf-8"))["symbols"]}
    for sid in FAMILY["required_symbols"]:
        assert sid in reg and reg[sid]["license"]

def test_no_real_company_data_in_repo_outputs():
    blob = (ROOT / "data/synthetic/demo_family.json").read_text(encoding="utf-8")
    assert "fictional" in blob
    for banned in ["Steris", "Becton", "Medtronic", "Bryan Medical"]:
        assert banned not in blob

def test_generation_is_deterministic():
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        (t / "data/rules").mkdir(parents=True)
        shutil.copy(ROOT / "data/rules/symbols.yaml", t / "data/rules/symbols.yaml")
        subprocess.run([sys.executable, "-I", str(ROOT / "scripts/data/generate_synthetic.py"), str(t)],
                       check=True, capture_output=True)
        for rel in ["data/synthetic/demo_family.json", "data/eval/ground_truth.json"]:
            assert (t / rel).read_bytes() == (ROOT / rel).read_bytes(), rel
        # Compare pixels, not file bytes: the PNG encoder's compression differs between Pillow/zlib versions.
        from PIL import Image
        fresh, kept = (Image.open(d / "data/synthetic/barcodes/v12-us-en-pouch.png").convert("RGB") for d in (t, ROOT))
        assert fresh.size == kept.size and fresh.tobytes() == kept.tobytes()

def test_recall_filter_keeps_label_defects_drops_quality_recalls():
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "o.json"
        subprocess.run([sys.executable, "-I", str(ROOT / "scripts/data/filter_recalls.py"),
                        str(pathlib.Path(__file__).parent / "fixtures/recalls_paraphrased.json"), str(out)],
                       check=True, capture_output=True)
        kept = {r["recall_number"] for r in json.load(open(out))["records"]}
    assert kept == {"Z-2401-2026", "Z-1857-2017", "Z-0464-2014", "Z-2049-2015"}, kept
