"""Generate the LARGE fictional dataset as database-shaped CSV tables (docs/DATABASE.md).

Default: 40 product families, ~180 variants, 10 languages, 5 markets, 3 packaging levels
(~5,400 labels, ~75k label elements), ~10% of labels with one seeded defect, and 400
change events whose impacted label sets are known.

Everything is invented (AGENTS.md rule 6). GTINs use the GS1 restricted prefix 29.
Answer keys are written ONLY to data/eval/ (the app must not read them):
  ground_truth_large.json  seeded defects
  impact_truth_large.json  per change event: labels truly affected vs labels reachable
                           by following element_source_link rows (2% of elements have no link)

Usage: python3 -I generate_large.py <repo_root> [--families 40] [--seed 777] [--images]
Output: <repo_root>/data/synthetic/large/*.csv, load.sql, manifest.json (git-ignored; regenerate).
"""
import argparse, csv, datetime as dt, hashlib, json, pathlib, random, sys, uuid

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend")); sys.path.insert(0, str(pathlib.Path(__file__).parent))
import generate_synthetic as small                       # reuse construction + defect helpers
from generate_synthetic import gtin14, yymmdd, add_months, apply_defect, NRL_FREE_CLAIM, STALE_SINGLE_USE_EN

NS = uuid.UUID("c0ffee00-0000-4000-8000-000000000001")
def uid(*parts):
    return str(uuid.uuid5(NS, "|".join(str(p) for p in parts)))

LANGS = {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
         "pt": "Portuguese", "nl": "Dutch", "ja": "Japanese", "zh": "Chinese", "ko": "Korean"}
MARKETS = {"US": ("United States", "US FDA"), "EU": ("European Union", "EU MDR"),
           "JP": ("Japan", "Japan PMDA"), "CN": ("China", "China NMPA"), "KR": ("South Korea", "Korea MFDS")}
MARKET_LANGS = {"US": ["en"], "EU": ["de", "fr", "es", "it", "pt", "nl"], "JP": ["ja"], "CN": ["zh"], "KR": ["ko"]}
LEVELS = {"pouch": ("unit", "0"), "unit_carton": ("box", "1"), "shipper_carton": ("shipper", "2")}
# Wording written by us, no native-speaker review. Superseded English wording is STALE_SINGLE_USE_EN.
APPROVED = {
    "single_use": {**small.APPROVED["single_use"], "it": "Monouso", "pt": "Uso único",
                   "nl": "Voor eenmalig gebruik", "ko": "일회용"},
    "pkg_damaged": {**small.APPROVED["pkg_damaged"], "it": "Non utilizzare se la confezione è danneggiata",
                    "pt": "Não utilizar se a embalagem estiver danificada",
                    "nl": "Niet gebruiken als de verpakking beschadigd is", "ko": "포장이 손상된 경우 사용하지 마십시오"},
}
COMPANIES = [  # (name, address, EC rep name, EC rep address) all fictional
    ("Northwind Medical Devices (fictional)", "1 Example Way, Springfield, XX 00000, USA", "Example EU Representative GmbH (fictional)", "Musterstrasse 1, 00000 Musterstadt, Germany"),
    ("Harbor Point Surgical (fictional)", "22 Sample Road, Rivertown, XX 11111, USA", "Sample Regulatory BV (fictional)", "Voorbeeldlaan 2, 0000 AA Voorbeeldstad, Netherlands"),
    ("Alder Lane Medical (fictional)", "7 Demo Street, Lakeside, XX 22222, USA", "Demo Conformity SARL (fictional)", "1 rue Exemple, 00000 Exempleville, France"),
    ("Quillon Biomedical (fictional)", "300 Test Avenue, Hillview, XX 33333, USA", "Test Authorised Rep SL (fictional)", "Calle Ejemplo 3, 00000 Ejemplo, Spain"),
]
TYPES = [  # (device type, size options); keyword links the type to 510(k) device names
    ("sterile single-use catheter set", ["10 Fr", "12 Fr", "14 Fr", "16 Fr", "18 Fr", "20 Fr"]),
    ("sterile surgical drape pack", ["Small", "Medium", "Large", "Extra large", "Standard", "Split"]),
    ("single-use syringe", ["1 mL", "3 mL", "5 mL", "10 mL", "20 mL", "50 mL"]),
    ("sterile wound dressing kit", ["5x5 cm", "10x10 cm", "10x20 cm", "15x15 cm", "20x20 cm", "Standard"]),
    ("sterile examination glove", ["XS", "S", "M", "L", "XL", "XXL"]),
    ("IV administration set", ["Standard", "Micro-drip", "Vented", "Extension", "Pump", "Gravity"]),
    ("single-use suction canister", ["500 mL", "800 mL", "1000 mL", "1500 mL", "2000 mL", "3000 mL"]),
    ("sterile specimen container", ["40 mL", "60 mL", "90 mL", "120 mL", "250 mL", "500 mL"]),
]
SHELF = [24, 36, 48, 60]
STORAGE = [[15, 30], [2, 8], [10, 25], [5, 40]]
DEFECTS = ["gtin_check_digit", "gtin_wrong_variant", "barcode_hri_mismatch", "expiry_invalid_date",
           "expiry_exceeds_shelf_life", "missing_symbol", "storage_range_mismatch",
           "stale_approved_text", "claim_contradicts_master"]
FIELD_ELEMENT = {"barcode_data": "udi_barcode", "hri_text": "udi_hri", "symbols": "symbol:do_not_reuse",
                 "text_single_use": "text_single_use", "text_nrl_claim": "text_nrl_claim", "storage_c": "storage_c"}
T0 = dt.datetime(2026, 10, 1, tzinfo=dt.timezone.utc)

def pseudo_word(rng, used):
    syl = ["zel", "vor", "quin", "tar", "mar", "vel", "tes", "si", "lo", "or", "van", "lum", "er", "is", "bre",
           "va", "no", "cor", "dun", "mere", "elv", "ar", "o", "kai", "ren", "tal", "mon", "ix"]
    while True:
        w = "".join(rng.choice(syl) for _ in range(3)).capitalize()
        if w not in used:
            used.add(w); return w

class Rows(dict):
    def add(self, table, **row):
        self.setdefault(table, []).append(row)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("--families", type=int, default=40)
    ap.add_argument("--seed", type=int, default=777); ap.add_argument("--images", action="store_true")
    ap.add_argument("--defect-rate", type=float, default=0.10)
    ap.add_argument("--unlinked-rate", type=float, default=0.02)
    ap.add_argument("--events", type=int, default=400)
    ap.add_argument("--pmn", help="product_codes.json from load_510k.py")
    ap.add_argument("--recalls", help="recall_patterns.json from filter_recalls.py")
    ap.add_argument("--gudid", help="gudid_profile.json from load_gudid.py")
    a = ap.parse_args()
    root = pathlib.Path(a.root); out = root / "data/synthetic/large"; out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    T = Rows()
    ld = lambda p: json.load(open(p, encoding="utf-8")) if p else None
    pmn, recalls, gudid = ld(a.pmn), ld(a.recalls), ld(a.gudid)
    src_used = {"pmn": None, "recalls": None, "gudid": None, "gudid_codes": None}

    # GUDID: share of labelled-contains-NRL devices sets how many variants contain latex
    p_nrl = 0.12
    if gudid:
        d = gudid.get("distributions", {}).get("contains_nrl", {}); tot = sum(d.values())
        if tot and "true" in d:
            p_nrl = min(0.5, max(0.02, d["true"] / tot)); src_used["gudid"] = f"p_nrl={p_nrl:.3f} from {tot} records"
    # openFDA: more real recalls of a kind -> more seeded defects of that kind (floor of 1 keeps every type present)
    weights = {d: 1.0 for d in DEFECTS}
    if recalls:
        cnt = {d: sum(1 for r in recalls["records"] if set(small.CATALOG[d][1]) & set(r["categories"]))
               for d in DEFECTS}
        top = max(cnt.values()) or 1
        for d in DEFECTS:
            weights[d] = 1.0 + 5.0 * cnt[d] / top
        src_used["recalls"] = {"records_used": len(recalls["records"]), "matching_recalls_by_defect": cnt}
    def pick_code(keyword):
        g = (gudid or {}).get("keyword_hits", {}).get(keyword, {})
        if g:                                            # GUDID: far more records, and real FDA product-code names
            code, n = max(g.items(), key=lambda kv: (kv[1], kv[0]))
            nm = gudid.get("product_codes", {}).get(code, {}).get("name", "")
            return {"code": code, "evidence": f"{n} GUDID records mentioning '{keyword}' carry FDA product code {code} ({nm})"}
        hits = (pmn or {}).get("keyword_hits", {}).get(keyword, {})
        if not hits: return None
        code, n = max(hits.items(), key=lambda kv: (kv[1], kv[0]))
        return {"code": code, "evidence": f"{n} 510(k) clearances with '{keyword}' in the device name, panel {pmn['product_codes'][code]['panel']}"}
    now = T0.isoformat()

    # ---------------------------------------------------------------- reference tables
    for c, n in LANGS.items(): T.add("language", code=c, name=n)
    for c, (n, r) in MARKETS.items(): T.add("market", code=c, name=n, regime=r)
    users = {r: uid("user", r) for r in ["admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor"]}
    for r, i in users.items():
        T.add("app_user", id=i, email=f"{r}@example.invalid", display_name=f"Demo {r}", password_hash="!",
              role=r, is_active="true", created_at=now)
    author = users["labeling_engineer"]

    # one rule per market (required symbol set), each with version 1. Clause is TODO(verify).
    mkt_rv = {}
    for m, (_, regime) in MARKETS.items():
        rule_id = uid("rule", "LABEL.SYM.REQUIRED_SET", m)
        T.add("rule", id=rule_id, code=f"LABEL.SYM.REQUIRED_SET.{m}", title=f"Required label symbols ({m})",
              kind="hard", check_type="symbol_presence", created_at=now)
        mkt_rv[m] = uid("rv", m, 1)
        T.add("rule_version", id=mkt_rv[m], rule_id=rule_id, version_no=1,
              params=json.dumps({"required": small.REQUIRED_SYMBOLS, "market": m}),
              applies_to=json.dumps({"markets": [m]}), severity="major", citation_doc=regime,
              citation_clause="TODO(verify)", citation_version="TODO(verify)", source_url="",
              effective_from=now, effective_to="", supersedes_id="")

    # approved text: English v1 superseded + v2 current; other languages translate the English v2 row
    appr = {}      # (key, lang) -> id of current row
    appr_old = {}  # key -> superseded en row id
    for key in APPROVED:
        en_id = uid("approved", key, "en", 2); appr[(key, "en")] = en_id
        if key == "single_use":
            appr_old[key] = uid("approved", key, "en", 1)
            T.add("approved_text", id=appr_old[key], key=key, language_code="en", text=STALE_SINGLE_USE_EN,
                  source_text_id="", source_version=1, status="superseded", effective_from=now)
        T.add("approved_text", id=en_id, key=key, language_code="en", text=APPROVED[key]["en"],
              source_text_id="", source_version=2, status="current", effective_from=now)
        for lang in LANGS:
            if lang == "en": continue
            appr[(key, lang)] = uid("approved", key, lang, 2)
            T.add("approved_text", id=appr[(key, lang)], key=key, language_code=lang, text=APPROVED[key][lang],
                  source_text_id=en_id, source_version=2, status="current", effective_from=now)

    # ---------------------------------------------------------------- products, variants, master fields
    used = set(); products = []; pf_ids = {}
    def pf(owner_id, product_id, key, value, unit=""):
        i = uid("pf", owner_id, key); pf_ids[(owner_id, key)] = i
        T.add("product_field", id=i, product_id=product_id, key=key, value=value, unit=unit,
              source_system="mock_plm", source_record_id=uid("src", owner_id, key)[:8], valid_from=now,
              valid_to="")
        return i
    all_variants = []
    for f in range(a.families):
        co = COMPANIES[f % len(COMPANIES)]
        dtype, sizes = TYPES[f % len(TYPES)]
        pname = f"{pseudo_word(rng, used)} {dtype}"
        pid = uid("product", f)
        T.add("product", id=pid, code=f"SYN-{f:03d}", name=pname, device_class="TODO(verify)",
              source_system="mock_plm", source_record_id=f"SYN-{f:03d}", created_at=now)
        fam = {"idx": f, "id": pid, "name": pname, "company": f % len(COMPANIES), "variants": []}
        pf(pid, pid, "name", pname); pf(pid, pid, "manufacturer", f"{co[0]}, {co[1]}")
        pf(pid, pid, "ec_rep", f"{co[2]}, {co[3]}")
        kwd = {"catheter": "catheter", "drape": "drape", "syringe": "syringe", "dressing": "dressing",
               "glove": "glove", "administration": "administration", "canister": "canister",
               "container": "container"}
        key = next(k for k in kwd if k in dtype)
        pc = pick_code(key)
        pf(pid, pid, "product_code", pc["code"] if pc else "TODO(verify)")
        pf(pid, pid, "product_code_evidence", pc["evidence"] if pc else "no GUDID/510(k) input supplied or no keyword match")
        if pc: src_used["pmn" if "510(k)" in pc["evidence"] else "gudid_codes"] = "product codes chosen by keyword evidence"
        nv = rng.randint(3, 6)
        for k, size in enumerate(rng.sample(sizes, nv)):
            vid = uid("variant", f, k); vcode = f"SYN-{f:03d}-{k:02d}"
            v = {"id": vid, "code": vcode, "family": fam, "size": size,
                 "shelf_life_months": rng.choice(SHELF), "storage_c": list(rng.choice(STORAGE)),
                 "contains_nrl": (k == 0 and f % 3 == 0) or rng.random() < p_nrl, "gtin_by_level": {}}
            for lvl, ind in (("unit", "0"), ("box", "1"), ("shipper", "2")):
                v["gtin_by_level"][lvl] = gtin14(ind + "29" + f"{f:05d}" + f"{k:02d}" + "000")
                pf(vid, pid, f"{vcode}.gtin.{lvl}", v["gtin_by_level"][lvl])
            pf(vid, pid, f"{vcode}.shelf_life_months", str(v["shelf_life_months"]), "months")
            pf(vid, pid, f"{vcode}.storage_c", f"{v['storage_c'][0]}-{v['storage_c'][1]}", "C")
            pf(vid, pid, f"{vcode}.contains_nrl", str(v["contains_nrl"]).lower())
            pf(vid, pid, f"{vcode}.size", size)
            v["gtin"] = v["gtin_by_level"]["unit"]
            T.add("variant", id=vid, product_id=pid, code=vcode, attributes=json.dumps(
                {"size": size, "shelf_life_months": v["shelf_life_months"], "contains_nrl": v["contains_nrl"]}))
            fam["variants"].append(v); all_variants.append(v)
        products.append(fam)

    # ---------------------------------------------------------------- labels (clean first)
    labels = []
    for fam in products:
        co = COMPANIES[fam["company"]]
        for v in fam["variants"]:
            for market, langs in MARKET_LANGS.items():
                for lang in langs:
                    for ltype, (level, _) in LEVELS.items():
                        mfg = dt.date(2026, rng.randint(1, 9), rng.randint(1, 28))
                        exp = add_months(mfg, v["shelf_life_months"]); lot = f"L{rng.randint(10000, 99999)}"
                        gt = v["gtin_by_level"][level]
                        parts = [("01", gt), ("11", yymmdd(mfg)), ("17", yymmdd(exp)), ("10", lot)]
                        claim = NRL_FREE_CLAIM if (lang == "en" and not v["contains_nrl"]) else None
                        key = f"{v['code']}-{market}-{lang}-{level}"
                        labels.append({
                            "key": key, "id": uid("label", key), "variant": v, "market": market, "language": lang,
                            "packaging_level": level, "type": ltype, "defect": None, "stale_row": False,
                            "elements": {
                                "product_name": f"{fam['name']} {v['size']}",
                                "barcode_data": "".join(f"({x}){y}" for x, y in parts),
                                "hri_text": " ".join(f"({x}) {y}" for x, y in parts),
                                "manufacturer": f"{co[0]}, {co[1]}",
                                "ec_rep": f"{co[2]}, {co[3]}" if market == "EU" else None,
                                "symbols": list(small.REQUIRED_SYMBOLS),
                                "text_single_use": APPROVED["single_use"][lang],
                                "text_pkg_damaged": APPROVED["pkg_damaged"][lang],
                                "text_nrl_claim": claim, "storage_c": list(v["storage_c"])}})

    # ---------------------------------------------------------------- seed defects (~rate, one per label)
    truth = []
    def eligible(l, d):
        en, v = l["language"] == "en", l["variant"]
        return (d != "stale_approved_text" or en) and (d != "claim_contradicts_master" or (en and v["contains_nrl"]))
    def seed_one(l, d):
        v = l["variant"]
        own = v["gtin_by_level"][l["packaging_level"]]
        other = rng.choice([x for x in all_variants if x["id"] != v["id"]])["gtin_by_level"][l["packaging_level"]]
        field = apply_defect(d, {"elements": l["elements"]}, {"shelf_life_months": v["shelf_life_months"]}, own, other)
        l["defect"] = d; l["stale_row"] = d == "stale_approved_text"
        truth.append({"label_id": l["id"], "label_key": l["key"], "defect_type": d, "rule_id": d,
                      "field": field, "element_key": FIELD_ELEMENT[field]})
    WEIGHT = dict(weights); WEIGHT["claim_contradicts_master"] = 0; WEIGHT["stale_approved_text"] *= 5   # rare-eligibility types, balanced below
    for l in labels:
        if eligible(l, "claim_contradicts_master") and rng.random() < 0.35:   # only ~1% of labels can carry this one
            seed_one(l, "claim_contradicts_master"); continue
        if rng.random() >= a.defect_rate: continue
        elig = [d for d in DEFECTS if eligible(l, d) and WEIGHT.get(d, 1) > 0]
        seed_one(l, rng.choices(elig, weights=[WEIGHT.get(d, 1) for d in elig])[0])
    for d in DEFECTS:                                   # quota: at least 3 seeded cases per defect type
        while sum(t["defect_type"] == d for t in truth) < 3:
            pool = [l for l in labels if l["defect"] is None and eligible(l, d)]
            assert pool, f"no eligible clean label for {d}"
            seed_one(rng.choice(pool), d)

    # ---------------------------------------------------------------- emit label tables + links
    dep_true, dep_linked = {}, {}      # target id -> set(label ids)
    def link(lid, el_id, target_kind, target_id, note, unlinked):
        dep_true.setdefault(target_id, set()).add(lid)
        if unlinked: return
        dep_linked.setdefault(target_id, set()).add(lid)
        T.add("element_source_link", id=uid("lnk", el_id, target_id), label_element_id=el_id, link_type=target_kind,
              product_field_id=target_id if target_kind == "product_field" else "",
              rule_version_id=target_id if target_kind == "rule" else "",
              approved_text_id=target_id if target_kind == "approved_text" else "", note=note)
    unlinked_elements = 0; total_elements = 0
    for l in labels:
        v, e, lid = l["variant"], l["elements"], l["id"]; fam = v["family"]
        vid = uid("lv", l["key"], 1)
        T.add("label", id=lid, variant_id=v["id"], market_code=l["market"], language_code=l["language"],
              packaging_level=l["packaging_level"], status="released", created_at=now)
        T.add("label_version", id=vid, label_id=lid, version_no=1, content=json.dumps({"label_key": l["key"]}),
              file_uri=f"barcodes/{l['key']}.png" if a.images else "", file_hash="", created_by=author,
              created_at=now, state="released")
        pos = 0
        def el(ekey, etype, value, locale, links):
            nonlocal pos, unlinked_elements, total_elements
            eid = uid("el", l["key"], ekey); pos += 1; total_elements += 1
            T.add("label_element", id=eid, label_version_id=vid, element_key=ekey, element_type=etype,
                  value=value, locale=locale, bbox="", ocr_confidence="", position=pos)
            unl = rng.random() < a.unlinked_rate; unlinked_elements += unl
            for kind, tid, note in links: link(lid, eid, kind, tid, note, unl)
        lang = l["language"]; code = v["code"]
        gk = f"{code}.gtin.{l['packaging_level']}"
        el("product_name", "text", e["product_name"], lang,
           [("product_field", pf_ids[(fam["id"], "name")], "product name"), ("product_field", pf_ids[(v["id"], f"{code}.size")], "size")])
        el("udi_barcode", "udi_barcode", e["barcode_data"], "", [("product_field", pf_ids[(v["id"], gk)], "GTIN"),
           ("product_field", pf_ids[(v["id"], f"{code}.shelf_life_months")], "expiry")])
        el("udi_hri", "udi_hri", e["hri_text"], "", [("product_field", pf_ids[(v["id"], gk)], "GTIN"),
           ("product_field", pf_ids[(v["id"], f"{code}.shelf_life_months")], "expiry")])
        el("manufacturer", "text", e["manufacturer"], lang, [("product_field", pf_ids[(fam["id"], "manufacturer")], "manufacturer")])
        if e["ec_rep"]:
            el("ec_rep", "text", e["ec_rep"], lang, [("product_field", pf_ids[(fam["id"], "ec_rep")], "EU representative")])
        for s in e["symbols"]:
            el(f"symbol:{s}", "symbol", s, "", [("rule", mkt_rv[l["market"]], "required symbol set")])
        su = appr_old["single_use"] if l["stale_row"] else appr[("single_use", lang)]
        el("text_single_use", "warning", e["text_single_use"], lang, [("approved_text", su, "approved wording")])
        el("text_pkg_damaged", "warning", e["text_pkg_damaged"], lang, [("approved_text", appr[("pkg_damaged", lang)], "approved wording")])
        if e["text_nrl_claim"]:
            el("text_nrl_claim", "text", e["text_nrl_claim"], lang, [("product_field", pf_ids[(v["id"], f"{code}.contains_nrl")], "NRL status")])
        el("storage_c", "text", f"{e['storage_c'][0]}-{e['storage_c'][1]} C", "", [("product_field", pf_ids[(v["id"], f"{code}.storage_c")], "storage")])

    # stale labels are truly affected by a revision of the current approved text, but are linked to the old row
    by_key_lang = {}
    for l in labels:
        by_key_lang.setdefault(("single_use", l["language"]), set()).add(l["id"])
        by_key_lang.setdefault(("pkg_damaged", l["language"]), set()).add(l["id"])
    for (key, lang), ids in by_key_lang.items():
        dep_true.setdefault(appr[(key, lang)], set()).update(ids)

    # ---------------------------------------------------------------- change events + impact truth
    impact = []
    kinds = (["shelf_life_changed"] * 80 + ["storage_changed"] * 60 + ["nrl_flag_changed"] * 40 + ["gtin_changed"] * 30
             + ["product_renamed"] * 30 + ["manufacturer_address_changed"] * 40 + ["ec_rep_changed"] * 20
             + ["approved_text_revised"] * 55 + ["approved_text_source_revised"] * 15 + ["required_symbols_revised"] * 30)
    kinds = (kinds * (a.events // len(kinds) + 1))[: a.events]; rng.shuffle(kinds)
    translations = {}
    for r in T["approved_text"]:
        if r["source_text_id"]: translations.setdefault(r["source_text_id"], []).append(r["id"])
    for i, kind in enumerate(kinds):
        v = rng.choice(all_variants); fam = v["family"]; code = v["code"]; changed = []; true = set(); reach = set()
        def touch(tid, key, old, new, extra_true=None):
            changed.append({"object_type": "rule_version" if key == "required_symbols" else
                            ("approved_text" if key.startswith("approved") else "product_field"),
                            "id": tid, "key": key, "old": old, "new": new})
            true.update(dep_true.get(tid, set())); reach.update(dep_linked.get(tid, set()))
        if kind == "shelf_life_changed":
            new = rng.choice([x for x in SHELF if x != v["shelf_life_months"]])
            touch(pf_ids[(v["id"], f"{code}.shelf_life_months")], f"{code}.shelf_life_months", v["shelf_life_months"], new)
        elif kind == "storage_changed":
            new = rng.choice([x for x in STORAGE if x != v["storage_c"]])
            touch(pf_ids[(v["id"], f"{code}.storage_c")], f"{code}.storage_c", v["storage_c"], new)
        elif kind == "nrl_flag_changed":
            cands = [x for x in all_variants if not x["contains_nrl"]]; v = rng.choice(cands); code = v["code"]
            touch(pf_ids[(v["id"], f"{code}.contains_nrl")], f"{code}.contains_nrl", False, True)
        elif kind == "gtin_changed":
            lvl = rng.choice(["unit", "box", "shipper"])
            touch(pf_ids[(v["id"], f"{code}.gtin.{lvl}")], f"{code}.gtin.{lvl}", v["gtin_by_level"][lvl], "new GTIN requested")
        elif kind == "product_renamed":
            touch(pf_ids[(fam["id"], "name")], "name", fam["name"], fam["name"] + " II")
        elif kind in ("manufacturer_address_changed", "ec_rep_changed"):
            ci = rng.randrange(len(COMPANIES)); fld = "manufacturer" if kind.startswith("manu") else "ec_rep"
            for f2 in [p for p in products if p["company"] == ci]:
                touch(pf_ids[(f2["id"], fld)], fld, "old address", "new address")
        elif kind == "approved_text_revised":
            key = rng.choice(list(APPROVED)); lang = rng.choice(list(LANGS))
            touch(appr[(key, lang)], f"approved_text:{key}:{lang}", "v2", "v3")
        elif kind == "approved_text_source_revised":
            key = rng.choice(list(APPROVED)); src = appr[(key, "en")]
            touch(src, f"approved_text:{key}:en", "v2", "v3")
            for tid in translations.get(src, []):       # follow source_text_id to the translations
                true.update(dep_true.get(tid, set())); reach.update(dep_linked.get(tid, set()))
        else:  # required_symbols_revised
            m = rng.choice(list(MARKETS))
            touch(mkt_rv[m], "required_symbols", "v1", "v2")
        eid = uid("event", i)
        T.add("change_event", id=eid, type=kind, source_system="mock_plm" if "approved" not in kind and "symbols" not in kind else "rule_base",
              source_record_id=f"CHG-{i:04d}", payload=json.dumps({"changed": changed}),
              received_at=(T0 + dt.timedelta(minutes=17 * i)).isoformat(), status="received")
        impact.append({"change_event_id": eid, "type": kind, "expected_label_ids": sorted(true),
                       "reachable_via_links_label_ids": sorted(reach & true), "n_expected": len(true),
                       "n_reachable": len(reach & true)})

    # ---------------------------------------------------------------- write
    COLS = {
        "language": ["code", "name"], "market": ["code", "name", "regime"],
        "app_user": ["id", "email", "display_name", "password_hash", "role", "is_active", "created_at"],
        "rule": ["id", "code", "title", "kind", "check_type", "created_at"],
        "rule_version": ["id", "rule_id", "version_no", "params", "applies_to", "severity", "citation_doc",
                         "citation_clause", "citation_version", "source_url", "effective_from", "effective_to", "supersedes_id"],
        "approved_text": ["id", "key", "language_code", "text", "source_text_id", "source_version", "status", "effective_from"],
        "product": ["id", "code", "name", "device_class", "source_system", "source_record_id", "created_at"],
        "product_field": ["id", "product_id", "key", "value", "unit", "source_system", "source_record_id", "valid_from", "valid_to"],
        "variant": ["id", "product_id", "code", "attributes"],
        "label": ["id", "variant_id", "market_code", "language_code", "packaging_level", "status", "created_at"],
        "label_version": ["id", "label_id", "version_no", "content", "file_uri", "file_hash", "created_by", "created_at", "state"],
        "label_element": ["id", "label_version_id", "element_key", "element_type", "value", "locale", "bbox", "ocr_confidence", "position"],
        "element_source_link": ["id", "label_element_id", "link_type", "product_field_id", "rule_version_id", "approved_text_id", "note"],
        "change_event": ["id", "type", "source_system", "source_record_id", "payload", "received_at", "status"],
    }
    manifest = {"seed": a.seed, "families": a.families, "real_sources_applied": src_used, "args": vars(a) | {"root": "."}, "tables": {}}
    sql = ["-- run from this directory:  psql -f load.sql   (tables must already exist, see docs/DATABASE.md)\n"]
    for t, cols in COLS.items():
        p = out / f"{t}.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n"); w.writeheader(); w.writerows(T[t])
        manifest["tables"][t] = {"rows": len(T[t]), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        sql.append(f"\\copy {t} ({', '.join(cols)}) FROM '{t}.csv' CSV HEADER\n")
    (out / "load.sql").write_text("".join(sql), encoding="utf-8")
    with open(out / "label_index.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n"); w.writerow(["label_id", "label_key"])
        w.writerows((l["id"], l["key"]) for l in labels)
    (root / "data/eval").mkdir(parents=True, exist_ok=True)
    truth.sort(key=lambda t: t["label_key"])
    json.dump({"note": "Answer key. App code must not read this file.", "seed": a.seed, "label_count": len(labels),
               "clean_label_count": len(labels) - len(truth), "defects": truth},
              open(root / "data/eval/ground_truth_large.json", "w"), indent=0)
    json.dump({"note": "Answer key. expected = labels truly affected; reachable = found by following element_source_link "
                       f"rows (about {a.unlinked_rate:.0%} of elements are unlinked, and labels carrying a stale approved "
                       "text point at the superseded row). App code must not read this file.",
               "events": impact}, open(root / "data/eval/impact_truth_large.json", "w"), indent=0)
    manifest.update(labels=len(labels), defects=len(truth), elements=total_elements,
                    unlinked_elements=unlinked_elements, events=len(impact))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if a.images:
        import numpy as np, zxingcpp
        from PIL import Image
        (out / "barcodes").mkdir(exist_ok=True)
        for l in labels:
            bc = zxingcpp.create_barcode(l["elements"]["barcode_data"], zxingcpp.BarcodeFormat.DataMatrix, gs1=True)
            Image.fromarray(np.array(zxingcpp.write_barcode_to_image(bc, scale=6))).save(out / f"barcodes/{l['key']}.png", optimize=True)
    print(f"{len(labels)} labels, {len(truth)} defects ({len(truth)/len(labels):.1%}), {total_elements} elements, "
          f"{len(T['element_source_link'])} links, {len(impact)} events")

if __name__ == "__main__":
    main()
