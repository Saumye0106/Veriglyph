import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MOCK = ROOT / "tests/fixtures/gudid_mechanics_mock.xml"      # invented structure, tests mechanics only
S = ROOT / "scripts/data"

def run(script, *args, ok=True):
    r = subprocess.run([sys.executable, "-I", str(S / script), *map(str, args)], capture_output=True, text=True)
    assert (r.returncode == 0) == ok, (r.returncode, r.stdout, r.stderr)
    return r

def parts_folder(tmp, nums):
    d = tmp / "gudid"; d.mkdir()
    for n in nums:
        shutil.copy(MOCK, d / f"FULLDownload_Part{n}_Of_210_2026-10-01.xml")
    return d

def test_folder_input_reads_every_part_in_numeric_order(tmp_path):
    d = parts_folder(tmp_path, [1, 2, 10])
    out = tmp_path / "deep/new/dir/g.json"                      # output folder does not exist yet
    r = run("load_gudid.py", d, out)
    assert json.load(open(out))["files_read"] == 3 and json.load(open(out))["records_read"] == 6
    order = [l.split("] ")[1] for l in r.stderr.splitlines() if l.startswith("[")]
    assert order == [f"FULLDownload_Part{n}_Of_210_2026-10-01.xml" for n in (1, 2, 10)]   # 2 before 10

def test_parts_range_and_limit(tmp_path):
    d = parts_folder(tmp_path, [1, 2, 3, 10])
    run("load_gudid.py", d, tmp_path / "a.json", "--parts", "2-3")
    assert json.load(open(tmp_path / "a.json"))["files_read"] == 2
    run("load_gudid.py", d, tmp_path / "b.json", "--limit", "3")
    assert json.load(open(tmp_path / "b.json"))["records_read"] == 3
    run("load_gudid.py", d, tmp_path / "c.json", "--parts", "99", ok=False)

def test_profile_accepts_folder(tmp_path):
    r = run("gudid_profile.py", parts_folder(tmp_path, [3, 1]))
    assert "Part1_Of" in r.stdout and "deviceIdIssuingAgency" in r.stdout

def test_other_extractors_create_missing_output_folders(tmp_path):
    pmn = tmp_path / "p.txt"
    pmn.write_bytes(b"K1|A|C|S||City|ST|US|1|1|01/01/2025|02/02/2025|SESE|AN|BTR|Summary|AN||Traditional|N||Dev\xae\n")
    run("load_510k.py", pmn, tmp_path / "x/y/pc.json")
    assert "BTR" in json.load(open(tmp_path / "x/y/pc.json"))["product_codes"]
    enf = tmp_path / "e.json"; enf.write_text('{"results": []}')
    run("filter_recalls.py", enf, tmp_path / "m/n/r.json")
    assert (tmp_path / "m/n/r.json").exists()

REAL = ROOT / "tests/fixtures/gudid_realshape_mock.xml"

def test_realshape_gudid_header_skipped_and_codes_aggregated(tmp_path):
    out = tmp_path / "g.json"
    r = run("load_gudid.py", REAL, out)
    assert "not marked verified" not in r.stderr
    g = json.load(open(out))
    assert g["records_read"] == 4                                  # header is not a device
    assert g["product_codes"]["ZZA"] == {"name": "Catheter, Example, Urological", "count": 2}
    assert g["keyword_hits"]["catheter"] == {"ZZA": 2} and g["keyword_hits"]["glove"] == {"ZZB": 1}
    assert g["distributions"]["contains_nrl"] == {"false": 3, "true": 1}
    assert g["distributions"]["issuing_agency"] == {"GS1": 3, "HIBCC": 1}
    assert g["distributions"]["label_has_expiry"] == {"true": 1}
    assert g["field_coverage_pct"]["single_use"] == 100.0

def test_gudid_output_drives_codes_and_latex_share(tmp_path):
    g = tmp_path / "g.json"; run("load_gudid.py", REAL, g)
    import shutil
    import subprocess
    (tmp_path / "data/rules").mkdir(parents=True)
    shutil.copy(ROOT / "data/rules/symbols.yaml", tmp_path / "data/rules/symbols.yaml")
    subprocess.run([sys.executable, "-I", str(S / "generate_large.py"), str(tmp_path), "--families", "9", "--gudid", str(g)],
                   check=True, capture_output=True)
    import csv
    pf = list(csv.DictReader(open(tmp_path / "data/synthetic/large/product_field.csv", encoding="utf-8")))
    names = {r["product_id"]: r["value"] for r in pf if r["key"] == "name"}
    codes = {r["product_id"]: r["value"] for r in pf if r["key"] == "product_code"}
    ev = {r["product_id"]: r["value"] for r in pf if r["key"] == "product_code_evidence"}
    cath = [i for i, n in names.items() if "catheter" in n]; glove = [i for i, n in names.items() if "glove" in n]
    assert cath and all(codes[i] == "ZZA" and "2 GUDID records" in ev[i] for i in cath)
    assert glove and all(codes[i] == "ZZB" for i in glove)
    assert any(codes[i] == "TODO(verify)" for i in names)          # types with no keyword hit stay unverified

def test_profiler_never_prints_identifying_values(tmp_path):
    x = tmp_path / "p.xml"
    x.write_text('<g xmlns:n="u"><n:header/><n:device><n:contacts><n:email>jane.doe@example.com</n:email>'
                 '<n:phone>+1(555)010-0100</n:phone></n:contacts><n:companyName>ACME REAL CO</n:companyName>'
                 '<n:dunsNumber>123456789</n:dunsNumber><n:singleUse>true</n:singleUse></n:device></g>')
    out = run("gudid_profile.py", x).stdout
    for secret in ["jane.doe", "555", "ACME", "123456789"]:
        assert secret not in out, secret
    assert "singleUse" in out and "'true'" in out                 # structural values still shown
