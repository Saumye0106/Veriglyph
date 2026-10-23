"""Reduce a GUDID full-release XML to de-identified attribute distributions.

Keeps only categorical/numeric attributes (issuing agency, DI length, single
use, sterile, NRL, MRI status, storage values). Drops device identifiers, brand
names, company names and descriptions (AGENTS.md rule 6). The field names come
from gudid_fields.json and are checked: the run FAILS if a required field never
appears, so a wrong schema guess cannot silently produce an empty file.

Usage: python3 -I load_gudid.py <file.xml> <out.json> [--fields gudid_fields.json]
                                [--keyword catheter] [--limit 200000]
"""
import argparse, collections, json, pathlib, sys
import xml.etree.ElementTree as ET

def local(t):
    return t.rsplit("}", 1)[-1]

def leaves(rec):
    """Yield (local tag, ancestor tags, text) for every leaf under a record."""
    def walk(el, anc):
        kids = list(el)
        if not kids:
            t = (el.text or "").strip()
            if t:
                yield local(el.tag), anc, t
        for k in kids:
            yield from walk(k, anc + [local(el.tag)])
    yield from walk(rec, [])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml"); ap.add_argument("out")
    ap.add_argument("--fields", default=str(pathlib.Path(__file__).with_name("gudid_fields.json")))
    ap.add_argument("--keyword", default=None, help="keep only records whose description contains this")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    cfg = json.load(open(a.fields))
    if not cfg.get("verified"):
        print("WARNING: field names in", a.fields, "are not marked verified. "
              "Run gudid_profile.py and confirm them first.", file=sys.stderr)
    fields = cfg["fields"]

    dist = {k: collections.Counter() for k in fields if k not in ("description",)}
    di_len = collections.Counter()
    seen_records = kept = 0
    hits = collections.Counter()
    depth = 0
    for ev, el in ET.iterparse(a.xml, events=("start", "end")):
        if ev == "start":
            depth += 1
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
                for f, vs in vals.items():
                    if f == "description":
                        continue
                    if f == "device_id":
                        di_len[str(len(vs[0]))] += 1
                    else:
                        for v in set(vs):
                            dist[f][v] += 1
            el.clear()
            if a.limit and seen_records >= a.limit:
                break
        depth -= 1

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
    out = {"source": "FDA AccessGUDID full release", "keyword": a.keyword,
           "records_read": seen_records, "records_kept": kept,
           "field_coverage_pct": {f: round(100 * hits[f] / seen_records, 2) for f in fields},
           "device_id_length": dict(di_len),
           "distributions": {f: dict(c.most_common(25)) for f, c in dist.items() if f != "device_id"}}
    json.dump(out, open(a.out, "w"), indent=1)
    print("->", a.out)

if __name__ == "__main__":
    sys.exit(main())
