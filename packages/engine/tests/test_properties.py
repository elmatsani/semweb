"""Uji sifat matematis yang harus selalu berlaku."""

from __future__ import annotations

import numpy as np
import pytest

from semweb_engine import PLSSettings, estimate, parse_syntax


@pytest.fixture
def result(mobi):
    fx, df = mobi
    return estimate(df, parse_syntax(fx["syntax"]))


def test_scores_standardized(result):
    s = result.scores
    np.testing.assert_allclose(s.mean().to_numpy(), 0, atol=1e-10)
    np.testing.assert_allclose(s.std(ddof=1).to_numpy(), 1, atol=1e-10)


def test_r2_in_unit_interval(result):
    assert ((result.r_squared["r2"] >= 0) & (result.r_squared["r2"] <= 1)).all()
    assert (result.r_squared["r2_adj"] <= result.r_squared["r2"]).all()


def test_reflective_loading_equals_correlation(result):
    """Loading reflektif = korelasi indikator dengan skor konstruknya."""
    cross = result.cross_loadings
    for c in result.spec.constructs:
        for ind in c.indicators:
            assert result.outer_loadings.loc[ind, c.name] == pytest.approx(cross.loc[ind, c.name])


def test_reliability_ranges(result):
    rel = result.reliability
    assert ((rel["ave"] > 0) & (rel["ave"] <= 1)).all()
    assert ((rel["rho_c"] > 0) & (rel["rho_c"] <= 1)).all()
    np.testing.assert_allclose(rel.loc["Complaints"].to_numpy(), 1.0)  # satu indikator


def test_htmt_symmetric(result):
    h = result.htmt.to_numpy()
    assert np.isnan(np.diag(h)).all()
    np.testing.assert_allclose(h, h.T, equal_nan=True)


def test_r2_matches_ols(result):
    s = result.scores
    for target in result.spec.endogenous:
        preds = result.spec.antecedents(target)
        x = s[preds].to_numpy()
        y = s[target].to_numpy()
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
        resid = y - x @ beta
        r2 = 1 - resid @ resid / (y @ y)
        assert result.r_squared.loc[target, "r2"] == pytest.approx(r2)
        np.testing.assert_allclose(result.path_coefficients.loc[preds, target], beta)


def test_scale_invariance(mobi):
    """Mengubah skala/geseran indikator tidak mengubah hasil."""
    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    a = estimate(df, spec)
    b = estimate(df * 3.5 + 10, spec)
    np.testing.assert_allclose(a.path_coefficients, b.path_coefficients, atol=1e-10)


@pytest.mark.parametrize("scheme", ["factor", "centroid"])
def test_other_weighting_schemes_close_to_path(mobi, scheme):
    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    a = estimate(df, spec)
    b = estimate(df, spec, PLSSettings(weighting=scheme))
    assert b.converged
    # skema berbeda memberi angka sedikit berbeda, tetapi tidak jauh
    np.testing.assert_allclose(a.path_coefficients, b.path_coefficients, atol=0.05)
