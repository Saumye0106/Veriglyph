import datetime as dt

from app.rules import hard_checks as h


def test_gtin_known_answers():
    # externally published example numbers, not produced by our own generator
    for ok in ["4006381333931", "04006381333931", "614141999996", "00614141999996", "96385074"]:
        assert h.gtin_check_ok(ok), ok
    for bad in ["4006381333932", "04006381333930", "123", "400638133393X", ""]:
        assert not h.gtin_check_ok(bad), bad

def test_parse_gs1():
    assert h.parse_gs1("(01) 04006381333931 (17) 290705 (10) AB 1") == {"01": "04006381333931", "17": "290705", "10": "AB1"}

def test_dates():
    assert h.parse_yymmdd("290705") == dt.date(2029, 7, 5)
    assert h.parse_yymmdd("290200") == dt.date(2029, 2, 28)       # day 00 = last day of month
    assert h.parse_yymmdd("280200") == dt.date(2028, 2, 29)       # leap year
    for bad in ["291305", "290230", "290700x", "29070", "000000"]:
        assert h.parse_yymmdd(bad) is None, bad

def test_add_months_clamps():
    assert h.add_months(dt.date(2026, 1, 31), 1) == dt.date(2026, 2, 28)
    assert h.add_months(dt.date(2026, 3, 5), 36) == dt.date(2029, 3, 5)

def test_shelf_life_boundary():
    ok = "(01)04006381333931(11)260305(17)290305(10)A"
    over = "(01)04006381333931(11)260305(17)290306(10)A"
    assert h.check_shelf_life(ok, 36) is None
    assert h.check_shelf_life(over, 36).rule_id == "expiry_exceeds_shelf_life"

def test_invalid_dates_do_not_cascade():
    bad = "(01)04006381333931(11)260305(17)291305(10)A"
    assert h.check_dates_valid(bad).rule_id == "expiry_invalid_date"
    assert h.check_shelf_life(bad, 36) is None

def test_bad_gtin_does_not_cascade_into_variant_rule():
    assert h.check_gtin_matches_master("04006381333932", "04006381333931") is None
    assert h.check_gtin_matches_master("00614141999996", "04006381333931").rule_id == "gtin_wrong_variant"


def test_ai01_must_be_14_digits_even_if_checksum_is_valid():
    assert h.check_gtin_check_digit("4006381333931").rule_id == "gtin_check_digit"      # valid EAN-13, wrong length for AI 01
    assert h.check_gtin_check_digit("04006381333931") is None

def test_repeated_ai_and_long_lot_are_flagged():
    assert h.check_barcode_structure("(01)04006381333931(10)A(10)B").rule_id == "barcode_structure"
    assert h.check_barcode_structure("(01)04006381333931(10)" + "A" * 21).rule_id == "barcode_structure"
    assert h.check_barcode_structure("(01)04006381333931(10)" + "A" * 20) is None
