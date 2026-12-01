"""run_hard_checks reports checks it cannot run instead of crashing or skipping them."""
from app.rules.hard_checks import run_hard_checks

BARCODE = "(01)02900000000001(11)260328(17)310328(10)L99652"
LABEL = {"language": "en", "packaging_level": "unit", "elements": {
    "barcode_data": BARCODE, "hri_text": "(01) 02900000000001 (11) 260328 (17) 310328 (10) L99652",
    "symbols": ["manufacturer"], "text_single_use": "For single use only", "text_nrl_claim": None,
    "storage_c": [5, 40]}}
VARIANT = {"gtin": "02900000000001", "gtin_by_level": {"unit": "02900000000001"}, "shelf_life_months": 60,
           "contains_nrl": False, "storage_c": [5, 40]}
APPROVED = {"single_use": {"en": "For single use only"}}


def ids(findings):
    return sorted((f.rule_id, f.element) for f in findings)


def test_clean_label_has_no_findings():
    assert run_hard_checks(LABEL, VARIANT, APPROVED, ["manufacturer"]) == []


def test_missing_barcode_reports_every_check_that_needs_it_and_still_runs_the_rest():
    label = {**LABEL, "elements": {k: v for k, v in LABEL["elements"].items() if k != "barcode_data"}}
    got = ids(run_hard_checks(label, VARIANT, APPROVED, ["manufacturer", "use_by_date"]))
    not_run = {el for rule, el in got if rule == "check_not_run"}
    assert not_run == {"gtin_check_digit", "gtin_wrong_variant", "barcode_structure", "barcode_hri_mismatch",
                       "expiry_exceeds_shelf_life"}
    assert ("missing_symbol", "symbols") in got      # the independent checks still ran


def test_missing_master_data_and_missing_approved_wording_are_reported():
    got = ids(run_hard_checks(LABEL, {}, {}, ["manufacturer"]))
    assert {el for rule, el in got if rule == "check_not_run"} == {
        "gtin_wrong_variant", "expiry_exceeds_shelf_life", "stale_approved_text", "claim_contradicts_master",
        "storage_range_mismatch"}


def test_no_rule_for_the_market_means_the_symbol_check_is_not_run():
    got = ids(run_hard_checks(LABEL, VARIANT, APPROVED, None))
    assert got == [("check_not_run", "missing_symbol")]


def test_unreadable_storage_range_is_not_treated_as_a_match():
    label = {**LABEL, "elements": {**LABEL["elements"], "storage_c": None}}
    assert ids(run_hard_checks(label, VARIANT, APPROVED, ["manufacturer"])) == [
        ("check_not_run", "storage_range_mismatch")]


def _with_barcode(code: str):
    label = {**LABEL, "elements": {**LABEL["elements"], "barcode_data": code,
                                   "hri_text": "(01) 02900000000001 " + code.split("(01)02900000000001")[1]}}
    return ids(run_hard_checks(label, VARIANT, APPROVED, ["manufacturer"]))


def test_a_barcode_without_an_expiry_date_is_not_a_pass():
    """A product with a shelf life must carry AI(17); without it the shelf-life check cannot run and must say so."""
    assert ("check_not_run", "expiry_exceeds_shelf_life") in _with_barcode("(01)02900000000001(11)260328(10)L1")


def test_a_missing_manufacture_date_is_optional_and_does_not_block():
    """AI(11) is optional in GS1: the limit cannot be computed, so the check does not apply and raises nothing."""
    assert _with_barcode("(01)02900000000001(17)310328(10)L1") == []


def test_an_expiry_before_the_manufacture_date_is_reported():
    got = _with_barcode("(01)02900000000001(11)310328(17)260328(10)L1")
    assert ("expiry_invalid_date", "AI(17)") in got
