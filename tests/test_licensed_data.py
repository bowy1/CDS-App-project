"""Checks against licensed Capital IQ files in data/licensed/.

Each test is skipped when a file is not present.

data/licensed/capiq_ai-capex-cds_2026-11-19.csv has two blocks: Capital IQ conventional spreads
for 10 companies, and a results block computed with the same model (R = 40%, r = 4% flat,
quarterly premiums) outside this code base. Matching that block is a regression check only: it was
computed with the same model and is not an independent reference.
"""
import io
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import cds_model as m
from cds_data import parse_capiq_file

AI_CAPEX = Path(__file__).parent.parent / "data" / "licensed" / "capiq_ai-capex-cds_2026-11-19.csv"
pytestmark = pytest.mark.skipif(not AI_CAPEX.exists(), reason="licensed data file not present")
R, RF = 0.40, 0.04


@pytest.fixture(scope="module")
def results_block():
    blocks = AI_CAPEX.read_text(encoding="utf-8-sig").split("\n\n")
    block = next(b for b in blocks if "Bootstrap lambda" in b)
    return pd.read_csv(io.StringIO(block.strip()), index_col="Ticker")


@pytest.fixture(scope="module")
def curves():
    return {c.ticker: c for c in parse_capiq_file(AI_CAPEX)}


def test_ten_companies(curves, results_block):
    assert sorted(curves) == sorted(results_block.index)


@pytest.mark.parametrize("ticker", ["MSFT", "AMZN", "GOOGL", "META", "ORCL", "CRWV", "AAPL",
                                    "TSLA", "IBM", "INTC"])
def test_bootstrap_matches_file_results(ticker, curves, results_block):
    ref = results_block.loc[ticker]
    boot = m.bootstrap(curves[ticker].model_spreads(), R, RF)
    Q = m.survival_path(boot.hq)[[4, 12, 20, 28, 40]]
    lam_ref = ref[[c for c in ref.index if c.startswith("Bootstrap lambda")]].to_numpy(float)
    q_ref = ref[[c for c in ref.index if c.startswith("Survival Q")]].to_numpy(float)
    # The file rounds to 6 decimals, so allow 1e-6
    assert boot.lambdas == pytest.approx(lam_ref, abs=1e-6)
    assert Q == pytest.approx(q_ref, abs=1e-6)
    assert 1 - Q[2] == pytest.approx(ref["5Y default prob"], abs=1e-6)
    assert 1 - Q[4] == pytest.approx(ref["10Y default prob"], abs=1e-6)
    assert boot.flagged == []


@pytest.mark.parametrize("ticker", ["MSFT", "ORCL", "CRWV", "INTC"])
def test_nelson_siegel_rmse_matches_file(ticker, curves, results_block):
    s = curves[ticker].model_spreads()
    p = m.fit_nelson_siegel(s, R, RF)
    rmse = m.rmse_bp(m.fair_spreads(m.ns_quarter_hazard(p), R, RF) * 1e4, s)
    ref = results_block.loc[ticker, "NS RMSE (bp)"]
    if ticker == "INTC":
        # Team decision 2026-11-21: the file's 5.38 bp comes from a fit that only kept λ >= 0 on
        # the quarterly grid and dipped to -0.043%/yr at t = 0.58y. We enforce λ >= 0 every
        # 0.01y, which costs a little fit quality: never better than the file (the stricter fit
        # cannot beat it), at most 0.03 bp worse (measured: 5.400 bp).
        assert ref - 0.006 <= rmse <= ref + 0.03
        assert np.all(m.nelson_siegel_hazard(np.linspace(0, 10, 10001), *p) >= -1e-6)
    else:
        # The file rounds RMSE to 0.01 bp; a different local optimum would show up as a larger gap
        assert rmse == pytest.approx(ref, abs=0.006)


SP100 = AI_CAPEX.parent / "capiq_sp100-cds_2026-11-19.csv"
HISTORY = AI_CAPEX.parent / "capiq_cds-history-sample_2026-11-19.csv"


@pytest.mark.skipif(not (SP100.exists() and HISTORY.exists()), reason="licensed files not present")
def test_history_latest_date_matches_sp100_snapshot():
    # [REF] the data itself: two separate Capital IQ exports must agree on the shared date
    snap = {c.ticker: c for c in parse_capiq_file(SP100)}
    hist = parse_capiq_file(HISTORY)
    assert len(hist) == 3
    for c in hist:
        assert c.dates[0] == pd.Timestamp("2026-11-19")
        assert c.model_spreads() == pytest.approx(snap[c.ticker].model_spreads(), abs=1e-9)
