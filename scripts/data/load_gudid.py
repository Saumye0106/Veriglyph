"""Reduce a GUDID full-release XML to de-identified attribute distributions.

Keeps only categorical/numeric attributes (issuing agency, DI length, single
use, sterile, NRL, MRI status, storage values). Drops device identifiers, brand
names, company names and descriptions (AGENTS.md rule 6). The field names come
from gudid_fields.json and are checked: the run FAILS if a required field never
appears, so a wrong schema guess cannot silently produce an empty file.

<xml> may be one file or a folder of part files (FULLDownload_PartN_Of_210_*.xml).
Usage: python3 -I load_gudid.py <file.xml|folder> <out.json> [--fields gudid_fields.json]
                                [--keyword catheter] [--limit 200000] [--parts 1-10]
"""
import argparse, collections, json, pathlib, re, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from load_510k import KEYWORDS                      # same generic device words as the 510(k) tool

def local(t):
    return t.rsplit("}", 1)[-1]

def leaves(rec):
    """Yield (local tag, ancestor tags, text) for every leaf under a record."""
    def walk(el, anc):
        for k, v in el.attrib.items():
            if v.strip():
                yield local(el.tag) + "@" + local(k), anc, v.strip()
        kids = list(el)
        if not kids:
            t = (el.text or "").strip()
            if t:
                yield local(el.tag), anc, t
        for k in kids:
            yield from walk(k, anc + [local(el.tag)])
    yield from walk(rec, [])

def find_files(src, parts):
    p = pathlib.Path(src)
    if p.is_file():
        return [p]
    num = lambda f: int((re.search(r"Part(\d+)_", f.name) or re.search(r"(\d+)", f.name)).group(1))
    fs = sorted(p.glob("*.xml"), key=num)
    if not fs:
        sys.exit(f"no .xml files in {src}")
    if parts:
        lo, _, hi = parts.partition("-"); lo, hi = int(lo), int(hi or lo)
        fs = [f for f in fs if lo <= num(f) <= hi]
        if not fs:
            sys.exit(f"no part files in range {parts}")
    return fs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml"); ap.add_argument("out")
    ap.add_argument("--fields", default=str(pathlib.Path(__file__).with_name("gudid_fields.json")))
    ap.add_argument("--keyword", default=None, help="keep only records whose description contains this")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many records in total")
    ap.add_argument("--parts", default=None, help="only these part numbers of a folder, e.g. 1-10 or 5")
    a = ap.parse_args()
    files = find_files(a.xml, a.parts)
    cfg = json.load(open(a.fields))
    if not cfg.get("verified"):
        print("WARNING: field names in", a.fields, "are not marked verified. "
              "Run gudid_profile.py and confirm them first.", file=sys.stderr)
    fields = cfg["fields"]

    dist = {k: collections.Counter() for k in fields if k not in ("description",)}
    di_len = collections.Counter()
    codes = {}                                              # product code -> {"name", "count"}
    kw_hits = {k: collections.Counter() for k in KEYWORDS}
    seen_records = kept = 0
    hits = collections.Counter()
    done = False
    for fi, path in enumerate(files, 1):
        print(f"[{fi}/{len(files)}] {path.name}", file=sys.stderr, flush=True)
        depth = 0
        for ev, el in ET.iterparse(path, events=("start", "end")):
            if ev == "start":
                depth += 1
                continue
            if depth == 2 and local(el.tag) == "header":     # file header, not a device record
                el.clear(); depth -= 1
                continue
            if depth == 2:
                seen_records += 1
                vals = collections.defaultdict(list)
                for tag, anc, text in leaves(el):
                    for f, spec in fields.items():
                        if tag in spec["names"] and all(u in anc for u in spec.get("under", [])):
                            vals[f].append(text)
                for f in vals:
                    hits[f] += 1
                desc = " ".join(vals.get("description", [])).lower()
                if a.keyword is None or a.keyword.lower() in desc:
                    kept += 1
                    pcs, pns = vals.get("product_code", []), vals.get("product_code_name", [])
                    for i, pc in enumerate(pcs):
                        c = codes.setdefault(pc, {"name": pns[i] if i < len(pns) else "", "count": 0})
                        c["count"] += 1
                        text = (c["name"] + " " + desc).lower()
                        for k in KEYWORDS:
                            if k in text:
                                kw_hits[k][pc] += 1
                    for f, vs in vals.items():
                        if f in ("description", "product_code", "product_code_name"):
                            continue
                        if f == "device_id":
                            di_len[str(len(vs[0]))] += 1
                        else:
                            for v in set(vs):
                                dist[f][v] += 1
                el.clear()
                if a.limit and seen_records >= a.limit:
                    done = True; break
            depth -= 1

        if done:
            break

    print(f"records read: {seen_records}, kept: {kept}")
    bad = []
    for f, spec in fields.items():
        pct = 100 * hits[f] / seen_records if seen_records else 0
        print(f"  {f:<15} present in {pct:5.1f}% of records")
        if spec.get("required") and hits[f] == 0:
            bad.append(f)
    if bad:
        print(f"FAILED: required field(s) never found: {bad}. Fix gudid_fields.json.", file=sys.stderr)
        return 2
    out = {"source": "FDA AccessGUDID full release", "keyword": a.keyword, "files_read": len(files),
           "records_read": seen_records, "records_kept": kept,
           "field_coverage_pct": {f: round(100 * hits[f] / seen_records, 2) for f in fields},
           "device_id_length": dict(di_len),
           "product_codes": dict(sorted(codes.items(), key=lambda kv: -kv[1]["count"])[:500]),
           "keyword_hits": {k: dict(c.most_common(10)) for k, c in kw_hits.items()},
           "distributions": {f: dict(c.most_common(25)) for f, c in dist.items() if f != "device_id"}}
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    print("->", a.out)

if __name__ == "__main__":
    sys.exit(main())
