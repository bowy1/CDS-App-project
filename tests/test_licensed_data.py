"""Checks against the licensed Capital IQ files in data/licensed/ (snapshot pulled 2026-12-07).

Universe files (read by the app): S&P 100 names and two high-risk AI-infrastructure names
(CoreWeave, Lumen), Sr. Unsecured USD XR14, Conventional Spread Mid (bp), on three quote dates:
12/06/2025, 06/06/2026 and 12/06/2026. data/licensed/extra/ holds three curves on other
conventions that the app does not load (Linde EUR, SoftBank JPY, T-Mobile with older dates).

Each test is skipped when its files are not present.
Units: spreads in bp; R and r as decimals; Treasury yields in the file are in percent.
"""
from pathlib import Path

import pandas as pd
import pytest

import cds_model as m
from cds_data import merge_curves, parse_capiq_file, parse_treasury, quote_metadata_warnings, \
    treasury_yield_on

DATA = Path(__file__).parent.parent / "data"
LICENSED = DATA / "licensed"
DATES = ["2025-12-06", "2026-06-06", "2026-12-06"]
SP100 = [LICENSED / f"capiq_sp100-cds_{d}.csv" for d in DATES]
HIGHRISK = [LICENSED / f"capiq_ai-highrisk-cds_{d}.csv" for d in DATES]
TREASURY = DATA / "fred_treasury-yields-quotedates_2026-12-06.csv"
EXTRA = LICENSED / "extra"
R = 0.40

pytestmark = pytest.mark.skipif(not all(p.exists() for p in SP100 + HIGHRISK),
                                reason="licensed data files not present")


@pytest.fixture(scope="module")
def sources():
    return {p.name: parse_capiq_file(p) for p in SP100 + HIGHRISK}


@pytest.fixture(scope="module")
def universe(sources):
    curves, notes = merge_curves([c for cs in sources.values() for c in cs])
    return {c.ticker: c for c in curves}, notes


def test_three_sp100_exports_list_the_same_companies_and_coupons(sources):
    # [REF] the data itself: 89 companies on 12/06/2026; the two older exports have the same
    # tickers without BLK (team decision 2026-12-08: those two BLK rows were removed to match the
    # history export, which has no BLK quote on those dates); a 500 bp coupon only for AMD, GM,
    # MA, NFLX and UBER (as in the files' Coupon column)
    per_file = [{c.ticker: c.contract for c in sources[p.name]} for p in SP100]
    assert [len(f) for f in per_file] == [88, 88, 89]
    assert per_file[0].keys() == per_file[1].keys() == per_file[2].keys() - {"BLK"}
    for f in per_file:
        assert sorted(t for t, k in f.items() if "coupon 500" in k) == ["AMD", "GM", "MA", "NFLX",
                                                                        "UBER"]


def test_universe_has_91_companies_each_on_all_three_dates_except_blk(universe):
    # [REF] the data itself: 89 S&P 100 names + CRWV + LUMN; no ticker is in two files on the
    # same date, so combining the six files cannot produce a conflict; BLK only on 12/06/2026
    curves, notes = universe
    assert len(curves) == 91 and {"CRWV", "LUMN"} <= curves.keys()
    assert notes == []
    for t, c in curves.items():
        want = DATES[-1:] if t == "BLK" else DATES
        assert sorted(c.dates) == [pd.Timestamp(d) for d in want], t


def test_every_file_states_the_same_contract_and_quote_type(sources):
    # [REF] the data itself: every Source line names Sr. Unsecured USD XR14, Conventional Spread
    # Mid, so the app must not show a quote-convention warning for these files
    assert quote_metadata_warnings(sources) == []


@pytest.mark.parametrize("ticker,date,spreads", [
    # [REF] the data itself: rows copied from the raw CSV files
    ("AAPL", "2025-12-06", [12.241, 17.685, 24.898, 30.426, 33.203]),
    ("KO", "2026-06-06", [10.395, 18.990, 30.352, 43.345, 54.831]),
    ("ORCL", "2026-12-06", [156.494, 312.806, 397.608, 434.924, 450.920]),
    ("CRWV", "2026-12-06", [943.432, 1224.249, 1283.388, 1365.077, 1378.360]),
])
def test_spreads_read_as_in_the_file(universe, ticker, date, spreads):
    curves, _ = universe
    assert curves[ticker].model_spreads(pd.Timestamp(date)) == pytest.approx(spreads, abs=1e-9)


@pytest.mark.skipif(not TREASURY.exists(), reason="Treasury file not present")
def test_bootstrap_reprices_every_observed_curve_on_every_date(universe):
    # [REF] identity: the piecewise bootstrap is exact, so feeding its hazard curve back into the
    # pricer must return every observed quote (within 0.01 bp), at that date's 5Y Treasury rate
    curves, _ = universe
    tsy = parse_treasury(TREASURY)
    for d in DATES:
        r = treasury_yield_on(tsy, d) / 100   # percent -> decimal
        for t, c in curves.items():
            if pd.Timestamp(d) not in c.dates:
                continue                      # BLK has no quote on the two older dates
            s = c.model_spreads(pd.Timestamp(d))
            boot = m.bootstrap(s, R, r)
            assert m.fair_spreads(boot.hq, R, r) * 1e4 == pytest.approx(s, abs=0.01), (t, d)
            assert boot.flagged == [], (t, d)


HISTORY = LICENSED / "capiq_sp100-cds-history_2026-12-06.csv"


@pytest.mark.skipif(not (HISTORY.exists() and TREASURY.exists()), reason="history not present")
def test_history_has_91_companies_on_the_41_treasury_dates():
    # [REF] the data itself: one row per company per date, on exactly the dates of the FRED file,
    # so every quote date has a same-day Treasury rate; the Source line states the contract
    hist = parse_capiq_file(HISTORY)
    tsy = parse_treasury(TREASURY)
    assert len(hist) == 91
    assert all(sorted(c.dates) == list(tsy.index) for c in hist)
    assert quote_metadata_warnings({HISTORY.name: hist}) == []


@pytest.mark.skipif(not HISTORY.exists(), reason="history not present")
def test_history_matches_the_three_snapshots(universe):
    # [REF] the data itself: two separate exports must agree on their shared dates. As pulled,
    # they disagreed on MRK (all three dates) and BLK (history blank on the two older dates);
    # team decision 2026-12-08: the snapshot MRK rows were replaced with the history values and
    # the two older BLK rows removed. Every other company-date agrees as exported.
    snap, _ = universe
    hist = {c.ticker: c for c in parse_capiq_file(HISTORY)}
    for t, c in snap.items():
        for d in DATES:
            h = hist[t].spreads[pd.Timestamp(d)]
            if pd.Timestamp(d) not in c.dates:
                assert (t, d) in {("BLK", "2025-12-06"), ("BLK", "2026-06-06")} and h.isna().all()
            else:
                assert h.to_numpy() == pytest.approx(c.model_spreads(pd.Timestamp(d)), abs=1e-9), (t, d)


@pytest.mark.skipif(not EXTRA.exists(), reason="extra folder not present")
def test_extra_curves_use_other_conventions_and_are_not_read_by_the_app():
    # [REF] the data itself: each Source line names a different contract or older dates
    linde, = parse_capiq_file(EXTRA / "capiq_linde-cds_2026-12-06.csv")
    softbank, = parse_capiq_file(EXTRA / "capiq_softbank-cds_2026-12-06.csv")
    tmobile, = parse_capiq_file(EXTRA / "capiq_tmobile-cds_2025-09-16.csv")
    assert "EUR MM14" in linde.contract
    assert "JPY CR14" in softbank.contract
    assert "USD XR14" in tmobile.contract and max(tmobile.dates) == pd.Timestamp("2025-09-16")
    # The app reads data/licensed/*.csv only (not subfolders)
    assert not any(p.parent == EXTRA for p in LICENSED.glob("*.csv"))


FLAGS = DATA / "team_stale-quote-flags_2026-12-08.csv"


@pytest.mark.skipif(not (FLAGS.exists() and HISTORY.exists()), reason="flags or history missing")
def test_flagged_windows_match_held_marks_in_the_history():
    # [REF] the data itself: each team flag (2026-12-08) must still describe a held mark in the
    # history export; if a data refresh changes this, the test fails and the flag needs review
    from cds_data import parse_quote_flags
    flags = parse_quote_flags(FLAGS)
    assert set(flags["Ticker"]) <= set(c.ticker for c in parse_capiq_file(HISTORY))
    hist = {c.ticker: c.spreads.T.sort_index() for c in parse_capiq_file(HISTORY)}
    mrk_windows = flags.loc[flags["Ticker"] == "MRK", ["From", "To"]]
    assert list(mrk_windows.itertuples(index=False, name=None)) == [
        (pd.Timestamp("2023-10-31"), pd.Timestamp("2024-02-29")),
        (pd.Timestamp("2024-06-30"), pd.Timestamp("2026-08-31")),
    ]
    intu = hist["INTU"].loc["2025-01-31":"2026-02-28"]  # 15 dates: 14 month-ends + 2025-12-06
    assert pd.Timestamp("2025-12-06") in intu.index
    assert len(intu) == 15 and (intu.max() - intu.min()).max() < 0.001
    assert intu.iloc[0].tolist() == pytest.approx([14.725, 37.25, 61.5, 81.5, 101.5])
    crm = hist["CRM"].loc["2026-04-30":"2026-12-06"]
    assert (crm[3.0] - 70.55).abs().max() < 0.05
    assert (crm[[5.0, 7.0, 10.0]] - 120.0).abs().max().max() < 0.1
    mrk_early = hist["MRK"].loc["2023-10-31":"2024-02-29", 5.0]
    assert len(mrk_early) == 5 and mrk_early.between(27.30, 27.80).all()
    mrk = hist["MRK"].loc["2024-06-30":"2026-08-31", 5.0]
    assert mrk.between(29.0, 30.3).all()
