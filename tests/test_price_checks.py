"""Price checks on small synthetic price series (TEST DATA, not market data)."""
import pandas as pd

from src.price_checks import check_day, curve_outliers, index_prices

DAYS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
TODAY = DAYS[-1]


def inst(ticker, asset_class, source="NSE"):
    return {"isin": "", "ticker": ticker, "name": ticker, "issuer": "", "asset_class": asset_class,
            "currency": "INR", "coupon": "", "maturity_date": "", "day_count": "",
            "price_source": source, "exchange": ""}


def run(instruments, prices):
    """prices: list of (ticker, source, date, price)."""
    book = index_prices(pd.DataFrame(prices, columns=["ticker", "source", "date", "price"]))
    return {r["check"] for r in check_day(TODAY, pd.DataFrame(instruments), book, {"NSE": DAYS, "YAHOO": DAYS})}


def series(ticker, values, source="NSE"):
    return [(ticker, source, d, v) for d, v in zip(DAYS, values) if v is not None]


def test_clean_series_has_no_exceptions():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 100, 102])) == set()


def test_missing_price():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 100, None])) == {"missing_price"}


def test_zero_price():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 100, 0])) == {"non_positive_price"}


def test_equity_move_over_10_percent_flagged():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 100, 112])) == {"tolerance_breach"}


def test_equity_move_under_10_percent_passes():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 100, 105])) == set()


def test_stale_price():
    assert run([inst("EQ", "EQUITY")], series("EQ", [100, 101, 99, 99, 99])) == {"stale_price"}


def test_fx_cross_source_deviation_flagged():
    fx = inst("USDINR=X", "FX", "YAHOO")
    prices = series("USDINR=X", [92.0, 92.1, 92.0, 92.2, 93.0], "YAHOO") + [("USDINR=X", "ECB", TODAY, 92.0)]
    assert run([fx], prices) == {"cross_source_deviation"}  # 1.09% > 0.75%


def test_fx_small_gap_passes():
    fx = inst("USDINR=X", "FX", "YAHOO")
    prices = series("USDINR=X", [92.0, 92.1, 92.0, 92.2, 92.1], "YAHOO") + [("USDINR=X", "ECB", TODAY, 92.0)]
    assert run([fx], prices) == set()  # 0.11% < 0.75%


def test_curve_outlier_found():
    points = {"1Y": (1, 0.0600), "2Y": (2, 0.0625), "5Y": (5, 0.0660), "10Y": (10, 0.0690), "3Y": (3, 0.0900)}
    assert set(curve_outliers(points)) == {"3Y"}


def test_smooth_curve_has_no_outliers():
    points = {"1Y": (1, 0.0600), "2Y": (2, 0.0625), "3Y": (3, 0.0640), "5Y": (5, 0.0660), "10Y": (10, 0.0690)}
    assert curve_outliers(points) == {}
