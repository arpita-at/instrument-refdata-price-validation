# Self-check questions

Two questions per part of the project. Try each one before opening the answer.

## 1. Reference master

**Q1. Why does the master store ISINs as text and not as numbers?**
<details><summary>Answer</summary>
ISINs contain letters, and some identifiers have leading zeros. Read as a number, a value
would lose characters or fail to load. `load_master` reads every column as text.
</details>

**Q2. FX pairs have no ISIN. How is each instrument identified?**
<details><summary>Answer</summary>
By `ticker`, which is unique for all 30 rows (for example `USDINR=X`). The ISIN is a
reference attribute that equities and bonds must have, but it is not the key.
</details>

## 2. Reference data checks

**Q1. How is an ISIN check digit calculated?**
<details><summary>Answer</summary>
Letters become numbers (A=10 ... Z=35). Then, from the right, every second digit is doubled,
all digits are added up, and the check digit is the number that brings the total to the next
multiple of 10 (the Luhn rule).
</details>

**Q2. What is a golden source, and which ones does this project use?**
<details><summary>Answer</summary>
The single trusted source a record is checked against. Here: the NSE equity list for equity
ISINs, and the RBI list of outstanding securities for G-Sec coupons and maturity dates.
</details>

## 3. Price loading

**Q1. Why do T-bills show so many missing prices?**
<details><summary>Answer</summary>
The bhavcopy only has rows for securities that traded that day. T-bills rarely trade on the
NSE retail segment, so most days have no close at all.
</details>

**Q2. How is USD/INR built from ECB data?**
<details><summary>Answer</summary>
The ECB quotes every currency against the euro. USD/INR = (EUR/INR) / (EUR/USD). This is a
cross rate.
</details>

## 4. Price checks

**Q1. Why compare bond yields to a curve instead of comparing prices?**
<details><summary>Answer</summary>
The same price error means very different yield errors at different maturities: 0.5% of
price is about 50 bp on a 1-year bond but about 7 bp on a 10-year bond. Yields put all
bonds on one scale.
</details>

**Q2. The cross-source limit started at 0.25% and moved to 0.75%. Why?**
<details><summary>Answer</summary>
Yahoo and the ECB take their rates hours apart, so normal market movement left a median gap
of about 0.2%. At 0.25% the check flagged normal days. The limit was set from the measured
distribution (95th percentile about 0.5–0.8%), so it still catches the real breaks of 2–3%.
</details>

## 5. Bond maths

**Q1. What is the difference between the clean and dirty price?**
<details><summary>Answer</summary>
The clean price is the quoted price. The dirty price is what the buyer pays: clean price plus
accrued interest, the coupon earned since the last payment date.
</details>

**Q2. For 7.26% GS 2032 settling on 21-Dec-2026, why are there 119 days of accrued interest?**
<details><summary>Answer</summary>
The last coupon was 22-Aug-2026. Under 30/360, Aug→Dec is 4 months × 30 = 120 days, minus 1
because the 21st is a day before the 22nd: 119. Accrued = 3.63 × 119/180 = 2.3998.
</details>

## 6. Exception report

**Q1. A HIGH tolerance breach on Reliance shows +11.6%. What do you do?**
<details><summary>Answer</summary>
Check news, corporate actions and a second source. On 2-Nov-2026 the new level held in the
following days, so the move was real: approve the price and mark the exception resolved,
with the reason.
</details>

**Q2. When do you escalate rather than resolve?**
<details><summary>Answer</summary>
When the break cannot be explained within the agreed time window, when the instrument is held
and has no approved price, or when the source itself is wrong and needs the vendor to fix it.
</details>

## 7. Tests

**Q1. Why do the tests use a fixture of deliberately broken records?**
<details><summary>Answer</summary>
Each broken row proves one check fires. The clean control row proves the checks do not flag
good data.
</details>

**Q2. What does `test_real_master_is_clean` protect against?**
<details><summary>Answer</summary>
Typos in the real master. Every ISIN must pass its check digit, every field must be filled
and every value valid. A bad edit to the CSV fails the test.
</details>
