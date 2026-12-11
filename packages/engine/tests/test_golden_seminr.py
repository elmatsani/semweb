"""Golden test: hasil semweb_engine harus sama dengan seminr (toleransi 1e-6).

Fixture dibuat oleh tools/seminr-oracle/generate_fixtures.R.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from conftest import ref_frame

from semweb_engine import PLSSettings, estimate, parse_syntax

TOL = 1e-6


def _run(golden):
    fx, df = golden
    spec = parse_syntax(fx["syntax"])
    return fx, estimate(df, spec, PLSSettings(missing_value=fx["missing_value"]))


def _assert_close(ours: pd.DataFrame, ref: pd.DataFrame) -> None:
    ours = ours.reindex(index=ref.index, columns=ref.columns)
    np.testing.assert_allclose(ours.to_numpy(), ref.to_numpy(), atol=TOL, rtol=0)


def test_outer_weights(golden):
    fx, r = _run(golden)
    _assert_close(r.outer_weights, ref_frame(fx["outer_weights"]))


def test_outer_loadings(golden):
    fx, r = _run(golden)
    _assert_close(r.outer_loadings, ref_frame(fx["outer_loadings"]))


def test_path_coefficients(golden):
    fx, r = _run(golden)
    _assert_close(r.path_coefficients, ref_frame(fx["path_coef"]))


def test_r_squared(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["r_squared"]).T.rename(columns={"Rsq": "r2", "AdjRsq": "r2_adj"})
    _assert_close(r.r_squared, ref)


def test_reliability(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["reliability"]).rename(
        columns={"alpha": "alpha", "rhoC": "rho_c", "AVE": "ave", "rhoA": "rho_a"}
    )
    _assert_close(r.reliability, ref)


def test_htmt(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["htmt"])
    # seminr mengisi satu segitiga; kita simetris dengan diagonal kosong
    full = ref.combine_first(ref.T)
    _assert_close(r.htmt, full)


def test_fornell_larcker(golden):
    fx, r = _run(golden)
    _assert_close(r.fornell_larcker, ref_frame(fx["fornell_larcker"]))


def test_construct_scores(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["construct_scores_head"])
    ours = r.scores.iloc[: len(ref)]
    ours.index = ref.index
    _assert_close(ours, ref)


def test_iterations_and_convergence(golden):
    fx, r = _run(golden)
    assert r.converged
    assert r.iterations == fx["iterations"]
