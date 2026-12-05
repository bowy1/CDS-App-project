import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "app.py"
COMPARE_MODE = "Compare companies vs. universe"


def _chart_traces(app, key):
    chart = next(item for item in app.get("plotly_chart") if item.key == key)
    return json.loads(chart.proto.spec)["data"]


def _contrast_ratio(hex_color, opacity=1.0):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    composited = [opacity * value + (1 - opacity) for value in channels]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in composited
    ]
    luminance = sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))
    return 1.05 / (luminance + 0.05)


def _assert_chart_contrast(app):
    for chart in app.get("plotly_chart"):
        for trace in json.loads(chart.proto.spec).get("data", []):
            trace_opacity = trace.get("opacity", 1.0)
            marker = trace.get("marker", {})
            marker_opacity = marker.get("opacity", 1.0)
            for style, opacity in ((trace.get("line", {}), trace_opacity),
                                   (marker, trace_opacity * marker_opacity)):
                colors = style.get("color")
                if isinstance(colors, str):
                    colors = [colors]
                for color in colors or []:
                    if isinstance(color, str) and len(color) == 7 and color.startswith("#"):
                        assert _contrast_ratio(color, opacity) >= 3.0, (
                            f"{color} at opacity {opacity} is below 3:1 against white"
                        )


def test_compare_warns_about_unverified_quote_terms_and_keeps_selections():
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not app.exception

    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    assert not app.exception
    warning_text = "\n".join(warning.value for warning in app.warning)
    assert "Quote-convention warning" in warning_text
    assert "capiq_sp100-cds_2026-11-19.csv" in warning_text
    assert "remain included in the benchmark" in warning_text
    assert any("Data-quality summary" in item.value for item in app.subheader)
    quality_table = next(
        frame.value for frame in app.dataframe if "Source file(s)" in frame.value.columns
    )
    assert not quality_table.empty
    assert {
        "Quote date used", "Newest-date missing tenors", "Contract / quote type",
        "Risk-free rate used", "Incomplete history dates",
    }.issubset(quality_table.columns)

    app.selectbox(key="main_company_input").set_value("ORCL").run()
    app.multiselect(key="peer_companies_input").set_value(["AMZN", "GOOGL", "MSFT"]).run()
    app.segmented_control(key="mode").set_value("Single curve").run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()

    assert not app.exception
    assert app.selectbox(key="main_company_input").value == "ORCL"
    assert app.multiselect(key="peer_companies_input").value == ["AMZN", "GOOGL", "MSFT"]
    traces = {trace["name"]: trace for trace in _chart_traces(app, "cmp_haz")
              if trace.get("name") in {"ORCL", "AMZN", "GOOGL"}}
    assert traces["ORCL"]["marker"]["symbol"] == "circle"
    assert traces["AMZN"]["line"]["dash"] == "dot"
    assert traces["GOOGL"]["line"]["dash"] == "dash"
    assert len({traces[name]["marker"]["symbol"] for name in traces}) == 3
    history_traces = _chart_traces(app, "hist_chart")
    history_lines = {trace["name"]: trace for trace in history_traces
                     if trace.get("mode") == "lines"}
    assert history_lines["ORCL"]["line"]["dash"] == "solid"
    assert history_lines["MSFT"]["line"]["dash"] == "dot"
    # [WCAG 2.2 SC 1.4.11] Meaningful chart strokes have at least 3:1 contrast with the background.
    _assert_chart_contrast(app)


def test_history_explains_when_focus_company_has_one_quote_date():
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("TSLA").run()

    assert not app.exception
    assert any("No history numbers for TSLA" in item.value for item in app.info)


def test_single_curve_scenario_and_sensitivity_controls_update():
    app = AppTest.from_file(str(APP), default_timeout=120).run()

    assert not app.exception
    assert app.number_input(key="what_if_spread_shift").value == 50.0
    assert app.slider(key="what_if_recovery").value == 50
    assert any("Scenario comparison and sensitivity" in item.value for item in app.header)
    assert any("One-way sensitivity" in item.value for item in app.subheader)
    table = next(frame.value for frame in app.dataframe if "Case" in frame.value.columns)
    assert table["Case"].tolist() == [
        "Baseline", "Spread change only", "Recovery change only", "What-if scenario"
    ]
    assert table.loc[0, "Change in 5Y default probability (pp)"] == 0
    assert table.loc[1, "Change in 5Y default probability (pp)"] > 0
    assert table.loc[2, "Change in 5Y default probability (pp)"] > 0
    spread_traces = _chart_traces(app, "scenario_spreads")
    assert spread_traces[0]["marker"]["symbol"] == "circle"
    assert spread_traces[1]["marker"]["symbol"] == "diamond"
    assert spread_traces[1]["line"]["dash"] == "dash"
    # [WCAG 2.2 SC 1.4.11] Check the single-curve and scenario chart palette, including opacity.
    _assert_chart_contrast(app)

    app.number_input(key="what_if_spread_shift").set_value(100.0)
    app.slider(key="what_if_recovery").set_value(60)
    app.run()

    assert not app.exception
    assert app.number_input(key="what_if_spread_shift").value == 100.0
    assert app.slider(key="what_if_recovery").value == 60
    table = next(frame.value for frame in app.dataframe if "Case" in frame.value.columns)
    assert table.loc[1, "Parallel spread shift (bp)"] == 100
    assert table.loc[2, "Recovery rate (%)"] == 60

    # [ID] Zero spread and recovery shocks must reproduce the baseline outputs exactly.
    app.number_input(key="what_if_spread_shift").set_value(0.0)
    app.slider(key="what_if_recovery").set_value(40)
    app.run()
    table = next(frame.value for frame in app.dataframe if "Case" in frame.value.columns)
    for column in ("5Y default probability (%)", "10Y default probability (%)",
                   "5Y RPV01 (years)"):
        assert table.loc[0, column] == table.loc[3, column]
