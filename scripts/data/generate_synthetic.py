"""Generate the fictional demo product family and its seeded defects.

Everything here is invented (AGENTS.md rule 6). Symbols are referenced by the
ids in data/rules/symbols.yaml, using only names read from Wikimedia filenames.
Seeded defects are written ONLY to data/eval/ground_truth.json; the app must
never read that file.

Usage: python3 -I generate_synthetic.py <repo_root>
Deterministic: same output every run (fixed seed).
"""
import copy, json, pathlib, random, sys

SEED = 4242
MFR = {"name": "Northwind Medical Devices (fictional)",
       "address": "1 Example Way, Springfield, XX 00000, USA"}
EC_REP = {"name": "Example EU Representative GmbH (fictional)",
          "address": "Musterstrasse 1, 00000 Musterstadt, Germany"}

PRODUCT = {"id": "NW-CSC", "name": "AquaPath sterile single-use catheter set",
           "device_class": "TODO(verify)", "fictional": True}
VARIANTS = [  # (sku, size, base GTIN-13 body without check digit)
    {"id": "v12", "sku": "NW-CSC-12", "size": "12 Fr", "gtin_body": "0850000100012"},
    {"id": "v14", "sku": "NW-CSC-14", "size": "14 Fr", "gtin_body": "0850000100014"},
    {"id": "v16", "sku": "NW-CSC-16", "size": "16 Fr", "gtin_body": "0850000100016"},
]
MARKET_LANGS = {"US": ["en"], "EU": ["de", "fr", "es"], "JP": ["ja"], "CN": ["zh"]}
LABEL_TYPES = ["unit_carton", "pouch"]

# Approved text, version 2 is current. Stale defect reuses version 1 wording.
APPROVED = {
    "single_use": {"en": "For single use only", "de": "Nur zur einmaligen Verwendung",
                   "fr": "À usage unique", "es": "Un solo uso", "ja": "再使用禁止", "zh": "仅限一次性使用"},
    "pkg_damaged": {"en": "Do not use if package is damaged", "de": "Nicht verwenden, wenn die Verpackung beschädigt ist",
                    "fr": "Ne pas utiliser si l'emballage est endommagé", "es": "No utilizar si el envase está dañado",
                    "ja": "包装が破損している場合は使用しないでください", "zh": "如包装破损请勿使用"},
}
STALE_SINGLE_USE_EN = "Single use"            # superseded wording (v1)

def gtin14(body13: str) -> str:
    """GS1 mod-10 check digit appended to a 13-digit body."""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body13)))
    return body13 + str((10 - total % 10) % 10)

def valid_gtin14(g: str) -> bool:
    return len(g) == 14 and g.isdigit() and gtin14(g[:13]) == g

def valid_yymmdd(s: str) -> bool:
    if len(s) != 6 or not s.isdigit():
        return False
    mm, dd = int(s[2:4]), int(s[4:])
    return 1 <= mm <= 12 and 0 <= dd <= 31   # dd 00 allowed by GS1 (= last day)

def build_labels(rng):
    labels = []
    for v in VARIANTS:
        gtin = gtin14(v["gtin_body"])
        for market, langs in MARKET_LANGS.items():
            for lang in langs:
                for ltype in LABEL_TYPES:
                    expiry = f"29{rng.randint(1,12):02d}{rng.randint(1,28):02d}"
                    lot = f"L{rng.randint(10000,99999)}"
                    symbols = ["manufacturer", "date_of_manufacture", "use_by_date",
                               "do_not_reuse", "do_not_use_if_package_damaged"]
                    labels.append({
                        "id": f"{v['id']}-{market.lower()}-{lang}-{ltype}",
                        "variant": v["id"], "market": market, "language": lang, "type": ltype,
                        "elements": {
                            "product_name": f"{PRODUCT['name']} {v['size']}",
                            "gtin": gtin,
                            "barcode_data": f"(01){gtin}(17){expiry}(10){lot}",
                            "hri_text": f"(01) {gtin} (17) {expiry} (10) {lot}",
                            "expiry": expiry, "lot": lot,
                            "manufacturer": MFR,
                            "ec_rep": EC_REP if market == "EU" else None,
                            "symbols": symbols,
                            "text_single_use": APPROVED["single_use"][lang],
                            "text_pkg_damaged": APPROVED["pkg_damaged"][lang],
                            "text_language": lang,
                        }})
    return labels

def seed_defects(labels, rng):
    """Mutate copies of chosen labels; return ground truth list. 3 defects x 5 types."""
    by_id = {l["id"]: l for l in labels}
    en_ids = sorted(i for i in by_id if by_id[i]["language"] == "en")
    rng.shuffle(en_ids)
    stale_ids = en_ids[:3]                      # stale wording is only checkable on English text
    rest = sorted(i for i in by_id if i not in stale_ids)
    rng.shuffle(rest)
    plan = [(t, i) for t, i in zip(
        ["gtin_check_digit"] * 3 + ["barcode_hri_mismatch"] * 3 + ["expiry_invalid_date"] * 3 + ["missing_symbol"] * 3, rest)]
    plan += [("stale_approved_text", i) for i in stale_ids]
    truth = []
    for dtype, lid in plan:
        e = by_id[lid]["elements"]
        if dtype == "gtin_check_digit":
            bad = e["gtin"][:13] + str((int(e["gtin"][13]) + 3) % 10)
            e["barcode_data"] = e["barcode_data"].replace(e["gtin"], bad)
            e["hri_text"] = e["hri_text"].replace(e["gtin"], bad)
            e["gtin"] = bad; field = "gtin"
        elif dtype == "barcode_hri_mismatch":
            e["hri_text"] = e["hri_text"].replace(e["lot"], e["lot"][:-1] + str((int(e["lot"][-1]) + 1) % 10))
            field = "hri_text"
        elif dtype == "expiry_invalid_date":
            bad = e["expiry"][:2] + "13" + e["expiry"][4:]
            e["barcode_data"] = e["barcode_data"].replace(f"(17){e['expiry']}", f"(17){bad}")
            e["hri_text"] = e["hri_text"].replace(f"(17) {e['expiry']}", f"(17) {bad}")
            e["expiry"] = bad; field = "expiry"
        elif dtype == "missing_symbol":
            e["symbols"] = [s for s in e["symbols"] if s != "do_not_reuse"]; field = "symbols"
        else:
            e["text_single_use"] = STALE_SINGLE_USE_EN; field = "text_single_use"
        truth.append({"label_id": lid, "defect_type": dtype, "field": field})
    return truth

def self_check(labels, truth):
    """Clean labels must pass every rule; each seeded defect must trip exactly its rule."""
    bad = {t["label_id"]: t["defect_type"] for t in truth}
    for l in labels:
        e = l["elements"]
        fails = set()
        if not valid_gtin14(e["gtin"]): fails.add("gtin_check_digit")
        if e["barcode_data"].replace("(", "").replace(")", "") != e["hri_text"].replace("(", "").replace(")", "").replace(" ", ""): fails.add("barcode_hri_mismatch")
        if not valid_yymmdd(e["expiry"]): fails.add("expiry_invalid_date")
        if "do_not_reuse" not in e["symbols"]: fails.add("missing_symbol")
        if l["language"] == "en" and e["text_single_use"] != APPROVED["single_use"]["en"]: fails.add("stale_approved_text")
        want = {bad[l["id"]]} if l["id"] in bad else set()
        assert fails == want, (l["id"], fails, want)

def main(root):
    root = pathlib.Path(root)
    rng = random.Random(SEED)
    labels = build_labels(rng)
    assert len(labels) == 36
    clean = copy.deepcopy(labels)
    truth = seed_defects(labels, rng)
    assert len(truth) == 15
    self_check(labels, truth)
    (root / "data/synthetic").mkdir(parents=True, exist_ok=True)
    (root / "data/eval").mkdir(parents=True, exist_ok=True)
    json.dump({"product": PRODUCT, "variants": VARIANTS, "markets": MARKET_LANGS,
               "approved_text": APPROVED, "labels": labels},
              open(root / "data/synthetic/demo_family.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump({"note": "Ground truth for evaluation only. App code must not read this file.",
               "seed": SEED, "label_count": len(labels),
               "clean_label_count": len(labels) - len(truth), "defects": truth},
              open(root / "data/eval/ground_truth.json", "w"), indent=1)
    print(f"{len(labels)} labels, {len(truth)} seeded defects, {len(labels)-len(truth)} clean")

if __name__ == "__main__":
    main(sys.argv[1])
