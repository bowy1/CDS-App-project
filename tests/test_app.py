from pathlib import Path

import pytest

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "app.py"
COMPARE_MODE = "Compare companies vs. universe"


def test_compare_has_no_quote_warning_for_consistent_files_and_keeps_selections():
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not app.exception

    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    assert not app.exception
    # [REF] the data itself: every file in data/licensed/ states Sr. Unsecured USD XR14,
    # Conventional Spread Mid, so there is nothing to warn about. The warning logic itself is
    # tested in test_data.py (test_quote_metadata_warnings_*).
    warning_text = "\n".join(warning.value for warning in app.warning)
    assert "Quote-convention warning" not in warning_text

    app.selectbox(key="main_company_input").set_value("ORCL").run()
    app.multiselect(key="peer_companies_input").set_value(["AMZN", "GOOGL"]).run()
    app.segmented_control(key="mode").set_value("Single curve").run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()

    assert not app.exception
    assert app.selectbox(key="main_company_input").value == "ORCL"
    assert app.multiselect(key="peer_companies_input").value == ["AMZN", "GOOGL"]


def test_history_shows_12_month_and_3_year_numbers():
    # [REF] the data itself: the history export has TSLA quotes from 10/31/2023 to 12/06/2026,
    # which covers both the 12-month and the 3-year lookback
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("TSLA").run()

    assert not app.exception
    assert not any("No history numbers for TSLA" in item.value for item in app.info)
    text = "\n".join(md.value for md in app.markdown)
    assert "Over the last 12 months" in text and "Over the last 3 years" in text
    assert "not enough history" not in text


def _time_axes(app):
    """{x-axis title: [x range, ...]} for every plotly chart with a 'Years' or 'Quote date' axis."""
    import json
    out = {}
    for ch in app.get("plotly_chart"):
        xa = json.loads(ch.proto.spec)["layout"].get("xaxis", {})
        title = (xa.get("title") or {}).get("text", "")
        if title in ("Years", "Quote date"):
            out.setdefault(title, []).append(xa.get("range"))
    return out


def test_time_axes_never_extend_past_the_data():
    # [REF] the data itself / the model's limits: the model runs to 10 years and the quotes from
    # 10/31/2023 to 12/06/2026. End-of-line labels once stretched the axes to an "11" years tick
    # and a "Jan 2027" date tick with no data; every time axis must now be pinned to the data
    # (single mode keeps 0.2 years of padding so the 10Y marker is not cut in half).
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    single = _time_axes(app)
    assert single["Years"] and all(r == [0, 10.2] for r in single["Years"])

    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("TSLA").run()
    for horizon in ("NTM default prob.", "3Y default prob."):
        app.radio(key="hist_met").set_value(horizon).run()
        assert not app.exception
        axes = _time_axes(app)
        # universe hazard and survival (0-10Y) plus the focus company's detail charts
        assert len(axes["Years"]) == 4 and all(r[0] == 0 and r[1] <= 10.2 for r in axes["Years"])
        assert axes["Quote date"] == [["2023-10-31", "2026-12-06"]], horizon


def test_history_skips_an_unfittable_date_instead_of_dropping_the_company():
    # [REF] the data itself: LUMN's 07/31/2024 curve (5Y 15,097 bp) cannot be fitted at R = 40%
    # and its 10/2023-06/2024 curves lack the 5Y-10Y tenors; the other dates still give history
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("LUMN").run()

    assert not app.exception
    assert not any("LUMN" in w.value and "bootstrap" in w.value for w in app.warning)
    text = "\n".join(md.value for md in app.markdown)
    assert "Over the last 12 months" in text
    note = "\n".join(c.value for c in app.caption if "left out of the history" in c.value)
    assert "incomplete curve: 9 dates, 2023-10-31 to 2024-06-30" in note
    assert "2024-07-31: The 5Y spread of 15,097 bp is too high" in note


def test_flagged_company_is_marked_and_measured_up_to_its_last_unflagged_date():
    # [REF] the data itself: the team flags INTU from 12/31/2024 to 12/06/2026, so its newest
    # unflagged history date is 11/30/2024 (decision 2026-12-08: measure up to that date, keep
    # INTU in the universe averages with a marker)
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("INTU").run()

    assert not app.exception
    assert any("Team flag" in c.value and "INTU 2024-12-31 to 2026-12-06" in c.value
               for c in app.caption)
    assert any("INTU's quote on 2026-12-06 falls in a team-flagged window" in w.value
               for w in app.warning)
    table = next(df.value for df in app.dataframe if "Quote flag" in df.value.columns)
    assert table.loc["INTU", "Quote flag"].startswith("⚠ stale")
    assert any("91 cos." in i and table.loc[i, "Quote flag"] == "" for i in table.index)
    note = "\n".join(c.value for c in app.caption if "left out of the history" in c.value)
    assert "held (stale) mark, team flag: 27 dates, 2024-12-31 to 2026-12-06" in note
    assert "history measured up to 2024-11-30" in note
    text = "\n".join(md.value for md in app.markdown)
    assert "On November 30, 2024 the market priced" in text


def _kpis(app):
    """{label: value as a decimal} for the single-mode KPI cards shown in percent."""
    return {m.label: float(m.value.rstrip("%")) / 100 for m in app.metric if m.value.endswith("%")}


def test_single_mode_handles_boundary_inputs():
    # [REF] limits and direction: with the same spreads, a higher recovery R needs a higher
    # hazard rate (λ ≈ s / (1 - R)), so the 10Y default probability must rise with R; zero
    # spreads mean zero hazard (100% survival); the 20,000 bp input maximum must not crash.
    pd10 = "10Y cumulative default probability"
    out = {}
    for R in (0, 40, 80):
        app = AppTest.from_file(str(APP), default_timeout=120).run()
        app.slider[0].set_value(R).run()
        assert not app.exception and not app.error
        out[R] = _kpis(app)[pd10]
    assert out[0] < out[40] < out[80] and all(0 <= v <= 1 for v in out.values())
    for r in (0.0, 8.0):                                  # rate slider limits, in percent
        app = AppTest.from_file(str(APP), default_timeout=120).run()
        app.slider[1].set_value(r).run()
        assert not app.exception and not app.error and 0 < _kpis(app)[pd10] < 1
    for level, survival, default in ((0.0, 1.0, 0.0), (20000.0, 0.0, 1.0)):
        app = AppTest.from_file(str(APP), default_timeout=120).run()
        for T in (1, 3, 5, 7, 10):
            app.number_input(key=f"s{T}").set_value(level)
        app.run()
        assert not app.exception and not app.error
        k = _kpis(app)
        assert k["5Y survival probability"] == pytest.approx(survival, abs=0.0005)
        assert k[pd10] == pytest.approx(default, abs=0.0005)
    # (A negative spread is refused by the input box itself in the browser; AppTest bypasses
    # that check, so it is covered by the browser check recorded in the README.)


def test_compare_mode_high_recovery_leaves_unfittable_companies_out():
    # [REF] the data itself: at R = 80% no hazard rate reproduces CRWV's 1,365 bp 7Y quote or
    # LUMN's curve, so both are left out with a warning and the other 89 companies stay
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.slider[0].set_value(80).run()
    assert not app.exception
    warn = next(w.value for w in app.warning if "Left out at R = 80%" in w.value)
    assert "CRWV" in warn and "LUMN" in warn
    assert any("**89 companies**" in i.value for i in app.info)


def test_educational_notice_is_shown_with_balanced_bold_markers():
    # [REF] the data itself: the notice is required on every page (instructor's condition for
    # publishing the Capital IQ data); an unclosed ** once showed up as literal asterisks
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    notice = next(w.value for w in app.warning if "educational purposes only" in w.value.lower())
    assert notice.startswith("**For educational purposes only.**") and notice.count("**") % 2 == 0


def _compare_with(main, R=40, date=None):
    app = AppTest.from_file(str(APP), default_timeout=150).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    if date:
        sb = next(s for s in app.selectbox if s.label == "Quote date")
        sb.select_index(next(i for i, o in enumerate(sb.options) if str(o).startswith(date))).run()
    app.selectbox(key="main_company_input").set_value(main).run()
    app.slider[0].set_value(R).run()
    assert not app.exception
    notice = [w.value for w in app.warning if "your main company" in w.value]
    return app, notice


def test_excluded_main_company_gets_its_own_notice_and_fitted_ones_still_show():
    # [REF] the data itself: CRWV's 1,365 bp 7Y quote cannot be fitted at R = 80% but can at 40%;
    # BLK has no quote on 2026-06-06; KO fits at both recoveries. A main company that drops out
    # must be named with its reason where its section would be; one that fits keeps its section.
    app, notice = _compare_with("CRWV", R=80)
    assert len(notice) == 1 and "CRWV, your main company, is not in this comparison" in notice[0]
    assert "1,365 bp" in notice[0] and "Lower the recovery rate" in notice[0]
    assert not any("CRWV vs." in s.value for s in app.subheader)
    app, notice = _compare_with("BLK", date="2026-06-06")
    assert len(notice) == 1 and "no complete 1–10Y curve on the chosen quote date" in notice[0]
    for main, R in (("KO", 80), ("CRWV", 40)):
        app, notice = _compare_with(main, R=R)
        assert notice == [] and any(f"{main} vs." in s.value for s in app.subheader), (main, R)
