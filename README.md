# CDS App

MSF 8615 Derivatives, Villanova University · Team: Bo Wu, Ben Hennig, Aryan Rath

**Live app:** [https://cds-proj.streamlit.app/](https://cds-proj.streamlit.app/)

## The question
What default risk is the CDS market pricing in? Given a term structure of CDS spreads and a
recovery rate, the app backs out the implied hazard-rate curve and survival probabilities, and
compares an exact piecewise-constant bootstrap with a smooth Nelson-Siegel curve.

## Inputs and outputs
- **Inputs:** CDS spreads in bp for 1, 3, 5, 7 and 10 years (typed in, or one of three hypothetical
  presets); a parallel spread shift and recovery-rate assumption for a hypothetical what-if case;
  recovery rate R (0-80%, default 40%); flat continuously compounded risk-free rate r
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
  company. Single-curve mode also shows spread-only, recovery-only and combined what-if cases
  against the current baseline, including changes in 5Y/10Y default probability and overlay
  charts of spread, bootstrapped hazard and survival curves.
- Compare mode's data-quality summary lists source files, quote dates and terms, incomplete tenors
  and history dates, parsing errors, merge conflicts, model exclusions, and Treasury-rate fallbacks.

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
The S&P 100 snapshot and history sample do not identify their contract and/or quote type. They
remain in Compare mode, but the app warns that the universe benchmark and rankings may not be
comparable until those terms are verified.
`tests/fixtures/synthetic_capiq-layout_cds.csv` copies the export layout with made-up numbers.

| File in `data/` | Source | Date and time saved | Terms of use: can it be public? |
|---|---|---|---|
| `licensed/capiq_ai-capex-cds_2026-11-19.csv` | S&P Capital IQ Pro: Sr. Unsecured USD XR14 conventional spread mid (bp) as of 11/19/2026 for MSFT, AMZN, GOOGL, META, ORCL, CRWV (coupon 500), AAPL, TSLA, IBM, INTC; plus a results block computed with the same model outside this code base (regression check, not an independent reference) | 2026-11-20 | Yes, with the instructor's written permission: educational use only |
| `licensed/capiq_ko-cds_2026-11-19.csv` | S&P Capital IQ Pro: The Coca-Cola Company (NYSE:KO), Sr. Unsecured USD XR14, Coupon 100, Conventional Spread Mid (bp); quotes for 11/19, 10/19 and 8/19/2026 | 2026-11-20 | Yes, with the instructor's written permission: educational use only |
| `licensed/capiq_sp100-cds_2026-11-19.csv` | S&P Capital IQ Pro: CDS spreads (bp) as of 11/19/2026 at 1Y, 3Y, 5Y, 7Y, 10Y for the 90 S&P 100 companies with quotes (coupon 100, except AMD, GM, MA, NFLX, UBER at 500). Contract and quote type are not stated in the file. Included in Compare mode with an on-screen comparability warning. | 2026-11-21 | Yes, with the instructor's written permission: educational use only |
| `licensed/capiq_cds-history-sample_2026-11-19.csv` | S&P Capital IQ Pro: CDS spreads (bp) at 1Y, 3Y, 5Y, 7Y, 10Y for MSFT, ORCL and KO, month-end 11/30/2023 to 10/31/2026 plus 11/19/2026 (37 dates each; coupon 100). Contract and quote type are not stated in the file. Included in Compare mode with an on-screen comparability warning. | 2026-11-21 | Yes, with the instructor's written permission: educational use only |
| `fred_treasury-yields-monthend_2026-11-19.csv` | FRED (Federal Reserve Bank of St. Louis): constant-maturity Treasury yields DGS1, DGS3, DGS5, DGS7, DGS10, **in percent** (bond-equivalent, semiannual compounding), on the same 38 dates as the CDS history. When a date is not a business day (12 of 38), the value is from the last business day before it. The data build report says all 190 values matched a second FRED download. | 2026-11-21 | Yes: FRED data is public |

- Save market data as dated files, for example `cboe_spx-options_2026-10-20.csv`, and show the date
  on screen.
- Licensed data (Bloomberg, FactSet, Risk.net, WRDS, ...) does not go into a public repository or
  into AI tools without permission. The Capital IQ files above are the exception: committed with
  the instructor's written permission, for educational use only (see `data/licensed/README.md`).
- Hypothetical inputs and stress scenarios are fine. Label them as such.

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
- **Scenario comparison and sensitivity:** the user-specified parallel spread shift is added in bp
  to every quoted tenor. The app separately shows that spread-only case, a recovery-only case,
  and their combination against the current baseline. Each case is re-bootstrapped at the same
  flat risk-free rate; probability changes are reported in percentage points. All what-if cases
  are hypothetical, not observed market data.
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
- **Combining files:** the same ticker in several files becomes one curve with all quote dates;
  where two files quote the same date and differ by more than 0.01 bp, the first file (by file
  name) is kept and the app shows a warning.
- **Assumptions:** flat risk-free rate; fixed recovery paid at default; default independent of
  rates; quoted spread is the par spread (no upfront or standard coupon); no counterparty risk.

## Tests
Run `pytest`. The prototype-derived values below were supplied by the team, but the cited prompt
and prototype are not tracked; retain them as regression targets, not independent evidence.
Independent checks include hand algebra, identities, dated data facts, and alternate calculations.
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
    A direction check also confirms that widening every spread while holding recovery and rates
    fixed lowers 5Y and 10Y survival.
- `tests/test_data.py`: the Capital IQ file reader and the comparison table.
  - **The data itself:** parsed header fields, dates, tenors (3M = 0.25 years) and spreads equal
    the synthetic fixture file's contents; blank cells, missing tenors, unknown dates, wrong date
    formats, text or negative spreads and non-CDS files give clear errors.
  - Missing model-tenor reporting identifies the fixture's blank 7Y quote without changing how
    valid spread curves are selected; existing tests check that merges report conflicting quotes
    and that Treasury data uses only permitted dates.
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
  - **Two exports agree** (`tests/test_licensed_data.py`, skipped without the licensed files):
    the history sample's 11/19/2026 rows equal the S&P 100 snapshot for MSFT, ORCL and KO.
  - **Treasury file** (`data/fred_treasury-yields-monthend_2026-11-19.csv`, public): the data
    itself (38 dates, 5 tenors, values as in the file); the rate on a date is the last FRED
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
  history gives blanks.
- Combining files (`tests/test_data.py`): dates from two files are joined; NYSE:KO and KO are
  the same company; a missing tenor is filled from the other file; a disagreement over 0.01 bp
  keeps the first file and is reported.
- `tests/test_app.py`: Streamlit AppTest verifies company and peer selections persist across modes,
  unverified quote terms produce an on-screen warning, the data-quality summary exposes source and
  quote details, scenario controls update results, and zero shocks reproduce the baseline outputs.
  Rendered chart specs are checked for distinct line/marker cues and at least 3:1 contrast for
  meaningful chart strokes against white (WCAG 2.2, SC 1.4.11).
- `tests/test_licensed_data.py`: runs only where `data/licensed/capiq_ai-capex-cds_2026-11-19.csv`
  exists. For all 10 companies, our bootstrapped λ, Q(1-10Y) and 5Y/10Y
  default probabilities match the file's own results block within its 6-decimal rounding (1e-6),
  and the Nelson-Siegel RMSE matches to 0.01 bp for MSFT, ORCL and CRWV. For INTC the file's
  5.38 bp comes from a fit with λ slightly below 0 between quarterly points; ours keeps λ ≥ 0
  everywhere and gives 5.40 bp, so the test allows up to 0.03 bp worse (team decision).
  - **What the tests cannot establish:** matching the same-model results block confirms regression
    behavior, not correctness. No test compares against observed market prices or a commercial CDS
    pricer; the missing prototype prevents tracing the team-supplied targets.
- `tests/test_quantlib_crosscheck.py`: an independent QuantLib 1.44 midpoint-engine check compares
  fair spreads for a synthetic flat-hazard curve with the app's quarterly model, then checks that
  bootstrapping those spreads recovers the input hazard and survival curve. It validates the
  implementation under matched 90-day ACT/360 conventions, not Capital IQ data or market quotes.

The GitHub Actions workflow in `.github/workflows/tests.yml` runs `pytest -q` on every push and
pull request. The agent skill in `.agents/skills/check-the-numbers/` tells coding agents how to add
checks like these.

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

## AI use
AI assisted code review and targeted implementation; see [`AI_LOG.md`](AI_LOG.md).

## Team contributions
| Name | GitHub username | Main contributions |
|---|---|---|
| Team member name to be added | benhennig | Repository setup (team to verify) |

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
