"""Write the daily exception report (Excel) for the operations team to work through."""
import pandas as pd
from openpyxl.styles import Font

FIELDS = ["date", "ticker", "isin", "name", "asset_class", "check", "value", "threshold"]

SEVERITY = {
    "missing_price": "HIGH", "non_positive_price": "HIGH", "tolerance_breach": "HIGH",
    "stale_price": "MEDIUM", "cross_source_deviation": "MEDIUM", "yield_curve_outlier": "MEDIUM",
    "matured_instrument": "MEDIUM", "not_in_golden_source": "MEDIUM",
}  # every other check (reference data errors) is HIGH

GOLDEN_FIX = "Correct the record from the golden source (NSE equity list / RBI G-Sec list) and re-run."
ACTION = {
    "missing_price": "Check whether it traded; use an approved secondary or evaluated price, "
                     "or carry forward with sign-off; escalate if the instrument is held.",
    "non_positive_price": "Reject the price, reload from source and escalate to the data vendor.",
    "tolerance_breach": "Confirm the move against news, a corporate action or a second source "
                        "before releasing the price.",
    "stale_price": "Check trading activity; request a fresh quote or evaluated price; "
                   "escalate if stale for 5+ days.",
    "cross_source_deviation": "Compare the snapshot times of both sources; if the gap remains, "
                              "use the approved source and log the difference.",
    "yield_curve_outlier": "Check trade size and time (odd-lot or off-market trade); use an "
                           "evaluated price if the close is confirmed off-market.",
    "missing_mandatory_field": "Populate the field from the golden source before the instrument is priced.",
    "invalid_isin": GOLDEN_FIX, "isin_mismatch_vs_nse": GOLDEN_FIX,
    "maturity_mismatch_vs_rbi": GOLDEN_FIX, "coupon_mismatch_vs_rbi": GOLDEN_FIX,
    "duplicate_isin": "Merge or retire the duplicate record.",
    "duplicate_ticker": "Merge or retire the duplicate record.",
    "matured_instrument": "Mark the instrument inactive and stop pricing it.",
    "coupon_out_of_range": "Verify the coupon against the RBI list or offer document.",
    "invalid_currency": "Correct to a valid ISO 4217 currency code.",
    "invalid_day_count": "Set the market convention (G-Sec 30/360, T-bill ACT/365).",
    "not_in_golden_source": "Confirm the instrument exists; check for redemption or a new issue.",
}


def to_frame(rows, run_date):
    """Exception rows -> report table with severity, status and suggested action."""
    df = pd.DataFrame(rows, columns=FIELDS)
    df.insert(0, "run_date", str(run_date))
    df["severity"] = df["check"].map(SEVERITY).fillna("HIGH")
    df["status"] = "open"
    df["suggested_action"] = df["check"].map(ACTION).fillna("Investigate, then resolve or escalate.")
    return df


def write_report(path, today_rows, history_rows, run_date):
    """Sheets: Exceptions (today), Summary (today, by check and asset class), History (per day)."""
    today = to_frame(today_rows, run_date)
    history = pd.DataFrame(history_rows, columns=FIELDS)
    summary = today.pivot_table(index="check", columns="asset_class", values="ticker", aggfunc="count",
                                fill_value=0, margins=True, margins_name="Total") if len(today) else pd.DataFrame()
    per_day = history.pivot_table(index="date", columns="check", values="ticker", aggfunc="count",
                                  fill_value=0) if len(history) else pd.DataFrame()
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        today.to_excel(xw, sheet_name="Exceptions", index=False)
        summary.to_excel(xw, sheet_name="Summary")
        per_day.to_excel(xw, sheet_name="History")
        for ws in xw.book.worksheets:
            for cell in ws[1]:
                cell.font = Font(bold=True)
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(width + 2, 60)
    return today
