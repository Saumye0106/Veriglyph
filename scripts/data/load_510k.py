"""Reduce FDA pmnlstmn.txt (510(k) list) to structural reference data.

Keeps product code, review panel, decision, submission type and counts. Drops
applicant, contact, address and device names (real company data, AGENTS.md
rule 6). Parses by position, because the header row was not available when this
was written; if a header row is present it is detected and skipped.

Usage: python3 -I load_510k.py <pmnlstmn.txt> <out.json>
"""
import collections, csv, json, pathlib, sys

COLS = ["knumber", "applicant", "contact", "street1", "street2", "city", "state",
        "country", "zip", "postal", "date_received", "decision_date", "decision",
        "review_comm", "product_code", "summary_type", "class_comm", "ssp",
        "type", "third_party", "expedited", "device_name"]

def main(src, dst):
    stats = collections.defaultdict(lambda: {"count": 0, "panel": None, "types": collections.Counter()})
    bad = 0
    with open(src, encoding="cp1252", errors="replace", newline="") as fh:
        for row in csv.reader(fh, delimiter="|", quoting=csv.QUOTE_NONE):
            if not row or row[0].upper() == "KNUMBER":
                continue
            if len(row) != len(COLS):
                bad += 1
                continue
            r = dict(zip(COLS, row))
            s = stats[r["product_code"]]
            s["count"] += 1
            s["panel"] = r["review_comm"]
            s["types"][r["type"]] += 1
    out = {c: {"count": s["count"], "panel": s["panel"], "types": dict(s["types"])}
           for c, s in sorted(stats.items())}
    pathlib.Path(dst).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"source": "FDA 510(k) pmnlstmn", "skipped_rows": bad, "product_codes": out},
              open(dst, "w"), indent=1)
    print(f"{len(out)} product codes, {bad} malformed rows skipped -> {dst}")

if __name__ == "__main__":
    main(*sys.argv[1:3])
