# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
CDS hazard-rate bootstrapper: back out hazard rates and survival probabilities from a CDS spread
curve, piecewise bootstrap vs. Nelson-Siegel, in Streamlit.

## Decisions so far
- 2026-11-20: Model in `cds_model.py`, UI in `app.py`, tests in `tests/test_model.py` (repo template
  layout instead of a `cds_hazard/` subfolder). Math matches the JS prototype `reference_app.html`.
- 2026-11-20: Units: spreads in bp at the interface, R / r / λ as decimals, time in years; quarterly
  grid to 10Y; mid-quarter default for discounting; accrued premium on default.
- 2026-11-20: Presets are hypothetical scenarios, labelled on screen.
- 2026-11-20: Instructor allowed pro data sources. Capital IQ CDS exports live in `data/licensed/`
  (git-ignored); `cds_data.py` parses them; "Compare companies" mode handles up to 10 files.
  Tests use a synthetic fixture in the same layout. Conventional spreads treated as par spreads.
- 2026-11-20: Reader also takes the one-company-per-row layout (AI-capex file, 10 names).
  tests/test_licensed_data.py checks our numbers against that file's results block (skips if absent).
- 2026-11-21: Compare mode = peer universe (e.g. S&P 100, no size cap) + up to 10 individual comps.
  Average = mean/median of each metric across the universe. New metrics: avg λ, expected loss,
  RPV01, slope, risk percentile. NS fit only for the focus company (2 s each).
- 2026-11-21: S&P 100 export saved as `data/licensed/capiq_sp100-cds_2026-11-19.csv` (90 names,
  git-ignored). Parses, all 90 bootstrap without flags; spreads match the AI-capex and KO files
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

## Next steps
0. Team copies the history file into `data/licensed/`; then move the snapshot
   `capiq_sp100-cds_2026-11-19.csv` to `data/private/` (it holds Par quotes for 12 names) and
   check the "Files disagree" warnings are gone.
0a. DONE 2026-11-21 (team confirmed 5Y): history uses each date's DGS5 → r = 2·ln(1 + y/2)
   (`cds_model.cmt_to_continuous`, `cds_data.parse_treasury` / `treasury_yield_on`); radio in the
   history section switches back to the flat slider r. Effect ≤ 0.015 pp on the sample. The
   single-date universe table still uses the slider r (possible follow-up: use the quote date's
   5Y yield there too).
0c. 2026-11-21 test-pass fixes, DONE: (1) a company that cannot be fitted (CRWV at R >= 60%) is
   left out with a warning instead of blanking the Compare page (`universe_table_partial`);
   (2) percentile column shows "–" for the average rows; (3) one sidebar "Risk-free rate" choice
   for the whole Compare page (5Y Treasury on each company's quote date, or flat slider r);
   (4) Nelson-Siegel λ >= 0 enforced every 0.01y. Fix 4 makes INTC's NS RMSE 5.400 bp vs. the
   AI-capex results block's 5.38 (old fit had λ = -0.043%/yr at 0.58y); team chose to keep fix 4
   and let that test allow up to +0.03 bp (option 1).
0b. Stale-quote label: all 5 tenors within ~0.1 bp of the prior month (INTU, GD, CRM, SCHW...).
   MRK: 7Y > 10Y on 32/38 dates; warn on screen, keep the data. Team checks MRK and ABT 11/19 rows
   in Capital IQ.
1. Team approves adding `scipy` and `plotly` to `requirements.txt` (needed for deployment).
1b. Export more comps from Capital IQ into `data/licensed/`; compare with Capital IQ's own
    CDS-implied default probability if it shows one (independent check).
2. Commit `reference_app.html` to the repo so the test reference is traceable (team decision).
3. Cite the textbook section in README Method; fill AGENTS.md "App:" line.
4. Run the critic in a fresh session; log findings in AI_LOG.md.
5. Optional: Jupyter notebook walking through the bootstrap step by step.

## Open questions
- Remove the template Black-Scholes files, or keep them?
- Use a real dated CDS curve (with permission to publish) in addition to the presets?
