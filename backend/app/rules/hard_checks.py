"""Deterministic label checks. Pure Python, no LLM (AGENTS.md rule 2).

Each check returns a Finding or None. `rule_id` values are internal ids; the
regulatory clause behind each one is TODO(verify) until checked against the
source standard (AGENTS.md rule 7).
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass

CITATION_TODO = "TODO(verify)"

@dataclass(frozen=True)
class Finding:
    rule_id: str
    element: str
    expected: str
    found: str
    citation: str = CITATION_TODO

# ---------------------------------------------------------------- GS1 helpers
def gtin_check_ok(gtin: str) -> bool:
    """GS1 mod-10 check for GTIN-8/12/13/14 (digits only)."""
    if not (gtin.isascii() and gtin.isdigit()) or len(gtin) not in (8, 12, 13, 14):
        return False
    body, check = gtin[:-1], int(gtin[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check

_AI = re.compile(r"\((\d{2,4})\)([^(]*)")

def parse_gs1(text: str) -> dict[str, str]:
    """Parse '(01)...(17)...' into {AI: value}. Spaces are ignored."""
    return {ai: val.replace(" ", "") for ai, val in _AI.findall(text)}

def parse_yymmdd(s: str) -> dt.date | None:
    """GS1 date. Day 00 is read as 'last day of the month'; whether every date AI allows 00 is TODO(verify).
    Returns None if invalid."""
    if len(s) != 6 or not s.isdigit():
        return None
    yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:])
    if not 1 <= mm <= 12:
        return None
    last = calendar.monthrange(2000 + yy, mm)[1]
    if dd == 0:
        dd = last
    if dd > last:
        return None
    return dt.date(2000 + yy, mm, dd)

def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))

# ---------------------------------------------------------------------- checks
def check_gtin_check_digit(gtin: str):
    # AI (01) always carries 14 digits; a valid 13-digit number is still a malformed AI (01) value
    if len(gtin) != 14 or not gtin_check_ok(gtin):
        return Finding("gtin_check_digit", "gtin", "valid GS1 check digit", gtin)

def check_gtin_matches_master(gtin: str, master_gtin: str):
    if len(gtin) != 14 or not gtin_check_ok(gtin):
        return None                      # malformed GTIN is reported by check_gtin_check_digit
    if gtin != master_gtin:
        return Finding("gtin_wrong_variant", "gtin", master_gtin, gtin)

def check_barcode_structure(barcode_text: str):
    """Structural problems a dictionary parse would hide: repeated AIs, over-long lot (AI 10).
    Maximum AI (10) length of 20 is from memory of the GS1 General Specifications: TODO(verify)."""
    ais = [a for a, _ in _AI.findall(barcode_text)]
    dup = sorted({a for a in ais if ais.count(a) > 1})
    if dup:
        return Finding("barcode_structure", f"AI {dup}", "each AI at most once", f"repeated: {dup}")
    lot = parse_gs1(barcode_text).get("10", "")
    if len(lot) > 20:
        return Finding("barcode_structure", "AI(10)", "at most 20 characters (TODO(verify))", f"{len(lot)} characters")

def check_barcode_vs_hri(barcode_text: str, hri_text: str):
    a, b = parse_gs1(barcode_text), parse_gs1(hri_text)
    if a != b:
        diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        return Finding("barcode_hri_mismatch", "hri_text", f"AI {diff} as encoded",
                       "; ".join(f"({k}){b.get(k)}" for k in diff))

def check_dates_valid(barcode_text: str):
    ai = parse_gs1(barcode_text)
    for k in ("11", "17"):
        v = ai.get(k)
        if v is not None and parse_yymmdd(v) is None:
            return Finding("expiry_invalid_date", f"AI({k})", "valid YYMMDD", v)
    mfg, exp = parse_yymmdd(ai.get("11", "")), parse_yymmdd(ai.get("17", ""))
    if mfg and exp and exp < mfg:
        return Finding("expiry_invalid_date", "AI(17)", f"not before the manufacture date {mfg.isoformat()}",
                       exp.isoformat())

def check_shelf_life(barcode_text: str, shelf_life_months: int):
    ai = parse_gs1(barcode_text)
    if "17" not in ai:                   # a product with a shelf life must carry an expiry date
        return _not_run("expiry_exceeds_shelf_life", "the barcode has no AI(17) expiry date")
    # shortcut: the manufacture date AI(11) is optional in GS1, so without it the limit cannot be computed and the
    # check does not apply; upgrade if a market requires AI(11) on every label.
    mfg, exp = parse_yymmdd(ai.get("11", "")), parse_yymmdd(ai["17"])
    if mfg is None or exp is None:
        return None                      # invalid dates are reported by check_dates_valid
    limit = add_months(mfg, shelf_life_months)
    if exp > limit:
        return Finding("expiry_exceeds_shelf_life", "AI(17)", f"on or before {limit.isoformat()}", exp.isoformat())

def check_required_symbols(symbols: list[str], required: list[str]):
    missing = sorted(set(required) - set(symbols))
    if missing:
        return Finding("missing_symbol", "symbols", ", ".join(required), f"missing: {', '.join(missing)}")

def _squash(text: str) -> str:
    """Whitespace only: a PDF or a paste adds trailing, doubled, non-breaking or line-break spaces. Case and
    punctuation are left alone, because a different word or capital is a different approved text."""
    return " ".join(text.split())


def check_approved_text(text: str, approved: str, element: str = "text_single_use"):
    if _squash(text) != _squash(approved):
        return Finding("stale_approved_text", element, approved, text)

_LATEX_FREE = re.compile(
    r"\b(latex[\s-]*free|free\s+(?:of|from)\b.*latex|(?:not|never)\s+(?:made|manufactured)\s+with\b.*latex|"
    r"(?:does\s+not|doesn't|do\s+not|without|no)\s+(?:contain\s+)?(?:\w+\s+){0,3}latex)", re.IGNORECASE)


def claims_latex_free(claim: str) -> bool:
    """True for wording that says the device has no latex. 'Contains natural rubber latex' is a correct disclosure."""
    return bool(_LATEX_FREE.search(claim))


def check_nrl_claim(claim: str | None, master_contains_nrl: bool):
    if claim and master_contains_nrl and claims_latex_free(claim):
        return Finding("claim_contradicts_master", "text_nrl_claim", "no latex-free claim (master: contains NRL)",
                       claim)

def check_storage(label_range: list[int], master_range: list[int]):
    if list(label_range) != list(master_range):
        return Finding("storage_range_mismatch", "storage_c", str(master_range), str(label_range))

def _not_run(check: str, why: str) -> Finding:
    """A check that cannot run is reported, never skipped silently: compliance is unknown, not fine."""
    return Finding("check_not_run", check, "check could run", why)

def run_hard_checks(label: dict, variant: dict, approved: dict, required_symbols: list[str] | None,
                    decoded_barcode: str | None = None) -> list[Finding]:
    """Run every hard check on one label. `decoded_barcode` is the text read from the image.

    Missing label elements or missing master data give a `check_not_run` finding for each check that
    depends on them; the other checks still run.
    """
    e = label.get("elements", {})
    code = decoded_barcode if decoded_barcode is not None else e.get("barcode_data")
    out: list[Finding | None] = []

    def need(check: str, **inputs) -> bool:
        missing = [name for name, value in inputs.items() if value is None]
        if missing:
            out.append(_not_run(check, "missing " + ", ".join(missing)))
        return not missing

    level = label.get("packaging_level")
    master_gtin = variant.get("gtin_by_level", {}).get(level, variant.get("gtin"))
    gtin = parse_gs1(code).get("01", "") if code is not None else ""      # unused when there is no barcode
    if need("gtin_check_digit", barcode=code):
        out.append(check_gtin_check_digit(gtin))
    if need("gtin_wrong_variant", barcode=code, master_gtin=master_gtin):
        out.append(check_gtin_matches_master(gtin, master_gtin))
    if need("barcode_structure", barcode=code):
        out.append(check_barcode_structure(code))
        out.append(check_dates_valid(code))
    if need("barcode_hri_mismatch", barcode=code, hri_text=e.get("hri_text")):
        out.append(check_barcode_vs_hri(code, e["hri_text"]))
    if need("expiry_exceeds_shelf_life", barcode=code, shelf_life_months=variant.get("shelf_life_months")):
        out.append(check_shelf_life(code, variant["shelf_life_months"]))
    if need("missing_symbol", symbols=e.get("symbols"), required_symbols=required_symbols):
        out.append(check_required_symbols(e["symbols"], required_symbols or []))
    wording = approved.get("single_use", {}).get(label.get("language"))
    if need("stale_approved_text", text_single_use=e.get("text_single_use"), approved_wording=wording):
        out.append(check_approved_text(e["text_single_use"], wording))
    if need("claim_contradicts_master", contains_nrl=variant.get("contains_nrl")):
        out.append(check_nrl_claim(e.get("text_nrl_claim"), variant["contains_nrl"]))
    if need("storage_range_mismatch", storage_c=e.get("storage_c"), master_storage_c=variant.get("storage_c")):
        out.append(check_storage(e["storage_c"], variant["storage_c"]))
    return [f for f in out if f]
