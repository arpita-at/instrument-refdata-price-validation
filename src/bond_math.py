"""Bond maths for Indian government securities.

G-Secs pay a fixed coupon twice a year and use the 30/360 day count.
T-bills pay no coupon: they are bought at a discount and repaid at 100.
All prices are per 100 of face value; yields and coupons are decimals (0.0726 = 7.26%).
"""
from datetime import date, timedelta

import pandas as pd


def settlement_date(trade_date):
    """T+1: the next weekday after the trade date."""
    # ponytail: ignores exchange holidays; plug in an NSE holiday list if exact settlement matters.
    d = trade_date + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def days_30_360(start, end):
    """Days between two dates when every month counts as 30 days."""
    d1 = min(start.day, 30)
    d2 = min(end.day, 30) if d1 == 30 else end.day
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)


def coupon_dates(maturity, settle):
    """(last coupon date on or before settle, remaining coupon dates up to maturity).

    Coupons fall every 6 months, counted back from maturity.
    """
    remaining, k = [], 0
    while True:
        d = (pd.Timestamp(maturity) - pd.DateOffset(months=6 * k)).date()
        if d <= settle:
            return d, remaining[::-1]
        remaining.append(d)
        k += 1


def accrued_interest(coupon, maturity, settle):
    """Coupon earned since the last payment, owed by the buyer to the seller."""
    last, _ = coupon_dates(maturity, settle)
    return 100 * coupon / 2 * days_30_360(last, settle) / 180


def dirty_price(ytm, coupon, maturity, settle):
    """Present value of all remaining cash flows (the price actually paid)."""
    _, dates = coupon_dates(maturity, settle)
    w = days_30_360(settle, dates[0]) / 180  # fraction of a half-year until the next coupon
    cash = 100 * coupon / 2
    pv = sum(cash / (1 + ytm / 2) ** (w + k) for k in range(len(dates)))
    return pv + 100 / (1 + ytm / 2) ** (w + len(dates) - 1)


def clean_price(ytm, coupon, maturity, settle):
    """Quoted price: dirty price minus accrued interest."""
    return dirty_price(ytm, coupon, maturity, settle) - accrued_interest(coupon, maturity, settle)


def ytm_from_clean(clean, coupon, maturity, settle):
    """Yield to maturity that reprices the bond to `clean`, found by bisection.

    Price falls as yield rises, so halve the search range until it is tiny.
    """
    lo, hi = -0.05, 0.50
    for _ in range(100):
        mid = (lo + hi) / 2
        if clean_price(mid, coupon, maturity, settle) > clean:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def tbill_yield(price, settle, maturity):
    """Annualised T-bill yield on an actual/365 basis."""
    days = (maturity - settle).days
    return (100 - price) / price * 365 / days


def tbill_price(ytm, settle, maturity):
    """T-bill price for a given yield (inverse of tbill_yield)."""
    return 100 / (1 + ytm * (maturity - settle).days / 365)


if __name__ == "__main__":
    # Worked example: 7.26% GS 2032, NSE close on 18-Dec-2026.
    trade, clean, coupon, maturity = date(2026, 12, 18), 102.75, 0.0726, date(2032, 8, 22)
    settle = settlement_date(trade)
    last, dates = coupon_dates(maturity, settle)
    ai = accrued_interest(coupon, maturity, settle)
    ytm = ytm_from_clean(clean, coupon, maturity, settle)
    print(f"Trade date            {trade}")
    print(f"Settlement (T+1)      {settle}")
    print(f"Last / next coupon    {last} / {dates[0]}  ({len(dates)} coupons left)")
    print(f"Days accrued (30/360) {days_30_360(last, settle)}")
    print(f"Accrued interest      {ai:.4f}")
    print(f"Clean price           {clean:.4f}")
    print(f"Dirty price           {clean + ai:.4f}")
    print(f"Yield to maturity     {ytm:.4%}")
    print(f"Check: price from YTM {clean_price(ytm, coupon, maturity, settle):.4f}")
