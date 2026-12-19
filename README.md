# Instrument Reference Data & End-of-Day Price Validation

A small version of the daily control a bank's pricing and reference data team runs before
prices are released to valuation, risk and client reporting. It covers 30 instruments
(Indian equities, government bonds, T-bills and FX pairs) and uses real, free market data.

Every run it:

1. checks the **reference (static) data** of each instrument against golden sources (NSE and RBI),
2. loads **end-of-day prices** from the exchange, a market data vendor and a central bank,
3. checks each price (missing, stale, out of tolerance, wrong against a second source, off the yield curve),
4. writes an **exception report** in Excel, with severity and a suggested action for each break.

## Why banks do this

A wrong ISIN, coupon or maturity date makes every price, yield and valuation built on it
wrong. A wrong price flows into fund NAVs, collateral calls, risk limits and client
statements. So pricing teams check reference data first, then prices, every day, within an
agreed time window, and investigate or escalate every exception before sign-off.

## Daily BAU flow

```mermaid
flowchart LR
    A[Reference master] --> B[Reference checks<br/>vs NSE and RBI]
    B --> C[Load EOD prices<br/>NSE, Yahoo, ECB]
    C --> D[Price checks]
    D --> E[Exception report]
    E --> F{Analyst review}
    F -->|explained| G[Resolve]
    F -->|not explained| H[Escalate]
    G --> I[Sign-off and release]
    H --> I
```

## Data sources (all free)

| Data | Source | Used for |
|---|---|---|
| Equity, G-Sec and T-bill closing prices, with ISINs | [NSE daily bhavcopy](https://www.nseindia.com/all-reports) | Primary price, NSE instruments |
| Listed equities: symbol and ISIN | [NSE equity list](https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv) | Golden source for equity ISINs |
| Outstanding G-Secs: ISIN, issue date, maturity | [RBI list of outstanding securities](https://rbi.org.in/Scripts/bs_viewcontent.aspx?Id=1956) | Golden source for bond static data |
| FX closing rates | Yahoo Finance via `yfinance` | Primary FX price |
| Euro reference rates | [ECB](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) | Independent second FX source |

Raw files are downloaded at run time and cached in `data/raw/` (not committed). No Bloomberg
or other licensed vendor data is used or stored here.

## Instrument universe (`data/reference_master.csv`)

| Asset class | Count | Examples | Key reference fields |
|---|---|---|---|
| EQUITY | 10 | Reliance, TCS, HDFC Bank, Infosys | ISIN, issuer, exchange |
| GSEC | 6 | 7.26% GS 2032, 7.54% GS 2036 | ISIN, coupon, maturity, 30/360 |
| TBILL | 4 | 91-day, 182-day and 364-day bills | ISIN, maturity, ACT/365 |
| FX | 10 | USD/INR, EUR/INR, JPY/INR, EUR/USD | currency pair (no ISIN) |

## The checks

**Reference data** (`src/ref_checks.py`)

| Check | Catches |
|---|---|
| `invalid_isin` | Wrong format or wrong ISO 6166 check digit (Luhn) |
| `missing_mandatory_field` | Blank field the asset class needs (e.g. maturity for a bond) |
| `duplicate_isin`, `duplicate_ticker` | The same instrument set up twice |
| `matured_instrument` | Maturity date already passed: stop pricing it |
| `coupon_out_of_range` | G-Sec coupon outside 0–20% |
| `invalid_currency`, `invalid_day_count` | Not an ISO 4217 code / not an allowed convention |
| `maturity_mismatch_vs_rbi`, `coupon_mismatch_vs_rbi` | Master disagrees with the RBI golden source |
| `isin_mismatch_vs_nse` | Equity ISIN disagrees with the NSE golden source |

**Prices** (`src/price_checks.py`)

| Check | Rule |
|---|---|
| `missing_price` | No close on a business day for that market |
| `non_positive_price` | Price is zero or negative |
| `stale_price` | Same price 3 business days in a row |
| `tolerance_breach` | Day-on-day move above: equity 10%, bonds 1.5%, FX 2% |
| `cross_source_deviation` | FX rate differs from the ECB-derived rate by more than 0.75% |
| `yield_curve_outlier` | Bond yield more than 50 bp from a curve fitted through the other bonds |

The yield-curve check converts each bond price into a yield (`src/bond_math.py`), fits
`yield = a + b·ln(maturity)` through all bonds, removes the worst bond if it is more than
50 bp away, refits and repeats. Comparing yields, not prices, keeps the test fair across
maturities: 0.5% of price is about 50 bp of yield on a 1-year bond but only about 7 bp on a
10-year bond.

## Calibrating the limits

The first run used textbook limits (FX 0.25%, curve 25 bp). On 60 days of real data they
flagged mostly noise, so I measured the data and set the limits from it:

- **FX cross-source:** Yahoo and the ECB take their rates hours apart (the ECB fixes at 14:15
  CET). For major pairs the median gap was about 0.2% and the 95th percentile about 0.5–0.8%,
  so 0.25% flagged 239 FX-days, mostly normal ones. At 0.75% the count falls to 29 and still
  includes the large breaks: Yahoo JPY/INR and EUR/INR gaps of up to 3.4%.
- **Yield curve:** NSE retail G-Sec closes scatter about ±30–50 bp around a smooth curve, so
  25 bp flagged about 40% of bond-days. At 50 bp the check still catches every off-market
  T-bill print.

In production the FX limit could be tightened by taking both sources at the same time, for
example the WM/Reuters 4pm London fix.

## Results: 60 trading days (22-Sep-2026 to 18-Dec-2026)

| | Count |
|---|---|
| Reference data exceptions vs NSE and RBI golden sources | 0 |
| Price exceptions across the window | 421 |
| Price exceptions on 18-Dec-2026 | 6 |

What the exceptions show:

1. **T-bills hardly trade on the NSE retail segment.** There was no close on 220 of 240
   T-bill-days. A pricing team would use an evaluated price (for example FBIL) instead.
2. **When they do trade, the price can be off-market.** On 18-Dec-2026 the 91-day bill closed
   at 98.77, a yield of 11.96% against a curve of about 6.1%. That is an odd-lot trade, not a
   valuation price.
3. **G-Sec exchange closes are noisy.** 90 G-Sec price-days (about 27%) sat more than 50 bp
   off the curve. Exchange last-trade prices for thinly traded bonds are not valuation-grade.
4. **A vendor feed can be wrong.** Yahoo JPY/INR broke the 2% daily limit 15 times, usually as
   a spike and reversal (−2.12% on 28-Sep, +3.15% the next day), and disagreed with the ECB
   cross rate 11 times. The ECB-derived JPY/INR never moved more than 1.2% in a day, which is
   why a second source matters.
5. **A breach is not always an error.** Reliance closed 11.6% higher on 2-Nov-2026 and held the
   new level in the following days. The analyst confirms such a move against news before
   approving the price, rather than rejecting it.

### Sample exception report: 18-Dec-2026

`output/exceptions_2026-12-18.xlsx` has three sheets: **Exceptions**, **Summary** (by check
and asset class) and **History** (exceptions per day across the window).

| Instrument | Check | Value | Limit | Severity |
|---|---|---|---|---|
| 7.38% GS 2027 | tolerance_breach | −3.42% vs 17-Dec | ±1.5% | HIGH |
| 364-day T-bill 02-Sep-2027 | tolerance_breach | −2.00% vs 04-Dec | ±1.5% | HIGH |
| 91-day T-bill 28-Jan-2027 | yield_curve_outlier | price 98.77: yield 11.96% vs curve 6.10% (+587 bp) | ±50 bp | MEDIUM |
| 364-day T-bill 02-Sep-2027 | yield_curve_outlier | price 92.71: yield 11.26% vs curve 6.36% (+490 bp) | ±50 bp | MEDIUM |
| 182-day T-bill 17-Jun-2027 | yield_curve_outlier | price 98.67: yield 2.76% vs curve 6.31% (−354 bp) | ±50 bp | MEDIUM |
| 364-day T-bill 16-Dec-2027 | yield_curve_outlier | price 96.80: yield 3.35% vs curve 6.41% (−305 bp) | ±50 bp | MEDIUM |

Each row also carries a status (open, resolved or escalated) and a suggested action, for
example: *"Check trade size and time (odd-lot or off-market trade); use an evaluated price if
the close is confirmed off-market."*

## Worked example: 7.26% GS 2032

`python -m src.bond_math` prices the bond from its NSE close on 18-Dec-2026:

```
Trade date            2026-12-18
Settlement (T+1)      2026-12-21
Last / next coupon    2026-08-22 / 2027-02-22  (12 coupons left)
Days accrued (30/360) 119
Accrued interest      2.3998
Clean price           102.7500
Dirty price           105.1498
Yield to maturity     6.6667%
Check: price from YTM 102.7500
```

- **Coupon:** 7.26% a year, paid as 3.63 every six months on 22-Feb and 22-Aug.
- **Accrued interest:** 3.63 × 119 / 180 = 2.3998. The buyer pays the seller the coupon earned
  since 22-Aug.
- **Dirty price** = clean price + accrued interest = 102.75 + 2.3998 = 105.1498. This is the
  amount actually paid.
- **Yield to maturity:** the rate that discounts all remaining cash flows back to the dirty
  price. The code finds it by bisection, then reprices the bond from it as a check.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py                    # latest trading day, 60 days of history
python run.py --date 2026-12-18  # rerun a past day
pytest                           # 34 tests
```

## Project structure

```
data/reference_master.csv   30 instruments (the master)
src/ref_checks.py           reference data checks, ISIN check digit, golden-source match
src/load_prices.py          downloads and caching, SQLite storage (data/prices.db)
src/bond_math.py            30/360, accrued interest, clean/dirty price, YTM, T-bill yield
src/price_checks.py         price checks and yield-curve fit
src/report.py               Excel exception report
run.py                      the daily run
tests/                      34 pytest tests; fixtures/ holds deliberately broken TEST DATA
```

## What a production version would add

- Evaluated bond prices (FBIL, or a vendor such as Bloomberg BVAL / Refinitiv) instead of exchange last trades
- Exchange holiday calendars for settlement dates and missing-price checks
- A corporate actions feed, so splits and bonuses are not flagged as price breaks
- Same-time FX snapshots for a tighter cross-source limit
- An audit trail of who resolved or escalated each exception, and when

## Key concepts used

- **ISIN** (ISO 6166): 12-character identifier. Country code, 9-character national code,
  check digit. Indian G-Secs start `IN002`, equities `INE`.
- **Clean vs dirty price:** bonds are quoted clean; the buyer pays clean plus accrued interest.
- **Day count:** G-Secs use 30/360 (every month is 30 days); T-bill yields use actual/365.
- **Yield to maturity:** price and yield move in opposite directions; longer bonds move more
  for the same yield change (duration).
- **T-bills:** zero-coupon, issued at a discount, repaid at 100.
  Yield = (100 − price) / price × 365 / days to maturity.
- **FX cross rates:** with every rate quoted against the euro, USD/INR = (EUR/INR) / (EUR/USD).
