"""Pick labeling-related recalls out of openFDA device enforcement JSON.

Matches on reason_for_recall only. Output keeps recall number, class, product
type, date and the matched categories. It drops the reason text itself (it names real
firms and products), plus firm, address, UDI and lot/expiry data (code_info), so no real
identifiers enter the repo. Use the output as the
pattern library for seeded defects, not as label content.

Usage: python3 -I filter_recalls.py <enforcement.json|dir> <out.json>
"""
import json, pathlib, re, sys

PATTERNS = {
    "udi_or_barcode": r"\b(udi|barcode|bar code|gtin|data matrix)\b",
    "expiry_or_date": r"\b(expir\w*|use[- ]by|date of manufacture|manufactur\w* date)\b",
    "ifu_or_instructions": r"\b(ifu|instructions? for use|manual|insert)\b",
    "wrong_or_missing_label": r"\b(mislabel\w*|(incorrect|wrong|missing|illegible|omitted|inaccurate|incomplete)\s+(\w+\s+){0,2}label(s|ing|ling)?|label(s|ing|ling)?\s+(error|mix-?up|missing|incorrect|omission))\b",
    "language_or_translation": r"\b(language|translat\w*)\b",
    "symbol_or_warning": r"\b(symbols?|contraindications?|warnings? (statement|label|text|section))\b",
    "false_claim": r"\b(latex[- ]free|not made with natural rubber latex|contains? natural rubber latex)\b",
}
COMPILED = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}
# a category alone is too broad ("shelf life shorter than labeled" is not a labeling defect);
# require an actual label/packaging word as well
# "packag" is deliberately NOT a label word: sterile-barrier seal failures are packaging defects, not labeling
LABEL_WORD = re.compile(r"\blabel(s|ed|led|ing|ling)?\b|\binsert\b|\bifu\b|instructions for use", re.I)

def records(path):
    p = pathlib.Path(path)
    for f in ([p] if p.is_file() else sorted(p.glob("*.json"))):
        doc = json.load(open(f, encoding="utf-8"))
        yield from doc.get("results", doc.get("records", []))

def main(src, dst):
    keep, total = [], 0
    prior = None
    if pathlib.Path(src).is_file():                  # re-filtering an earlier patterns file keeps its original scan size
        prior = json.load(open(src, encoding="utf-8")).get("scanned")
    for r in records(src):
        total += 1
        reason = r.get("reason_for_recall") or ""
        cats = [k for k, rx in COMPILED.items() if rx.search(reason)]
        if cats and LABEL_WORD.search(reason):
            keep.append({"recall_number": r.get("recall_number"),
                         "classification": r.get("classification"),
                         "product_type": r.get("product_type"),
                         "report_date": r.get("report_date"),
                         "categories": cats})
    pathlib.Path(dst).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"source": "openFDA device enforcement", "scanned": prior or total,
               "kept": len(keep), "records": keep}, open(dst, "w"), indent=1)
    print(f"scanned {total}, kept {len(keep)} -> {dst}")

if __name__ == "__main__":
    main(*sys.argv[1:3])
