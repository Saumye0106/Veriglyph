"""Print the real structure of a GUDID full-release XML file. Makes no assumptions.

Streams the file, treats each child of the root as one record, and reports for
the first N records: every tag path, how many records contain it, and one
example value. Also prints the first record in full. Run this first, paste the
output back, and only then trust scripts/data/gudid_fields.json.

Usage: python3 -I gudid_profile.py <file.xml> [--records 300]
"""
import argparse, collections, sys
import xml.etree.ElementTree as ET

def local(tag):
    return tag.rsplit("}", 1)[-1]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml")
    ap.add_argument("--records", type=int, default=300)
    a = ap.parse_args()
    import pathlib, re
    if pathlib.Path(a.xml).is_dir():           # a folder of part files: profile the first part
        a.xml = str(sorted(pathlib.Path(a.xml).glob("*.xml"),
                           key=lambda f: int(re.search(r"Part(\d+)_", f.name).group(1)))[0])
        print("profiling", a.xml)

    seen = collections.Counter()
    example = {}
    first = None
    root_tag = None
    depth, n = 0, 0
    stack = []
    record_paths = set()
    for ev, el in ET.iterparse(a.xml, events=("start", "end")):
        if ev == "start":
            depth += 1
            stack.append(local(el.tag))
            if depth == 1:
                root_tag = local(el.tag)
            continue
        # end event
        path = "/".join(stack[2:]) if depth > 2 else None
        if depth >= 3 and el.attrib:
            for ak, av in el.attrib.items():
                ap_ = path + "@" + local(ak)
                record_paths.add(ap_); example.setdefault(ap_, av[:60])
        if depth >= 3 and path is not None and (el.text or "").strip() and len(el) == 0:
            record_paths.add(path)
            example.setdefault(path, el.text.strip()[:60])
        if depth == 2:                      # one record finished
            n += 1
            seen.update(record_paths)
            if first is None:
                first = ET.tostring(el, encoding="unicode")[:6000]
                rec_tag = local(el.tag)
            record_paths = set()
            el.clear()
            if n >= a.records:
                break
        stack.pop(); depth -= 1

    print(f"root element : {root_tag}")
    print(f"record element: {rec_tag if first else '(none found)'}   records read: {n}")
    print("\nleaf paths (relative to the record), records containing it, example value:")
    for p, c in sorted(seen.items()):
        print(f"  {c:>5}/{n}  {p}   e.g. {example[p]!r}")
    print("\n--- first record (truncated to 6000 chars) ---")
    print(first)

if __name__ == "__main__":
    sys.exit(main())
