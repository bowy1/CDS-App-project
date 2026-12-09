"""Checks for cds_data.py (Capital IQ file reader) and the multi-company comparison.

The fixture tests/fixtures/synthetic_capiq-layout_cds.csv is SYNTHETIC: it copies the layout of
a Capital IQ Pro CDS export but its numbers are made up, so no licensed data is in the repo.
Its 11/19/2026 column equals the Investment-grade preset and its 8/19/2026 column the Distressed
preset, so the team-supplied regression targets (5Y survival 0.9107 and 0.5414 at R = 40%,
r = 4%) must come out of the file -> parser -> bootstrap chain unchanged. Their cited prototype
source is not tracked, so they are not independent checks. The 10/19/2026 column has no 7Y quote,
to test the missing-data path.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import cds_model as m
from cds_data import (
    MAX_COMPS, merge_curves, parse_capiq_cds, quote_metadata_warnings, tenor_to_years,
    unique_labels,
)

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_capiq-layout_cds.csv"
R, RF = 0.40, 0.04


@pytest.fixture(scope="module")
def curve():
    return parse_capiq_cds(FIXTURE)


# ---------------------------------------------------------------- parsing (the data itself)
def test_header_fields(curve):
    assert curve.entity == "Synthetic Test Co"
    assert curve.ticker == "TEST:SYN"
    assert curve.label == "SYN"
    assert curve.contract == "SYN Sr. Unsecured USD XR14 Coupon 100"
    assert curve.quote_type == "Conventional Spread Mid (bps)"
    assert curve.file_name == FIXTURE.name


def test_quote_metadata_warnings_identifies_missing_fields(curve, history_curves):
    warnings = quote_metadata_warnings({
        "known.csv": [curve],
        "unknown.csv": [history_curves[0]],
    })
    assert warnings == ["Contract and/or quote type is not stated in: unknown.csv"]


def test_quote_metadata_warnings_identifies_multiple_quote_types(curve):
    from dataclasses import replace

    other = replace(curve, quote_type="Par Spread Mid (bps)")
    warnings = quote_metadata_warnings({"first.csv": [curve], "second.csv": [other]})
    assert warnings == ["Multiple quote types are present: conventional spread mid, par spread mid"]


def test_quote_metadata_warnings_identifies_different_contract_types(curve):
    from dataclasses import replace

    other = replace(curve, contract="Subordinated USD XR14, coupon 100 bp")
    warnings = quote_metadata_warnings({"first.csv": [curve], "second.csv": [other]})
    assert warnings == [
        "Multiple contract types are present: sr unsecured usd xr14, subordinated usd xr14"
    ]


def test_merge_fills_missing_terms_from_a_later_source(curve):
    from dataclasses import replace

    unknown = replace(curve, contract="coupon 100 bp", quote_type="", source="",
                      file_name="unknown.csv")
    known = replace(curve, file_name="known.csv")
    merged, _ = merge_curves([unknown, known])
    assert merged[0].contract == curve.contract
    assert merged[0].quote_type == curve.quote_type
    assert merged[0].source == curve.source


def test_dates_newest_first(curve):
    assert curve.dates == [pd.Timestamp("2026-11-19"), pd.Timestamp("2026-10-19"),
                           pd.Timestamp("2026-08-19")]


def test_tenors_in_years_and_values_match_file(curve):
    assert curve.spreads.index.tolist() == [0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 30.0]
    assert curve.spreads.loc[0.5, pd.Timestamp("2026-08-19")] == 48.0
    assert np.isnan(curve.spreads.loc[0.0, pd.Timestamp("2026-10-19")])  # blank cell


@pytest.mark.parametrize("tenor, years", [("0M", 0.0), ("3M", 0.25), ("9M", 0.75), ("1Y", 1.0),
                                          ("10Y", 10.0), (" 6m ", 0.5)])
def test_tenor_to_years(tenor, years):
    assert tenor_to_years(tenor) == years


def test_bad_tenor_rejected():
    with pytest.raises(ValueError):
        tenor_to_years("5 years")


def test_model_spreads_default_is_newest_date(curve):
    assert curve.model_spreads() == m.PRESETS["Investment grade"]
    assert curve.model_spreads("2026-08-19") == m.PRESETS["Distressed (inverted)"]


def test_missing_tenor_raises(curve):
    with pytest.raises(ValueError, match="7Y"):
        curve.model_spreads("2026-10-19")


def test_unknown_date_raises(curve):
    with pytest.raises(ValueError, match="no quotes"):
        curve.model_spreads("2020-01-01")


def test_reads_bytes_same_as_path(curve):
    from_bytes = parse_capiq_cds(FIXTURE.read_bytes(), "upload.csv")
    pd.testing.assert_frame_equal(from_bytes.spreads, curve.spreads)
    assert from_bytes.file_name == "upload.csv"


@pytest.mark.parametrize("text, msg", [
    ("just,some\n1,2\n", "Tenor"),                                   # not a CDS export
    ("Tenor,2026-11-19\n1Y,10\n", "MM/DD/YYYY"),                     # wrong date format
    ("Tenor,11/19/2026\n1Y,abc\n", "numbers"),                       # text in a spread cell
    ("Tenor,11/19/2026\n1Y,-5\n", "negative"),                       # negative spread
    ("Tenor,11/19/2026\n3M,10\n6M,12\n", "no 1Y-10Y"),               # no model tenors at all
    ("Tenor,11/19/2026\n5 years,10\n", "tenor"),                     # unreadable tenor
])
def test_bad_files_rejected(text, msg):
    with pytest.raises(ValueError, match=msg):
        parse_capiq_cds(text, "bad.csv")


def test_header_without_ticker_falls_back_to_file_name():
    c = parse_capiq_cds("Tenor,11/19/2026\n1Y,10\n3Y,20\n5Y,30\n7Y,40\n10Y,50\n", "acme_cds.csv")
    assert c.ticker == "" and c.label == "acme_cds"


def test_unique_labels(curve):
    assert unique_labels([curve, curve, curve]) == ["SYN", "SYN (2)", "SYN (3)"]


# ---------------------------------------------------------------- file -> model chain
def test_file_to_model_matches_team_targets(curve):
    # Team-supplied regression targets; the cited JavaScript prototype is not tracked.
    for date, q5 in [("2026-11-19", 0.9107), ("2026-08-19", 0.5414)]:
        boot = m.bootstrap(curve.model_spreads(date), R, RF)
        assert m.survival_path(boot.hq)[20] == pytest.approx(q5, abs=0.0005)


# ---------------------------------------------------------------- universe table
@pytest.fixture(scope="module")
def table():
    return m.universe_table({name: s for name, s in m.PRESETS.items()}, R, RF)


def test_universe_rows_match_single_bootstrap(table):
    # Another route to the same numbers: each row must equal a stand-alone bootstrap
    for _, row in table.iterrows():
        s = m.PRESETS[row["Company"]]
        boot = m.bootstrap(s, R, RF)
        Q = m.survival_path(boot.hq)
        lam_cols = [c for c in table.columns if c.startswith("λ ")]
        assert row[lam_cols].to_numpy(dtype=float) == pytest.approx(boot.lambdas, abs=1e-15)
        assert row["5Y survival"] == pytest.approx(Q[20], abs=1e-15)
        assert row["10Y default prob."] == pytest.approx(1 - Q[40], abs=1e-15)
        assert [row[f"{T}Y spread (bp)"] for T in m.MATURITIES] == s


def test_universe_matches_team_targets(table):
    # Team-supplied regression targets; the cited JavaScript prototype is not tracked.
    q5 = dict(zip(table["Company"], table["5Y survival"]))
    assert q5["Investment grade"] == pytest.approx(0.9107, abs=0.0005)
    assert q5["High yield"] == pytest.approx(0.6958, abs=0.0005)
    assert q5["Distressed (inverted)"] == pytest.approx(0.5414, abs=0.0005)


def test_universe_keeps_order_and_has_every_metric(table):
    assert table["Company"].tolist() == list(m.PRESETS)
    assert set(m.METRICS) <= set(table.columns)
    assert [c for c in table.columns if c.startswith("λ ")] == \
        ["λ 0-1Y", "λ 1-3Y", "λ 3-5Y", "λ 5-7Y", "λ 7-10Y"]


def test_universe_flags_inversion():
    t = m.universe_table({"inverted": [1200, 300, 300, 300, 300]}, R, RF)
    assert "3Y" in t.loc[0, "Floored at λ=0"]


def test_universe_handles_100_companies_and_rejects_empty():
    with pytest.raises(ValueError):
        m.universe_table({}, R, RF)
    many = {f"c{i}": [50 + i, 70 + i, 90 + i, 100 + i, 110 + i] for i in range(100)}
    assert len(m.universe_table(many, R, RF)) == 100
    assert MAX_COMPS == 10  # companies shown individually against the universe


def test_hq_from_lambdas_matches_bootstrap():
    boot = m.bootstrap(m.PRESETS["High yield"], R, RF)
    assert m.hq_from_lambdas(boot.lambdas) == pytest.approx(boot.hq, abs=1e-15)


# ---------------------------------------------------------------- one-company-per-row layout
TABLE = Path(__file__).parent / "fixtures" / "synthetic_capiq-table_cds_2026-11-19.csv"


@pytest.fixture(scope="module")
def table_curves():
    from cds_data import parse_capiq_file
    return parse_capiq_file(TABLE)


def test_table_reads_every_company_row_and_ignores_results_block(table_curves):
    assert [c.label for c in table_curves] == ["SIG", "SHY", "SDI", "SGP"]
    assert [c.entity for c in table_curves][0] == "Synthetic IG Co"


def test_table_header_fields(table_curves):
    c = table_curves[1]
    assert c.dates == [pd.Timestamp("2026-11-19")]  # from 'as of 11/19/2026'
    assert c.contract == "Sr. Unsecured USD XR14, coupon 500 bp"
    assert c.quote_type == "conventional spread mid (bps)"
    assert c.spreads.index.tolist() == [0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 30.0]


def test_table_to_model_matches_team_targets(table_curves):
    # Team-supplied regression targets; the cited JavaScript prototype is not tracked.
    for c, q5 in zip(table_curves[:3], [0.9107, 0.6958, 0.5414]):
        boot = m.bootstrap(c.model_spreads(), R, RF)
        assert m.survival_path(boot.hq)[20] == pytest.approx(q5, abs=0.0005)


def test_table_missing_tenor_raises(table_curves):
    with pytest.raises(ValueError, match="SGP: missing 7Y"):
        table_curves[3].model_spreads()


def test_table_date_from_file_name_when_no_as_of():
    from cds_data import parse_capiq_table
    text = "Company,Ticker,1Y,3Y,5Y,7Y,10Y\nA Co,AAA,10,20,30,40,50\n"
    c = parse_capiq_table(text, "comps_2026-10-01.csv")[0]
    assert c.dates == [pd.Timestamp("2026-10-01")] and c.label == "AAA"


@pytest.mark.parametrize("text, name, msg", [
    ("Company,Ticker,1Y,3Y\nA,AAA,10,20\n", "comps.csv", "quote date"),     # no date anywhere
    ("as of 11/19/2026\nCompany,Ticker,Coupon\nA,AAA,100\n", "x.csv", "tenor columns"),
    ("as of 11/19/2026\nCompany,Ticker,1Y,5Y\nA,AAA,10,abc\n", "x.csv", "AAA: spreads must be"),
    ("as of 11/19/2026\nCompany,Ticker,1Y,5Y\nA,AAA,10,-1\n", "x.csv", "negative"),
    ("as of 11/19/2026\nCompany,Ticker,1Y,5Y\n", "x.csv", "no company rows"),
])
def test_table_bad_files_rejected(text, name, msg):
    from cds_data import parse_capiq_table
    with pytest.raises(ValueError, match=msg):
        parse_capiq_table(text, name)


def test_parse_capiq_file_dispatches_both_layouts():
    from cds_data import parse_capiq_file
    assert len(parse_capiq_file(FIXTURE)) == 1
    assert len(parse_capiq_file(TABLE)) == 4
    assert len(parse_capiq_file(HISTORY)) == 2
    with pytest.raises(ValueError, match="header row"):
        parse_capiq_file("hello,world\n1,2\n", "junk.csv")


# ---------------------------------------------------------------- history layout (Date column)
HISTORY = Path(__file__).parent / "fixtures" / "synthetic_capiq-history_cds_2026-11-19.csv"


@pytest.fixture(scope="module")
def history_curves():
    from cds_data import parse_capiq_file
    return parse_capiq_file(HISTORY)


def test_history_groups_rows_by_company(history_curves):
    assert [c.label for c in history_curves] == ["SIG", "SDI"]
    assert history_curves[1].entity == "Synthetic Distressed Co, Inc."
    assert history_curves[1].contract == "coupon 500 bp"


def test_history_dates_newest_first_even_if_rows_unsorted(history_curves):
    assert history_curves[0].dates == [pd.Timestamp(d) for d in
                                       ("2026-11-19", "2026-10-31", "2026-09-30")]
    assert history_curves[1].dates == [pd.Timestamp("2026-11-19"), pd.Timestamp("2026-09-30")]


def test_history_values_match_file(history_curves):
    # [REF] the data itself: the 09/30 SIG row of the fixture
    assert history_curves[0].model_spreads("2026-09-30") == [55.0, 80.0, 100.0, 118.0, 132.0]


def test_history_to_model_matches_team_targets(history_curves):
    # Team-supplied regression targets; the cited JavaScript prototype is not tracked.
    for c, q5 in zip(history_curves, [0.9107, 0.5414]):
        boot = m.bootstrap(c.model_spreads(), R, RF)
        assert m.survival_path(boot.hq)[20] == pytest.approx(q5, abs=0.0005)


def test_history_blank_cell_is_missing_on_that_date_only(history_curves):
    with pytest.raises(ValueError, match="SIG: missing 7Y spread on 2026-10-31"):
        history_curves[0].model_spreads("2026-10-31")
    assert len(history_curves[0].model_spreads("2026-11-19")) == 5


def test_history_accepts_us_dates():
    from cds_data import parse_capiq_history
    c = parse_capiq_history("Date,Ticker,1Y,5Y\n11/19/2026,AAA,10,30\n", "x.csv")[0]
    assert c.dates == [pd.Timestamp("2026-11-19")]


def test_history_reads_contract_and_quote_type_from_source_line():
    # [REF] the data itself: made-up rows under a Source line in the same form as the
    # one-company-per-row export; the terms it states are kept, so no warning is raised
    from cds_data import parse_capiq_history
    text = ("Source: S&P Capital IQ Pro, Credit Default Swaps, Sr. Unsecured USD XR14, "
            "Conventional Spread Mid (bps), month-end history. Recovery 40%.\n\n"
            "Date,Company,Ticker,Coupon,1Y,5Y\n2026-10-31,Acme,AAA,500,10,30\n"
            "2026-11-30,Acme,AAA,500,11,31\n")
    c, = parse_capiq_history(text, "h.csv")
    assert c.contract == "Sr. Unsecured USD XR14, coupon 500 bp"
    assert c.quote_type == "Conventional Spread Mid (bps)"
    assert quote_metadata_warnings({"h.csv": [c]}) == []
    # Without a Source line the terms stay unknown, as before
    bare, = parse_capiq_history(text.split("\n\n", 1)[1], "bare.csv")
    assert (bare.contract, bare.quote_type) == ("coupon 500 bp", "")
    assert quote_metadata_warnings({"bare.csv": [bare]}) != []


@pytest.mark.parametrize("text, msg", [
    ("Date,Ticker,Coupon\n2026-11-19,AAA,100\n", "tenor columns"),
    ("Date,Ticker,1Y,5Y\n19 Nov 2026,AAA,10,30\n", "dates must be"),
    ("Date,Ticker,1Y,5Y\n2026-11-19,AAA,10,abc\n", "AAA: spreads must be"),
    ("Date,Ticker,1Y,5Y\n2026-11-19,AAA,10,-1\n", "negative"),
    ("Date,Ticker,1Y,5Y\n2026-11-19,AAA,10,30\n2026-11-19,AAA,11,31\n", "two rows for 2026-11-19"),
    ("Date,Ticker,1Y,5Y\n", "no rows"),
])
def test_history_bad_files_rejected(text, msg):
    from cds_data import parse_capiq_history
    with pytest.raises(ValueError, match=msg):
        parse_capiq_history(text, "x.csv")


# ---------------------------------------------------------------- combining files
def _hist(text, name):
    from cds_data import parse_capiq_history
    return parse_capiq_history("Date,Company,Ticker,1Y,3Y,5Y,7Y,10Y\n" + text, name)


def test_merge_keeps_every_date_from_both_files():
    from cds_data import merge_curves
    a = _hist("2026-11-19,A Co,AAA,10,20,30,40,50\n", "snap.csv")
    b = _hist("2026-10-31,A Co,AAA,11,21,31,41,51\n2026-11-19,A Co,AAA,10,20,30,40,50\n"
              "2026-11-19,B Co,BBB,1,2,3,4,5\n", "hist.csv")
    merged, notes = merge_curves(a + b)
    assert [c.label for c in merged] == ["AAA", "BBB"] and notes == []
    assert merged[0].dates == [pd.Timestamp("2026-11-19"), pd.Timestamp("2026-10-31")]
    assert merged[0].model_spreads("2026-10-31") == [11, 21, 31, 41, 51]
    assert merged[0].file_name == "snap.csv + hist.csv"


def test_merge_exchange_prefix_and_fill_missing_tenor():
    from cds_data import merge_curves
    a = _hist("2026-11-19,A Co,NYSE:AAA,10,20,30,,50\n", "a.csv")
    b = _hist("2026-11-19,A Co,AAA,10,20,30,40,50\n", "b.csv")
    merged, notes = merge_curves(a + b)
    assert len(merged) == 1 and notes == []
    assert merged[0].model_spreads() == [10, 20, 30, 40, 50]  # 7Y filled from b.csv


def test_merge_conflict_keeps_first_file_and_reports_it():
    from cds_data import merge_curves
    a = _hist("2026-11-19,A Co,AAA,10,20,30,40,50\n", "a.csv")
    b = _hist("2026-11-19,A Co,AAA,10.005,20,35,40,50\n", "b.csv")  # 1Y within 0.01 bp, 5Y not
    merged, notes = merge_curves(a + b)
    assert merged[0].model_spreads() == [10, 20, 30, 40, 50]
    assert len(notes) == 1 and "by up to 5.000 bp on 2026-11-19; kept a.csv" in notes[0]


def test_model_history_skips_dates_with_missing_tenor(history_curves):
    by_date, skipped = history_curves[0].model_history()
    assert list(by_date) == [pd.Timestamp("2026-09-30"), pd.Timestamp("2026-11-19")]
    assert skipped == [pd.Timestamp("2026-10-31")]
    by_date, _ = history_curves[0].model_history(until="2026-10-31")
    assert list(by_date) == [pd.Timestamp("2026-09-30")]


def test_latest_complete_date_skips_blank_newest_row():
    # BLK case: the series ends before the export date, so the newest row is blank
    (c,) = _hist("2026-10-31,B Co,BBB,11,21,31,41,51\n2026-11-19,B Co,BBB,,,,,\n", "h.csv")
    assert c.dates[0] == pd.Timestamp("2026-11-19")
    assert c.latest_complete_date() == pd.Timestamp("2026-10-31")
    assert c.model_spreads(c.latest_complete_date()) == [11, 21, 31, 41, 51]


def test_latest_complete_date_none_when_no_full_curve(curve):
    (c,) = _hist("2026-11-19,C Co,CCC,10,20,30,,50\n", "h.csv")  # 7Y missing
    assert c.latest_complete_date() is None
    assert curve.latest_complete_date() == pd.Timestamp("2026-11-19")  # complete newest kept


# ---------------------------------------------------------------- FRED Treasury file (public)
TREASURY = Path(__file__).parent.parent / "data" / "fred_treasury-yields-quotedates_2026-12-06.csv"


def test_treasury_file_reads_every_date_and_tenor():
    # [REF] the data itself: 41 dates, 5 tenors, values in percent as in the file
    from cds_data import parse_treasury
    t = parse_treasury(TREASURY)
    assert t.shape == (41, 5) and list(t.columns) == [1.0, 3.0, 5.0, 7.0, 10.0]
    assert t.index[0] == pd.Timestamp("2023-10-31") and t.index[-1] == pd.Timestamp("2026-12-06")
    assert t.loc["2026-12-06", 5.0] == 4.85 and t.loc["2023-10-31", 1.0] == 5.44
    assert t.notna().all().all() and t.index.is_monotonic_increasing and t.index.is_unique


def test_treasury_file_has_a_row_for_each_weekend_cds_quote_date():
    # [REF] the data itself: the three CDS quote dates fall on a weekend (Sat, Sat, Sun); the
    # file has a row for each, so the rate is that row's value, not an earlier date's
    from cds_data import parse_treasury, treasury_yield_on
    t = parse_treasury(TREASURY)
    for d, y5 in (("2025-12-06", 3.72), ("2026-06-06", 4.29), ("2026-12-06", 4.85)):
        assert pd.Timestamp(d).day_of_week >= 5
        assert treasury_yield_on(t, d) == y5


def test_treasury_yield_on_exact_earlier_and_too_old():
    from cds_data import parse_treasury, treasury_yield_on
    t = parse_treasury("Date,DGS5\n2026-10-30,4.70\n2026-11-19,4.86\n")
    assert treasury_yield_on(t, "2026-11-19") == 4.86             # same date
    assert treasury_yield_on(t, "2026-10-31") == 4.70             # 1 day later: uses 10/30
    assert treasury_yield_on(t, "2026-11-10") is None             # 11 days after 10/30
    assert treasury_yield_on(t, "2026-10-01") is None             # before the first date
    assert treasury_yield_on(t, "2026-11-19", tenor=10) is None   # tenor not in the file


@pytest.mark.parametrize("text,msg", [
    ("Day,DGS5\n2026-11-19,4.86\n", "first column must be 'Date'"),
    ("Date,5Y\n2026-11-19,4.86\n", "no DGS columns"),
    ("Date,DGS5\n2026-11-19,4.8x\n", "yields must be numbers"),
])
def test_treasury_bad_files_rejected(text, msg):
    from cds_data import parse_treasury
    with pytest.raises(ValueError, match=msg):
        parse_treasury(text, "t.csv")


# ---------------------------------------------------------------- universe with an unfittable name
def test_universe_partial_leaves_out_unfittable_curve_and_keeps_the_rest():
    # [REF] another route: the kept rows equal universe_table on the fittable curves alone.
    # Made-up curve: at R = 80% no hazard rate reaches a 7Y spread of 1,400 bp.
    curves = {"IG": m.PRESETS["Investment grade"], "BAD": [900, 1100, 1200, 1400, 1400],
              "HY": m.PRESETS["High yield"]}
    table, failed = m.universe_table_partial(curves, 0.80, RF)
    assert list(table["Company"]) == ["IG", "HY"]
    assert list(failed) == ["BAD"] and "7Y spread of 1,400 bp is too high" in failed["BAD"]
    alone = m.universe_table({k: curves[k] for k in ("IG", "HY")}, 0.80, RF)
    pd.testing.assert_frame_equal(table, alone)


def test_universe_partial_nothing_failed_equals_universe_table():
    table, failed = m.universe_table_partial(dict(m.PRESETS), R, RF)
    assert failed == {}
    pd.testing.assert_frame_equal(table, m.universe_table(dict(m.PRESETS), R, RF))


def test_universe_partial_all_failed_or_empty_raises():
    with pytest.raises(ValueError, match="No curve can be fitted"):
        m.universe_table_partial({"BAD": [900, 1100, 1200, 1400, 1400]}, 0.80, RF)
    with pytest.raises(ValueError, match="No curves to compare"):
        m.universe_table_partial({}, R, RF)


def test_universe_partial_rate_per_company_equals_one_company_at_a_time():
    # [REF] another route: each row equals the universe table of that company alone at its rate
    curves = {"IG": m.PRESETS["Investment grade"], "HY": m.PRESETS["High yield"]}
    rates = {"IG": 0.0480, "HY": 0.0353}
    table, failed = m.universe_table_partial(curves, R, rates)
    assert failed == {}
    for i, k in enumerate(curves):
        alone = m.universe_table({k: curves[k]}, R, rates[k])
        pd.testing.assert_frame_equal(table.iloc[[i]].reset_index(drop=True), alone)
    with pytest.raises(ValueError, match="No risk-free rate for HY"):
        m.universe_table_partial(curves, R, {"IG": 0.04})


# ---------------------------------------------------------------- team stale-quote flags
FLAGS_TEXT = ("Ticker,From,To,Reason,Checked\n"
              "AAA,2025-01-31,2025-06-30,Held mark,2026-12-08 by hand\n"
              "AAA,2026-01-31,2026-02-28,Held again,\n"
              "BBB,2026-04-30,2026-12-06,Flat long end,\n")


def test_quote_flags_read_and_look_up_windows_inclusive():
    # [REF] the data itself: made-up rows; both window ends are included
    from cds_data import parse_quote_flags, quote_flag
    f = parse_quote_flags(FLAGS_TEXT, "flags.csv")
    assert list(f["Ticker"]) == ["AAA", "AAA", "BBB"]
    assert quote_flag(f, "AAA", "2025-01-31")["Reason"] == "Held mark"     # first day
    assert quote_flag(f, "AAA", "2025-06-30") is not None                   # last day
    assert quote_flag(f, "AAA", "2025-07-31") is None                       # between windows
    assert quote_flag(f, "AAA", "2026-02-28")["Reason"] == "Held again"
    assert quote_flag(f, "BBB", "2026-03-31") is None
    assert quote_flag(f, "CCC", "2026-05-31") is None                       # no flag at all
    assert quote_flag(None, "AAA", "2025-03-31") is None


@pytest.mark.parametrize("text,msg", [
    ("Ticker,From,Reason,Checked\nAAA,2025-01-31,x,\n", "missing column"),
    ("Ticker,From,To,Reason,Checked\n,2025-01-31,2025-02-28,x,\n", "ticker and a reason"),
    ("Ticker,From,To,Reason,Checked\nAAA,2025-01-31,2025-02-28,,\n", "ticker and a reason"),
    ("Ticker,From,To,Reason,Checked\nAAA,31/01/2025,2025-02-28,x,\n", "YYYY-MM-DD"),
    ("Ticker,From,To,Reason,Checked\nAAA,2025-03-31,2025-02-28,x,\n", "From is after To"),
    ("Ticker,From,To,Reason,Checked\nAAA,2025-01-31,2025-06-30,x,\nAAA,2025-06-30,2025-09-30,y,\n",
     "overlap"),
])
def test_quote_flags_bad_files_rejected(text, msg):
    from cds_data import parse_quote_flags
    with pytest.raises(ValueError, match=msg):
        parse_quote_flags(text, "flags.csv")


# ---------------------------------------------------------------- public data matches its documentation
def test_every_published_data_file_is_documented_with_its_terms():
    # [REF] the data itself: every CSV published in data/ must have a row in the README's Data
    # table (by name, or by its folder for data/licensed/extra/); licensed Capital IQ files must be
    # marked "educational use only" there, and each licensed folder must carry the notice that the
    # instructor's permission requires
    root = Path(__file__).parent.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    table = [ln for ln in readme.splitlines() if ln.startswith("| `")]
    rows = {ln.split(" | ")[0]: ln.split(" | ")[-1] for ln in table}
    for f in sorted((root / "data").rglob("*.csv")):
        rel = f.relative_to(root / "data").as_posix()
        key = "licensed/extra/" if rel.startswith("licensed/extra/") else rel
        hits = [cell for cell in rows if f"`{key}`" in cell]
        assert hits, f"{rel} is published but not documented in the README Data table"
        terms = rows[hits[0]].lower()
        if rel.startswith("licensed/"):
            assert "educational use only" in terms, f"{rel}: terms must say educational use only"
    for folder in ("licensed", "licensed/extra"):
        notice = (root / "data" / folder / "README.md").read_text(encoding="utf-8").lower()
        assert "educational use only" in notice and "written permission" in notice, folder
