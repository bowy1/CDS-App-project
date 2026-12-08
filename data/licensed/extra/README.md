# Extra CDS curves (not loaded by the app)

The app reads only `data/licensed/*.csv`, so files in this folder are kept out of the universe on
purpose. Each would break the universe's single convention (Sr. Unsecured USD XR14, Conventional
Spread Mid, quote dates 12/6/2025, 6/6/2026, 12/6/2026):

- `capiq_linde-cds_2026-12-06.csv`: Linde plc, an S&P 100 member. Only its EUR MM14 contract is quoted
  (the USD XR14 contract has no quotes).
- `capiq_softbank-cds_2026-12-06.csv`: SoftBank Group, JPY CR14 contract; Capital IQ uses a 35%
  recovery rate for it, not 40%.
- `capiq_tmobile-cds_2025-09-16.csv`: T-Mobile US, USD XR14, but quotes stop at 9/16/2025, so its
  three dates are 9/16/2024, 3/16/2025 and 9/16/2025.

Source: S&P Capital IQ Pro, CDS Curves chart, Display "Conv Spread Mid", read 2026-12-07. Same
licence terms as `data/licensed/README.md` (educational use only, instructor's written permission).
