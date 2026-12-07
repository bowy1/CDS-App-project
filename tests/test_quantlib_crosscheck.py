import numpy as np
import pytest
import QuantLib as ql

from cds_model import DT, MATURITIES, bootstrap, fair_spreads, hq_from_lambdas, survival_path


def _quantlib_flat_hazard_spreads(lam, recovery, risk_free_rate):
    today = ql.Date(1, 1, 2025)
    day_count = ql.Actual360()
    settings = ql.Settings.instance()
    previous_date = settings.evaluationDate
    settings.evaluationDate = today
    try:
        discount_curve = ql.YieldTermStructureHandle(
            ql.FlatForward(
                today, risk_free_rate, day_count, ql.Continuous, ql.Annual
            )
        )
        default_curve = ql.DefaultProbabilityTermStructureHandle(
            ql.FlatHazardRate(
                today, ql.QuoteHandle(ql.SimpleQuote(lam)), day_count
            )
        )
        engine = ql.MidPointCdsEngine(default_curve, recovery, discount_curve)
        spreads_bp = []
        for maturity_years in MATURITIES:
            quarters = int(round(maturity_years / DT))
            maturity = today + quarters * 90
            schedule = ql.Schedule(
                today,
                maturity,
                ql.Period(90, ql.Days),
                ql.NullCalendar(),
                ql.Unadjusted,
                ql.Unadjusted,
                ql.DateGeneration.Forward,
                False,
            )
            cds = ql.CreditDefaultSwap(
                ql.Protection.Buyer,
                1.0,
                0.01,
                schedule,
                ql.Unadjusted,
                day_count,
                True,
                True,
            )
            cds.setPricingEngine(engine)
            spreads_bp.append(cds.fairSpread() * 1e4)
        return np.asarray(spreads_bp)
    finally:
        settings.evaluationDate = previous_date


def test_flat_hazard_pricing_matches_quantlib():
    # [Independent implementation: QuantLib 1.44] Midpoint CDS engine; synthetic inputs only.
    # 90-day ACT/360 periods match the model's 0.25-year grid and midpoint default treatment.
    # 1e-7 bp tolerance covers floating-point differences for these matched conventions.
    lam, recovery, risk_free_rate = 0.02, 0.40, 0.04

    quantlib_spreads_bp = _quantlib_flat_hazard_spreads(
        lam, recovery, risk_free_rate
    )
    model_spreads_bp = fair_spreads(
        hq_from_lambdas([lam] * len(MATURITIES)), recovery, risk_free_rate
    ) * 1e4

    assert quantlib_spreads_bp == pytest.approx(model_spreads_bp, abs=1e-7)

    boot = bootstrap(quantlib_spreads_bp, recovery, risk_free_rate)
    assert boot.lambdas == pytest.approx([lam] * len(MATURITIES), abs=1e-10)
    expected_survival = np.exp(-lam * DT * np.arange(41))
    assert survival_path(boot.hq) == pytest.approx(expected_survival, abs=1e-12)
