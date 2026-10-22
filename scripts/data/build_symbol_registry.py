"""Build data/rules/symbols.yaml from the Wikimedia ISO 15223-1 category dump.

Reads manifest.json only (provenance + licence). It does not guess what a
symbol means: only names that appear in the filename are recorded, and any
clause number or meaning we cannot read from the filename is TODO(verify).

Usage: python3 -I build_symbol_registry.py <manifest.json> <out.yaml>
"""
import html, json, re, sys
import yaml

REF = re.compile(r"^(ISO 15223-1|ISO 7000|IEC 60417) - Ref-No (\S+)\.svg$")

def artist(raw):
    return html.unescape(re.sub(r"<[^>]+>", "", raw or "")).strip() or None

def main(manifest_path, out_path):
    m = json.load(open(manifest_path, encoding="utf-8"))
    out = []
    for f in m["files"]:
        name = f["filename"]
        r = REF.match(name)
        if r:
            std, ref = r.groups()
            sid = f"{std.split()[0].lower()}_{ref.lower()}".replace("-", "")
            entry = {"id": sid, "standard": std, "ref_no": ref,
                     "name": "TODO(verify)"}
            entry["iso_15223_1_clause"] = ref if std == "ISO 15223-1" else "TODO(verify)"
        else:
            sid = re.sub(r"[^a-z0-9]+", "_", name[:-4].lower()).strip("_")
            entry = {"id": sid, "standard": "TODO(verify)", "ref_no": "TODO(verify)",
                     "name": name[:-4], "iso_15223_1_clause": "TODO(verify)"}
        entry.update({
            "file": name.replace(" ", "_"),
            "source_url": f["source_url"],
            "license": f["license"],
            "artist": artist(f.get("artist")),
            "attribution_required": f["license"] != "Public domain",
            "share_alike": "SA" in f["license"],
        })
        out.append(entry)
    doc = {"source": m["source_category"], "downloaded_at_utc": m["downloaded_at_utc"],
           "note": "Names and clauses marked TODO(verify) must be confirmed against the standard before any rule uses them.",
           "symbols": out}
    with open(out_path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=100)
    print(f"{len(out)} symbols -> {out_path}")

if __name__ == "__main__":
    main(*sys.argv[1:3])
