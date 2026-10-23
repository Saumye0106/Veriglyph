import json, pathlib, shutil, subprocess, sys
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
