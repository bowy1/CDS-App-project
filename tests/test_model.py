"""Checks for cds_model.py using independent algebra/identities and team-supplied targets.

Sources of expected values:
- [TEAM TARGET, UNVERIFIED] Values supplied by the team; the cited prompt and JavaScript prototype
  are not tracked, so these targets are not independently traceable from this repository.
- [ALG]  Hand algebra: with a flat hazard rate every term of both CDS legs is proportional to
         exp(-(r + lambda) t_i), so the fair spread has a closed form (see flat_hazard_spread).
- [ID]   Identities and limits that must hold for any correct implementation.
All cases use R = 0.40, r = 0.04 and the quarterly grid unless stated otherwise.
"""
import math

import numpy as np
import pytest

from cds_model import (
    DT, MATURITIES, PRESETS, bootstrap, credit_triangle, curve_shape, fair_spreads,
    fit_nelson_siegel, flat_hazard_spread, nelson_siegel_hazard, ns_quarter_hazard,
    results_table, risky_annuity, rmse_bp, survival_path,
)

R, RF = 0.40, 0.04


@pytest.fixture(scope="module")
def fits():
    """Bootstrap and Nelson-Siegel fit for each preset (NS takes ~2 s each, so fit once)."""
    return {name: (bootstrap(s, R, RF), fit_nelson_siegel(s, R, RF)) for name, s in PRESETS.items()}


# ---------------------------------------------------------------- team-supplied regression targets (source unavailable)
@pytest.mark.parametrize("name", list(PRESETS))
def test_bootstrap_reprices_every_quote(name, fits):
    boot, _ = fits[name]
    model_bp = fair_spreads(boot.hq, R, RF) * 1e4
    assert model_bp == pytest.approx(PRESETS[name], abs=0.01)  # within 0.01 bp
    assert boot.flagged == []


def test_investment_grade_lambdas(fits):
    boot, _ = fits["Investment grade"]
    expected = np.array([0.995, 1.634, 2.546, 2.853, 3.138]) / 100  # team target, per year
    assert boot.lambdas == pytest.approx(expected, abs=0.00005)  # 0.005 percentage points


@pytest.mark.parametrize("name, q5", [
    ("Investment grade", 0.9107), ("High yield", 0.6958), ("Distressed (inverted)", 0.5414),
])
def test_five_year_survival(name, q5, fits):
    # Team-supplied target; the cited JavaScript prototype is not tracked.
    boot, _ = fits[name]
    assert survival_path(boot.hq)[int(5 / DT)] == pytest.approx(q5, abs=0.0005)


@pytest.mark.parametrize("name", list(PRESETS))
def test_nelson_siegel_rmse_below_5bp(name, fits):
    _, p = fits[name]
    ns_bp = fair_spreads(ns_quarter_hazard(p), R, RF) * 1e4
    assert rmse_bp(ns_bp, PRESETS[name]) < 5.0  # team-supplied target; not independently sourced


@pytest.mark.parametrize("name", list(PRESETS))
def test_credit_triangle_close_to_1y_lambda(name, fits):
    boot, _ = fits[name]
    tri = credit_triangle(PRESETS[name], R)[0]
    assert abs(tri / boot.lambdas[0] - 1) < 0.10  # team-supplied sanity threshold


# ---------------------------------------------------------------- [ALG] closed form
@pytest.mark.parametrize("lam", [0.0, 0.01, 0.05, 0.25, 1.0])
@pytest.mark.parametrize("r", [0.0, 0.04, 0.08])
def test_flat_hazard_matches_closed_form_at_every_maturity(lam, r):
    hq = np.full(int(round(10 / DT)), lam * DT)
    assert fair_spreads(hq, R, r) == pytest.approx(flat_hazard_spread(lam, R, r), rel=1e-12, abs=1e-15)


def test_closed_form_hand_number():
    # Hand calculation, lam = 2%, R = 40%, r = 4%:
    # a = e^(0.04*0.25/2) = 1.0050125, x = e^(0.02*0.25) - 1 = 0.0050125, a*x = 0.0050376
    # numerator   0.6 * 0.0050376                 = 0.0030226
    # denominator 0.25 * (1 + 0.5 * 0.0050376)    = 0.2506297
    # s = 0.0030226 / 0.2506297 = 0.012060 -> 120.60 bp
    assert flat_hazard_spread(0.02, 0.40, 0.04) * 1e4 == pytest.approx(120.60, abs=0.01)


def test_flat_spread_curve_bootstraps_to_flat_lambda():
    # Invert the closed form for 150 bp: x = s*dt / (a*((1-R) - 0.5*s*dt)), lam = ln(1+x)/dt
    s = 0.0150
    a = math.exp(RF * DT / 2)
    x = s * DT / (a * ((1 - R) - 0.5 * s * DT))
    lam = math.log1p(x) / DT
    boot = bootstrap([150] * 5, R, RF)
    assert boot.lambdas == pytest.approx([lam] * 5, abs=1e-10)


def test_closed_form_tends_to_credit_triangle():
    # [ID] With continuous premiums the spread equals lam * (1 - R); quarterly payment is close
    lam = 0.03
    assert flat_hazard_spread(lam, R, RF) == pytest.approx(lam * (1 - R), rel=0.01)


# ---------------------------------------------------------------- [ID] identities
def test_survival_starts_at_one_and_decreases(fits):
    boot, p = fits["High yield"]
    for hq in (boot.hq, ns_quarter_hazard(p)):
        Q = survival_path(hq)
        assert Q[0] == 1.0
        assert np.all(np.diff(Q) <= 0)
        assert np.all((Q > 0) & (Q <= 1))


def test_nelson_siegel_limits():
    b0, b1, b2, tau = 0.03, -0.01, 0.02, 2.0
    assert nelson_siegel_hazard(0.0, b0, b1, b2, tau) == pytest.approx(b0 + b1)  # t -> 0
    assert nelson_siegel_hazard(1e8, b0, b1, b2, tau) == pytest.approx(b0, abs=1e-9)  # t -> inf (f1 ~ tau/t)


def test_simpson_exact_for_constant_hazard():
    hq = ns_quarter_hazard((0.02, 0.0, 0.0, 1.0))  # lambda(t) = 2% flat
    assert hq == pytest.approx(np.full(40, 0.02 * DT), abs=1e-15)


@pytest.mark.parametrize("name", list(PRESETS))
def test_nelson_siegel_hazard_nonnegative_and_tau_in_bounds(name, fits):
    _, p = fits[name]
    assert 0.1 <= p[3] <= 30
    assert np.all(nelson_siegel_hazard(np.linspace(0, 10, 1001), *p) >= -1e-6)


def test_higher_recovery_means_higher_hazard():
    # Same spread, less loss given default -> more defaults needed to justify it
    low = bootstrap(PRESETS["Investment grade"], 0.20, RF).lambdas
    high = bootstrap(PRESETS["Investment grade"], 0.60, RF).lambdas
    assert np.all(high > low)


def test_results_table_columns_and_rows(fits):
    boot, p = fits["Investment grade"]
    df = results_table(PRESETS["Investment grade"], R, RF, boot, p)
    assert list(df["Tenor (years)"]) == list(MATURITIES)
    assert df["Bootstrap repriced (bp)"].to_numpy() == pytest.approx(PRESETS["Investment grade"], abs=0.01)
    assert df["NS error (bp)"].to_numpy() == pytest.approx(
        (df["NS spread (bp)"] - df["Market spread (bp)"]).to_numpy())


def test_curve_shape():
    assert curve_shape(PRESETS["Investment grade"]) == "Upward"
    assert curve_shape(PRESETS["Distressed (inverted)"]) == "Inverted"
    assert curve_shape([100, 100, 100, 100, 101]) == "Flat"


# ---------------------------------------------------------------- edge cases
def test_steep_inversion_is_floored_and_flagged():
    # 3Y far below 1Y would need a negative 1-3Y hazard rate
    boot = bootstrap([1200, 300, 300, 300, 300], R, RF)
    assert 3 in boot.flagged
    assert boot.lambdas[1] == 0.0
    assert np.all(boot.lambdas >= 0)


def test_zero_spreads_mean_no_default_risk():
    boot = bootstrap([0, 0, 0, 0, 0], R, RF)
    assert np.all(boot.lambdas == 0) and boot.flagged == []
    assert survival_path(boot.hq)[-1] == 1.0


@pytest.mark.parametrize("bad", [
    dict(spreads=[60, 85, -1, 125, 140]),            # negative spread
    dict(spreads=[60, 85, 110, 125]),                # wrong number of tenors
    dict(spreads=[60, 85, float("nan"), 125, 140]),  # missing value
    dict(R=1.0), dict(R=-0.1), dict(R=40),           # recovery not a decimal in [0, 1)
    dict(spreads=[60, 85, 110, 125, 1e6]),           # unreachable spread
])
def test_rejects_bad_inputs(bad):
    args = dict(spreads=PRESETS["Investment grade"], R=R)
    args.update(bad)
    with pytest.raises(ValueError):
        bootstrap(args["spreads"], args["R"], RF)


# ---------------------------------------------------------------- extra metrics
def test_rpv01_no_default_no_discounting_is_maturity():
    # [ALG] lambda = 0, r = 0: the premium leg pays 0.25 per quarter, so RPV01(T) = T years
    hq = np.zeros(40)
    assert risky_annuity(hq, R, 0.0) == pytest.approx([1, 3, 5, 7, 10], abs=1e-12)


def test_rpv01_flat_hazard_closed_form():
    # [ALG] flat lambda: every term is proportional to v^i, v = exp(-(r + lambda) dt), so
    # RPV01(T) = dt * (1 + 0.5 * a * x) * v * (1 - v^n) / (1 - v), a = e^(r dt/2), x = e^(lambda dt) - 1
    lam, r = 0.03, 0.04
    a, x, v = math.exp(r * DT / 2), math.expm1(lam * DT), math.exp(-(r + lam) * DT)
    expected = [DT * (1 + 0.5 * a * x) * v * (1 - v ** (T / DT)) / (1 - v) for T in MATURITIES]
    assert risky_annuity(np.full(40, lam * DT), R, r) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("name", list(PRESETS))
def test_spread_times_rpv01_equals_protection_leg(name, fits):
    # [ID] fair spread x RPV01 = protection leg, recomputed here independently
    boot, _ = fits[name]
    Q = survival_path(boot.hq)
    t = DT * np.arange(1, 41)
    prot5 = np.sum(((1 - R) * np.exp(-RF * (t - DT / 2)) * (Q[:-1] - Q[1:]))[:20])
    assert PRESETS[name][2] / 1e4 * risky_annuity(boot.hq, R, RF, (5,))[0] == pytest.approx(prot5, rel=1e-9)


def test_curve_metrics_identities():
    from cds_model import curve_metrics
    s = PRESETS["High yield"]
    out = curve_metrics(s, R, RF)
    lam = bootstrap(s, R, RF).lambdas
    # Avg lambda to 5Y is the time-weighted average of the interval rates (1, 2 and 2 years)
    assert out["Avg λ to 5Y"] == pytest.approx((lam[0] * 1 + lam[1] * 2 + lam[2] * 2) / 5, rel=1e-12)
    assert out["Avg λ to 10Y"] == pytest.approx(
        (lam[0] + 2 * lam[1] + 2 * lam[2] + 2 * lam[3] + 3 * lam[4]) / 10, rel=1e-12)
    assert out["5Y expected loss"] == pytest.approx((1 - R) * out["5Y default prob."])
    assert out["5Y survival"] + out["5Y default prob."] == pytest.approx(1.0)
    assert out["Slope 10Y-1Y (bp)"] == 470 - 250
    assert out["Triangle λ 5Y"] == pytest.approx(0.0420 / 0.6)
    assert out["Shape"] == "Upward" and out["Floored at λ=0"] == ""


def test_benchmark_row_hand_values():
    import pandas as pd
    from cds_model import METRICS, benchmark_row
    t = pd.DataFrame({c: [1.0, 2.0, 6.0] for c in METRICS})
    assert benchmark_row(t, "mean").tolist() == [3.0] * len(METRICS)
    assert benchmark_row(t, "median").tolist() == [2.0] * len(METRICS)
    with pytest.raises(ValueError):
        benchmark_row(t, "mode")
    with pytest.raises(ValueError):
        benchmark_row(t.iloc[0:0])


def test_survival_curves_match_bootstrap():
    from cds_model import survival_curves, universe_table
    t = universe_table(PRESETS, R, RF)
    Qs = survival_curves(t)
    assert Qs.shape == (3, 41)
    for row, s in zip(Qs, PRESETS.values()):
        assert row == pytest.approx(survival_path(bootstrap(s, R, RF).hq), abs=1e-15)


def test_percentile_rank_hand_values():
    from cds_model import percentile_rank
    vals = [0.1, 0.2, 0.3, 0.4]
    assert percentile_rank(vals, 0.4) == 100.0   # riskiest
    assert percentile_rank(vals, 0.1) == 25.0
    assert percentile_rank(vals, 0.25) == 50.0
    with pytest.raises(ValueError):
        percentile_rank([], 1.0)


# ---------------------------------------------------------------- history: NTM / 3Y and lookbacks
import pandas as pd  # noqa: E402

import cds_model as cm  # noqa: E402


def test_ntm_and_3y_default_prob_match_team_target_lambdas():
    # Team-supplied λ targets; prototype source is not tracked. Derived survival is hand-checked.
    # NTM PD = 1 - exp(-0.00995) and 3Y PD = 1 - exp(-(0.00995 + 2 × 0.01634))
    h = cm.default_prob_history({"2026-11-19": cm.PRESETS["Investment grade"]}, R, RF)
    assert h.loc["2026-11-19", "NTM default prob."] == pytest.approx(1 - math.exp(-0.00995),
                                                                     abs=0.00005)
    assert h.loc["2026-11-19", "3Y default prob."] == pytest.approx(
        1 - math.exp(-(0.00995 + 2 * 0.01634)), abs=0.00015)


def test_flat_curve_identity_three_years_of_survival():
    # [REF] identity: a flat curve gives a flat λ, so Q(3) = Q(1)^3
    h = cm.default_prob_history({"2026-01-31": [150.0] * 5}, R, RF).iloc[0]
    assert 1 - h["3Y default prob."] == pytest.approx((1 - h["NTM default prob."]) ** 3, rel=1e-9)


def test_history_one_row_per_date_sorted_and_equal_to_single_bootstrap():
    # [REF] another route: each row equals a stand-alone bootstrap of that date's curve
    curves = {"2026-11-19": [60, 85, 110, 125, 140], "2025-11-30": [250, 350, 420, 450, 470]}
    h = cm.default_prob_history(curves, R, RF)
    assert list(h.index) == [pd.Timestamp("2025-11-30"), pd.Timestamp("2026-11-19")]
    for d, s in curves.items():
        Q = cm.survival_path(cm.bootstrap(s, R, RF).hq)
        assert h.loc[d].tolist() == pytest.approx([1 - Q[4], 1 - Q[12]], abs=1e-12)


# Month-end series used below: value = month number, so changes can be checked by hand
MONTHLY = pd.Series(range(1, 38), index=pd.date_range("2023-11-30", periods=37, freq="ME"))


def test_lookback_12_months_by_hand():
    # [REF] hand calculation: as of 2026-11-30 (value 37), 12 months earlier is 2025-11-30
    # (value 25); the window holds values 25..37, so high 37, low 25, average 31
    lb = cm.lookback(MONTHLY, 12)
    assert lb["as_of"] == pd.Timestamp("2026-11-30") and lb["start"] == pd.Timestamp("2025-11-30")
    assert (lb["now"], lb["then"], lb["change"]) == (37, 25, 12)
    assert (lb["high"], lb["low"], lb["average"]) == (37, 25, 31)


def test_lookback_36_months_and_earlier_as_of():
    lb = cm.lookback(MONTHLY, 36)
    assert lb["start"] == pd.Timestamp("2023-11-30") and lb["change"] == 36
    assert lb["average"] == pytest.approx(19)  # mean of 1..37
    # as of 2025-11-30 only data up to that date counts: 12 months earlier is 2024-11-30 (13)
    lb = cm.lookback(MONTHLY, 12, as_of="2025-11-30")
    assert (lb["now"], lb["then"], lb["high"]) == (25, 13, 25)


def test_lookback_picks_closest_date_to_a_mid_month_as_of():
    # 2026-11-19 minus 12 months = 2025-11-19; 2025-11-30 (11 days) beats 2025-10-31 (19 days)
    s = pd.concat([MONTHLY.iloc[:-1], pd.Series([99], index=[pd.Timestamp("2026-11-19")])])
    lb = cm.lookback(s, 12)
    assert lb["start"] == pd.Timestamp("2025-11-30") and lb["change"] == 99 - 25


def test_lookback_not_enough_history_gives_nan():
    lb = cm.lookback(MONTHLY.iloc[-6:], 12)  # only 6 months of data
    assert lb["start"] is None and math.isnan(lb["change"]) and math.isnan(lb["average"])
    assert lb["now"] == 37


def test_lookback_rejects_missing_as_of_and_empty_series():
    with pytest.raises(ValueError, match="No value on 2026-11-15"):
        cm.lookback(MONTHLY, 12, as_of="2026-11-15")
    with pytest.raises(ValueError, match="No values"):
        cm.lookback(pd.Series(dtype=float), 12)


# ---------------------------------------------------------------- per-date Treasury rates
def test_cmt_to_continuous_hand_calculation():
    # [REF] hand calculation: 4% semiannual -> 2 * ln(1.02) = 0.0396053 (continuous)
    assert cm.cmt_to_continuous(4.0) == pytest.approx(0.0396053, abs=1e-7)
    assert cm.cmt_to_continuous(0.0) == 0.0


@pytest.mark.parametrize("y_pct", [0.5, 3.39, 4.86, 5.44, 12.0])
def test_cmt_to_continuous_identity(y_pct):
    # [REF] identity: six months of growth must agree, exp(r / 2) = 1 + y / 2; and r < y
    r = cm.cmt_to_continuous(y_pct)
    assert math.exp(r / 2) == pytest.approx(1 + y_pct / 200, rel=1e-12)
    assert r < y_pct / 100


def test_history_with_rate_per_date_equals_bootstrap_at_that_rate():
    # [REF] another route: each date's row equals a stand-alone history at that date's flat rate
    curves = {"2026-11-19": [60, 85, 110, 125, 140], "2025-11-30": [250, 350, 420, 450, 470]}
    rates = {"2026-11-19": 0.0475, "2025-11-30": 0.0353}
    h = cm.default_prob_history(curves, R, rates)
    for d, s in curves.items():
        alone = cm.default_prob_history({d: s}, R, rates[d])
        assert h.loc[d].tolist() == pytest.approx(alone.loc[d].tolist(), abs=1e-15)
    # the rates really are used: a flat 4% gives a different 3Y number on 2025-11-30
    flat = cm.default_prob_history(curves, R, RF)
    assert abs(h.loc["2025-11-30", "3Y default prob."]
               - flat.loc["2025-11-30", "3Y default prob."]) > 1e-6


def test_history_rate_dict_missing_date_raises():
    with pytest.raises(ValueError, match="No risk-free rate for 2025-11-30"):
        cm.default_prob_history({"2025-11-30": [100] * 5}, R, {"2026-11-19": 0.04})


def test_history_partial_leaves_out_unfittable_date_and_keeps_the_rest():
    # [REF] another route: the kept rows equal default_prob_history on the fittable dates alone.
    # Made-up curves; at R = 80% no hazard rate reaches a 7Y spread of 1,400 bp (as in the
    # universe test), so that date is reported with its reason instead of failing the company.
    curves = {"2026-10-31": [60, 85, 110, 125, 140], "2026-11-19": [900, 1100, 1200, 1400, 1400],
              "2026-12-06": [250, 350, 420, 450, 470]}
    rates = {"2026-10-31": 0.047, "2026-11-19": 0.048, "2026-12-06": 0.0479}
    h, failed = cm.default_prob_history_partial(curves, 0.80, rates)
    assert list(failed) == [pd.Timestamp("2026-11-19")]
    assert "7Y spread of 1,400 bp is too high" in failed[pd.Timestamp("2026-11-19")]
    fittable = {d: s for d, s in curves.items() if d != "2026-11-19"}
    pd.testing.assert_frame_equal(h, cm.default_prob_history(fittable, 0.80, rates))
    # nothing unfittable: same table as default_prob_history, nothing reported
    h2, failed2 = cm.default_prob_history_partial(fittable, R, RF)
    assert failed2 == {}
    pd.testing.assert_frame_equal(h2, cm.default_prob_history(fittable, R, RF))


def test_history_partial_all_failed_empty_or_missing_rate_raises():
    with pytest.raises(ValueError, match="No quote date can be fitted"):
        cm.default_prob_history_partial({"2026-11-19": [900, 1100, 1200, 1400, 1400]}, 0.80, RF)
    with pytest.raises(ValueError, match="No quote dates"):
        cm.default_prob_history_partial({}, R, RF)
    with pytest.raises(ValueError, match="No risk-free rate for 2025-11-30"):
        cm.default_prob_history_partial({"2025-11-30": [100] * 5}, R, {"2026-11-19": 0.04})


def test_nelson_siegel_nonnegative_between_quarterly_points():
    # [REF] limit: a hazard rate can never be negative, at any t, not only on the quarterly grid.
    # Made-up upward curve; with the old quarterly-only check its fit dipped to -0.0435%/yr near
    # t = 0.6. Checked every 0.001 years; the fit must still reprice within 1 bp RMSE.
    s = [30, 60, 90, 105, 120]
    p = fit_nelson_siegel(s, R, RF)
    assert np.all(nelson_siegel_hazard(np.linspace(0, 10, 10001), *p) >= -1e-6)
    fit_bp = cm.fair_spreads(ns_quarter_hazard(p), R, RF) * 1e4
    assert cm.rmse_bp(fit_bp, s) < 1.0
