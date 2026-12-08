"""CDS hazard-rate model: fair spreads, piecewise bootstrap and Nelson-Siegel fit.

No Streamlit code here, so every function can be tested with pytest.

Units used throughout:
- spreads in basis points (bp) at the interface (100 bp = 1% per year); converted to
  decimals (0.01) inside the pricing functions
- recovery rate R as a decimal fraction of notional (0.40, not 40)
- risk-free rate r as an annual, continuously compounded decimal (0.04, not 4)
- hazard rates lambda as decimals per year (0.02 = 2% per year)
- time and maturities in years
Premiums are paid quarterly (dt = 0.25), with accrued premium on default. Defaults are
assumed to happen mid-quarter for discounting. The grid runs to 10 years (40 quarters).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import brentq, minimize

MATURITIES = (1, 3, 5, 7, 10)  # years
DT = 0.25  # premium period in years (quarterly)
HORIZON = 10.0  # years
N_PERIODS = int(round(HORIZON / DT))  # 40 quarters

# Hypothetical spread curves in bp for MATURITIES. These are illustrative scenarios,
# not observed market quotes.
PRESETS = {
    "Investment grade": [60, 85, 110, 125, 140],
    "High yield": [250, 350, 420, 450, 470],
    "Distressed (inverted)": [1200, 950, 800, 720, 650],
}

TAU_MIN, TAU_MAX = 0.1, 30.0  # bounds on the Nelson-Siegel decay parameter tau (years)
LAMBDA_CAP = 100.0  # largest hazard rate per year the bootstrap will search up to


# ---------------------------------------------------------------- input checks
def _check_inputs(spreads_bp, R: float, r: float) -> np.ndarray:
    """Validate spreads (bp), recovery R (decimal) and rate r (decimal); return spreads as an array."""
    s = np.asarray(spreads_bp, dtype=float)
    if s.shape != (len(MATURITIES),):
        raise ValueError(f"Need one spread for each maturity {MATURITIES}")
    if not np.all(np.isfinite(s)) or np.any(s < 0):
        raise ValueError("Spreads must be finite and non-negative (in bp)")
    if not (0.0 <= R < 1.0):
        raise ValueError("Recovery rate R must be in [0, 1) as a decimal")
    if not np.isfinite(r):
        raise ValueError("Risk-free rate r must be finite")
    return s


# ---------------------------------------------------------------- pricing
def survival_path(hq) -> np.ndarray:
    """Survival probabilities Q(t) on the quarterly grid t = 0, 0.25, ..., 10 years.

    hq[i] is the integrated hazard over quarter i (dimensionless, = lambda * dt for a flat
    lambda). Q(t) = exp(-integral of lambda from 0 to t). Returns N_PERIODS + 1 values, Q(0) = 1.
    """
    hq = np.asarray(hq, dtype=float)
    return np.exp(-np.concatenate(([0.0], np.cumsum(hq))))


def fair_spreads(hq, R: float, r: float, maturities=MATURITIES) -> np.ndarray:
    """Fair CDS spreads as decimals per year (0.01 = 100 bp) for each maturity (years).

    hq: integrated hazard per quarter (see survival_path). R: recovery (decimal).
    r: flat continuously compounded risk-free rate (decimal).
    For quarter i ending at t_i:
      premium leg (per 1 of spread) += dt*D(t_i)*Q(t_i) + 0.5*dt*D(t_i - dt/2)*[Q(t_{i-1}) - Q(t_i)]
      protection leg               += (1 - R)*D(t_i - dt/2)*[Q(t_{i-1}) - Q(t_i)]
    The fair spread to maturity T is protection(T) / premium(T).
    """
    Q = survival_path(hq)
    n = len(Q) - 1
    t = DT * np.arange(1, n + 1)
    D = np.exp(-r * t)
    Dm = np.exp(-r * (t - DT / 2))
    dQ = Q[:-1] - Q[1:]  # default probability in each quarter
    prem = np.cumsum(DT * D * Q[1:] + 0.5 * DT * Dm * dQ)
    prot = np.cumsum((1.0 - R) * Dm * dQ)
    idx = [int(round(T / DT)) - 1 for T in maturities]
    return prot[idx] / prem[idx]


def flat_hazard_spread(lam: float, R: float, r: float) -> float:
    """Closed-form fair spread (decimal) for a flat hazard rate lam (per year), by hand algebra.

    With flat lambda every term of both legs is proportional to exp(-(r + lam) * t_i), so the
    sums cancel and the spread does not depend on maturity:
      s = (1 - R) * a * x / (dt * (1 + 0.5 * a * x)),  a = exp(r*dt/2),  x = exp(lam*dt) - 1.
    As dt -> 0 this tends to lam * (1 - R): the credit triangle.
    """
    a = np.exp(r * DT / 2)
    x = np.expm1(lam * DT)
    return (1.0 - R) * a * x / (DT * (1.0 + 0.5 * a * x))


def credit_triangle(spreads_bp, R: float) -> np.ndarray:
    """Credit-triangle hazard approximation lambda = S / (1 - R), per year (decimal).

    spreads_bp in bp, R as a decimal. It is roughly the average hazard rate to each maturity.
    """
    if not (0.0 <= R < 1.0):
        raise ValueError("Recovery rate R must be in [0, 1) as a decimal")
    return np.asarray(spreads_bp, dtype=float) / 1e4 / (1.0 - R)


# ---------------------------------------------------------------- bootstrap
@dataclass
class BootstrapResult:
    """Output of bootstrap().

    lambdas: flat hazard rate (per year) on each interval 0-1, 1-3, 3-5, 5-7, 7-10 years.
    hq: integrated hazard per quarter on the 40-quarter grid.
    flagged: maturities (years) where the required lambda was negative and was floored at 0,
      so that quote is not repriced exactly.
    """

    lambdas: np.ndarray
    hq: np.ndarray
    flagged: list = field(default_factory=list)


def bootstrap(spreads_bp, R: float = 0.40, r: float = 0.04) -> BootstrapResult:
    """Bootstrap piecewise-constant hazard rates from CDS spreads (bp).

    Solves the shortest maturity first, then each later interval with the earlier lambdas
    locked in, using scipy.optimize.brentq. If even lambda = 0 on an interval gives a spread
    above the quote, lambda is floored at 0 and the maturity is added to `flagged`.
    Raises ValueError if a spread is too high for any lambda up to LAMBDA_CAP.
    """
    s = _check_inputs(spreads_bp, R, r)
    hq = np.zeros(N_PERIODS)
    lambdas, flagged = [], []
    prev = 0.0
    for k, T in enumerate(MATURITIES):
        a, b = int(round(prev / DT)), int(round(T / DT))
        target = s[k] / 1e4

        def gap(lam, a=a, b=b, T=T, target=target):
            hq[a:b] = lam * DT
            return fair_spreads(hq, R, r, (T,))[0] - target

        g0 = gap(0.0)
        if g0 >= 0.0:
            lam = 0.0
            if g0 > 1e-12:  # a genuine shortfall, not an exact zero spread
                flagged.append(T)
        else:
            hi = 1.0
            while gap(hi) < 0.0:
                hi *= 2.0
                if hi > LAMBDA_CAP:
                    raise ValueError(
                        f"The {T}Y spread of {s[k]:,.0f} bp is too high to fit with any hazard rate"
                    )
            lam = brentq(gap, 0.0, hi, xtol=1e-14, rtol=1e-14, maxiter=200)
        hq[a:b] = lam * DT
        lambdas.append(lam)
        prev = T
    return BootstrapResult(np.array(lambdas), hq.copy(), flagged)


def hq_from_lambdas(lambdas) -> np.ndarray:
    """Integrated hazard per quarter from flat hazard rates (per year) on 0-1, 1-3, 3-5, 5-7, 7-10Y."""
    ends = [int(round(T / DT)) for T in MATURITIES]
    return np.repeat(np.asarray(lambdas, dtype=float), np.diff([0, *ends])) * DT


# ---------------------------------------------------------------- Nelson-Siegel
def nelson_siegel_hazard(t, b0: float, b1: float, b2: float, tau: float):
    """Nelson-Siegel hazard rate lambda(t) per year at time t (years).

    lambda(t) = b0 + b1*f1 + b2*(f1 - exp(-t/tau)),  f1 = (1 - exp(-t/tau)) / (t/tau), f1(0) = 1.
    b0 is the long-run level, b0 + b1 the level at t = 0, b2 a hump; tau (years) sets the decay.
    """
    t = np.asarray(t, dtype=float)
    x = t / tau
    e = np.exp(-x)
    with np.errstate(divide="ignore", invalid="ignore"):
        f1 = np.where(x < 1e-8, 1.0, -np.expm1(-x) / np.where(x < 1e-8, 1.0, x))
    out = b0 + b1 * f1 + b2 * (f1 - e)
    return float(out) if out.ndim == 0 else out


def ns_quarter_hazard(params) -> np.ndarray:
    """Integrated Nelson-Siegel hazard over each quarter, by Simpson's rule.

    params = (b0, b1, b2, tau). Returns N_PERIODS values (dimensionless).
    """
    t0 = DT * np.arange(N_PERIODS)
    lam = lambda t: nelson_siegel_hazard(t, *params)  # noqa: E731
    return DT / 6.0 * (lam(t0) + 4.0 * lam(t0 + DT / 2) + lam(t0 + DT))


# lambda(t) >= 0 is enforced every 0.01 years: a quarterly grid let the smooth curve dip below 0
# between grid points (seen for 12 of 91 S&P 100 names, down to -0.05% per year near t = 0.6)
_PENALTY_GRID = np.linspace(0.0, MATURITIES[-1], 1001)  # 0, 0.01, ..., 10 years


def _ns_objective(p, s_bp, R, r):
    """Sum of squared spread errors (bp^2) plus penalties; p = (b0, b1, b2, log tau)."""
    b0, b1, b2, logtau = p
    tau = np.exp(logtau)
    pen = 0.0
    if not (np.log(TAU_MIN) <= logtau <= np.log(TAU_MAX)):
        pen += 1e6
        tau = float(np.clip(tau, TAU_MIN, TAU_MAX))
    params = (b0, b1, b2, tau)
    lam = nelson_siegel_hazard(_PENALTY_GRID, *params)
    neg = np.minimum(lam, 0.0)
    pen += 1e10 * float(np.sum(neg * neg))
    model_bp = fair_spreads(ns_quarter_hazard(params), R, r) * 1e4
    return float(np.sum((model_bp - s_bp) ** 2)) + pen


def fit_nelson_siegel(spreads_bp, R: float = 0.40, r: float = 0.04):
    """Fit a Nelson-Siegel hazard curve to all spreads (bp) at once by least squares.

    Minimises the sum of squared spread errors in bp with Nelder-Mead from 8 starting points
    (tau in 0.5, 1.5, 3, 6 years x two hump starts), keeping the best. lambda(t) >= 0 every
    0.01 years from 0 to 10 and tau in [0.1, 30] years are enforced by penalties.
    Returns (b0, b1, b2, tau) with tau in years.
    """
    s = _check_inputs(spreads_bp, R, r)
    tri = credit_triangle(s, R)
    steps = np.array([0.01, 0.01, 0.01, 0.5])
    best = None
    for tau0 in (0.5, 1.5, 3.0, 6.0):
        for b2_0 in (0.0, 0.5 * (tri[0] - tri[-1])):
            x0 = np.array([tri[-1], tri[0] - tri[-1], b2_0, np.log(tau0)])
            res = None
            for _ in range(2):  # restart once from the first solution
                simplex = np.vstack([x0, x0 + np.diag(steps)])
                res = minimize(
                    _ns_objective, x0, args=(s, R, r), method="Nelder-Mead",
                    options={"initial_simplex": simplex, "maxiter": 2000,
                             "xatol": 1e-10, "fatol": 1e-10},
                )
                x0 = res.x
            if best is None or res.fun < best.fun:
                best = res
    b0, b1, b2, logtau = best.x
    return float(b0), float(b1), float(b2), float(np.clip(np.exp(logtau), TAU_MIN, TAU_MAX))


# ---------------------------------------------------------------- summaries
def rmse_bp(model_bp, market_bp) -> float:
    """Root-mean-square spread error in bp."""
    d = np.asarray(model_bp, dtype=float) - np.asarray(market_bp, dtype=float)
    return float(np.sqrt(np.mean(d * d)))


def curve_shape(spreads_bp) -> str:
    """'Upward' if the 10Y spread is >2% above the 1Y, 'Inverted' if >2% below, else 'Flat'."""
    s1, s10 = float(spreads_bp[0]), float(spreads_bp[-1])
    if s10 > s1 * 1.02:
        return "Upward"
    if s10 < s1 * 0.98:
        return "Inverted"
    return "Flat"


def results_table(spreads_bp, R: float, r: float, boot: BootstrapResult, ns_params) -> pd.DataFrame:
    """One row per maturity comparing the bootstrap and the Nelson-Siegel fit.

    Columns: hazard rates and survival probabilities as decimals, spreads and errors in bp.
    'Bootstrap λ' is the flat rate on the interval ending at that tenor.
    """
    s = _check_inputs(spreads_bp, R, r)
    ns_hq = ns_quarter_hazard(ns_params)
    idx = [int(round(T / DT)) for T in MATURITIES]
    q_pw, q_ns = survival_path(boot.hq)[idx], survival_path(ns_hq)[idx]
    ns_bp = fair_spreads(ns_hq, R, r) * 1e4
    return pd.DataFrame({
        "Tenor (years)": list(MATURITIES),
        "Market spread (bp)": s,
        "Triangle λ": credit_triangle(s, R),
        "Bootstrap λ": boot.lambdas,
        "Bootstrap repriced (bp)": fair_spreads(boot.hq, R, r) * 1e4,
        "Bootstrap Q(T)": q_pw,
        "NS λ(T)": nelson_siegel_hazard(np.array(MATURITIES, dtype=float), *ns_params),
        "NS spread (bp)": ns_bp,
        "NS error (bp)": ns_bp - s,
        "NS Q(T)": q_ns,
    })


def risky_annuity(hq, R: float, r: float, maturities=MATURITIES) -> np.ndarray:
    """Risky annuity (RPV01) in years: premium-leg value per 1 of spread per year, per 1 notional.

    Same premium leg as fair_spreads (quarterly, accrued premium on default). Multiply by
    notional x 0.0001 for the value of a 1 bp change in spread (e.g. x 1,000 per $10m).
    """
    Q = survival_path(hq)
    n = len(Q) - 1
    t = DT * np.arange(1, n + 1)
    prem = np.cumsum(DT * np.exp(-r * t) * Q[1:]
                     + 0.5 * DT * np.exp(-r * (t - DT / 2)) * (Q[:-1] - Q[1:]))
    return prem[[int(round(T / DT)) - 1 for T in maturities]]


# Metric columns of curve_metrics(), with units, for tables and charts.
METRICS = {
    "1Y spread (bp)": "bp", "3Y spread (bp)": "bp", "5Y spread (bp)": "bp",
    "7Y spread (bp)": "bp", "10Y spread (bp)": "bp",
    "Slope 10Y-1Y (bp)": "bp",
    "λ 0-1Y": "pct", "λ 1-3Y": "pct", "λ 3-5Y": "pct", "λ 5-7Y": "pct", "λ 7-10Y": "pct",
    "Avg λ to 5Y": "pct", "Avg λ to 10Y": "pct",
    "Triangle λ 5Y": "pct",
    "5Y survival": "pct", "10Y survival": "pct",
    "5Y default prob.": "pct", "10Y default prob.": "pct",
    "5Y expected loss": "pct",
    "5Y RPV01 (years)": "years",
}


def curve_metrics(spreads_bp, R: float, r: float) -> dict:
    """Bootstrap one curve (spreads in bp) and return the METRICS for it, plus 'Shape' and
    'Floored at λ=0'. Rates and probabilities are decimals; spreads in bp; RPV01 in years.

    Avg λ to T = -ln Q(T) / T (the flat hazard rate giving the same survival to T).
    5Y expected loss = (1 - R) x 5Y default probability, per 1 notional, undiscounted.
    """
    s = _check_inputs(spreads_bp, R, r)
    boot = bootstrap(s, R, r)
    Q = survival_path(boot.hq)
    q5, q10 = Q[int(round(5 / DT))], Q[int(round(10 / DT))]
    out = {f"{T}Y spread (bp)": float(v) for T, v in zip(MATURITIES, s)}
    out["Slope 10Y-1Y (bp)"] = float(s[-1] - s[0])
    prev = 0
    for T, lam in zip(MATURITIES, boot.lambdas):
        out[f"λ {prev}-{T}Y"] = float(lam)
        prev = T
    out |= {
        "Avg λ to 5Y": float(-np.log(q5) / 5), "Avg λ to 10Y": float(-np.log(q10) / 10),
        "Triangle λ 5Y": float(credit_triangle(s, R)[2]),
        "5Y survival": float(q5), "10Y survival": float(q10),
        "5Y default prob.": float(1 - q5), "10Y default prob.": float(1 - q10),
        "5Y expected loss": float((1 - R) * (1 - q5)),
        "5Y RPV01 (years)": float(risky_annuity(boot.hq, R, r, (5,))[0]),
        "Shape": curve_shape(s),
        "Floored at λ=0": ", ".join(f"{T}Y" for T in boot.flagged),
    }
    return out


def universe_table(curves: dict, R: float, r: float) -> pd.DataFrame:
    """curve_metrics for every company. curves: {label: [1Y, 3Y, 5Y, 7Y, 10Y spreads in bp]}.

    Returns one row per company, in input order, with a 'Company' column.
    """
    if not curves:
        raise ValueError("No curves to compare")
    return pd.DataFrame([{"Company": k, **curve_metrics(v, R, r)} for k, v in curves.items()])


def universe_table_partial(curves: dict, R: float, r) -> tuple[pd.DataFrame, dict]:
    """Like universe_table, but a company whose curve cannot be fitted is left out, not fatal.

    curves: {label: [1Y, 3Y, 5Y, 7Y, 10Y spreads in bp]}; R: annual decimal.
    r: one flat risk-free rate for all companies (annual decimal, continuously compounded), or a
    dict {label: rate} giving each company its own flat rate (e.g. the Treasury yield on its
    quote date); raises ValueError if a label is missing from the dict.
    Returns (table of the companies that could be fitted, in input order,
             {label: reason} for those that could not, e.g. a spread too high for any λ at R).
    Raises ValueError if no company can be fitted.
    """
    if isinstance(r, dict):
        missing = [k for k in curves if k not in r]
        if missing:
            raise ValueError(f"No risk-free rate for {missing[0]}")
    rows, failed = [], {}
    for k, v in curves.items():
        try:
            r_k = r[k] if isinstance(r, dict) else r
            rows.append({"Company": k, **curve_metrics(v, R, r_k)})
        except ValueError as err:
            failed[k] = str(err)
    if not rows:
        raise ValueError("No curve can be fitted" if curves else "No curves to compare")
    return pd.DataFrame(rows), failed


def benchmark_row(table: pd.DataFrame, stat: str = "mean") -> pd.Series:
    """Mean or median of each METRICS column across the companies in `table` (same units)."""
    if stat not in ("mean", "median"):
        raise ValueError("stat must be 'mean' or 'median'")
    if table.empty:
        raise ValueError("No companies to average")
    return table[list(METRICS)].astype(float).agg(stat)


def survival_curves(table: pd.DataFrame) -> np.ndarray:
    """Survival Q(t) on the quarterly grid (0 to 10 years) for every row of a universe_table.

    Rebuilt from each row's bootstrapped λ columns; shape (companies, 41).
    """
    lam_cols = [c for c in table.columns if c.startswith("λ ")]
    return np.array([survival_path(hq_from_lambdas(row)) for row in
                     table[lam_cols].to_numpy(dtype=float)])


def percentile_rank(values, x: float) -> float:
    """Share of `values` that are <= x, in percent (100 = highest in the group)."""
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        raise ValueError("No values to rank against")
    return float(100.0 * np.mean(v <= x))


# ---------------------------------------------------------------- history over quote dates
HISTORY_METRICS = {"NTM default prob.": 1, "3Y default prob.": 3}  # name -> horizon in years
LOOKBACK_TOL_DAYS = 45  # how far the "12 months ago" quote may sit from the exact date


def cmt_to_continuous(yield_pct: float) -> float:
    """Convert a Treasury constant-maturity yield to a continuously compounded rate.

    yield_pct: FRED DGS-series yield in percent (4.86, not 0.0486), a bond-equivalent yield
    with semiannual compounding. Returns r as an annual decimal, continuously compounded, so
    that exp(r / 2) = 1 + y / 2:  r = 2 * ln(1 + y / 2), with y = yield_pct / 100.
    """
    return 2.0 * np.log1p(yield_pct / 100.0 / 2.0)


def default_prob_history(curves_by_date: dict, R: float, r) -> pd.DataFrame:
    """NTM and 3-year default probabilities implied by each date's CDS curve.

    curves_by_date: {date: [1Y, 3Y, 5Y, 7Y, 10Y spreads in bp]}. R: annual decimal.
    r: one flat risk-free rate for every date (annual decimal, continuously compounded), or a
    dict {date: rate} giving each date its own flat rate (raises ValueError if a date is missing).
    For each date the curve is bootstrapped on its own; NTM (next twelve months) default
    probability = 1 - Q(1 year), 3Y default probability = 1 - Q(3 years). Both are risk-neutral
    decimals (0.01 = 1%). Returns a DataFrame indexed by date (oldest first), one column per
    HISTORY_METRICS entry.
    """
    if isinstance(r, dict):
        rates = {pd.Timestamp(d): v for d, v in r.items()}
        missing = [pd.Timestamp(d) for d in curves_by_date if pd.Timestamp(d) not in rates]
        if missing:
            raise ValueError(f"No risk-free rate for {missing[0]:%Y-%m-%d}")
    rows = {}
    for d, s in curves_by_date.items():
        r_d = rates[pd.Timestamp(d)] if isinstance(r, dict) else r
        Q = survival_path(bootstrap(s, R, r_d).hq)
        rows[pd.Timestamp(d)] = {name: 1.0 - Q[int(round(T / DT))]
                                 for name, T in HISTORY_METRICS.items()}
    return pd.DataFrame.from_dict(rows, orient="index",
                                  columns=list(HISTORY_METRICS)).sort_index()


def default_prob_history_partial(curves_by_date: dict, R: float, r) -> tuple[pd.DataFrame, dict]:
    """Like default_prob_history, but a date whose curve cannot be fitted is left out, not fatal.

    Same inputs and units as default_prob_history (spreads in bp; R and r as annual decimals;
    r one flat rate or a dict {date: rate}, raising ValueError if a date is missing from it).
    Returns (table of the dates that could be fitted, oldest first,
             {date: reason} for those that could not, e.g. a spread too high for any λ at R).
    Raises ValueError if no date can be fitted.
    """
    if isinstance(r, dict):
        rates = {pd.Timestamp(d): v for d, v in r.items()}
        missing = [pd.Timestamp(d) for d in curves_by_date if pd.Timestamp(d) not in rates]
        if missing:
            raise ValueError(f"No risk-free rate for {missing[0]:%Y-%m-%d}")
    tables, failed = [], {}
    for d, s in curves_by_date.items():
        r_d = rates[pd.Timestamp(d)] if isinstance(r, dict) else r
        try:
            tables.append(default_prob_history({d: s}, R, r_d))
        except ValueError as err:
            failed[pd.Timestamp(d)] = str(err)
    if not tables:
        raise ValueError("No quote date can be fitted" if curves_by_date else "No quote dates")
    return pd.concat(tables).sort_index(), failed


def lookback(series: pd.Series, months: int, as_of=None,
             tol_days: int = LOOKBACK_TOL_DAYS) -> dict:
    """How a dated series moved over the `months` months up to `as_of`.

    series: values indexed by date (any units; the outputs keep them). as_of: default the newest
    date; later dates are ignored. The start date is the quote date closest to as_of minus
    `months` calendar months, if it is within `tol_days` days of it; otherwise the change and
    range are NaN (not enough history). Returns a dict with:
      as_of, now (value on as_of), start (date used, or None), then (value on start),
      change (now - then), high, low, average (simple mean of the quotes from start to as_of,
      both included; each quote date counts once).
    """
    s = series.dropna().sort_index()
    if s.empty:
        raise ValueError("No values in the series")
    as_of = s.index[-1] if as_of is None else pd.Timestamp(as_of)
    s = s[s.index <= as_of]
    if s.empty or s.index[-1] != as_of:
        raise ValueError(f"No value on {as_of:%Y-%m-%d}")
    target = as_of - pd.DateOffset(months=months)
    gap = np.abs((s.index - target).days)
    out = dict(as_of=as_of, now=float(s.iloc[-1]), start=None, then=np.nan, change=np.nan,
               high=np.nan, low=np.nan, average=np.nan)
    if gap.min() > tol_days:
        return out
    start = s.index[int(np.argmin(gap))]
    window = s[s.index >= start]
    out.update(start=start, then=float(s[start]), change=float(s.iloc[-1] - s[start]),
               high=float(window.max()), low=float(window.min()), average=float(window.mean()))
    return out
