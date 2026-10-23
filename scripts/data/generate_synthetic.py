"""Generate the fictional demo product family, its barcodes and seeded defects.

Everything is invented (AGENTS.md rule 6). Real public data shapes it:
  * 510(k) product-code list  -> validates the product code (optional input)
  * GUDID attribute profile   -> records how common the master attributes are (optional input)
  * openFDA labeling recalls  -> evidence for which defect types are realistic (optional input)
  * ISO 15223-1 symbol registry -> every label symbol id must exist in it
Barcodes are real GS1 DataMatrix images, so label checks run on decoded pixels.
GTINs use the GS1 restricted-circulation prefix (29), which is never allocated
to a company, so no synthetic GTIN can collide with a real product.

Seeded-defect locations go ONLY to data/eval/ground_truth.json (the app must
not read it).

Usage: python3 -I generate_synthetic.py <repo_root> [--pmn data/synthetic/ref/product_codes.json
        --product-code XXX] [--gudid data/synthetic/ref/gudid_profile.json]
        [--recalls data/eval/recall_patterns.json]
Deterministic: same inputs, same output.
"""
import argparse, copy, datetime as dt, json, pathlib, random, sys
import numpy as np
import yaml
import zxingcpp

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.rules.hard_checks import add_months, gtin_check_ok  # noqa: E402  (construction helpers only)

SEED = 4242
MFR = {"name": "Northwind Medical Devices (fictional)",
       "address": "1 Example Way, Springfield, XX 00000, USA"}
EC_REP = {"name": "Example EU Representative GmbH (fictional)",
          "address": "Musterstrasse 1, 00000 Musterstadt, Germany"}
NRL_FREE_CLAIM = "Not made with natural rubber latex"
STALE_SINGLE_USE_EN = "Single use"            # superseded wording (v1)

PRODUCT = {"id": "NW-CSC", "name": "AquaPath sterile single-use catheter set",
           "device_class": "TODO(verify)", "product_code": "TODO(verify)", "fictional": True}
# Master data per variant. v16 deliberately contains NRL so a latex-free claim is a real contradiction.
VARIANTS = [
    {"id": "v12", "sku": "NW-CSC-12", "size": "12 Fr", "digit": "1", "contains_nrl": False},
    {"id": "v14", "sku": "NW-CSC-14", "size": "14 Fr", "digit": "2", "contains_nrl": False},
    {"id": "v16", "sku": "NW-CSC-16", "size": "16 Fr", "digit": "3", "contains_nrl": True},
]
MASTER_COMMON = {"shelf_life_months": 36, "sterile": True, "single_use": True, "storage_c": [15, 30]}
MARKET_LANGS = {"US": ["en"], "EU": ["de", "fr", "es"], "JP": ["ja"], "CN": ["zh"]}
LABEL_TYPES = ["unit_carton", "pouch", "shipper_carton"]
REQUIRED_SYMBOLS = ["manufacturer", "date_of_manufacture", "use_by_date",
                    "do_not_reuse", "do_not_use_if_package_is_damaged"]

# Wording below is written by us, not copied from a regulation. Non-English texts have had
# no native-speaker review.
APPROVED = {
    "single_use": {"en": "For single use only", "de": "Nur zur einmaligen Verwendung",
                   "fr": "À usage unique", "es": "Un solo uso", "ja": "再使用禁止", "zh": "仅限一次性使用"},
    "pkg_damaged": {"en": "Do not use if package is damaged", "de": "Nicht verwenden, wenn die Verpackung beschädigt ist",
                    "fr": "Ne pas utiliser si l'emballage est endommagé", "es": "No utilizar si el envase está dañado",
                    "ja": "包装が破損している場合は使用しないでください", "zh": "如包装破损请勿使用"},
}

# defect type -> (what the check compares, recall categories from filter_recalls.py, recall keywords)
CATALOG = {
    "gtin_check_digit":         ("GTIN fails the GS1 check digit", ["udi_or_barcode"]),
    "gtin_wrong_variant":       ("valid GTIN, but belongs to a different variant than the label", ["udi_or_barcode"]),
    "barcode_hri_mismatch":     ("printed text differs from the data in the barcode", ["udi_or_barcode"]),
    "expiry_invalid_date":      ("barcode date is not a real calendar date", ["expiry_or_date"]),
    "expiry_exceeds_shelf_life":("expiry is later than manufacture date + validated shelf life", ["expiry_or_date"]),
    "missing_symbol":           ("a required ISO 15223-1 symbol is absent", ["symbol_or_warning"]),
    "stale_approved_text":      ("text is not the current approved wording", ["ifu_or_instructions"]),
    "claim_contradicts_master": ("label claims latex-free, product master says it contains NRL", ["false_claim"]),
    "storage_range_mismatch":   ("label storage range differs from the product master", []),
}
# Recall numbers seen in a 25-record openFDA sample (reasons were paraphrased by a summariser,
# so confirm the wording in your own enforcement JSON before citing them).
SEEN_IN_SAMPLE = {
    "gtin_wrong_variant": ["Z-2401-2026"],
    "expiry_exceeds_shelf_life": ["Z-1857-2017", "Z-2049-2015", "Z-3031-2018"],
    "claim_contradicts_master": ["Z-0464-2014", "Z-1201-2018"],
}

def gtin14(body13: str) -> str:
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body13)))
    return body13 + str((10 - total % 10) % 10)

def yymmdd(d: dt.date) -> str:
    return f"{d.year % 100:02d}{d.month:02d}{d.day:02d}"

def build_variants():
    out = []
    for v in VARIANTS:
        g = gtin14("0" + "29900001000" + v["digit"])     # indicator 0 + restricted prefix 29
        assert gtin_check_ok(g)
        out.append({**{k: v[k] for k in ("id", "sku", "size", "contains_nrl")}, "gtin": g, **MASTER_COMMON})
    return out

def build_labels(variants, rng):
    vmap = {v["id"]: v for v in variants}
    labels = []
    for v in variants:
        for market, langs in MARKET_LANGS.items():
            for lang in langs:
                for ltype in LABEL_TYPES:
                    mfg = dt.date(2026, rng.randint(1, 9), rng.randint(1, 28))
                    exp = add_months(mfg, v["shelf_life_months"])
                    lot = f"L{rng.randint(10000, 99999)}"
                    parts = [("01", v["gtin"]), ("11", yymmdd(mfg)), ("17", yymmdd(exp)), ("10", lot)]
                    claim = NRL_FREE_CLAIM if (lang == "en" and not v["contains_nrl"]) else None
                    labels.append({
                        "id": f"{v['id']}-{market.lower()}-{lang}-{ltype}",
                        "variant": v["id"], "market": market, "language": lang, "type": ltype,
                        "elements": {
                            "product_name": f"{PRODUCT['name']} {v['size']}",
                            "barcode_data": "".join(f"({a}){x}" for a, x in parts),
                            "hri_text": " ".join(f"({a}) {x}" for a, x in parts),
                            "manufacturer": MFR,
                            "ec_rep": EC_REP if market == "EU" else None,
                            "symbols": list(REQUIRED_SYMBOLS),
                            "text_single_use": APPROVED["single_use"][lang],
                            "text_pkg_damaged": APPROVED["pkg_damaged"][lang],
                            "text_nrl_claim": claim,
                            "storage_c": list(v["storage_c"]),
                        }})
    return labels

def _swap_ai(e, ai, new):
    """Replace one AI value in both barcode data and printed text."""
    import re
    e["barcode_data"] = re.sub(rf"\({ai}\)[^(]*", f"({ai}){new}", e["barcode_data"])
    e["hri_text"] = re.sub(rf"\({ai}\) [^(]*", f"({ai}) {new} ", e["hri_text"]).rstrip()

def _ai(e, ai):
    import re
    return re.search(rf"\({ai}\)([^(]*)", e["barcode_data"]).group(1)

def apply_defect(dtype, label, variant, own_gtin, other_gtin):
    """Mutate one label in place to carry a single defect; return the changed field name.

    own_gtin: the label's correct GTIN. other_gtin: a valid GTIN of a different item.
    """
    e = label["elements"]
    if dtype == "gtin_check_digit":
        bad = own_gtin[:13] + str((int(own_gtin[13]) + 3) % 10)
        assert not gtin_check_ok(bad)
        _swap_ai(e, "01", bad); return "barcode_data"
    if dtype == "gtin_wrong_variant":
        _swap_ai(e, "01", other_gtin); return "barcode_data"
    if dtype == "barcode_hri_mismatch":
        lot = _ai(e, "10")
        e["hri_text"] = e["hri_text"].replace(lot, lot[:-1] + str((int(lot[-1]) + 1) % 10)); return "hri_text"
    if dtype == "expiry_invalid_date":
        x = _ai(e, "17"); _swap_ai(e, "17", x[:2] + "13" + x[4:]); return "barcode_data"
    if dtype == "expiry_exceeds_shelf_life":
        m = _ai(e, "11")
        mfg = dt.date(2000 + int(m[:2]), int(m[2:4]), int(m[4:]))
        _swap_ai(e, "17", yymmdd(add_months(mfg, variant["shelf_life_months"] + 12))); return "barcode_data"
    if dtype == "missing_symbol":
        e["symbols"] = [x for x in e["symbols"] if x != "do_not_reuse"]; return "symbols"
    if dtype == "stale_approved_text":
        e["text_single_use"] = STALE_SINGLE_USE_EN; return "text_single_use"
    if dtype == "claim_contradicts_master":
        e["text_nrl_claim"] = NRL_FREE_CLAIM; return "text_nrl_claim"
    if dtype == "storage_range_mismatch":
        e["storage_c"] = [15, 40]; return "storage_c"
    raise ValueError(dtype)

def seed_defects(labels, variants, rng):
    by_id = {l["id"]: l for l in labels}
    vmap = {v["id"]: v for v in variants}
    claim_ids = sorted(i for i, l in by_id.items() if l["language"] == "en" and vmap[l["variant"]]["contains_nrl"])
    stale_pool = sorted(i for i, l in by_id.items() if l["language"] == "en" and not vmap[l["variant"]]["contains_nrl"])
    rng.shuffle(stale_pool)
    stale_ids = stale_pool[:3]
    rest = sorted(i for i in by_id if i not in claim_ids and i not in stale_ids)
    rng.shuffle(rest)
    generic = ["gtin_check_digit", "gtin_wrong_variant", "barcode_hri_mismatch", "expiry_invalid_date",
               "expiry_exceeds_shelf_life", "missing_symbol", "storage_range_mismatch"]
    plan = [(t, rest[i * 3 + j]) for i, t in enumerate(generic) for j in range(3)]
    plan += [("stale_approved_text", i) for i in stale_ids] + [("claim_contradicts_master", i) for i in claim_ids]
    truth = []
    for dtype, lid in plan:
        v = vmap[by_id[lid]["variant"]]
        other = next(x for x in variants if x["id"] != v["id"])
        field = apply_defect(dtype, by_id[lid], v, v["gtin"], other["gtin"])
        truth.append({"label_id": lid, "defect_type": dtype, "rule_id": dtype, "field": field})
    return sorted(truth, key=lambda t: t["label_id"])

def render_barcodes(labels, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    for l in labels:
        bc = zxingcpp.create_barcode(l["elements"]["barcode_data"], zxingcpp.BarcodeFormat.DataMatrix, gs1=True)
        img = Image.fromarray(np.array(zxingcpp.write_barcode_to_image(bc, scale=6)))
        rel = f"barcodes/{l['id']}.png"
        img.save(out_dir.parent / rel, optimize=True)
        l["elements"]["barcode_file"] = rel

def load_json(path):
    return json.load(open(path, encoding="utf-8")) if path else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--pmn"); ap.add_argument("--product-code")
    ap.add_argument("--gudid"); ap.add_argument("--recalls")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    rng = random.Random(SEED)

    # symbol ids must exist in the registry built from the Wikimedia manifest
    reg = yaml.safe_load(open(root / "data/rules/symbols.yaml", encoding="utf-8"))
    known = {s["id"] for s in reg["symbols"]}
    missing = [s for s in REQUIRED_SYMBOLS if s not in known]
    assert not missing, f"symbols not in registry: {missing}"

    product = dict(PRODUCT)
    pmn = load_json(a.pmn)
    if a.product_code:
        assert pmn, "--product-code needs --pmn"
        info = pmn["product_codes"].get(a.product_code)
        assert info, f"product code {a.product_code} not found in the 510(k) list"
        product.update(product_code=a.product_code, pmn_review_panel=info["panel"], pmn_clearances_seen=info["count"])
    gudid = load_json(a.gudid)
    if gudid:
        sd = gudid["distributions"].get("single_use", {})
        tot = sum(sd.values()) or 1
        product["gudid_single_use_true_pct"] = round(100 * sd.get("true", 0) / tot, 1)
        product["gudid_records_profiled"] = gudid["records_kept"]

    variants = build_variants()
    labels = build_labels(variants, rng)
    assert len(labels) == 54
    truth = seed_defects(labels, variants, rng)
    assert len(truth) == 27 and len({t["label_id"] for t in truth}) == 27
    render_barcodes(labels, root / "data/synthetic/barcodes")

    recalls = load_json(a.recalls)
    catalog = []
    for dtype, (desc, cats) in CATALOG.items():
        item = {"defect_type": dtype, "rule_id": dtype, "description": desc,
                "seeded_count": sum(t["defect_type"] == dtype for t in truth)}
        if recalls:
            m = [r for r in recalls["records"] if set(cats) & set(r["categories"])]
            item["matching_recalls_in_supplied_file"] = len(m)
            item["example_recall_numbers"] = [r["recall_number"] for r in m[:3]]
        item["seen_in_openfda_sample"] = SEEN_IN_SAMPLE.get(dtype, [])
        catalog.append(item)

    (root / "data/eval").mkdir(parents=True, exist_ok=True)
    json.dump({"product": product, "variants": variants, "markets": MARKET_LANGS,
               "approved_text": APPROVED, "required_symbols": REQUIRED_SYMBOLS, "labels": labels},
              open(root / "data/synthetic/demo_family.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump({"note": "Ground truth for evaluation only. App code must not read this file.",
               "seed": SEED, "label_count": len(labels), "clean_label_count": len(labels) - len(truth),
               "defects": truth}, open(root / "data/eval/ground_truth.json", "w"), indent=1)
    json.dump({"note": "Defect taxonomy. Locations are NOT here (see ground_truth.json). "
                       "seen_in_openfda_sample ids came from reasons paraphrased by a summariser; verify before citing.",
               "types": catalog}, open(root / "data/eval/defect_catalog.json", "w"), indent=1)
    print(f"{len(labels)} labels, {len(truth)} seeded defects, {len(labels)-len(truth)} clean, 54 barcode images")

if __name__ == "__main__":
    main()
