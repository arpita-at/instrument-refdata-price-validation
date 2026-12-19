"""End-of-day price checks.

Every business day, each instrument's closing price is checked before it is
released: missing, zero or negative, stale, outside its daily tolerance,
different from a second source (FX), or off the yield curve (bonds).
"""
from datetime import date

import numpy as np

from src.bond_math import settlement_date, tbill_yield, ytm_from_clean
from src.ref_checks import flag

TOLERANCE = {"EQUITY": 0.10, "GSEC": 0.015, "TBILL": 0.015, "FX": 0.02}  # max day-on-day move
STALE_DAYS = 3              # same price this many business days in a row = stale
# Calibrated on 60 days of real data (see README, "Calibrating the limits"):
CROSS_SOURCE_LIMIT = 0.0075  # Yahoo vs ECB FX: the sources snapshot hours apart, median gap ~0.2%
CURVE_LIMIT_BP = 50          # NSE retail G-Sec closes scatter +/-30-50 bp around a smooth curve


def index_prices(prices):
    """{(ticker, source): {date: price}} so lookups are quick."""
    book = {}
    for t, s, d, p in prices[["ticker", "source", "date", "price"]].itertuples(index=False):
        book.setdefault((t, s), {})[d] = p
    return book


def check_day(day, master, book, calendars):
    """All price checks for one business day (`day` is an ISO date string).

    book: output of index_prices. calendars: {source: sorted ISO dates it published}.
    """
    out, bonds = [], {}
    for _, inst in master.iterrows():
        src = inst["price_source"]
        cal = [d for d in calendars[src] if d <= day]
        if not cal or cal[-1] != day:
            continue  # not a business day for this market
        series = book.get((inst["ticker"], src), {})
        price = series.get(day)
        if price is None:
            out.append(flag(inst, "missing_price", "no price", "price every business day", day))
            continue
        if price <= 0:
            out.append(flag(inst, "non_positive_price", price, "> 0", day))
            continue

        earlier = [d for d in cal[:-1] if d in series]
        if earlier:
            move = price / series[earlier[-1]] - 1
            limit = TOLERANCE[inst["asset_class"]]
            if abs(move) > limit:
                out.append(flag(inst, "tolerance_breach", f"{move:+.2%} vs {earlier[-1]}", f"±{limit:.1%}", day))

        recent = cal[-STALE_DAYS:]
        if len(recent) == STALE_DAYS and all(d in series for d in recent) \
                and len({series[d] for d in recent}) == 1:
            out.append(flag(inst, "stale_price", f"{price} for {STALE_DAYS} days", f"< {STALE_DAYS} days", day))

        if inst["asset_class"] == "FX":
            second = book.get((inst["ticker"], "ECB"), {}).get(day)
            if second:
                gap = price / second - 1
                if abs(gap) > CROSS_SOURCE_LIMIT:
                    out.append(flag(inst, "cross_source_deviation", f"{gap:+.2%} vs ECB {second:.4f}",
                                    f"±{CROSS_SOURCE_LIMIT:.2%}", day))

        if inst["asset_class"] in ("GSEC", "TBILL"):
            bonds[inst["ticker"]] = (inst, price)

    out += bond_curve_checks(day, bonds)
    return out


def bond_yield(inst, price, day):
    """Yield implied by a bond's clean price on `day`."""
    settle = settlement_date(date.fromisoformat(day))
    maturity = date.fromisoformat(inst["maturity_date"])
    if inst["asset_class"] == "TBILL":
        return tbill_yield(price, settle, maturity)
    return ytm_from_clean(price, float(inst["coupon"]) / 100, maturity, settle)


def curve_outliers(points, limit_bp=CURVE_LIMIT_BP):
    """Find bonds whose yield is far from a smooth curve through the others.

    points: {ticker: (years_to_maturity, yield)}. Fit yield = a + b*ln(years),
    remove the worst bond if it is more than `limit_bp` away, refit, repeat.
    Returns {ticker: (yield, curve_yield)} for every bond removed.
    """
    keep, removed = dict(points), {}
    if len(keep) < 3:
        return {}
    while len(keep) >= 3:
        years = np.array([v[0] for v in keep.values()])
        ylds = np.array([v[1] for v in keep.values()])
        b, a = np.polyfit(np.log(years), ylds, 1)
        resid = {t: y - (a + b * np.log(yr)) for t, (yr, y) in keep.items()}
        worst = max(resid, key=lambda t: abs(resid[t]))
        if abs(resid[worst]) * 10000 <= limit_bp:
            break
        removed[worst] = keep.pop(worst)
    return {t: (y, a + b * np.log(yr)) for t, (yr, y) in removed.items()}


def bond_curve_checks(day, bonds):
    """Flag bonds whose market yield is more than CURVE_LIMIT_BP off the curve."""
    settle = settlement_date(date.fromisoformat(day))
    points = {}
    for ticker, (inst, price) in bonds.items():
        years = (date.fromisoformat(inst["maturity_date"]) - settle).days / 365.25
        points[ticker] = (years, bond_yield(inst, price, day))
    out = []
    for ticker, (y, curve) in curve_outliers(points).items():
        inst, price = bonds[ticker]
        out.append(flag(inst, "yield_curve_outlier",
                        f"price {price}: yield {y:.2%} vs curve {curve:.2%} ({(y - curve) * 1e4:+.0f} bp)",
                        f"±{CURVE_LIMIT_BP} bp", day))
    return out
