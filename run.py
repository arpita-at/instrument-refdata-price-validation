"""Daily BAU run: reference data checks -> load prices -> price checks -> exception report.

Usage:
    python run.py                     # latest trading day, 60-day history
    python run.py --date 2026-12-18   # rerun a past day
"""
import argparse
from datetime import date, timedelta

import pandas as pd

from src import load_prices as lp
from src.price_checks import check_day, index_prices
from src.ref_checks import load_master, run_ref_checks
from src.report import write_report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="as-of date, YYYY-MM-DD (default: today)")
    ap.add_argument("--days", type=int, default=60, help="business days of price history (default 60)")
    args = ap.parse_args()
    as_of = date.fromisoformat(args.date) if args.date else date.today()

    master = load_master(lp.ROOT / "data" / "reference_master.csv")
    print(f"1. Reference master: {len(master)} instruments "
          f"({', '.join(f'{n} {c}' for c, n in master['asset_class'].value_counts().items())})")

    ref_rows = run_ref_checks(master, as_of, lp.load_rbi_gsec_list(), lp.load_nse_equity_list())
    print(f"2. Reference data checks vs NSE and RBI golden sources: {len(ref_rows)} exceptions")

    nse, nse_days = lp.load_nse_prices(master, as_of, args.days)
    as_of = date.fromisoformat(nse_days[-1])  # latest trading day that has published prices
    fx, fx_days = lp.load_yahoo_fx(master, date.fromisoformat(nse_days[0]) - timedelta(days=7), as_of)
    ecb = lp.load_ecb_fx(master, as_of)
    ecb = ecb[ecb["date"] >= nse_days[0]]  # the ECB file goes back to 1999; keep the window
    prices = pd.concat([nse, fx, ecb], ignore_index=True)
    calendars = {"NSE": nse_days, "YAHOO": [d for d in fx_days if d >= nse_days[0]]}
    lp.save(prices, pd.DataFrame([(s, d) for s, ds in calendars.items() for d in ds], columns=["source", "date"]))
    print(f"3. Prices loaded: {len(prices)} rows, {nse_days[0]} to {as_of} (NSE, Yahoo, ECB) -> data/prices.db")

    book = index_prices(prices)
    window = sorted(set(calendars["NSE"]) | set(calendars["YAHOO"]))
    history = [row for d in window for row in check_day(d, master, book, calendars)]
    today = [r for r in history if r["date"] == as_of.isoformat()]
    print(f"4. Price checks: {len(today)} exceptions on {as_of}, {len(history)} across {len(window)} days")

    path = lp.ROOT / "output" / f"exceptions_{as_of}.xlsx"
    report = write_report(path, ref_rows + today, history, as_of)
    print(f"5. Exception report: {path.relative_to(lp.ROOT)}")
    if len(report):
        print(report.groupby(["check", "severity"]).size().to_string())


if __name__ == "__main__":
    main()
