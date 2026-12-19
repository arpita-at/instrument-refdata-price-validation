from datetime import date

import pytest

from src.bond_math import (accrued_interest, clean_price, coupon_dates, days_30_360,
                           settlement_date, tbill_price, tbill_yield, ytm_from_clean)

MATURITY = date(2032, 8, 22)  # 7.26% GS 2032
COUPON = 0.0726


def test_settlement_skips_weekend():
    assert settlement_date(date(2026, 12, 18)) == date(2026, 12, 21)  # Friday -> Monday


def test_30_360_half_year_is_180_days():
    assert days_30_360(date(2026, 2, 22), date(2026, 8, 22)) == 180


def test_30_360_month_end():
    assert days_30_360(date(2026, 8, 31), date(2026, 9, 30)) == 30


def test_coupon_schedule():
    last, remaining = coupon_dates(MATURITY, date(2026, 12, 21))
    assert last == date(2026, 8, 22)
    assert remaining[0] == date(2027, 2, 22) and remaining[-1] == MATURITY
    assert len(remaining) == 12


def test_no_accrued_interest_on_coupon_date():
    assert accrued_interest(COUPON, MATURITY, date(2026, 8, 22)) == 0


def test_accrued_interest_after_three_months():
    # 90 of 180 days: half of the 3.63 half-yearly coupon
    assert accrued_interest(COUPON, MATURITY, date(2026, 11, 22)) == pytest.approx(1.815)


def test_bond_priced_at_its_coupon_rate_is_at_par():
    assert clean_price(COUPON, COUPON, MATURITY, date(2026, 8, 22)) == pytest.approx(100)


def test_higher_yield_means_lower_price():
    settle = date(2026, 12, 21)
    assert clean_price(0.08, COUPON, MATURITY, settle) < clean_price(0.06, COUPON, MATURITY, settle)


def test_yield_price_round_trip():
    settle = date(2026, 12, 21)
    price = clean_price(0.0655, COUPON, MATURITY, settle)
    assert ytm_from_clean(price, COUPON, MATURITY, settle) == pytest.approx(0.0655, abs=1e-9)


def test_tbill_yield_and_price():
    settle, maturity = date(2026, 12, 21), date(2027, 1, 28)  # 38 days
    y = tbill_yield(98.77, settle, maturity)
    assert y == pytest.approx((100 - 98.77) / 98.77 * 365 / 38)
    assert tbill_price(y, settle, maturity) == pytest.approx(98.77)
