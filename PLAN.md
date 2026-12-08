# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
Data refresh (2026-12-08): Capital IQ snapshot of 12/06/2025, 06/06/2026, 12/06/2026 plus a
monthly history (10/31/2023-12/06/2026) replace the 11/19/2026 files. Pushed 2026-12-08.
Weekend dates confirmed in Capital IQ (previous business day's close). MRK confirmed stale
mid-2024 to 08/2026. Done 2026-12-08: stale-quote flags (INTU, MRK, CRM whole curve) in
`data/team_stale-quote-flags_2026-12-08.csv`; MRK also has a suspected held-mark window from
10/2023 to 02/2024. INTU's identical run is 15 dates (14 month-ends plus 12/06/2025). History
leaves flagged dates out and measures a company up to its last unflagged date (team choice b);
flagged names stay in the averages with a marker (choice a). Review the flags at every data
refresh.
Done 2026-12-08: history skips unfittable dates (LUMN 07/31/2024) instead of dropping the company.

## Decisions so far
- 2026-12-08: Replaced all old Capital IQ files (AI-capex, KO, S&P 100 snapshot, history sample)
  and the FRED month-end file with: `capiq_sp100-cds_<date>.csv` ×3 (89 names),
  `capiq_ai-highrisk-cds_<date>.csv` ×3 (CRWV, LUMN), `fred_treasury-yields-quotedates_2026-12-06.csv`
  (41 dates, identical to the old file on its 38). Linde (EUR), SoftBank (JPY, 35% R) and T-Mobile
  (quotes end 9/16/2025) go in `data/licensed/extra/`, not loaded. The AI-capex results-block
  regression test was dropped with its file; `tests/test_licensed_data.py` now checks the new files.
  Same day: added `capiq_sp100-cds-history_2026-12-06.csv` (91 names × the 41 FRED dates), so 3Y
  lookbacks work again. `parse_capiq_history` now reads contract and quote type from a Source line.
  History equals the snapshots on 268 of 273 company-dates; exceptions MRK (all 3) and BLK (2 blank).
  Team decision: snapshot MRK rows replaced with history values; BLK rows removed from the two
  older snapshots (blank rows make the table reader reject the file).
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
