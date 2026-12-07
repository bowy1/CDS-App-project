# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
Deliver the requested CDS-app improvements through focused review slices. Scenario/sensitivity,
data-quality, and chart-accessibility changes are implemented locally on `Aryan-Changes`; the full
test suite passes.

## Decisions so far
- 2026-12-05: User chose focused, staged PRs; scenario inputs are a parallel spread shift plus
  recovery-rate change; sensitivity is one-way; verify with identities and directional checks.
- 2026-12-05: Single-curve scenarios keep the current curve as baseline and show spread-only,
  recovery-only and combined hypothetical cases. The existing GitHub Actions workflow already
  runs `pytest -q` for pushes and pull requests; verify it rather than duplicate it.
- 2026-12-05: Stage 1 adds a sensitivity table and spread/hazard/survival overlays. Tests cover
  spread and recovery direction, UI input changes, and the zero-shock identity. Baseline full suite:
  168 passed; after Stage 1: 170 passed.
- 2026-12-05: Stage 2 adds Compare-mode provenance, quote coverage, missing-data, conflict, model
  exclusion and rate-fallback details. Existing source selection and fallback behavior are retained.
- 2026-12-05: Stage 3 darkens chart colors and adds line/marker distinctions. App tests inspect
  rendered Plotly specs and enforce at least 3:1 contrast for meaningful strokes against white
  (WCAG 2.2 SC 1.4.11). Full suite: 171 passed.
Add an independent QuantLib pricing cross-check on `quantlib-cross-check`, separate from open
PR #1. Wait until PR #1 is merged before opening this as its own PR.

## Decisions so far
- 2026-12-06: User approved a test-only QuantLib 1.44 dependency in `requirements-test.txt`; the
  app's `requirements.txt` stays unchanged. CI installs the test requirements. The cross-check uses
  synthetic flat-hazard inputs and matched 90-day ACT/360 midpoint conventions; it validates
  implementation math, not market quotes. Local suite: 169 passed on Python 3.13. Hosted CI is
  pending a push.
- 2026-11-20: Model in `cds_model.py`, UI in `app.py`, tests in `tests/test_model.py` (repo template
  layout instead of a `cds_hazard/` subfolder). Math was compared with the JS prototype
  `reference_app.html`, which is not tracked.
- 2026-11-20: Units: spreads in bp at the interface, R / r / λ as decimals, time in years; quarterly
  grid to 10Y; mid-quarter default for discounting; accrued premium on default.
- 2026-11-20: Presets are hypothetical scenarios, labelled on screen.
- 2026-11-20: Instructor allowed pro data sources. Capital IQ CDS exports live in `data/licensed/`
  (tracked with instructor permission); `cds_data.py` parses them; "Compare companies" mode
  handles up to 10 files.
  Tests use a synthetic fixture in the same layout. Conventional spreads treated as par spreads.
- 2026-11-20: Reader also takes the one-company-per-row layout (AI-capex file, 10 names).
  tests/test_licensed_data.py checks our numbers against that file's results block (skips if absent).
- 2026-11-21: Compare mode = peer universe (e.g. S&P 100, no size cap) + up to 10 individual comps.
  Average = mean/median of each metric across the universe. New metrics: avg λ, expected loss,
  RPV01, slope, risk percentile. NS fit only for the focus company (2 s each).
- 2026-11-21: S&P 100 export saved as `data/licensed/capiq_sp100-cds_2026-11-19.csv` (90 names,
  tracked with instructor permission). Parses, all 90 bootstrap without flags; spreads match the
  AI-capex and KO files
  for the 10 shared tickers to within 0.001 bp.
- 2026-11-21: History layout (Date,Company,Ticker,Coupon,1Y..10Y; one row per company per date)
  read by `cds_data.parse_capiq_history`; sample `capiq_cds-history-sample_2026-11-19.csv`
  (MSFT, ORCL, KO, 37 month-ends). Comp picker searches by ticker or company name.
- 2026-11-21: Compare mode reads every file in `data/licensed/` automatically (no upload, no
  file picker). Same ticker in several files -> combined (all dates); conflicts > 0.01 bp keep
  the first file and warn. Team chose this over 'first file wins', which dropped history.
- 2026-11-21: Built 'Default probability over time': NTM = 1 − Q(1Y), 3Y = 1 − Q(3Y) per date;
  LTM / 3Y back = change, high, low, average vs. the closest quote to 12/36 months earlier
  (±45 days). Flat r for all dates for now; team will export a rate history.
- 2026-11-20: Template `pricing.py` / `tests/test_pricing.py` left in place (unused by the app).
- 2026-11-21: Full history export `capiq_sp100-cds-history_2026-11-19.csv` (91 names × 38 dates,
  all Conventional) checked by the team's build report. **Keep CRWV** in the universe (team
  decision). Not yet copied into `data/licensed/`. Never paste licensed files into the chat.
- 2026-11-21: Rate history saved as `data/fred_treasury-yields-monthend_2026-11-19.csv`
  (DGS1..DGS10, in %, semiannual bond-equivalent; same 38 dates). README rows added.
- 2026-11-21: "Latest in each file" now uses the newest date with all 5 tenors
  (`CdsCurveFile.latest_complete_date`), with an on-screen note naming companies on an older date
  (BLK: series ends 10/27/2026).
- 2026-12-05: Keep the S&P 100 snapshot and history sample in Compare mode per user choice, with a
  visible warning because their contract/quote type is not stated. User confirmed public-hosting
  permission; the original Course/LMS record is documented in `data/licensed/README.md`.
  Prototype targets remain regression-only until their source is available.

## Next steps
1. Review the complete branch diff before creating a PR; no commit or push has been made.
2. Confirm the existing push/PR GitHub Actions workflow on GitHub; local tests alone do not prove
   the hosted action ran.
3. Verify quote/contract types where possible and seek an independent CDS benchmark; team-supplied
   prototype targets remain regression-only until their source is available.
4. Add the textbook citation and complete team member/own-commit details. Run a fresh critic review
   and examiner practice at the milestone.
  permission; README records the original Course/LMS permission document date and form. Prototype
  targets remain regression-only until their source is available.

## Next steps
1. Verify the contract and quote type for the S&P 100 snapshot and history sample; the app warns
   and includes these files until their terms are confirmed.
2. Obtain an independent CDS market benchmark or worked example; QuantLib only cross-checks the
   pricing implementation under synthetic matched conventions.
3. Add the textbook citation and complete team member/own-commit details; verify the deployed URL.
4. After PR #1 merges, review and open the separate QuantLib PR, then confirm hosted CI passes.
5. Run examiner practice at the next milestone and log the evidence.

## Open questions
- Remove the template Black-Scholes files, or keep them?
- Use a real dated CDS curve (with permission to publish) in addition to the presets?
