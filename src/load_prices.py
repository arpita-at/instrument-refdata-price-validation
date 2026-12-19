"""Download end-of-day prices and golden-source reference files, and store them.

Sources (all free; official where possible):
- NSE daily bhavcopy: closing prices of equities, G-Secs and T-bills, with ISINs.
- NSE equity list: golden source for equity ISINs.
- RBI list of outstanding G-Secs: golden source for G-Sec coupon and maturity.
- Yahoo Finance (yfinance): FX closing rates, the primary FX source.
- ECB euro reference rates: independent second FX source for cross-checks.

Raw files are cached in data/raw/, so a rerun does not download them again.
"""
import html
import re
import sqlite3
import time
import zipfile
from datetime import timedelta
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "prices.db"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/120 Safari/537.36"}


def fetch(url, path):
    """Download `url` to `path` once; reuse the cached file afterwards."""
    if not path.exists():
        r = requests.get(url, headers=HEADERS, timeout=60)
        r.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
        time.sleep(0.5)  # be polite to public servers
    return path


def nse_bhavcopy(day):
    """One day's NSE cash-market bhavcopy, or None if there is none (holiday)."""
    ymd = day.strftime("%Y%m%d")
    url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
    try:
        path = fetch(url, RAW / "nse" / f"{ymd}.zip")
    except requests.HTTPError as e:
        if e.response.status_code == 404:
            return None
        raise
    with zipfile.ZipFile(path) as z:
        return pd.read_csv(z.open(z.namelist()[0]))


def load_nse_prices(master, as_of, days):
    """Closing prices of the master's NSE instruments for the last `days` trading days.

    Returns (prices, trading_days). An instrument that did not trade on a day
    has no row for that day: that is what the missing-price check looks for.
    """
    wanted = master.loc[master["price_source"] == "NSE", ["isin", "ticker"]]
    frames, trading_days, day, tried = [], [], as_of, 0
    while len(trading_days) < days and tried < days * 2:
        if day.weekday() < 5:
            tried += 1
            bhav = nse_bhavcopy(day)
            if bhav is not None:
                hit = bhav.merge(wanted, left_on=["ISIN", "TckrSymb"], right_on=["isin", "ticker"])
                frames.append(pd.DataFrame({"ticker": hit["ticker"], "date": day.isoformat(),
                                            "price": hit["ClsPric"], "source": "NSE"}))
                trading_days.append(day.isoformat())
        day -= timedelta(days=1)
    return pd.concat(frames, ignore_index=True), sorted(trading_days)


def load_yahoo_fx(master, start, as_of):
    """FX closing rates from Yahoo Finance. Returns (prices, business_days)."""
    path = RAW / f"yahoo_fx_{as_of}.csv"
    if not path.exists():
        tickers = master.loc[master["asset_class"] == "FX", "ticker"].tolist()
        close = yf.download(tickers, start=start, end=as_of + timedelta(days=1),
                            progress=False, auto_adjust=False)["Close"]
        path.parent.mkdir(parents=True, exist_ok=True)
        close.to_csv(path)
    close = pd.read_csv(path, index_col=0, parse_dates=True)
    close = close[(close.index.dayofweek < 5) & (close.index.date <= as_of)]
    long = close.reset_index(names="date").melt(id_vars="date", var_name="ticker", value_name="price")
    long["date"] = long["date"].dt.date.astype(str)
    long["source"] = "YAHOO"
    return long.dropna(), sorted(long["date"].unique())


def load_ecb_fx(master, as_of):
    """Second FX source: ECB euro reference rates, turned into the master's pairs.

    The ECB quotes everything against the euro, so for a pair BASE/QUOTE:
    BASE/QUOTE = (EUR/QUOTE) / (EUR/BASE). This is how cross rates are built.
    """
    path = fetch("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip", RAW / f"ecb_hist_{as_of}.zip")
    eur = pd.read_csv(path)
    eur["EUR"] = 1.0
    rows = []
    for ticker in master.loc[master["asset_class"] == "FX", "ticker"]:
        base, quote = ticker[:3], ticker[3:6]
        rate = pd.to_numeric(eur[quote], errors="coerce") / pd.to_numeric(eur[base], errors="coerce")
        rows.append(pd.DataFrame({"ticker": ticker, "date": eur["Date"], "price": rate, "source": "ECB"}))
    return pd.concat(rows, ignore_index=True).dropna()


def load_rbi_gsec_list():
    """RBI list of outstanding G-Secs: ISIN, coupon, issue date, maturity date."""
    path = fetch("https://rbi.org.in/Scripts/bs_viewcontent.aspx?Id=1956", RAW / "rbi_gsec_outstanding.html")
    text = html.unescape(re.sub(r"<[^>]+>", " ", path.read_text(errors="ignore")))
    text = re.sub(r"\s+", " ", text)
    rows = re.findall(r"(IN\w{10}) (\d+\.?\d*)% GS (\d{4}) (\d{1,2}-\w{3}-\d{4}) (\d{1,2}-\w{3}-\d{4})", text)
    df = pd.DataFrame(rows, columns=["isin", "coupon", "year", "issue_date", "maturity_date"])
    for col in ["issue_date", "maturity_date"]:
        df[col] = pd.to_datetime(df[col], format="%d-%b-%Y").dt.date.astype(str)
    return df.drop_duplicates("isin")


def load_nse_equity_list():
    """NSE list of listed equities: symbol and ISIN."""
    path = fetch("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", RAW / "nse_equity_list.csv")
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    return df.rename(columns={"SYMBOL": "ticker", "ISIN NUMBER": "isin"})[["ticker", "isin"]]


def save(prices, calendar):
    """Store prices and trading calendars in SQLite (data/prices.db)."""
    with sqlite3.connect(DB) as con:
        prices.to_sql("eod_prices", con, if_exists="replace", index=False)
        calendar.to_sql("calendar", con, if_exists="replace", index=False)
