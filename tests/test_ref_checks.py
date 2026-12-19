"""Reference data checks, run against a fixture of deliberately broken TEST DATA."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.ref_checks import isin_is_valid, load_master, run_ref_checks

HERE = Path(__file__).parent
FIXTURE = HERE / "fixtures" / "bad_reference_TEST_DATA.csv"
AS_OF = date(2026, 12, 18)


@pytest.fixture(scope="module")
def rows():
    return run_ref_checks(load_master(FIXTURE), AS_OF)


def checks_for(rows, ticker):
    return {r["check"] for r in rows if r["ticker"] == ticker}


def test_real_isins_pass():
    assert isin_is_valid("INE002A01018")  # Reliance Industries
    assert isin_is_valid("US0378331005")  # Apple, the textbook example
    assert isin_is_valid("IN002026X305")  # a T-bill: letters inside the ISIN


def test_wrong_check_digit_fails():
    assert not isin_is_valid("INE002A01019")


def test_bad_format_fails():
    for bad in ["", "INE002A0101", "1NE002A01018", "ine002a01018"]:
        assert not isin_is_valid(bad)


def test_control_row_only_flagged_as_duplicate(rows):
    assert checks_for(rows, "GOOD_EQ") == {"duplicate_isin"}  # DUP_ISIN copies its ISIN


def test_bad_check_digit_flagged(rows):
    assert "invalid_isin" in checks_for(rows, "BAD_CHECKDIGIT")


def test_duplicate_isin_flagged(rows):
    assert "duplicate_isin" in checks_for(rows, "DUP_ISIN")


def test_missing_ticker_flagged(rows):
    assert any(r["check"] == "missing_mandatory_field" and r["value"] == "ticker" for r in rows)


def test_matured_bond_flagged(rows):
    assert "matured_instrument" in checks_for(rows, "MATURED")


def test_coupon_out_of_range_flagged(rows):
    assert "coupon_out_of_range" in checks_for(rows, "HIGH_COUPON")


def test_invalid_currency_flagged(rows):
    assert "invalid_currency" in checks_for(rows, "BAD_CCY")


def test_invalid_day_count_flagged(rows):
    assert "invalid_day_count" in checks_for(rows, "BAD_DAYCOUNT")


def test_missing_maturity_flagged(rows):
    assert any(r["ticker"] == "NO_MATURITY" and r["value"] == "maturity_date" for r in rows)


def test_maturity_mismatch_vs_golden_source():
    master = load_master(FIXTURE)
    master = master[master["ticker"] == "BAD_DAYCOUNT"].copy()
    master["maturity_date"] = "2032-08-21"  # one day off the RBI record
    rbi = pd.DataFrame({"isin": ["IN0020220060"], "coupon": ["7.26"], "maturity_date": ["2032-08-22"]})
    assert "maturity_mismatch_vs_rbi" in checks_for(run_ref_checks(master, AS_OF, rbi=rbi), "BAD_DAYCOUNT")


def test_real_master_is_clean():
    master = load_master(HERE.parent / "data" / "reference_master.csv")
    assert run_ref_checks(master, AS_OF) == []
