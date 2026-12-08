from pathlib import Path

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
