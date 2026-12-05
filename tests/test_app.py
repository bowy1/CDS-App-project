from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).parent.parent / "app.py"
COMPARE_MODE = "Compare companies vs. universe"


def test_compare_warns_about_unverified_quote_terms_and_keeps_selections():
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not app.exception

    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    assert not app.exception
    warning_text = "\n".join(warning.value for warning in app.warning)
    assert "Quote-convention warning" in warning_text
    assert "capiq_sp100-cds_2026-11-19.csv" in warning_text
    assert "remain included in the benchmark" in warning_text

    app.selectbox(key="main_company_input").set_value("ORCL").run()
    app.multiselect(key="peer_companies_input").set_value(["AMZN", "GOOGL"]).run()
    app.segmented_control(key="mode").set_value("Single curve").run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()

    assert not app.exception
    assert app.selectbox(key="main_company_input").value == "ORCL"
    assert app.multiselect(key="peer_companies_input").value == ["AMZN", "GOOGL"]


def test_history_explains_when_focus_company_has_one_quote_date():
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    app.segmented_control(key="mode").set_value(COMPARE_MODE).run()
    app.selectbox(key="main_company_input").set_value("TSLA").run()

    assert not app.exception
    assert any("No history numbers for TSLA" in item.value for item in app.info)
