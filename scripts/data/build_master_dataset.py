"""Build ONE consolidated JSON from every source, plus one separate answer-key JSON.

Steps: (1) run generate_large.py (passing --families/--pmn/--recalls/--gudid through),
(2) read the database-shaped tables it wrote, (3) nest them into a single document:
    sources -> reference data -> products -> variants -> labels -> elements (with resolved links)
    -> change events.
The answer key (seeded defects + true impact sets) goes to a SECOND file on purpose: if the
labels and their own answers sit in one file, the checker can read the answers and every
accuracy number becomes meaningless (AGENTS.md: ground truth is kept apart from the app).

Usage: python3 -I build_master_dataset.py <repo_root> [--families 60] [--pmn P] [--recalls R]
                                          [--gudid G] [--out data/synthetic/master] [--compact]
"""
import argparse, csv, json, pathlib, subprocess, sys
import yaml

HERE = pathlib.Path(__file__).parent

def rows(d, name):
    with open(d / f"{name}.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))

def jload(v):
    return json.loads(v) if v else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("--families", type=int, default=60)
    ap.add_argument("--seed", type=int, default=777); ap.add_argument("--events", type=int, default=400)
    ap.add_argument("--pmn"); ap.add_argument("--recalls"); ap.add_argument("--gudid")
    ap.add_argument("--out", default="data/synthetic/master"); ap.add_argument("--compact", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    cmd = [sys.executable, "-I", str(HERE / "generate_large.py"), str(root), "--families", str(a.families),
           "--seed", str(a.seed), "--events", str(a.events)]
    for flag in ("pmn", "recalls", "gudid"):
        if getattr(a, flag): cmd += [f"--{flag}", getattr(a, flag)]
    subprocess.run(cmd, check=True)
    d = root / "data/synthetic/large"
    manifest = json.load(open(d / "manifest.json"))

    # ---------------------------------------------------------------- lookup tables
    pf = {r["id"]: r for r in rows(d, "product_field")}
    rv = {r["id"]: r for r in rows(d, "rule_version")}
    at = {r["id"]: r for r in rows(d, "approved_text")}
    def target(r):
        if r["product_field_id"]:
            x = pf[r["product_field_id"]]; return {"type": "product_field", "id": x["id"], "key": x["key"], "value": x["value"]}
        if r["rule_version_id"]:
            x = rv[r["rule_version_id"]]; return {"type": "rule_version", "id": x["id"], "rule_market": jload(x["params"])["market"],
                                                   "version_no": int(x["version_no"])}
        x = at[r["approved_text_id"]]; return {"type": "approved_text", "id": x["id"], "key": x["key"],
                                               "language": x["language_code"], "status": x["status"], "text": x["text"]}
    links_by_el = {}
    for r in rows(d, "element_source_link"):
        links_by_el.setdefault(r["label_element_id"], []).append({**target(r), "note": r["note"]})
    ver_label = {}
    for r in rows(d, "label_version"): ver_label[r["id"]] = r
    elements_by_ver = {}
    for r in rows(d, "label_element"):
        elements_by_ver.setdefault(r["label_version_id"], []).append({
            "id": r["id"], "key": r["element_key"], "type": r["element_type"], "value": r["value"],
            "locale": r["locale"] or None, "position": int(r["position"]),
            "source_links": links_by_el.get(r["id"], [])})
    labels_by_variant = {}
    ver_by_label = {r["label_id"]: r for r in ver_label.values()}
    for r in rows(d, "label"):
        v = ver_by_label[r["id"]]
        labels_by_variant.setdefault(r["variant_id"], []).append({
            "id": r["id"], "market": r["market_code"], "language": r["language_code"],
            "packaging_level": r["packaging_level"], "status": r["status"],
            "version": {"id": v["id"], "version_no": int(v["version_no"]), "state": v["state"],
                        "barcode_image": v["file_uri"] or None,
                        "elements": sorted(elements_by_ver[v["id"]], key=lambda e: e["position"])}})
    fields_by_product = {}
    for r in pf.values():
        fields_by_product.setdefault(r["product_id"], []).append(
            {"id": r["id"], "key": r["key"], "value": r["value"], "unit": r["unit"] or None})
    variants_by_product = {}
    for r in rows(d, "variant"):
        variants_by_product.setdefault(r["product_id"], []).append(
            {"id": r["id"], "code": r["code"], "attributes": jload(r["attributes"]),
             "labels": labels_by_variant.get(r["id"], [])})
    products = [{"id": r["id"], "code": r["code"], "name": r["name"], "device_class": r["device_class"],
                 "fields": fields_by_product.get(r["id"], []), "variants": variants_by_product.get(r["id"], [])}
                for r in rows(d, "product")]

    symbols = yaml.safe_load(open(root / "data/rules/symbols.yaml", encoding="utf-8"))
    applied = manifest.get("real_sources_applied", {})
    ref = lambda p: bool(p) and pathlib.Path(p).exists()
    sources = [
        {"name": "ISO 15223-1 symbol SVGs (Wikimedia Commons)", "status": "used", "records": len(symbols["symbols"]),
         "how": "symbol registry; every label symbol id must exist in it", "licence_note": "5 files CC BY-SA 4.0, rest public domain"},
        {"name": "openFDA device enforcement", "status": "used" if applied.get("recalls") else "not supplied",
         "detail": applied.get("recalls"), "how": "weights how often each defect type is seeded"},
        {"name": "FDA 510(k) list", "status": "used" if applied.get("pmn") else "not supplied",
         "detail": applied.get("pmn"), "how": "product code chosen per device type by device-name keyword"},
        {"name": "FDA AccessGUDID", "status": "used" if applied.get("gudid") else "not supplied",
         "detail": applied.get("gudid"), "how": "share of latex-containing variants"},
        {"name": "GS1 DataMatrix barcodes", "status": "data strings only" if not manifest["args"].get("images") else "images rendered",
         "how": "barcode_data follows GS1 AI syntax (01)(11)(17)(10); images optional"},
    ]
    master = {
        "dataset": {"name": "Project Elexis synthetic medical-device labeling dataset", "fictional": True,
                    "seed": manifest["seed"], "generator": "scripts/data/generate_large.py",
                    "counts": {"products": len(products), "variants": sum(len(p["variants"]) for p in products),
                               "labels": manifest["labels"], "label_elements": manifest["elements"],
                               "source_links": sum(len(e["source_links"]) for p in products for v in p["variants"]
                                                   for l in v["labels"] for e in l["version"]["elements"]),
                               "change_events": manifest["events"], "approved_texts": len(at), "symbols": len(symbols["symbols"])},
                    "notes": ["All products, companies, GTINs and label content are invented (GS1 restricted prefix 29).",
                              "Non-English wording is ours and has had no native-speaker review.",
                              "Device classes and regulatory clauses are TODO(verify)."]},
        "sources": sources,
        "reference": {
            "markets": rows(d, "market"), "languages": rows(d, "language"),
            "rules": [{"id": r["id"], "code": r["code"], "title": r["title"], "kind": r["kind"]} for r in rows(d, "rule")],
            "rule_versions": [{"id": x["id"], "market": jload(x["params"])["market"], "required_symbols": jload(x["params"])["required"],
                               "citation_doc": x["citation_doc"], "citation_clause": x["citation_clause"]} for x in rv.values()],
            "approved_texts": list(at.values()), "symbols": symbols["symbols"]},
        "products": products,
        "change_events": [{"id": r["id"], "type": r["type"], "source_system": r["source_system"],
                           "source_record_id": r["source_record_id"], "received_at": r["received_at"],
                           "status": r["status"], "payload": jload(r["payload"])} for r in rows(d, "change_event")],
    }
    out = root / a.out; out.mkdir(parents=True, exist_ok=True)
    kw = dict(ensure_ascii=False) if a.compact else dict(ensure_ascii=False, indent=2)
    if a.compact: kw["separators"] = (",", ":")
    with open(out / "elexis_master_dataset.json", "w", encoding="utf-8") as fh:
        json.dump(master, fh, **kw)
    gt = json.load(open(root / "data/eval/ground_truth_large.json"))
    it = json.load(open(root / "data/eval/impact_truth_large.json"))
    # impact sets are stored as positions in `label_ids` (document order of the master file): ~7x smaller than UUIDs
    label_ids = [l["id"] for p in products for v in p["variants"] for l in v["labels"]]
    pos = {lid: i for i, lid in enumerate(label_ids)}
    impact = [{"change_event_id": e["change_event_id"], "type": e["type"],
               "expected": [pos[x] for x in e["expected_label_ids"]],
               "reachable_via_links": [pos[x] for x in e["reachable_via_links_label_ids"]]} for e in it["events"]]
    with open(out / "elexis_answer_keys.json", "w", encoding="utf-8") as fh:
        json.dump({"note": "ANSWER KEYS. Never read from app code. Keep separate from the dataset.",
                   "seeded_defects": {k: gt[k] for k in ("seed", "label_count", "clean_label_count", "defects")},
                   "label_ids": label_ids,
                   "impact_truth_note": it["note"] + " Lists hold indexes into label_ids.",
                   "impact_truth": impact}, fh, **kw)
    n = sum(1 for _ in open(out / "elexis_master_dataset.json", encoding="utf-8"))
    print(f"elexis_master_dataset.json: {n:,} lines, {(out / 'elexis_master_dataset.json').stat().st_size/1e6:.1f} MB")

if __name__ == "__main__":
    main()
