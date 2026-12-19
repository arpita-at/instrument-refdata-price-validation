"""Reference (static) data checks on the instrument master.

Reference data is the description of an instrument: identifier, issuer,
currency, coupon, maturity, day count. If it is wrong, every price, yield
and valuation built on it is wrong too, so it is checked before prices.
"""
import re

import pandas as pd

# Subset of ISO 4217 currency codes this project trades. Extend as needed.
ISO_CURRENCIES = {
    "INR", "USD", "EUR", "GBP", "JPY", "CHF", "SGD", "AUD", "CAD", "CNY",
    "HKD", "AED", "SAR", "NZD", "SEK", "NOK", "DKK", "ZAR", "KRW", "THB",
}
DAY_COUNTS = {"30/360", "ACT/365", "ACT/360", "ACT/ACT"}

# Fields every row needs, plus the extra ones each asset class needs.
MANDATORY = {
    "ALL": ["ticker", "name", "asset_class", "currency", "price_source"],
    "EQUITY": ["isin", "issuer", "exchange"],
    "GSEC": ["isin", "issuer", "coupon", "maturity_date", "day_count"],
    "TBILL": ["isin", "issuer", "maturity_date", "day_count"],
    "FX": [],
}


def load_master(path):
    """Read the master as text, so blank cells stay '' and ISINs keep leading zeros."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def flag(inst, check, value="", threshold="", day=""):
    """One exception row. `inst` is a row of the reference master."""
    return {
        "date": str(day), "ticker": inst["ticker"], "isin": inst["isin"],
        "name": inst["name"], "asset_class": inst["asset_class"],
        "check": check, "value": str(value), "threshold": str(threshold),
    }


def isin_is_valid(isin):
    """ISO 6166 ISIN: 2-letter country, 9 letters/digits, 1 check digit.

    Letters become numbers (A=10 ... Z=35), then the Luhn rule is applied:
    from the right, double every second digit, add up all digits, and the
    check digit is what brings the total to a multiple of 10.
    """
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
        return False
    digits = "".join(str(int(c, 36)) for c in isin[:-1])
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * 2 if i % 2 == 0 else int(d)
        total += n // 10 + n % 10
    return (10 - total % 10) % 10 == int(isin[-1])


def run_ref_checks(master, as_of, rbi=None, nse_equities=None):
    """Return a list of exception rows for the reference master.

    rbi: RBI list of outstanding G-Secs (golden source for coupon and maturity).
    nse_equities: NSE equity list (golden source for equity ISINs).
    """
    out = []
    today = as_of.isoformat()
    for _, r in master.iterrows():
        cls = r["asset_class"]
        if cls not in MANDATORY:
            out.append(flag(r, "invalid_asset_class", cls, "EQUITY/GSEC/TBILL/FX", today))
            continue
        for field in MANDATORY["ALL"] + MANDATORY[cls]:
            if r[field].strip() == "":
                out.append(flag(r, "missing_mandatory_field", field, "", today))
        if r["isin"] and not isin_is_valid(r["isin"]):
            out.append(flag(r, "invalid_isin", r["isin"], "ISO 6166 check digit", today))
        if r["currency"] not in ISO_CURRENCIES:
            out.append(flag(r, "invalid_currency", r["currency"], "ISO 4217", today))
        if r["day_count"] and r["day_count"] not in DAY_COUNTS:
            out.append(flag(r, "invalid_day_count", r["day_count"], "/".join(sorted(DAY_COUNTS)), today))
        if r["maturity_date"] and r["maturity_date"] <= today:
            out.append(flag(r, "matured_instrument", r["maturity_date"], f"after {today}", today))
        if cls == "GSEC" and r["coupon"] and not 0 < float(r["coupon"]) <= 20:
            out.append(flag(r, "coupon_out_of_range", r["coupon"], "0-20%", today))

    for col in ["isin", "ticker"]:
        filled = master[master[col] != ""]
        for _, r in filled[filled[col].duplicated(keep=False)].iterrows():
            out.append(flag(r, f"duplicate_{col}", r[col], "unique", today))

    if rbi is not None:
        golden = rbi.set_index("isin")
        for _, r in master[master["asset_class"] == "GSEC"].iterrows():
            if r["isin"] not in golden.index:
                out.append(flag(r, "not_in_golden_source", r["isin"], "RBI outstanding list", today))
                continue
            g = golden.loc[r["isin"]]
            if r["maturity_date"] != g["maturity_date"]:
                out.append(flag(r, "maturity_mismatch_vs_rbi", r["maturity_date"], g["maturity_date"], today))
            if r["coupon"] and float(r["coupon"]) != float(g["coupon"]):
                out.append(flag(r, "coupon_mismatch_vs_rbi", r["coupon"], g["coupon"], today))

    if nse_equities is not None:
        golden = nse_equities.set_index("ticker")["isin"]
        for _, r in master[master["asset_class"] == "EQUITY"].iterrows():
            if r["ticker"] in golden.index and golden[r["ticker"]] != r["isin"]:
                out.append(flag(r, "isin_mismatch_vs_nse", r["isin"], golden[r["ticker"]], today))
    return out
