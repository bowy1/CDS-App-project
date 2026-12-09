# CDS App

MSF 8615 Derivatives, Villanova University · Team: Bo Wu, Ben Hennig, Aryan Rath

**Live app:** [https://cds-proj.streamlit.app/](https://cds-proj.streamlit.app/)

## The question
What default risk is the CDS market pricing in? Given a term structure of CDS spreads and a
recovery rate, the app backs out the implied hazard-rate curve and survival probabilities, and
compares an exact piecewise-constant bootstrap with a smooth Nelson-Siegel curve.

## Inputs and outputs
- **Inputs:** CDS spreads in bp for 1, 3, 5, 7 and 10 years (typed in, or one of three hypothetical
  presets); recovery rate R (0-80%, default 40%); flat continuously compounded risk-free rate r
  (0-8%, default 4%). In **Compare companies vs. universe** mode: a peer universe of Capital IQ
  Pro CDS exports (CSV, one company per file, one company per row, or one row per company per
  date; for example every S&P 100 constituent with CDS quotes), all read automatically from
  `data/licensed/` (the same company in several files is combined into one history); a quote
  date; mean or median as the average; a searchable main company; and up to 9 optional peer
  companies. The main company and peer selection are retained when switching modes in the same
  session.
- **Outputs:** 5Y survival probability and 10Y cumulative default probability (bootstrap);
  Nelson-Siegel fit RMSE in bp; curve shape (upward, inverted, flat); charts of the hazard rate
  λ(t) (bootstrap staircase, Nelson-Siegel curve, credit-triangle points) and survival Q(t);
  a table by maturity, downloadable as CSV; a warning when the bootstrap needs a negative λ.
  All probabilities are risk-neutral. Compare mode adds: a focus company's 5Y spread, 10Y default
  probability, 5Y expected loss and 5Y RPV01 against the universe average, and its risk
  percentile; hazard-rate and survival curves for every company with the average curve and the
  compared companies highlighted; for any metric, a bar chart of the compared companies against
  the average and the distribution across the whole universe; a comparison table with mean and
  median rows (CSV download, plus all companies); and the full single-curve detail for the focus
  company.

## Data
The three preset curves in `cds_model.PRESETS` are **hypothetical scenarios** chosen to illustrate
typical shapes, not observed quotes, and the app labels them as such on screen. The 40% recovery
and 4% flat rate are assumptions the user can change.

Observed CDS curves come from **S&P Capital IQ Pro**. They are licensed and included in
`data/licensed/` with the instructor's written permission for educational use. The team confirmed
on 2026-12-05 that this permission covers public hosting and data-derived downloads; the original
permission is recorded as a Course/LMS document dated 2026-11-30 in
[`data/licensed/README.md`](data/licensed/README.md). Every page shows an educational-use notice;
Compare mode adds the licensing and quote-convention notices, and CSV downloads are labelled for
educational use only. The data-source list shows each company's available contract, quote type,
and quote date; missing source fields are identified explicitly.
Capital IQ "Conventional Spread" quotes are converted from upfront prices (100 bp running coupon)
with a flat hazard curve and 40% recovery; the app treats them as par spreads.
All seven files the app reads state the same contract and quote type (Sr. Unsecured USD XR14,
Conventional Spread Mid), so the app shows no quote-convention warning for them; it still warns
if a file leaves these terms out or uses a different contract. Three curves on other conventions
are kept in `data/licensed/extra/`, which the app does not read. The history file gives monthly
quotes from 10/31/2023, so both the 12-month and the 3-year lookbacks are filled.
`tests/fixtures/synthetic_capiq-layout_cds.csv` copies the export layout with made-up numbers.

| File in `data/` | Source | Date and time saved | Terms of use: can it be public? |
|---|---|---|---|
| `licensed/capiq_sp100-cds_2025-12-06.csv`, `licensed/capiq_sp100-cds_2026-06-06.csv`, `licensed/capiq_sp100-cds_2026-12-06.csv` | S&P Capital IQ Pro, CDS Curves chart (Display: Conv Spread Mid): Sr. Unsecured USD XR14, Conventional Spread Mid (bp) at 1Y, 3Y, 5Y, 7Y, 10Y for the 89 S&P 100 companies with quotes, one file per quote date (12/06/2025, 06/06/2026, 12/06/2026). Coupon 500 bp for AMD, GM, MA, NFLX and UBER, 100 bp otherwise; recovery 40%. All three dates are weekends (Sat, Sat, Sun); Capital IQ fills calendar days with the previous business day's close, so these are the Friday marks (the CDS page's '12/6/2026' is the 12/4 close; confirmed in Capital IQ, 2026-12-08). **Edited after export (team decision 2026-12-08), to match the history export:** the MRK row in each file holds the history file's MRK values (as pulled, the snapshots had different MRK quotes, e.g. 5Y 15.01 vs 29.49 bp on 12/06/2025), and the BLK rows were removed from the 12/06/2025 and 06/06/2026 files (the history has no BLK quote on those dates), so those two files list 88 companies. Checked 2026-12-08: no blanks, duplicates or inverted curves; every curve bootstraps on every date. Known oddities, kept in the universe: CRM's 5Y, 7Y and 10Y quotes sit at about 120 bp on 06/06 and 12/06/2026 (a flat end that looks like a cap or fill); INTU's quotes barely change across the three dates (5Y: 61.50, 61.47, 61.49 bp), so they may be stale. | Pulled 2026-12-07 | Yes, with the instructor's written permission: educational use only |
| `licensed/capiq_ai-highrisk-cds_2025-12-06.csv`, `licensed/capiq_ai-highrisk-cds_2026-06-06.csv`, `licensed/capiq_ai-highrisk-cds_2026-12-06.csv` | Same source, contract and dates: CoreWeave (CRWV, coupon 500 bp) and Lumen Technologies (LUMN, coupon 100 bp), high-risk AI-infrastructure names that are not S&P 100 members, added to the universe on purpose (91 companies in all). | Pulled 2026-12-07 | Yes, with the instructor's written permission: educational use only |
| `licensed/capiq_sp100-cds-history_2026-12-06.csv` | S&P Capital IQ Pro, same contract and quote type (stated in the file's Source line): one row per company per date for the same 91 companies, on the 41 dates of the FRED file (month-ends 10/31/2023 to 10/31/2026, plus 11/19/2026 and the three snapshot dates). Weekend dates (15 of the 41, 1,365 cells) carry the previous business day's close: confirmed in Capital IQ on 2026-12-08, where 1,337 cells equal Capital IQ's calendar-day value and the other 28 (10/31/2026 for 28 names, which have no calendar-day row) use the 10/30 close; no weekend value disagreed. Checked 2026-12-08: 3,731 rows, no duplicates, coupons as in the snapshots. As pulled, it agreed exactly with the three snapshot files on 268 of 273 company-dates; the exceptions, MRK on all three dates and BLK on the two older dates, were resolved in favour of this file (see the snapshot row). **MRK looks like a held (stale) mark from mid-2024 to 08/2026:** Capital IQ's daily 5Y stays within 29.0-32.9 bp and moves about 0.01 bp a day, while pharma peers' month-end 5Y range widely (e.g. PFE 27.6-48.2, ABBV 24.4-58.6 bp); it moves again from 09/2026. A separate Merck curve in Capital IQ (MKCINC-MSDC) moves like its peers but is a different reference entity, so it is not substituted (checked 2026-12-08). Blanks: BLK before 11/19/2026 (one 5Y quote on 10/31/2026), CRWV before 05/2025, LUMN's 5Y-10Y in 2023-2024, MA on 03/31/2025. Oddities kept as exported: INTU unchanged for 19 dates (01/2025-06/2026) and CRM's ~120 bp flat 5Y-10Y since 04/2026; one-month jumps that may be contract changes (AMT 5Y 130.7 to 55.5 bp on 12/06/2025; MMM 49.5 to 23.1 bp on 10/31/2025; AVGO and COF in 03/2024); LUMN above 2,000 bp until 08/2024, and its 07/31/2024 curve (5Y 15,097 bp) cannot be fitted; the app leaves that date (and the 9 incomplete ones) out of LUMN's history and lists them. | Pulled 2026-12-07 | Yes, with the instructor's written permission: educational use only |
| `licensed/extra/` (3 files, **not read by the app**) | Same source; each curve breaks the universe's convention, so it is kept out: Linde (an S&P 100 member) is quoted only on EUR MM14; SoftBank on JPY CR14, with 35% recovery; T-Mobile's USD XR14 quotes stop on 09/16/2025. See [`data/licensed/extra/README.md`](data/licensed/extra/README.md). | Read 2026-12-07 | Yes, with the instructor's written permission: educational use only |
| `team_stale-quote-flags_2026-12-08.csv` | The team's own judgment, **not Capital IQ data**: one row per window in which a company's quotes look like a held (stale) mark rather than a traded market (Ticker, From, To, Reason, Checked). INTU 12/31/2024-12/06/2026; MRK 10/31/2023-02/29/2024 (suspected: 5Y stayed within 27.308-27.781 bp across five month-ends) and 06/30/2024-08/31/2026; CRM 04/30/2026-12/06/2026 (whole curve: its 1Y and 3Y are held too). Based on the history month-ends and Capital IQ's daily 5Y data, checked 2026-12-08. | 2026-12-08 | Yes: team notes (quotes a few licensed values, educational use) |
| `fred_treasury-yields-quotedates_2026-12-06.csv` | FRED (Federal Reserve Bank of St. Louis): constant-maturity Treasury yields DGS1, DGS3, DGS5, DGS7, DGS10, **in percent** (bond-equivalent, semiannual compounding), on 41 dates: the three CDS quote dates plus the 38 dates of the earlier month-end file (10/31/2023 to 11/19/2026), which it replaces; all 190 values on those 38 dates are identical to that file (checked 2026-12-08). When a date is not a business day, the value is from the last business day before it. | [team: date saved] | Yes: FRED data is public |

- Save market data as dated files, for example `cboe_spx-options_2026-10-20.csv`, and show the date
  on screen.
- Licensed data (Bloomberg, FactSet, Risk.net, WRDS, ...) does not go into a public repository or
  into AI tools without permission. The Capital IQ files above are the exception: committed with
  the instructor's written permission, for educational use only (see `data/licensed/README.md`).
- Hypothetical inputs and stress scenarios are fine. Label them as such.
- **Public outputs and downloads checked (2026-12-09, headless browser, AI-assisted):** every page
  shows the educational-use notice; Compare mode labels the data as licensed and the stale-quote
  flags as a team judgment; each download button carries the educational-use label; the four
  downloads contain only the displayed results (single-curve table: 5 maturities; comparison:
  main company, peers and 2 average rows with the quote-flag column; all 91 companies; history
  table). The app uses no secrets or credentials, and none are in the repository. A test (`test_data.py`)
  fails if a CSV in `data/` is not documented in the table above, if a licensed file's terms do
  not say "educational use only", or if a licensed folder lacks its permission notice. The live
  app was opened in a headless browser on 2026-12-09: public, no sign-in, educational notice shown.

## Method
All formulas are in `cds_model.py`; the app's "How the model works" panel shows them. The team
still needs to add its textbook citation for CDS valuation and hazard rates.

- **Survival:** Q(t) = exp(−∫λ(s)ds). Quarterly grid, dt = 0.25 years, out to 10 years.
- **Premium leg** (per 1 of spread): Σ dt·D(tᵢ)·Q(tᵢ) + ½·dt·D(tᵢ − dt/2)·[Q(tᵢ₋₁) − Q(tᵢ)]. The
  second term is accrued premium, assuming default happens mid-quarter.
- **Protection leg:** (1 − R)·Σ D(tᵢ − dt/2)·[Q(tᵢ₋₁) − Q(tᵢ)], with D(t) = e^(−rt).
- **Fair spread** = protection leg / premium leg.
- **Bootstrap:** one flat λ on each of 0-1, 1-3, 3-5, 5-7 and 7-10 years, solved shortest first
  with earlier values locked in (`scipy.optimize.brentq`). If even λ = 0 gives a spread above
  the quote, λ is floored at 0 and the app warns that the quote is not repriced.
- **Nelson-Siegel:** λ(t) = β₀ + β₁f₁ + β₂(f₁ − e^(−t/τ)), f₁ = (1 − e^(−t/τ))/(t/τ). The four
  parameters minimise the sum of squared spread errors in bp (Nelder-Mead from 8 starting
  points), with penalties keeping λ ≥ 0 every 0.01 years from 0 to 10 (a quarterly check let the
  curve dip to about −0.05%/yr between grid points for 12 of 91 S&P 100 names) and 0.1 ≤ τ ≤ 30.
  Each quarter's integral of
  λ uses Simpson's rule.
- **Credit triangle:** λ ≈ S/(1 − R), a rough average hazard rate used as a cross-check.
- **Comparison metrics** (per company, from its bootstrap): average λ to T = −ln Q(T)/T;
  5Y and 10Y survival and default probability; 5Y expected loss = (1 − R) × PD(5Y), per 1 of
  notional, undiscounted; 5Y RPV01 = the premium leg per 1 of spread (risky annuity, in years;
  × notional × 0.0001 = value of 1 bp); curve slope = 10Y − 1Y spread.
- **Average:** the mean (or median) of each number across all companies in the universe. The
  average hazard curve is the mean of each interval's λ; the average survival curve is the mean
  of the companies' Q(t) at each date. Risk percentile = share of companies with a 10Y default
  probability at or below the company's.
- **Default probability over time:** each quote date's curve is bootstrapped on its own. NTM
  (next twelve months) default probability = 1 − Q(1Y); 3-year = 1 − Q(3Y), both risk-neutral.
  LTM and 3 years back: change = value on the as-of date minus the value on the quote date
  closest to 12 (36) calendar months earlier, within 45 days; high, low and simple average over
  every quote date from that date to the as-of date. By default each past date uses its own
  flat r: the 5-year Treasury yield on that date (FRED DGS5, last business day on or before),
  converted from a semiannual bond yield y to continuous compounding, r = 2·ln(1 + y/2). The
  same choice (sidebar, "Risk-free rate") applies to the whole Compare page: the universe table
  and the focus company's detail use the 5Y yield of each company's quote date, so one curve
  never gets two rates on one page. The user can switch to the slider's single flat r. On the
  MSFT, ORCL and KO history the choice moves NTM and 3Y default probabilities by at most
  0.015 pp; MSFT's 10Y default probability on 11/19/2026 is 12.49% at r = 4.80% vs. 12.37% at 4%.
- **Companies that cannot be fitted:** at a high recovery rate a very wide curve (e.g. CRWV at
  R ≥ 60%) needs a hazard rate above the model's limit. Such a company is left out of the
  universe with a warning naming it and the reason; averages and percentiles use the rest.
  If the excluded company is the selected main company, a notice in its place names it and the
  reason (e.g. CRWV at R = 80%: its 1,365 bp 7Y quote cannot be fitted; lower R to include it),
  and the page carries on with the other selected companies.
  In the history the same rule applies per quote date: a date whose curve is incomplete (a
  missing 1Y-10Y tenor) or cannot be fitted is left out, and the page lists those dates under
  "Quote dates left out of the history"; the company keeps its other dates (e.g. LUMN, whose
  07/31/2024 curve cannot be fitted at R = 40%).
- **Stale-quote flags (team judgment, decision 2026-12-08):** `data/team_stale-quote-flags_*.csv`
  lists windows in which a company's quotes look like a held mark (INTU, MRK, CRM). In the
  history those dates are left out like unfittable ones, and a company whose newest quotes are
  flagged is measured up to its last unflagged date (INTU: 11/30/2024; CRM: 03/31/2026), which
  the page states. Flagged companies stay in the universe averages as quoted, marked "⚠ stale
  (team flag)" in the comparison table, with a warning on the focus company and a caption that
  labels the flags as a judgment, not Capital IQ data.
- **Combining files:** the same ticker in several files becomes one curve with all quote dates;
  where two files quote the same date and differ by more than 0.01 bp, the first file (by file
  name) is kept and the app shows a warning.
- **Assumptions:** flat risk-free rate; fixed recovery paid at default; default independent of
  rates; quoted spread is the par spread (no upfront or standard coupon); no counterparty risk.

## Tests
Run `pytest`. The prototype-derived values below were supplied by the team, but the cited prompt
and prototype are not tracked; retain them as regression targets, not independent evidence.
Independent checks include hand algebra, identities, dated data facts, and alternate calculations.

**What each independent check establishes, and what it does not.**

| Check (test file) | Kind of reference | Establishes | Does not establish |
|---|---|---|---|
| QuantLib cross-check (`test_quantlib_crosscheck.py`) | Another method: an independent pricing library | The app's CDS pricer and bootstrap compute the model correctly (1e-7 bp), under conventions both sides share, on synthetic flat-hazard inputs | Anything about KO's or any Capital IQ quote; agreement with ISDA standard-model conventions (IMM dates, 100 bp coupons, upfronts); market prices |
| Bootstrap reprices every observed quote (`test_model.py`, `test_licensed_data.py`) | Identity | Each fitted curve returns its own inputs: all 273 observed company-date curves within 0.01 bp, no λ floored | That 40% recovery, the flat rate or the par-spread treatment are right |
| Credit triangle λ ≈ s / (1 − R) (on the charts; hand checks in `AI_LOG.md`) | Another method (an approximation) | The bootstrapped λ has the right size (KO: 0.193% vs 0.192%) | Exact values; it ignores discounting and the shape of the curve |
| Limits and directions (`test_model.py`, `test_app.py`) | Identity / limit | Flat curve: Q(3) = Q(1)³; zero spreads give 100% survival; default probability rises with R | Correct levels for real data |
| Two exports agree; FRED re-download; rows read as in the files (`test_licensed_data.py`, `test_data.py`) | The data itself | Files are read correctly and agree with each other on shared dates | That Capital IQ's marks reflect trading (see the stale-quote flags) |
| Stale-quote windows still match the data (`test_licensed_data.py`) | The data itself | Each team flag still describes a held mark in the current files | That the market was not trading; the flags are a judgment |
| Team-supplied IG targets (`test_model.py`) | Regression (source unavailable) | Behaviour has not changed | Independent correctness |

**No market benchmark yet.** No test compares the app's default probabilities with a published,
independently computed figure for the same company and date. That needs a source the instructor
approves, for example an implied default probability that Capital IQ itself reports for KO, with
its date and method [team: check whether such a figure is available]. Values are never taken from
memory.
- `tests/test_pricing.py`: Black-Scholes prices match Hull's Chapter 15 example; put-call parity
  holds. (Template example; the CDS app does not use `pricing.py`.)
- `tests/test_model.py`:
  - **Team-supplied regression targets (not independently traceable):** at R = 40%, r = 4%, the bootstrap reprices all
    three presets within 0.01 bp; IG λ = 0.995%, 1.634%, 2.546%, 2.853%, 3.138% (±0.005 pp); 5Y
    survival IG 0.9107, HY 0.6958, Distressed 0.5414 (±0.0005); Nelson-Siegel RMSE < 5 bp; credit
    triangle within 10% of the 1Y λ.
  - **Hand algebra:** with a flat λ every term in both legs is proportional to e^(−(r+λ)tᵢ), so
    the fair spread has a closed form, s = (1−R)·a·x / (dt·(1 + ½·a·x)) with a = e^(r·dt/2) and
    x = e^(λ·dt) − 1. The code matches it at every maturity (15 combinations of λ and r), and a
    hand-worked example gives 120.60 bp for λ = 2%. A flat 150 bp curve bootstraps to the λ
    obtained by inverting that formula.
  - **Identities and edge cases:** Q(0) = 1 and Q falls over time; Nelson-Siegel limits at t = 0
    and t → ∞; Simpson's rule is exact for a constant λ; higher recovery gives higher λ; a steep
    inversion is floored at 0 and flagged; zero spreads give λ = 0; negative, missing or
    unreachable spreads and R outside [0, 1) raise errors.
- `tests/test_data.py`: the Capital IQ file reader and the comparison table.
  - **The data itself:** parsed header fields, dates, tenors (3M = 0.25 years) and spreads equal
    the synthetic fixture file's contents; blank cells, missing tenors, unknown dates, wrong date
    formats, text or negative spreads and non-CDS files give clear errors.
  - **Regression chain (team targets, not independently traceable):** the fixture's 11/19 and
    8/19 columns equal the Investment-grade and Distressed presets, so file → parser → bootstrap
    reproduces the supplied 5Y survival targets (0.9107, 0.5414).
  - **Another route:** every row of the comparison table equals a stand-alone bootstrap of that
    curve; at most 10 companies are accepted.
  - The one-company-per-row layout is tested the same way with
    `tests/fixtures/synthetic_capiq-table_cds_2026-11-19.csv` (made-up numbers).
  - The history layout (one row per company per date) is tested the same way with
    `tests/fixtures/synthetic_capiq-history_cds_2026-11-19.csv` (made-up numbers; its 11/19 rows
    equal the IG and Distressed presets, so 5Y survival must be 0.9107 and 0.5414).
  - **Licensed files** (`tests/test_licensed_data.py`, skipped without the licensed files): see
    below.
  - A history file with a comma-separated Source line takes its contract and quote type from that
    line, so it raises no quote-convention warning; without one, the terms stay unknown and the
    warning appears (made-up rows).
  - **Treasury file** (`data/fred_treasury-yields-quotedates_2026-12-06.csv`, public): the data
    itself (41 dates, 5 tenors, values as in the file, a row for each weekend CDS quote date); the rate on a date is the last FRED
    date on or before it, at most 7 days earlier; bad headers or values give clear errors.
- Universe with a company that cannot be fitted (`tests/test_data.py`): it is left out with its
  reason and the other rows equal the table without it (another route); a rate per company
  gives the same rows as each company alone at its rate (another route).
- Nelson-Siegel λ(t) ≥ 0 checked every 0.001 years for the presets and a made-up curve that
  dipped below 0 under the old quarterly check (limit: a hazard rate cannot be negative).
- Rate conversion (`tests/test_model.py`): 4% semiannual gives 2·ln(1.02) = 0.0396053 (hand
  calculation); exp(r/2) = 1 + y/2 for five yields (identity); a history with a rate per date
  equals a stand-alone history at each date's rate (another route).
- New metrics (`tests/test_model.py`): RPV01 equals T when λ = 0 and r = 0 (hand calculation)
  and matches a geometric-series closed form for flat λ (hand algebra); spread × RPV01 equals an
  independently recomputed protection leg (identity); average λ to 5Y and 10Y equals the
  time-weighted average of the interval λs; expected loss, mean/median and percentile ranks
  match hand-worked values; a 100-company universe runs.
- Default probability over time (`tests/test_model.py`): NTM and 3Y default probability for
  the IG preset use team-supplied λ targets (source unavailable; derived survival is hand-checked:
  1 − e^(−0.00995) and 1 − e^(−(0.00995 + 2 × 0.01634))); a flat curve gives Q(3) = Q(1)³
  (identity); each date equals a stand-alone
  bootstrap (another route). Lookbacks on a month-numbered series give hand-checkable change,
  high, low and average; the closest date is picked for a mid-month as-of date; too little
  history gives blanks. A date that cannot be fitted is left out with its reason and the kept
  rows equal the history of the fittable dates alone (another route); no fittable date, no
  dates or a missing rate raise an error.
- Stale-quote flags (`tests/test_data.py`): made-up rows are read with both window ends included;
  a missing column, blank ticker or reason, bad date, From after To or overlapping windows give
  clear errors.
- Combining files (`tests/test_data.py`): dates from two files are joined; NYSE:KO and KO are
  the same company; a missing tenor is filled from the other file; a disagreement over 0.01 bp
  keeps the first file and is reported.
- `tests/test_app.py`: Streamlit AppTest verifies company and peer selections persist across modes,
  that the current files (which all state their contract) produce no quote-convention warning,
  and that a company with history back to 2023 gets both 12-month and 3-year history numbers;
  LUMN keeps its history, with its 9 incomplete dates and the unfittable 07/31/2024 listed as
  left out; INTU is marked as flagged in the caption, the table and its focus warning (the
  average rows are not), its 27 flagged dates are listed as left out, and its history is
  measured as of 11/30/2024. Every time axis stays within the data: the 0-10Y charts end at 10 years
  (single mode adds 0.2 years so the 10Y marker shows) and the history's date axis ends on the
  last quote date, on both horizons; end-of-line labels sit in the margin and used to stretch
  the axes to an "11" years tick and a "Jan 2027" tick with no data.
- `tests/test_licensed_data.py`: runs only where the six universe files exist. The data itself:
  the S&P 100 exports have 89 companies on 12/06/2026 and the same less BLK (88) on the two older
  dates, with 500 bp coupons only for AMD, GM, MA, NFLX and UBER; combined with CRWV and LUMN that
  is 91 companies, each on all three dates except BLK (12/06/2026 only), with no conflicts and
  no quote-convention warning; four rows (AAPL, KO, ORCL, CRWV) read exactly as in
  the raw files; the `extra/` curves name a different contract or older dates, and the app does
  not read that folder. The history file has the 91 companies on exactly the 41 FRED dates; on the
  three snapshot dates it equals the snapshot files (another export of the same data); this holds
  as exported for every company except MRK and BLK, whose snapshot rows were edited to match. Identity: for all 91 companies on all three dates, at that date's 5Y
  Treasury rate, the bootstrap reprices every observed quote within 0.01 bp with no λ floored.
  The earlier check against the AI-capex file's same-model results block was removed with that
  file on 2026-12-08. Each stale-quote flag still matches the history: INTU identical to 0.001 bp
  on its 15 dates from 01/2025 to 02/2026 (14 month-ends plus 12/06/2025), CRM's 3Y within
  0.05 bp of 70.55 and 5Y-10Y within 0.1 bp of 120 since 04/2026, MRK's 5Y within
  27.30-27.80 bp from 10/2023 to 02/2024 and 29.0-30.3 bp from 06/2024 to 08/2026.
  - **What the tests cannot establish:** No test compares against observed market prices or a
    commercial CDS pricer; the missing prototype prevents tracing the team-supplied targets.
- `tests/test_quantlib_crosscheck.py`: a test-only QuantLib 1.44 cross-check is the independent
  implementation used to verify the app's CDS pricing math. For the synthetic flat-hazard case
  λ = 0.02/year, R = 0.40, and r = 0.04/year, QuantLib's midpoint CDS engine is given matched
  90-day ACT/360 premium periods, a continuously compounded flat 4% discount curve, and a flat
  hazard rate. It compares all maturity fair spreads (1Y, 3Y, 5Y, 7Y, 10Y) with
  `fair_spreads()` using an absolute tolerance of 1e-7 bp. The test then bootstraps those
  QuantLib spreads and checks that every fitted hazard rate is 0.02/year to 1e-10/year and the
  quarterly survival path is correct to an absolute tolerance of 1e-12. These checks validate
  matched-convention pricing, hazard bootstrapping, and survival calculation; they do not validate
  Capital IQ observations, market convention differences, or real-market CDS prices.

GitHub Actions installs `requirements-test.txt` (the app requirements plus the pinned QuantLib test
dependency) and runs `pytest -q` on every push and pull request. The deployed app uses
`requirements.txt` and does not depend on QuantLib. The agent skill in
`.agents/skills/check-the-numbers/` tells coding agents how to add checks like these.
On 2026-12-08, the local full suite passed with 179 tests, including the QuantLib cross-check.

**Reproducible results.** Every push runs the suite on GitHub Actions
([all runs](https://github.com/bowy1/CDS-App-project/actions/workflows/tests.yml)); for example the
run for commit `3da0d97` passed on 2026-12-09
([run 48214595489](https://github.com/bowy1/CDS-App-project/actions/runs/48214595489)). On
2026-12-09 the local full suite passed with 184 tests.

**Tolerances and why they are that size.**
- 1e-7 bp against QuantLib: both sides use the same conventions, so only floating-point rounding
  can differ.
- 0.01 bp for "the bootstrap reprices the quote": the root-finder stops well inside this, and it
  is far below the 0.1 bp the app displays and any real bid-ask spread.
- 1e-9 bp when reading files: parsing must reproduce the file's digits exactly.
- 0.0005 (0.05 percentage points) on displayed probabilities: the app shows them to 0.1%, so
  half a display step is the most rounding can explain.
- 0.001 bp (INTU), 0.05 bp (CRM 3Y) and 0.1 bp (CRM 5Y-10Y) for the stale-quote windows: smaller
  than an ordinary month-to-month move, so a quote inside them is "not moving".

**Boundary and invalid inputs** (`tests/test_app.py`): recovery at 0%, 40% and 80% (10Y default
probability must rise with R, the direction λ ≈ s / (1 − R) implies), the rate slider at 0% and
8%, all spreads at 0 bp (100% survival, 0% default: the zero-hazard limit) and at the 20,000 bp
input maximum (0% survival, no crash); at R = 80% Compare mode leaves CRWV and LUMN out with a
warning and keeps the other 89 companies; the educational notice is shown with balanced
formatting; a main company that drops out (CRWV at R = 80%, or BLK on 2026-06-06 with no quote) gets
its own notice with the reason, while a fitted one (KO at R = 80%, CRWV at R = 40%) keeps its
section. A negative spread is refused by the input box in the browser (AppTest bypasses that
check, so it is covered by the browser check below).

**Browser check (2026-12-09, AI-assisted, not part of CI).** Every interactive element was driven
in headless Chromium: 46 checks covering presets, spread inputs and their range limits, both
sliders, the main-company and peer pickers (including the 9-peer limit), universe name, average,
risk-free-rate source, quote date, horizon, metric, all downloads, expanders, chart hover and help
tooltips. All 46 passed with no browser console errors (see `AI_LOG.md`).

## How to run
In a GitHub Codespace, or in VS Code on your laptop (first follow
[`docs/local-setup.md`](docs/local-setup.md); this also works where Codespaces are blocked):

For an app-only demo, install the app dependencies and run Streamlit:
```
pip install -r requirements.txt
streamlit run app.py
```
To run the full test suite, including the QuantLib cross-check, install the test dependencies:
```
pip install -r requirements-test.txt
pytest
```
New to Streamlit? [`docs/streamlit.md`](docs/streamlit.md) explains how an app works (the script
reruns from top to bottom on every click), with caching, layout and deployment.

## Deploy on Streamlit Community Cloud
The team confirmed on 2026-12-05 that the instructor's written permission covers internet hosting
and displaying or downloading the Capital IQ data. The original Course/LMS permission document,
dated 2026-11-30, is recorded in `data/licensed/README.md`. The app automatically reads files in
`data/licensed/` and offers data-derived CSV downloads.
1. Push this repository to GitHub.
2. Sign in at [share.streamlit.io](https://share.streamlit.io/) with the GitHub account that can
   access this repository, then choose **Create app**.
3. Select repository `bowy1/CDS-App-project`, branch `main`, and main file `app.py`. Choose
   Python 3.12 if prompted.
4. Choose **Deploy**. Community Cloud installs the packages from `requirements.txt`; future
   pushes to the selected branch update the app.
5. After it starts, copy its URL into the **Live app** line at the top of this README.

The app does not need secrets to run. The single-curve mode uses hypothetical scenarios.

### Demo backup
If the live app is asleep or not reachable during the demo (Community Cloud apps sleep when unused;
open the link once beforehand and check it is set to public), these screenshots, taken on
2026-12-09 from the current code, show the main screens:
1. [Single curve, Investment grade scenario](docs/demo/1_single_curve.png)
2. [Compare mode: KO vs. the S&P 100 mean](docs/demo/2_compare_KO.png)
3. [KO's default probability over time](docs/demo/3_history_KO.png)
4. [A team-flagged (stale) company: INTU](docs/demo/4_flagged_INTU.png)
5. [R = 80%: CRWV and LUMN left out with a warning](docs/demo/5_high_recovery_left_out.png)
6. [Main company CRWV left out at R = 80%: its own notice](docs/demo/6_main_company_left_out.png)

## Limitations
- The preset spreads are hypothetical. Observed Capital IQ curves come from `data/licensed/` and
  are for educational use only.
- History lookbacks use one flat r for every past date; rates moved a lot in 2023-2026.
- Capital IQ conventional spreads are not par spreads (each tenor is converted with its own flat
  hazard curve); treating them as par spreads is an approximation.
- Probabilities are risk-neutral. They include a risk premium and usually overstate
  historical (real-world) default rates.
- Results depend heavily on the assumed recovery rate, which the market does not observe.
- Simplified contract: no standard coupon or upfront, no IMM roll dates, day counts or
  business-day rules; one flat risk-free rate instead of a discount curve.
- The bootstrap staircase depends on where the tenors fall; λ between quotes is an assumption.
- Nelson-Siegel parameters are only meaningful on 0-10 years (λ ≥ 0 is only enforced there);
  β₀ need not be a sensible long-run level, so do not extrapolate the curve.
- The universe average covers only companies with usable 1Y-10Y CDS quotes on the chosen date;
  many S&P 100 members have no liquid CDS, so the app lists the companies left out. One
  distressed name moves the mean a lot; the median is more robust.
- Very inverted curves cannot be fitted with λ ≥ 0; the app floors λ and warns rather than
  pretending the quote is repriced.
- Stale-quote flags are a team judgment at month-end precision. Flagged companies still count in
  the universe averages, and their current numbers (INTU, CRM) come from held quotes. The flags
  must be reviewed whenever the data is refreshed (a test fails if a window no longer matches).

## AI use
AI assisted code review and targeted implementation; see [`AI_LOG.md`](AI_LOG.md).

## Team contributions
| Name | GitHub username | Main contributions |
|---|---|---|
| Ben Hennig | benhennig | Repository setup |
| Bo Wu | bowy1, bw1umd | app logic, ui, add compare framework |
| Aryan Rath | arath2802 | QuantLib CDS validation check, CDS scenario analysis accessibility improvements |

---

## Project objective: explain and verify
The team can explain what the app computes, why the method fits the question, and how each
displayed number was verified, and every member presents part of the group demo. The team is
responsible for the output, whoever or whatever wrote the code. The evidence: tests against
independent numbers (`tests/`) and `AI_LOG.md` (AI use, the critic's review, examiner practice),
scored against [`RUBRIC.md`](RUBRIC.md). Every member also makes at least one commit under their
own GitHub account (criterion 7).

## Files in this repository
| File | Who uses it | What it is for |
|---|---|---|
| `README.md` | You | This page: the question, data, method, checks, limitations and team |
| `AI_LOG.md` | You | How you used AI, the critic's findings and your fixes, and examiner practice |
| `RUBRIC.md` | You read it | How the app is graded |
| `AGENTS.md` | The agent | Standing rules it reads every session. Add a rule when it repeats a mistake |
| `PLAN.md` | The agent | Notes on the current task, so a new session can pick up where the last one stopped |
| `app.py`, `pricing.py`, `tests/`, `data/` | Code | The page, the formulas, the checks, the dated data files |
| `docs/` | You, when needed | Guides: [laptop setup](docs/local-setup.md), [coding agents](docs/agent-setup.md), [Streamlit](docs/streamlit.md), [git as a team](docs/git-and-teamwork.md) |

To read a `.md` file with its formatting: on github.com, click it. In a Codespace, right-click it
and choose **Open Preview** (Ctrl+Shift+V).

## Working with agents
Set up the agent you want with [`docs/agent-setup.md`](docs/agent-setup.md): GitHub Copilot (free
for students), Antigravity CLI, Codex or Claude Code. All of them read `AGENTS.md`. Use each tool's
built-in plan mode to plan a step. Two review helpers live in `.github/agents/`:
- `critic`: adversarial review in a new session; cannot edit files; findings go in `AI_LOG.md`
- `examiner`: asks practice questions for the group demo and scores them against `RUBRIC.md`

In Copilot, pick them from the agent menu. In other tools, start a new session and ask the agent
to read the file and follow it (`docs/agent-setup.md` has the prompt).

## Working as a team
See [`docs/git-and-teamwork.md`](docs/git-and-teamwork.md): pull before you start, one owner per
file, push when a piece of work is done, and what to do when git reports a merge conflict.
