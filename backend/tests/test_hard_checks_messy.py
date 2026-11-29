"""Messy but realistic label text. The cases were written from how labels are really typed and extracted, not from
how the checks are written. Each row says what a careful reviewer would conclude, so a miss or a false alarm is a
real finding about a check. `expect` is the set of rule ids that should fire; empty means the label is fine.
"""
import pytest

from app.agents.compliance import _parse_range
from app.rules.hard_checks import run_hard_checks

BARCODE = "(01)02900000000001(11)260328(17)310328(10)L99652"
HRI = "(01) 02900000000001 (11) 260328 (17) 310328 (10) L99652"
BASE = {"barcode_data": BARCODE, "hri_text": HRI, "symbols": ["manufacturer"], "text_single_use": "For single use only",
        "text_nrl_claim": None}
VARIANT = {"gtin": "02900000000001", "gtin_by_level": {"unit": "02900000000001"}, "shelf_life_months": 60,
           "contains_nrl": False, "storage_c": [2, 8]}
APPROVED = {"single_use": {"en": "For single use only"}}


def fired(storage="2-8 C", variant=None, **elements):
    e = {**BASE, **elements, "storage_c": _parse_range(storage)}
    label = {"language": "en", "packaging_level": "unit", "elements": e}
    return {f.rule_id for f in run_hard_checks(label, {**VARIANT, **(variant or {})}, APPROVED, ["manufacturer"])}


# (name, call arguments, expected rule ids)
CASES = [
    # storage text written the ways people write it
    ("storage with degree signs and en dash", dict(storage="2 °C – 8 °C"), set()),
    ("storage with the word to", dict(storage="2 to 8 °C"), set()),
    ("storage with plus signs", dict(storage="+2 °C to +8 °C"), set()),
    ("storage, spaces around hyphen and no unit", dict(storage="2 - 8"), set()),
    ("storage with a minus sign range", dict(storage="-25 °C to -15 °C", variant={"storage_c": [-25, -15]}), set()),
    ("storage wrong, degree signs", dict(storage="2 °C – 25 °C"), {"storage_range_mismatch"}),
    ("storage wrong, plain", dict(storage="15-30 C"), {"storage_range_mismatch"}),
    ("storage in Fahrenheit cannot be compared", dict(storage="35.6-46.4 F"), {"check_not_run"}),
    # the latex claim
    ("master has latex, label discloses it", dict(variant={"contains_nrl": True},
                                                  text_nrl_claim="Contains natural rubber latex"), set()),
    ("master has latex, label says latex free", dict(variant={"contains_nrl": True},
                                                     text_nrl_claim="Not made with natural rubber latex"),
     {"claim_contradicts_master"}),
    ("master has latex, label says latex-free", dict(variant={"contains_nrl": True}, text_nrl_claim="Latex-free"),
     {"claim_contradicts_master"}),
    ("master has latex, label says does not contain latex",
     dict(variant={"contains_nrl": True}, text_nrl_claim="Does not contain natural rubber latex"),
     {"claim_contradicts_master"}),
    ("master has latex, caution wording that mentions latex without claiming none", dict(
        variant={"contains_nrl": True},
        text_nrl_claim="Caution: contains natural rubber latex. Do not use if you are allergic to latex."), set()),
    ("master has latex, label says no claim", dict(variant={"contains_nrl": True}, text_nrl_claim=""), set()),
    ("master latex free, label says latex free", dict(text_nrl_claim="Latex free"), set()),
    # approved wording
    ("approved wording with a trailing space", dict(text_single_use="For single use only "), set()),
    ("approved wording with a non-breaking space", dict(text_single_use="For single use only"), set()),
    ("approved wording with doubled spaces", dict(text_single_use="For  single use only"), set()),
    ("approved wording with a newline from a PDF", dict(text_single_use="For single\nuse only"), set()),
    ("approved wording changed in substance", dict(text_single_use="Single use"), {"stale_approved_text"}),
    ("approved wording in another case", dict(text_single_use="FOR SINGLE USE ONLY"), {"stale_approved_text"}),
    # barcode and printed text
    ("printed text with extra spaces and no brackets spacing",
     dict(hri_text="(01)02900000000001 (11)260328 (17)310328 (10)L99652"), set()),
    ("printed text in another AI order", dict(hri_text="(17) 310328 (01) 02900000000001 (11) 260328 (10) L99652"), set()),
    ("printed lot differs", dict(hri_text="(01) 02900000000001 (11) 260328 (17) 310328 (10) L99625"),
     {"barcode_hri_mismatch"}),
    ("printed text missing the expiry", dict(hri_text="(01) 02900000000001 (11) 260328 (10) L99652"),
     {"barcode_hri_mismatch"}),
    ("gtin written with full-width digits", dict(barcode_data="(01)０２９００００００００００１(11)260328(17)310328(10)L99652",
                                                 hri_text=HRI), {"gtin_check_digit", "barcode_hri_mismatch"}),
    ("gtin with a wrong check digit", dict(barcode_data="(01)02900000000002(11)260328(17)310328(10)L99652"),
     {"gtin_check_digit", "barcode_hri_mismatch"}),
    ("gtin of another variant", dict(barcode_data="(01)12900000000008(11)260328(17)310328(10)L99652"),
     {"gtin_wrong_variant", "barcode_hri_mismatch"}),
    ("expiry of day 00 is the last day of the month", dict(
        barcode_data="(01)02900000000001(11)260328(17)310200(10)L99652",
        hri_text="(01) 02900000000001 (11) 260328 (17) 310200 (10) L99652"), set()),
    ("expiry of day 00 can still run past the shelf life", dict(
        barcode_data="(01)02900000000001(11)260328(17)310300(10)L99652",
        hri_text="(01) 02900000000001 (11) 260328 (17) 310300 (10) L99652"), {"expiry_exceeds_shelf_life"}),
    ("leap day on a leap year", dict(
        barcode_data="(01)02900000000001(11)280229(17)330228(10)L99652",
        hri_text="(01) 02900000000001 (11) 280229 (17) 330228 (10) L99652"), set()),
    ("leap day on a normal year", dict(
        barcode_data="(01)02900000000001(11)270229(17)310328(10)L99652",
        hri_text="(01) 02900000000001 (11) 270229 (17) 310328 (10) L99652"), {"expiry_invalid_date"}),
    ("expiry one day past the shelf life", dict(
        barcode_data="(01)02900000000001(11)260328(17)310329(10)L99652",
        hri_text="(01) 02900000000001 (11) 260328 (17) 310329 (10) L99652"), {"expiry_exceeds_shelf_life"}),
    ("repeated expiry", dict(barcode_data=BARCODE + "(17)310328", hri_text=HRI + " (17) 310328"),
     {"barcode_structure"}),
]


@pytest.mark.parametrize("name,args,expect", CASES, ids=[c[0] for c in CASES])
def test_messy_case(name, args, expect):
    assert fired(**args) == expect
