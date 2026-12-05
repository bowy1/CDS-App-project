"""Streamlit user interface: bootstrapping CDS hazard-rate curves.

Run locally or in a Codespace with:  streamlit run app.py
Streamlit reruns this whole script on every click or input change. See docs/streamlit.md.
All formulas live in cds_model.py and file parsing in cds_data.py; this file only reads inputs
and shows results.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import cds_data as cd
import cds_model as m

st.set_page_config(page_title="CDS Hazard Rate Bootstrapper", page_icon="📉", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(
    """
    <style>
    [data-testid="stSidebar"] {
        position: sticky !important;
        top: 0;
        height: 100vh !important;
        max-height: 100vh;
        align-self: flex-start;
        overflow-y: auto;
    }
    [data-testid="stSidebar"][data-collapsed="true"] {
        min-width: 200px !important;
        width: 200px !important;
        max-width: 200px !important;
        transform: translateX(0) !important;
    }
    [data-testid="stSidebarCollapseButton"] {
        display: none !important;
    }
    [data-testid="stExpandSidebarButton"] {
        display: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Series colours: blue = piecewise bootstrap / highlighted company, orange = Nelson-Siegel,
# gray = credit triangle / other companies, purple = hypothetical what-if curve.
C_PW, C_NS, C_TRI, C_SCEN = "#1d4ed8", "#c2410c", "#374151", "#6d28d9"
PEER_LINE_DASHES = ("dot", "dash", "dashdot", "longdash", "longdashdot")
PEER_MARKERS = (
    "square", "diamond", "triangle-up", "cross", "x", "star", "hexagon", "pentagon",
    "circle-open", "square-open", "diamond-open", "triangle-down",
)
DEFAULT_PRESET = "Investment grade"
LICENSED_DIR = Path(__file__).parent / "data" / "licensed"
DATA_DIR = Path(__file__).parent / "data"
RATE_TENOR = 5  # years: the Treasury yield used as each history date's flat risk-free rate
MODES =("Single curve", "Compare companies vs. universe")
DATA_DISCLAIMER = (
    "**For educational purposes only. Nothing in this app is "
    "investment advice; market quotes may contain errors or be stale. Capital IQ data and "
    "downloads containing it are restricted to the permitted educational use."
)
DL_HELP = "Educational use only: may contain S&P Capital IQ data. Not for reuse or redistribution."


# ---------------------------------------------------------------- cached computations
@st.cache_data(show_spinner="Fitting curves…")
def run_model(spreads: tuple, R: float, r: float):
    boot = m.bootstrap(spreads, R, r)
    ns = m.fit_nelson_siegel(spreads, R, r)
    return boot, ns, m.results_table(spreads, R, r, boot, ns)


@st.cache_data(show_spinner=False)
def parse_file(data: bytes, name: str):
    return cd.parse_capiq_file(data, name)


@st.cache_data(show_spinner="Bootstrapping the universe…")
def run_universe(items: tuple, R: float, rates: tuple):
    """items: ((label, spreads bp), ...); rates: ((label, r decimal), ...), one per company."""
    table, failed = m.universe_table_partial({label: list(s) for label, s in items}, R,
                                             dict(rates))
    return table, m.survival_curves(table), failed

@st.cache_data(show_spinner=False)
def load_treasury():
    """(table, file name, error) for the newest FRED Treasury file in data/; table None if none."""
    files = sorted(DATA_DIR.glob("fred_treasury-yields-*.csv"))
    if not files:
        return None, "", ""
    try:
        return cd.parse_treasury(files[-1]), files[-1].name, ""
    except ValueError as err:
        return None, files[-1].name, str(err)


def _load_preset(name: str) -> None:
    for T, s in zip(m.MATURITIES, m.PRESETS[name]):
        st.session_state[f"s{T}"] = float(s)


def _remember_main_company() -> None:
    st.session_state["main_company_selection"] = st.session_state["main_company_input"]


def _remember_peer_companies() -> None:
    st.session_state["peer_company_selection"] = list(st.session_state["peer_companies_input"])


def _layout(fig: go.Figure, ytitle: str, ytick: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
        xaxis=dict(title="Years", range=[0, 10.2], dtick=1),
        yaxis=dict(title=ytitle, tickformat=ytick),
    )
    return fig


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    with st.container(border=True):
        mode = st.segmented_control(
            "Choose mode",
            MODES,
            default=MODES[0],
            required=True,
            format_func=lambda value: "Compare" if value == MODES[1] else value,
            help="Compare companies across the peer universe.",
            width="stretch",
            key="mode",
        )
    st.divider()

    curves, labels = [], []
    quote_warnings = []
    source_files, source_errors, merge_notes, treasury_error = [], [], [], ""
    tsy, tsy_file, use_tsy = None, "", False  # Treasury rates: compare mode only
    if mode == MODES[0]:
        if "s1" not in st.session_state:
            _load_preset(DEFAULT_PRESET)
        st.header("Spread curve")
        st.caption("Load a hypothetical spread curve:")
        for name in m.PRESETS:
            st.button(name, on_click=_load_preset, args=(name,), width="stretch")
        spreads = [
            st.number_input(f"{T}Y CDS spread (bp)", min_value=0.0, max_value=20000.0, step=5.0,
                            key=f"s{T}", format="%.2f")
            for T in m.MATURITIES
        ]
        st.caption("Spreads in basis points per year (100 bp = 1% of notional per year).")
    else:
        st.header("Peer universe")
        # Every Capital IQ file in data/licensed/ is loaded; the same company in several files is
        # combined into one curve with all its quote dates (cds_data.merge_curves).
        local = sorted(LICENSED_DIR.glob("*.csv")) if LICENSED_DIR.exists() else []
        sources = [(p.name, p.read_bytes()) for p in local]
        source_files = [name for name, _ in sources]
        parsed, parsed_by_file = [], {}
        for name, data in sources:
            try:
                file_curves = parse_file(data, name)
                parsed.extend(file_curves)
                parsed_by_file[name] = file_curves
            except ValueError as err:
                source_errors.append(f"{name}: {err}")
                st.warning(f"Skipped a data file: {err}")
        quote_warnings = cd.quote_metadata_warnings(parsed_by_file)
        universe, merge_notes = cd.merge_curves(parsed)
        for msg in merge_notes:
            st.warning(f"Files disagree: {msg}")
        curves, labels = universe, cd.unique_labels(universe)

        default_name = "S&P 100" if any("sp100" in n.lower().replace("&", "")
                                        for n, _ in sources) else "Peer universe"
        universe_name = st.text_input("Universe name (for labels)", default_name)
        common = sorted(set.intersection(*(set(c.dates) for c in curves)), reverse=True) \
            if curves else []
        date_choice = st.selectbox(
            "Quote date", ["Latest in each file", *common],
            format_func=lambda d: d if isinstance(d, str) else f"{d:%Y-%m-%d}",
            help="Specific dates are listed only when every loaded file has them.",
        )
        bench_stat = st.radio("Average", ["Mean", "Median"], horizontal=True,
                              help="Benchmark = mean or median of each number across every "
                                   "company in the universe. The median is less affected by "
                                   "a few distressed names.").lower()
        tsy, tsy_file, tsy_err = load_treasury()
        treasury_error = tsy_err
        if tsy_err:
            st.warning(f"Treasury file not used: {tsy_err}")
        use_tsy = tsy is not None and st.radio(
            "Risk-free rate",
            [f"{RATE_TENOR}Y Treasury yield on each quote date (FRED)", "Flat r (slider below)"],
            key="rate_source",
            help=f"The model takes one flat rate per curve. With the first option every curve, in "
                 f"the tables and in the history, uses the {RATE_TENOR}-year Treasury yield of its "
                 "own quote date; with the second, every curve uses the slider's r.",
        ).startswith(f"{RATE_TENOR}Y")

        names = {lab: c.entity for lab, c in zip(labels, curves)}
        if labels:
            saved_main = st.session_state.get("main_company_selection")
            if saved_main not in labels:
                saved_main = labels[0]
            st.session_state["main_company_input"] = saved_main
            main_company = st.selectbox(
                "Main company",
                labels,
                format_func=lambda lab: f"{lab} · {names[lab]}"
                if names[lab] and names[lab] != lab else lab,
                key="main_company_input",
                on_change=_remember_main_company,
                help="Search by ticker or company name. This company is included automatically.",
            )
            st.session_state["main_company_selection"] = main_company

            peer_options = [lab for lab in labels if lab != main_company]
            saved_peers = st.session_state.get("peer_company_selection")
            if saved_peers is None:
                saved_peers = peer_options[:min(4, cd.MAX_COMPS - 1)]
            saved_peers = [lab for lab in saved_peers if lab in peer_options]
            st.session_state["peer_companies_input"] = saved_peers[:cd.MAX_COMPS - 1]
            comps = st.multiselect(
                f"Optional peer companies (up to {cd.MAX_COMPS - 1})",
                peer_options,
                max_selections=cd.MAX_COMPS - 1,
                format_func=lambda lab: f"{lab} · {names[lab]}"
                if names[lab] and names[lab] != lab else lab,
                key="peer_companies_input",
                on_change=_remember_peer_companies,
                placeholder="Type a ticker or company name",
                help="The main company is included automatically. Your peer selection is kept "
                "when you switch modes in this session.",
            )
            st.session_state["peer_company_selection"] = list(comps)
        else:
            main_company, comps = None, []

    st.divider()
    R = st.slider("Recovery rate R (%)", 0, 80, 40, 1,
                  help="Share of notional recovered after default. 40% is the market convention "
                       "for senior unsecured debt, and the one Capital IQ uses to convert "
                       "upfront quotes into conventional spreads.") / 100
    r = st.slider("Risk-free rate r (%, flat, continuously compounded)", 0.0, 8.0, 4.0, 0.25) / 100
    if mode == MODES[1] and use_tsy:
        st.caption(f"Not used while the {RATE_TENOR}Y Treasury option is on, except for a quote "
                   "date with no Treasury yield (listed on the page).")
    st.caption("Assumptions: premiums paid quarterly, with accrued premium on default; one flat "
               "risk-free rate for all maturities.")


def rate_on(d) -> tuple:
    """(r as a continuously compounded decimal, Treasury yield in % or None) for quote date d.

    The 5Y Treasury yield of that date when that option is on and a yield exists; else the
    sidebar's flat r (the yield is then None)."""
    y = cd.treasury_yield_on(tsy, d, RATE_TENOR) if mode == MODES[1] and use_tsy else None
    return (m.cmt_to_continuous(y), y) if y is not None else (r, None)


# ---------------------------------------------------------------- single-curve detail
def render_detail(spreads: list, key: str, r_used: float | None = None,
                  include_scenarios: bool = False) -> None:
    """KPIs, charts and table for one spread curve (bp); r_used overrides the sidebar's r."""
    rr = r if r_used is None else r_used
    try:
        boot, ns, df = run_model(tuple(spreads), R, rr)
    except ValueError as err:
        st.error(f"Cannot fit these inputs: {err}")
        return

    Q_pw = m.survival_path(boot.hq)
    Q_ns = m.survival_path(m.ns_quarter_hazard(ns))
    t_grid = m.DT * np.arange(len(Q_pw))
    rmse = m.rmse_bp(df["NS spread (bp)"], df["Market spread (bp)"])
    shape = m.curve_shape(spreads)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("5Y survival probability", f"{Q_pw[20]:.1%}", border=True,
              help="Bootstrap: chance of no default within 5 years (risk-neutral).")
    k2.metric("10Y cumulative default probability", f"{1 - Q_pw[40]:.1%}", border=True,
              help="Bootstrap: 1 − Q(10), chance of default within 10 years (risk-neutral).")
    k3.metric("Nelson-Siegel fit RMSE", f"{rmse:.1f} bp", border=True,
              help="Root-mean-square gap between the smooth curve's spreads and the input spreads.")
    k4.metric("Curve shape", shape, border=True,
              help="Compares 10Y and 1Y spreads (±2% band counts as flat).")

    shape_text = {
        "Upward": "spreads rise with maturity: the market sees default risk building over time",
        "Inverted": "short spreads exceed long ones: near-term default risk dominates; "
                    "if the company survives the next few years, its risk is expected to fall",
        "Flat": "spreads are roughly the same at every maturity: stable default risk over time",
    }[shape]
    st.write(
        f"**Reading the numbers.** With these spreads and a {R:.0%} recovery rate, the prices "
        f"imply a {Q_pw[20]:.1%} chance the company survives 5 years and a {1 - Q_pw[40]:.1%} "
        f"chance it defaults within 10 years. The curve is **{shape.lower()}**: {shape_text}. "
        "These are *risk-neutral* probabilities: they include the premium investors charge for "
        "bearing credit risk, so they are usually higher than historical default rates."
    )

    if boot.flagged:
        tenors = ", ".join(f"{T}Y" for T in boot.flagged)
        st.warning(
            f"⚠️ The {tenors} spread is too low relative to shorter tenors: an exact fit would "
            "need a negative hazard rate, so λ was floored at 0 on that interval and that quote "
            "is **not** repriced exactly (see the 'Bootstrap repriced' column). A curve this "
            "inverted points to stale quotes or an arbitrage."
        )

    step_x = [0, *m.MATURITIES]
    step_y = [*boot.lambdas, boot.lambdas[-1]]
    fine = np.linspace(0, 10, 201)
    fig_h = go.Figure([
        go.Scatter(x=step_x, y=step_y, mode="lines", line_shape="hv", name="Piecewise bootstrap",
                   line=dict(color=C_PW, width=2.5), hovertemplate="%{y:.2%}"),
        go.Scatter(x=fine, y=m.nelson_siegel_hazard(fine, *ns), mode="lines",
                   name="Nelson-Siegel", line=dict(color=C_NS, width=2.5, dash="dash"),
                   hovertemplate="%{y:.2%}"),
        go.Scatter(x=list(m.MATURITIES), y=df["Triangle λ"], mode="markers",
                   name="Credit triangle S/(1−R)",
                   marker=dict(color=C_TRI, size=9, symbol="diamond"), hovertemplate="%{y:.2%}"),
    ])
    _layout(fig_h, "Hazard rate λ (per year)", ".1%").update_yaxes(rangemode="tozero")
    fig_q = go.Figure([
        go.Scatter(x=t_grid, y=Q_pw, mode="lines", name="Piecewise bootstrap",
                   line=dict(color=C_PW, width=2.5), hovertemplate="%{y:.2%}"),
        go.Scatter(x=t_grid, y=Q_ns, mode="lines", name="Nelson-Siegel",
                   line=dict(color=C_NS, width=2.5, dash="dash"), hovertemplate="%{y:.2%}"),
    ])
    _layout(fig_q, "Survival probability Q(t)", ".0%")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Hazard rate λ(t)")
        st.plotly_chart(fig_h, config={"displayModeBar": False}, key=f"{key}_haz")
        st.caption("Default intensity per year. The staircase holds λ flat between quoted tenors; "
                   "the diamonds are the quick credit-triangle estimate, roughly the *average* λ "
                   "to each maturity, so at longer tenors they sit below a rising staircase and "
                   "above a falling one.")
    with c2:
        st.subheader("Survival probability Q(t)")
        st.plotly_chart(fig_q, config={"displayModeBar": False}, key=f"{key}_surv")
        st.caption("Chance of no default by year t. The two methods usually nearly coincide "
                   "because both are fitted to the same spreads.")

    st.subheader("Results by maturity")
    pct_cols = ["Triangle λ", "Bootstrap λ", "Bootstrap Q(T)", "NS λ(T)", "NS Q(T)"]
    show = df.copy()
    show[pct_cols] = show[pct_cols] * 100
    fmt = {c: st.column_config.NumberColumn(f"{c} (%)", format="%.2f") for c in pct_cols}
    fmt |= {c: st.column_config.NumberColumn(c, format="%.1f")
            for c in ["Market spread (bp)", "Bootstrap repriced (bp)", "NS spread (bp)",
                      "NS error (bp)"]}
    fmt["Tenor (years)"] = st.column_config.NumberColumn("Tenor (years)", format="%dY")
    st.dataframe(show, hide_index=True, column_config=fmt)
    st.caption("Bootstrap λ applies over the interval ending at that tenor (the 3Y row is λ "
               "between years 1 and 3). NS λ(T) is the smooth curve's value at T. The bootstrap "
               "reprices every quote; the 'NS error' column shows what the smooth curve gives up.")
    csv = df.rename(columns={c: f"{c} (decimal)" for c in pct_cols}).to_csv(index=False)
    st.download_button("Download table (CSV)", csv, file_name=f"cds_hazard_{key}.csv",
                       mime="text/csv", key=f"{key}_dl", help=DL_HELP)
    if include_scenarios:
        render_scenario_analysis(spreads, boot)


def render_scenario_analysis(spreads: list, base_boot: m.BootstrapResult) -> None:
    """Compare spreads in bp and annual-decimal R/r using model times in years."""
    st.divider()
    st.header("Scenario comparison and sensitivity")
    st.caption(
        "The current input curve is the baseline. Every what-if case is hypothetical, not an "
        "observed market quote; a parallel shift adds the same basis-point change at each tenor."
    )
    left, right = st.columns(2)
    with left:
        scenario_label = st.text_input(
            "What-if case label", value="What-if scenario", key="what_if_label"
        ).strip() or "What-if scenario"
        spread_shift = st.number_input(
            "Parallel spread shift (bp)", min_value=-float(min(spreads)),
            max_value=20_000.0, value=50.0, step=25.0, key="what_if_spread_shift",
            help="The same change is added to the 1Y, 3Y, 5Y, 7Y and 10Y spreads.",
        )
    with right:
        base_recovery_pct = int(round(R * 100))
        scenario_recovery_default = (
            base_recovery_pct + 10 if base_recovery_pct <= 70 else base_recovery_pct - 10
        )
        scenario_R = st.slider(
            "What-if recovery rate (%)", 0, 80, scenario_recovery_default, 1,
            key="what_if_recovery",
            help="Recovery is the assumed share of notional recovered after default.",
        ) / 100

    base_metrics = m.curve_metrics(spreads, R, r)
    cases = [
        ("Baseline", 0.0, R),
        ("Spread change only", spread_shift, R),
        ("Recovery change only", 0.0, scenario_R),
        (scenario_label, spread_shift, scenario_R),
    ]
    rows = []
    for label, shift, recovery in cases:
        case_spreads = np.asarray(spreads, dtype=float) + shift
        try:
            metrics = m.curve_metrics(case_spreads, recovery, r)
        except ValueError as err:
            st.error(f"Cannot fit the {label} case: {err}")
            return
        rows.append({
            "Case": label,
            "Parallel spread shift (bp)": shift,
            "Recovery rate (%)": recovery * 100,
            "5Y default probability (%)": metrics["5Y default prob."] * 100,
            "Change in 5Y default probability (pp)": (
                metrics["5Y default prob."] - base_metrics["5Y default prob."]
            ) * 100,
            "10Y default probability (%)": metrics["10Y default prob."] * 100,
            "Change in 10Y default probability (pp)": (
                metrics["10Y default prob."] - base_metrics["10Y default prob."]
            ) * 100,
            "5Y RPV01 (years)": metrics["5Y RPV01 (years)"],
        })

    st.subheader("One-way sensitivity")
    st.write(
        "The two middle rows change one input at a time; the final row combines both changes. "
        "Probability changes are percentage points (pp) versus the baseline."
    )
    sensitivity = pd.DataFrame(rows)
    columns = {
        "Parallel spread shift (bp)": st.column_config.NumberColumn(
            "Parallel spread shift (bp)", format="%.1f"
        ),
        "Recovery rate (%)": st.column_config.NumberColumn("Recovery rate (%)", format="%.1f"),
        "5Y default probability (%)": st.column_config.NumberColumn(
            "5Y default probability (%)", format="%.2f"
        ),
        "Change in 5Y default probability (pp)": st.column_config.NumberColumn(
            "Change in 5Y default probability (pp)", format="%+.2f"
        ),
        "10Y default probability (%)": st.column_config.NumberColumn(
            "10Y default probability (%)", format="%.2f"
        ),
        "Change in 10Y default probability (pp)": st.column_config.NumberColumn(
            "Change in 10Y default probability (pp)", format="%+.2f"
        ),
        "5Y RPV01 (years)": st.column_config.NumberColumn("5Y RPV01 (years)", format="%.3f"),
    }
    st.dataframe(sensitivity, hide_index=True, column_config=columns)

    scenario_spreads = np.asarray(spreads, dtype=float) + spread_shift
    try:
        scenario_boot = m.bootstrap(scenario_spreads, scenario_R, r)
    except ValueError as err:
        st.error(f"Cannot fit the {scenario_label} curve: {err}")
        return

    base_Q, scenario_Q = m.survival_path(base_boot.hq), m.survival_path(scenario_boot.hq)
    t_grid = m.DT * np.arange(len(base_Q))
    step_x = [0, *m.MATURITIES]
    fig_s = go.Figure([
        go.Scatter(x=m.MATURITIES, y=spreads, mode="lines+markers", name="Baseline",
                   line=dict(color=C_PW, width=2.5), marker=dict(symbol="circle", size=7)),
        go.Scatter(x=m.MATURITIES, y=scenario_spreads, mode="lines+markers",
                   name=f"{scenario_label} (hypothetical)",
                   line=dict(color=C_SCEN, width=2.5, dash="dash"),
                   marker=dict(symbol="diamond", size=8)),
    ])
    _layout(fig_s, "CDS spread (bp)", ",.0f")
    fig_h = go.Figure([
        go.Scatter(x=step_x, y=[*base_boot.lambdas, base_boot.lambdas[-1]], mode="lines+markers",
                   line_shape="hv", name="Baseline", line=dict(color=C_PW, width=2.5),
                   marker=dict(symbol="circle", size=6)),
        go.Scatter(x=step_x, y=[*scenario_boot.lambdas, scenario_boot.lambdas[-1]],
                   mode="lines+markers", line_shape="hv", name=f"{scenario_label} (hypothetical)",
                   line=dict(color=C_SCEN, width=2.5, dash="dash"),
                   marker=dict(symbol="diamond", size=7)),
    ])
    _layout(fig_h, "Hazard rate λ (per year)", ".1%").update_yaxes(rangemode="tozero")
    fig_q = go.Figure([
        go.Scatter(x=t_grid, y=base_Q, mode="lines", name="Baseline",
                   line=dict(color=C_PW, width=2.5)),
        go.Scatter(x=t_grid, y=scenario_Q, mode="lines",
                   name=f"{scenario_label} (hypothetical)",
                   line=dict(color=C_SCEN, width=2.5, dash="dash")),
    ])
    _layout(fig_q, "Survival probability Q(t)", ".0%")

    spread_tab, hazard_tab, survival_tab = st.tabs(
        ["Spread curves", "Hazard rates", "Survival probabilities"]
    )
    with spread_tab:
        st.plotly_chart(fig_s, config={"displayModeBar": False}, key="scenario_spreads")
    with hazard_tab:
        st.plotly_chart(fig_h, config={"displayModeBar": False}, key="scenario_haz")
    with survival_tab:
        st.plotly_chart(fig_q, config={"displayModeBar": False}, key="scenario_surv")
    st.caption(
        "Solid blue is the baseline; dashed purple is the hypothetical case. The spread and hazard "
        "charts also distinguish them with circle versus diamond markers, so color is not the only cue."
    )


# ---------------------------------------------------------------- comparison
C_COMP, C_UNIV = "#1f2937", "#374151"  # other compared companies; rest of the universe


def _fmt(metric: str, v: float) -> str:
    unit = m.METRICS[metric]
    return {"bp": f"{v:,.1f} bp", "pct": f"{v:.2%}", "years": f"{v:.2f} y"}[unit]


def _scale(metric: str):
    """(multiplier, axis suffix) to show a metric on a chart."""
    return (100, " (%)") if m.METRICS[metric] == "pct" else (1, "")


@st.cache_data(show_spinner="Bootstrapping every quote date…")
def run_history(items: tuple, R: float, rates: tuple):
    """items: ((date, spreads bp), ...); rates: ((date, r decimal), ...), one per date."""
    return m.default_prob_history({d: list(s) for d, s in items}, R, dict(rates))



HORIZON_LABEL = {"NTM default prob.": "Next 12 months (NTM)",
                 "3Y default prob.": "Next 3 years"}


def render_history(src: dict, picked: list, focus) -> None:
    """NTM and 3-year default probability over time for the compared companies, with the change,
    high, low and average over the last 12 and 36 months (LTM and 3 years back)."""
    st.subheader("Default probability over time")
    hist, as_of, short, fallback = {}, {}, [], set()
    for label in picked:
        c, d = src[label]
        by_date, _ = c.model_history(until=d)
        if len(by_date) < 2:
            short.append(label)
            continue
        rates = {}
        for k in by_date:
            rates[k], y = rate_on(k)
            if use_tsy and y is None:
                fallback.add(k)
        try:
            hist[label] = run_history(tuple((k, tuple(v)) for k, v in by_date.items()), R,
                                      tuple(rates.items()))
            as_of[label] = d
        except ValueError as err:
            st.warning(f"{label}: cannot bootstrap every date ({err})")
    if not hist:
        if focus in short:
            st.info(f"No history numbers for {focus}: only one quote date is available. At least "
                    "two quote dates are needed to calculate changes over time. Save a Capital IQ "
                    "history export in `data/licensed/` to see how its default risk has moved.")
        else:
            st.info("None of the compared companies has more than one quote date. Save a Capital IQ "
                    "history export (one row per company per month) in `data/licensed/` to see "
                    "how their default risk has moved.")
        return
    if focus in short:
        st.info(f"No history numbers for {focus}: only one quote date is available. At least two "
                "quote dates are needed to calculate changes over time. Other selected companies "
                "with enough history can still appear below.")
    st.write(
        "Each quote date's CDS curve is bootstrapped on its own, giving the market's "
        "(risk-neutral) probability that the company defaults **within the next 12 months "
        "(NTM)** or **within the next 3 years**, as priced on that date. The table shows how that "
        "number moved over the **last 12 months (LTM)** and the **last 3 years**."
    )
    met = st.radio("Horizon", list(m.HISTORY_METRICS), format_func=HORIZON_LABEL.get,
                   horizontal=True, key="hist_met")

    # ---- focus company in words and numbers
    if focus in hist:
        lb12 = {n: m.lookback(hist[focus][n], 12, as_of[focus]) for n in m.HISTORY_METRICS}
        lb36 = {n: m.lookback(hist[focus][n], 36, as_of[focus]) for n in m.HISTORY_METRICS}
        kp = st.columns(4)
        for col, (name, lbs, span) in zip(kp, [(n, lb, s) for n in m.HISTORY_METRICS
                                                for lb, s in ((lb12, "12 months"),
                                                              (lb36, "3 years"))]):
            lb = lbs[name]
            delta = None if lb["start"] is None else \
                f"{lb['change'] * 100:+.2f} pp since {lb['start']:%b %Y}"
            col.metric(f"{HORIZON_LABEL[name]}: change over {span}", f"{lb['now']:.2%}",
                       delta=delta, delta_color="inverse", border=True,
                       help=f"{focus}'s {HORIZON_LABEL[name].lower()} default probability on "
                            f"{lb['as_of']:%Y-%m-%d}, and its change since the quote date "
                            f"closest to {span} earlier.")
        a, b = lb12[met], lb36[met]
        words = [f"**Reading the numbers.** On {a['as_of']:%B %d, %Y} the market priced a "
                 f"**{a['now']:.2%}** chance that **{focus}** defaults "
                 f"within the {HORIZON_LABEL[met].lower().replace(' (ntm)', '')}."]
        for lb, span in ((a, "12 months"), (b, "3 years")):
            if lb["start"] is None:
                words.append(f"There is not enough history to look back {span}.")
            else:
                words.append(
                    f"Over the last {span} it {'rose' if lb['change'] > 0 else 'fell'} by "
                    f"{abs(lb['change']) * 100:.2f} percentage points from {lb['then']:.2%} "
                    f"({lb['start']:%b %Y}), ranging from {lb['low']:.2%} to {lb['high']:.2%} "
                    f"(average {lb['average']:.2%}).")
        st.write(" ".join(words))

    # ---- chart
    fig = go.Figure()
    history_labels = [p for p in hist if p != focus] + ([focus] if focus in hist else [])
    peer_index = 0
    for label in history_labels:
        h, hi = hist[label][met], label == focus
        color = C_PW if hi else C_COMP
        if hi:
            dash, marker = "solid", "circle"
        else:
            dash = PEER_LINE_DASHES[peer_index % len(PEER_LINE_DASHES)]
            marker = PEER_MARKERS[peer_index % len(PEER_MARKERS)]
            peer_index += 1
        fig.add_scatter(x=h.index, y=h.to_numpy(), mode="lines", name=label,
                        line=dict(color=color, width=3 if hi else 1.8, dash=dash),
                        hovertemplate=f"{label}, %{{x|%Y-%m-%d}}: %{{y:.2%}}<extra></extra>")
        fig.add_scatter(x=[h.index[-1]], y=[h.iloc[-1]], mode="markers", name=label,
                        showlegend=False, marker=dict(color=color, size=9, symbol=marker),
                        hovertemplate=f"{label}, latest: %{{y:.2%}}<extra></extra>")
        fig.add_annotation(x=h.index[-1], y=h.iloc[-1], text=label, showarrow=False,
                           xanchor="left", xshift=4, font=dict(size=11, color=color))
    fig.update_layout(height=420, margin=dict(l=10, r=40, t=10, b=10), hovermode="closest",
                      showlegend=False, xaxis=dict(title="Quote date"),
                      yaxis=dict(title=f"{HORIZON_LABEL[met]} default probability",
                                 tickformat=".1%", rangemode="tozero"))
    st.plotly_chart(fig, config={"displayModeBar": False}, key="hist_chart")
    st.caption(
        "The focus company is solid with a circle at its latest quote; other selected companies "
        "use distinct line styles and latest-quote marker shapes. Names label each series."
    )

    # ---- table: LTM and 3 years back for every compared company
    rows, export = {}, {}
    for label, h in hist.items():
        row = {"As of": as_of[label].date(), "Now (%)": h[met].loc[as_of[label]] * 100}
        out = {"As of": as_of[label].date()}
        for months, tag in ((12, "12M"), (36, "3Y")):
            for name in m.HISTORY_METRICS:
                lb = m.lookback(h[name], months, as_of[label])
                start = lb["start"].date() if lb["start"] is not None else None
                out |= {f"{name} now (decimal)": lb["now"], f"{name} {tag} start date": start,
                        f"{name} {tag} change (decimal)": lb["change"],
                        f"{name} {tag} high (decimal)": lb["high"],
                        f"{name} {tag} low (decimal)": lb["low"],
                        f"{name} {tag} average (decimal)": lb["average"]}
                if name == met:
                    row |= {f"{tag} from": start, f"{tag} change (pp)": lb["change"] * 100,
                            f"{tag} high (%)": lb["high"] * 100, f"{tag} low (%)": lb["low"] * 100,
                            f"{tag} average (%)": lb["average"] * 100}
        rows[label], export[label] = row, out
    tbl = pd.DataFrame.from_dict(rows, orient="index")
    fmt = {c: st.column_config.NumberColumn(c, format="%.2f") for c in tbl.columns
           if c.endswith("(%)") or c.endswith("(pp)")}
    st.markdown(f"**{HORIZON_LABEL[met]} default probability: last 12 months and last 3 years**")
    st.dataframe(tbl, column_config=fmt)
    if use_tsy:
        last = max(as_of.values())
        y_last = cd.treasury_yield_on(tsy, last, RATE_TENOR)
        example = "" if y_last is None else (
            f" For example, on {last:%Y-%m-%d} the {RATE_TENOR}Y yield was {y_last:.2f}%, so "
            f"r = 2·ln(1 + {y_last / 100:.4f}/2) = {m.cmt_to_continuous(y_last):.2%}.")
        rate_text = (
            f"each date's own flat r = the {RATE_TENOR}-year Treasury yield on that date "
            f"(FRED, `{tsy_file}`; last business day on or before the quote date), converted from "
            "a semiannual bond yield to continuous compounding." + example +
            " **Assumption:** one rate for all maturities on each date, not a full yield curve.")
        if fallback:
            rate_text += (f" No Treasury yield within {cd.RATE_MAX_GAP_DAYS} days for "
                          f"{', '.join(f'{d:%Y-%m-%d}' for d in sorted(fallback))}; those dates "
                          f"use the sidebar's r = {r:.2%}.")
    else:
        rate_text = (f"a flat r = {r:.2%} from the sidebar applied to **every** past date (an "
                     "assumption: rates have moved over these years).")
        if tsy is None:
            rate_text += " No Treasury file found in `data/`."
    st.caption(
        f"Risk-neutral probabilities, from each date's curve with R = {R:.0%} and {rate_text} "
        "'12M from' / '3Y from' is the quote date closest to exactly 12 or 36 months before the "
        f"as-of date (within {m.LOOKBACK_TOL_DAYS} days; blank if there is no such quote). High, "
        "low and average use every quote date from that date to the as-of date, each counted "
        "once. Change is in percentage points (pp)."
    )
    other_short = [label for label in short if label != focus]
    if other_short:
        st.caption(f"No history loaded for: {', '.join(other_short)} (one quote date only).")
    st.download_button("Download history table (CSV, both horizons)",
                       pd.DataFrame.from_dict(export, orient="index").to_csv(),
                       file_name="cds_default_prob_history.csv", mime="text/csv", key="hist_dl",
                       help=DL_HELP)


def rate_sentence(rate_of: dict, src: dict) -> str:
    """One sentence saying which risk-free rate the universe table used (for the info box)."""
    if not use_tsy:
        return f"**Risk-free rate:** a flat r = {r:.2%} (sidebar) for every company (assumption)."
    by_date = {}
    for k, (rk, y) in rate_of.items():
        if k in src:
            by_date.setdefault(src[k][1], (rk, y))
    parts = [f"{d:%Y-%m-%d}: {y:.2f}% → r = {rk:.2%}" if y is not None
             else f"{d:%Y-%m-%d}: no Treasury yield, sidebar r = {rk:.2%}"
             for d, (rk, y) in sorted(by_date.items())]
    return (f"**Risk-free rate:** the {RATE_TENOR}-year Treasury yield on each company's quote "
            f"date (FRED), converted to continuous compounding, r = 2·ln(1 + y/2) "
            f"({'; '.join(parts)}). Assumption: one rate for all maturities.")


def render_data_quality_summary(source_files: list, source_errors: list, merge_notes: list,
                                quote_warnings: list, quote_rows: list, missing_quotes: list,
                                model_exclusions: dict, treasury_error: str,
                                modeled_count: int) -> None:
    """Show quote dates, spreads in bp, risk-free rates in percent, gaps and fallbacks."""
    parsed_files = len(source_files) - len(source_errors)
    date_fallbacks = sum(row["Quote date status"].startswith("Fallback") for row in quote_rows)
    rate_fallbacks = sum(row["Risk-free rate used"].startswith("Fallback") for row in quote_rows)
    history_rate_fallbacks = sum(row["Historical rate fallback count"] for row in quote_rows)

    st.subheader("Data-quality summary")
    summary = st.columns(6)
    summary[0].metric("Files parsed", f"{parsed_files}/{len(source_files)}")
    summary[1].metric("Curves modeled", modeled_count)
    summary[2].metric("Missing quote curves", len(missing_quotes))
    summary[3].metric("Older quote fallbacks", date_fallbacks)
    summary[4].metric("Quote-date rate fallbacks", rate_fallbacks)
    summary[5].metric("File conflicts", len(merge_notes))
    if history_rate_fallbacks:
        st.caption(
            f"{history_rate_fallbacks} historical company-date(s) also use the flat sidebar rate "
            "because no nearby Treasury yield is available; see the per-company details."
        )

    with st.expander("Source files, quote dates, terms and rates"):
        st.write("Files scanned: " + (", ".join(source_files) if source_files else "none"))
        if quote_rows:
            st.dataframe(pd.DataFrame(quote_rows), hide_index=True)
        else:
            st.info("No company curves with a usable quote date were available.")

    issues = []
    issues.extend(f"Could not parse source file: {item}" for item in source_errors)
    issues.extend(f"Quote convention: {item}" for item in quote_warnings)
    issues.extend(f"Merge conflict: {item}" for item in merge_notes)
    issues.extend(f"Missing quote: {item}" for item in missing_quotes)
    issues.extend(f"Model exclusion: {label}: {reason}"
                  for label, reason in model_exclusions.items())
    issues.extend(
        f"{row['Company']}: newest quote is missing {row['Newest-date missing tenors']}"
        for row in quote_rows if row["Newest-date missing tenors"] != "None"
    )
    rate_gaps = [
        row["Company"] for row in quote_rows
        if row["Risk-free rate used"].startswith("Fallback")
    ]
    if rate_gaps:
        issues.append("Quote-date Treasury fallback to the sidebar rate: " + ", ".join(rate_gaps))
    history_gap_companies = [
        row["Company"] for row in quote_rows if row["Incomplete history dates"] != "None"
    ]
    if history_gap_companies:
        issues.append(
            "Incomplete historical quotes for " + ", ".join(history_gap_companies)
            + "; exact dates are in the source table."
        )
    if history_rate_fallbacks:
        issues.append(
            f"{history_rate_fallbacks} historical company-date(s) use the sidebar rate; "
            "exact dates are in the source table."
        )
    if treasury_error:
        issues.append(f"Treasury file issue: {treasury_error}")
    with st.expander(f"Data gaps, conflicts and exclusions ({len(issues)})",
                     expanded=bool(issues)):
        if issues:
            st.markdown("\n".join(f"- {item}" for item in issues))
        else:
            st.info(
                "No parsing errors, quote gaps, conflicts, rate fallbacks or model exclusions "
                "were reported."
            )


def render_compare(curves: list, labels: list, main_company: str | None,
                   comps: list[str], quote_warnings: list[str], source_files: list,
                   source_errors: list, merge_notes: list, treasury_error: str) -> None:
    """The universe (e.g. S&P 100) vs. up to MAX_COMPS individual companies."""
    items, skipped, src, newest_missing = [], [], {}, {}
    for c, label in zip(curves, labels):
        latest_date = c.dates[0]
        missing_latest = c.missing_model_tenors(latest_date)
        if missing_latest:
            newest_missing[label] = ", ".join(f"{T:g}Y" for T in missing_latest)
        if date_choice == "Latest in each file":
            # newest date with all five tenors; a blank newest row falls back to an older date
            d = c.latest_complete_date() or c.dates[0]
        else:
            d = date_choice
        try:
            items.append((label, tuple(c.model_spreads(d))))
            src[label] = (c, d)
        except ValueError as err:
            skipped.append(str(err))
    if not items:
        st.info("No usable curves. Each company needs 1Y, 3Y, 5Y, 7Y and 10Y spreads on the "
                "chosen date.")
        render_data_quality_summary(
            source_files, source_errors, merge_notes, quote_warnings, [], skipped, {}, treasury_error, 0
        )
        return
    try:
        rate_of = {label: rate_on(d) for label, (_, d) in src.items()}  # (r, yield % or None)
        table, Qs, unfit = run_universe(tuple(items), R,
                                        tuple((k, v[0]) for k, v in rate_of.items()))
    except ValueError as err:
        st.error(f"Cannot fit these inputs: {err}")
        render_data_quality_summary(
            source_files, source_errors, merge_notes, quote_warnings, [], skipped, {}, treasury_error, 0
        )
        return
    candidate_src = dict(src)
    if unfit:
        st.warning(
            f"Left out at R = {R:.0%} because no hazard rate reproduces their "
            f"quotes: {', '.join(unfit)}. With a high recovery rate, very wide spreads would need "
            "a default intensity above the model's limit; lower R to include them. Averages and "
            "percentiles below use the remaining companies.")
        with st.expander("Why each one was left out"):
            st.markdown("\n".join(f"- **{k}**: {v}" for k, v in unfit.items()))
        src = {k: v for k, v in src.items() if k not in unfit}

    uname, stat = universe_name or "Universe", bench_stat
    bname = f"{uname} {stat}"
    bench = m.benchmark_row(table, stat)
    rows = table.set_index("Company")
    picked = [c for c in dict.fromkeys([main_company, *comps]) if c in rows.index]
    n = len(table)

    dates = sorted({d for _, d in src.values()})
    st.info(
        f"**Observed market data** from S&P Capital IQ Pro: **{n} companies** in *{uname}* with "
        f"usable 1–10Y CDS quotes (quote date{'s' if len(dates) > 1 else ''}: "
        f"{', '.join(f'{d:%Y-%m-%d}' for d in dates)}). Licensed; included with the "
        "instructor's written permission, **for educational use only**. Input spreads are treated "
        "as par spreads; this is an approximation for conventional-spread quotes. "
        f"**Benchmark = {stat} across these {n} companies** of each "
        f"number shown. {rate_sentence(rate_of, src)}", icon="ℹ️",
    )
    if quote_warnings:
        st.warning(
            "**Quote-convention warning.** " + ". ".join(quote_warnings) + ". These source files "
            "remain included in the benchmark. Contract or quote-type differences can make "
            "spreads, rankings and universe statistics non-comparable. The model treats all "
            "inputs as par spreads; verify the source fields before relying on these results."
        )
    older = (
        [f"{lab} ({d:%Y-%m-%d})" for lab, (c, d) in src.items() if d < c.dates[0]]
        if date_choice == "Latest in each file" else []
    )
    if older:
        st.caption("No full 1–10Y curve on the newest date, so the latest complete quote is used "
                   f"instead: {', '.join(older)}.")

    quote_rows = []
    for label, (c, d) in candidate_src.items():
        rate, yield_pct = rate_of[label]
        if use_tsy and yield_pct is None:
            rate_status = f"Fallback to flat r = {r:.2%}"
        elif use_tsy:
            rate_status = f"FRED DGS{RATE_TENOR} {yield_pct:.2f}% -> r = {rate:.2%}"
        else:
            rate_status = f"Flat sidebar r = {r:.2%} (assumption)"
        history, history_skipped = c.model_history(until=d)
        if use_tsy:
            history_rate_gaps = [
                hist_date for hist_date in history
                if cd.treasury_yield_on(tsy, hist_date, RATE_TENOR) is None
            ]
        else:
            history_rate_gaps = []
        quote_rows.append({
            "Company": label,
            "Source file(s)": c.file_name,
            "Quote date used": d.strftime("%Y-%m-%d"),
            "Quote date status": (
                f"Fallback from incomplete {c.dates[0]:%Y-%m-%d}"
                if date_choice == "Latest in each file" and d < c.dates[0]
                else "Selected historical quote" if d < c.dates[0] else "Newest quote"
            ),
            "Newest-date missing tenors": newest_missing.get(label, "None"),
            "Contract / quote type": (
                f"{c.contract or 'Not stated'} / {c.quote_type or 'Not stated'}"
            ),
            "Risk-free rate used": rate_status,
            "Incomplete history dates": (
                ", ".join(f"{hist_date:%Y-%m-%d}" for hist_date in history_skipped) or "None"
            ),
            "Historical rate fallback dates": (
                ", ".join(f"{hist_date:%Y-%m-%d}" for hist_date in history_rate_gaps) or "None"
            ),
            "Historical rate fallback count": len(history_rate_gaps),
        })
    render_data_quality_summary(
        source_files, source_errors, merge_notes, quote_warnings, quote_rows,
        skipped, unfit, treasury_error, n,
    )

    focus = main_company if main_company in picked else None

    # ---- KPIs: focus vs benchmark
    if focus:
        st.subheader(f"{focus} vs. {bname}")
        f = rows.loc[focus]
        kp = st.columns(5)
        for col, met in zip(kp[:4], ["5Y spread (bp)", "10Y default prob.", "5Y expected loss",
                                      "5Y RPV01 (years)"]):
            diff = f[met] - bench[met]
            delta = f"{diff:+,.1f} bp" if m.METRICS[met] == "bp" else \
                f"{diff * 100:+.2f} pp" if m.METRICS[met] == "pct" else f"{diff:+.2f} y"
            col.metric(met.replace(" (bp)", "").replace(" (years)", ""), _fmt(met, f[met]),
                       delta=f"{delta} vs {stat}", border=True,
                       delta_color="off" if met.startswith("5Y RPV01") else "inverse")
        pr = m.percentile_rank(table["10Y default prob."], f["10Y default prob."])
        kp[4].metric("Risk percentile in universe", f"{pr:.0f}", border=True,
                     help=f"Share of the {n} companies with a 10Y default probability at or "
                          "below this one (100 = riskiest).")
        riskier = "riskier" if f["10Y default prob."] > bench["10Y default prob."] else "safer"
        st.write(
            f"**Reading the numbers.** The market prices **{focus}** as **{riskier}** than the "
            f"{bname}: a {f['10Y default prob.']:.1%} risk-neutral chance of default within 10 "
            f"years versus {bench['10Y default prob.']:.1%}, and a 5Y spread of "
            f"{f['5Y spread (bp)']:,.0f} bp versus {bench['5Y spread (bp)']:,.0f} bp. Its 10Y "
            f"default probability is higher than or equal to that of {pr:.0f}% of the {n} "
            "companies. RPV01 is the value of a 1 bp change in spread per 1 of notional per year "
            "of protection: multiply by notional × 0.0001 for dollars (×1,000 per \\$10m)."
        )

    # ---- curves: universe, benchmark, compared companies
    t_grid = m.DT * np.arange(m.N_PERIODS + 1)
    lam_cols = [c for c in table.columns if c.startswith("λ ")]
    step_x = [0, *m.MATURITIES]
    fig_h, fig_q = go.Figure(), go.Figure()
    for i, label in enumerate(table["Company"]):
        if label in picked:
            continue
        lams = rows.loc[label, lam_cols].to_numpy(float)
        kw = dict(mode="lines", line=dict(color=C_UNIV, width=1), opacity=0.6,
                  legendgroup="u", name=f"Other {uname} companies", showlegend=False,
                  hovertemplate=f"{label}: %{{y:.2%}}<extra></extra>")
        fig_h.add_scatter(x=step_x, y=[*lams, lams[-1]], line_shape="hv", **kw)
        fig_q.add_scatter(x=t_grid, y=Qs[i], **kw)
    for fig in (fig_h, fig_q):  # one legend entry for the universe
        fig.add_scatter(x=[None], y=[None], mode="lines", line=dict(color=C_UNIV, width=1),
                        name=f"Other {uname} companies", legendgroup="u")
    b_lams = bench[lam_cols].to_numpy(float)
    b_Q = np.mean(Qs, axis=0) if stat == "mean" else np.median(Qs, axis=0)
    fig_h.add_scatter(x=step_x, y=[*b_lams, b_lams[-1]], mode="lines", line_shape="hv",
                      line=dict(color=C_NS, width=3, dash="dash"), name=bname,
                      hovertemplate=f"{bname}: %{{y:.2%}}<extra></extra>")
    fig_q.add_scatter(x=t_grid, y=b_Q, mode="lines", line=dict(color=C_NS, width=3, dash="dash"),
                      name=bname, hovertemplate=f"{bname}: %{{y:.2%}}<extra></extra>")
    compared_labels = [p for p in picked if p != focus] + ([focus] if focus else [])
    peer_index = 0
    for label in compared_labels:
        i = table.index[table["Company"] == label][0]
        hi = label == focus
        lams = rows.loc[label, lam_cols].to_numpy(float)
        if hi:
            dash, marker = "solid", "circle"
        else:
            dash = PEER_LINE_DASHES[peer_index % len(PEER_LINE_DASHES)]
            marker = PEER_MARKERS[peer_index % len(PEER_MARKERS)]
            peer_index += 1
        color, width = (C_PW, 3) if hi else (C_COMP, 2.2)
        kw = dict(line=dict(color=color, width=width, dash=dash), name=label,
                  legendgroup=label, showlegend=True,
                  hovertemplate=f"{label}: %{{y:.2%}}<extra></extra>")
        fig_h.add_scatter(
            x=step_x, y=[*lams, lams[-1]], mode="lines+markers", line_shape="hv",
            marker=dict(color=color, size=7, symbol=marker), **kw,
        )
        fig_q.add_scatter(x=t_grid, y=Qs[i], mode="lines", **kw)
        fig_q.add_scatter(
            x=[10], y=[Qs[i][-1]], mode="markers", showlegend=False,
            marker=dict(color=color, size=9, symbol=marker),
            hovertemplate=f"{label} at 10Y: %{{y:.2%}}<extra></extra>",
        )
        for fig, y in ((fig_h, lams[-1]), (fig_q, Qs[i][-1])):
            fig.add_annotation(x=10, y=y, text=label, showarrow=False, xanchor="left",
                               xshift=4, font=dict(size=11, color=color))
    for fig, yt, tick in ((fig_h, "Bootstrapped hazard rate λ (per year)", ".1%"),
                          (fig_q, "Survival probability Q(t)", ".0%")):
        _layout(fig, yt, tick, height=420)
        fig.update_layout(hovermode="closest", xaxis_range=[0, 11])
    fig_h.update_yaxes(rangemode="tozero")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Hazard rate λ(t)")
        st.plotly_chart(fig_h, config={"displayModeBar": False}, key="cmp_haz")
    with c2:
        st.subheader("Survival probability Q(t)")
        st.plotly_chart(fig_q, config={"displayModeBar": False}, key="cmp_surv")
    st.caption(
        f"Piecewise-constant bootstrap. Dashed orange is the {stat} benchmark; selected companies "
        "are named in the legend and use distinct line styles and marker shapes. The remaining "
        f"{uname} curves are gray. Hover over a line to identify it."
    )

    render_history(src, picked, focus)

    # ---- metric explorer
    st.subheader("Compare any metric")
    metric = st.selectbox("Metric", list(m.METRICS), index=list(m.METRICS).index("10Y default prob."))
    k, suf = _scale(metric)
    bval = bench[metric]
    c1, c2 = st.columns(2)
    with c1:
        if picked:
            sub = rows.loc[picked, metric].sort_values()
            bar_labels = [f"Focus: {label}" if label == focus else label for label in sub.index]
            fig_b = go.Figure(go.Bar(
                x=sub.to_numpy() * k, y=bar_labels, orientation="h",
                marker=dict(color=[C_PW if c == focus else C_COMP for c in sub.index],
                            cornerradius=4),
                hovertemplate="%{y}: %{x:,.2f}" + suf.strip(" ()") + "<extra></extra>",
            ))
            fig_b.add_vline(x=bval * k, line=dict(color=C_NS, width=2.5, dash="dash"),
                            annotation_text=f"{bname}: {_fmt(metric, bval)}",
                            annotation_position="top")
            fig_b.update_layout(height=90 + 36 * len(sub), margin=dict(l=10, r=10, t=30, b=10),
                                xaxis=dict(title=metric + suf, rangemode="tozero"), bargap=0.25)
            st.markdown(f"**Compared companies vs. {bname}**")
            st.plotly_chart(fig_b, config={"displayModeBar": False}, key="cmp_bar")
        else:
            st.info("Pick companies to compare in the sidebar.")
    with c2:
        vals = table[metric].to_numpy(float) * k
        fig_d = go.Figure(go.Box(
            x=vals, y=[uname] * n, orientation="h", boxpoints="all", jitter=0.5, pointpos=0,
            fillcolor="rgba(0,0,0,0)", line=dict(color=C_TRI, width=1.5),
            marker=dict(color=C_TRI, size=7, opacity=0.6), name=uname,
            text=table["Company"], hovertemplate="%{text}: %{x:,.2f}<extra></extra>",
        ))
        for label in picked:
            v = rows.loc[label, metric] * k
            hi = label == focus
            fig_d.add_scatter(x=[v], y=[uname], mode="markers+text", text=[label],
                              textposition="top center", showlegend=False,
                              marker=dict(color=C_PW if hi else C_COMP, size=13 if hi else 10,
                                          symbol="diamond" if hi else "circle",
                                          line=dict(color="white", width=1.5)),
                              hovertemplate=f"{label}: %{{x:,.2f}}<extra></extra>")
        fig_d.add_vline(x=bval * k, line=dict(color=C_NS, width=2.5, dash="dash"))
        fig_d.update_layout(height=260, margin=dict(l=10, r=10, t=30, b=10), showlegend=False,
                            xaxis=dict(title=metric + suf), yaxis=dict(showticklabels=False))
        st.markdown(f"**Distribution across all {n} companies**")
        st.plotly_chart(fig_d, config={"displayModeBar": False}, key="cmp_dist")
        if focus:
            st.caption(f"{focus} is at the {m.percentile_rank(table[metric], rows.loc[focus, metric]):.0f}"
                       f"th percentile of {uname} on this metric (100 = highest value). Box: "
                       "middle 50% of companies and the median; dashed line: the benchmark.")

    # ---- tables
    st.subheader("Comparison table")
    cols = list(m.METRICS)
    show = rows.loc[picked, cols].copy() if picked else rows.iloc[0:0][cols].copy()
    show.loc[f"{bname} ({n} cos.)"] = bench[cols]
    other = "median" if stat == "mean" else "mean"
    show.loc[f"{uname} {other} ({n} cos.)"] = m.benchmark_row(table, other)[cols]
    show.insert(0, "Risk percentile (10Y PD)", [
        m.percentile_rank(table["10Y default prob."], v) if i < len(picked) else np.nan
        for i, v in enumerate(show["10Y default prob."])])
    pct = [c for c in cols if m.METRICS[c] == "pct"]
    fmt = {c: st.column_config.NumberColumn(f"{c} (%)", format="%.2f") for c in pct}
    fmt |= {c: st.column_config.NumberColumn(c, format="%.1f")
            for c in cols if m.METRICS[c] == "bp"}
    fmt["5Y RPV01 (years)"] = st.column_config.NumberColumn("5Y RPV01 (years)", format="%.3f")
    fmt["Risk percentile (10Y PD)"] = st.column_config.TextColumn(
        help="Share of the universe with a 10Y default probability at or below this company's. "
             "Not defined for the average rows (shown as –).")
    disp = show.copy()
    disp[pct] = disp[pct] * 100
    # show a dash, not "None", where a percentile does not apply (the mean / median rows)
    disp["Risk percentile (10Y PD)"] = [f"{v:.0f}" if pd.notna(v) else "–"
                                        for v in disp["Risk percentile (10Y PD)"]]
    st.dataframe(disp, column_config=fmt)
    st.caption("λ a–bY: bootstrapped hazard rate on that interval (per year). Avg λ to T: the flat "
               "rate giving the same T-year survival. Expected loss = (1 − R) × default "
               "probability, per 1 of notional, undiscounted. RPV01: risky annuity in years. All "
               "probabilities are risk-neutral.")
    with st.expander(f"All {n} companies in {uname}"):
        full = table.set_index("Company")
        full_disp = full.copy()
        full_disp[pct] = full_disp[pct] * 100
        st.dataframe(full_disp, column_config=fmt)
    out = show.rename(columns={c: f"{c} (decimal)" for c in pct})
    full_out = table.set_index("Company").rename(columns={c: f"{c} (decimal)" for c in pct})
    d1, d2 = st.columns(2)
    d1.download_button("Download comparison (CSV)", out.to_csv(), file_name="cds_comparison.csv",
                       mime="text/csv", key="cmp_dl", help=DL_HELP)
    d2.download_button(f"Download all {n} companies (CSV)", full_out.to_csv(),
                       file_name="cds_universe.csv", mime="text/csv", key="uni_dl",
                       help=DL_HELP)

    if focus:
        st.divider()
        st.header(f"Detail: {focus}")
        render_detail(list(dict(items)[focus]), key="focus", r_used=rate_of[focus][0])


# ---------------------------------------------------------------- page
st.title("Bootstrapping a hazard-rate curve from CDS spreads")
st.write(
    "A credit default swap (CDS) spread is the annual price of insurance against a company "
    "defaulting. This app turns a term structure of CDS spreads into the **default intensity "
    "(hazard rate)** the market is pricing in, and the probability the company **survives** to "
    "each date. It does this two ways: a **piecewise-constant bootstrap**, which reprices every "
    "quote exactly but has a staircase shape, and a smooth **Nelson-Siegel** curve, fitted to "
    "all quotes at once, which is smooth but only approximately repriced."
)
st.warning(DATA_DISCLAIMER, icon="⚠️")

if mode == MODES[0]:
    preset = next((n for n, v in m.PRESETS.items() if list(map(float, v)) == spreads), None)
    if preset:
        st.info(f"**Scenario: {preset}.** These spreads are a hypothetical illustration, not "
                "observed market quotes.", icon="ℹ️")
    else:
        st.info("**User-entered spreads.** Results are only as good as the quotes you type in.",
                icon="ℹ️")
    render_detail(spreads, key="single", include_scenarios=True)
elif curves:
    render_compare(curves, labels, main_company, comps, quote_warnings, source_files,
                   source_errors, merge_notes, treasury_error)
else:
    st.info("No market data found. This mode reads the Capital IQ CDS exports saved in "
            "`data/licensed/`, and none could be read. Use *Single curve* to try the model "
            "with hypothetical spreads.")
    render_data_quality_summary(
        source_files, source_errors, merge_notes, quote_warnings, [], [], {}, treasury_error, 0
    )

with st.expander("How the model works"):
    st.markdown(r"""
1. **Survival.** With hazard rate $\lambda(t)$, the probability of no default by $t$ is
   $Q(t) = \exp\!\left(-\int_0^t \lambda(s)\,ds\right)$.
2. **Premium leg** (per 1 of spread, quarterly $\Delta t = 0.25$, with accrued premium if default
   happens mid-quarter): $\sum_i \Delta t\, D(t_i) Q(t_i) + \tfrac12 \Delta t\, D(t_i - \tfrac{\Delta t}{2})\,[Q(t_{i-1}) - Q(t_i)]$.
3. **Protection leg:** $(1-R)\sum_i D(t_i - \tfrac{\Delta t}{2})\,[Q(t_{i-1}) - Q(t_i)]$, with
   $D(t) = e^{-rt}$.
4. **Fair spread** = protection leg ÷ premium leg, the spread that makes the swap worth zero.
5. **Bootstrap:** solve for one flat $\lambda$ on 0–1Y that reprices the 1Y quote, lock it in,
   then solve 1–3Y for the 3Y quote, and so on (Brent's root-finder). If even $\lambda = 0$
   overprices a quote, $\lambda$ is floored at 0 and a warning is shown.
6. **Nelson-Siegel:** $\lambda(t) = \beta_0 + \beta_1 f_1 + \beta_2 (f_1 - e^{-t/\tau})$ with
   $f_1 = (1 - e^{-t/\tau})/(t/\tau)$. The four parameters are chosen to minimise the sum of
   squared spread errors (in bp) over all five quotes, keeping $\lambda \ge 0$ and
   $0.1 \le \tau \le 30$ years. Each quarter's integral of $\lambda$ uses Simpson's rule.
7. **Credit triangle:** $\lambda \approx S/(1-R)$, a quick check on the average hazard rate.

**Assumptions:** one flat risk-free rate; recovery is a fixed fraction of notional paid at default;
default is independent of interest rates; quoted spreads are treated as par spreads (no upfront or
standard coupon); no counterparty risk. Probabilities are risk-neutral, not real-world.
""")
