"""Konstruk orde tinggi (dua tahap): validasi model dan analisis lanjutan."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import load_fixture

from semweb_engine import bootstrap, estimate, mga, parse_syntax
from semweb_engine.errors import ModelError


@pytest.fixture(scope="module")
def hoc():
    fx, df = load_fixture("mobi_hoc_mode_a")
    return parse_syntax(fx["syntax"]), df


def test_spec_detects_higher_order(hoc):
    spec, _ = hoc
    assert spec.higher_order == ["Citra"]
    assert spec.dimensions == {"Image": "Citra", "Expectation": "Citra"}
    assert "Image" not in spec.indicators and "IMAG1" in spec.indicators
    assert spec.problems() == []


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ("Loyalty ~ Image", "dimensi dari konstruk orde tinggi"),
        ("Super =~ Citra + Quality\nLoyalty ~ Super", "dua tingkat"),
    ],
)
def test_invalid_higher_order(hoc, extra, message):
    fx, _ = load_fixture("mobi_hoc_mode_a")
    spec = parse_syntax(fx["syntax"] + "\n" + extra)
    assert any(message in p for p in spec.problems())


def test_single_dimension_rejected():
    spec = parse_syntax("A =~ x1 + x2\nH =~ A\nB =~ y1 + y2\nB ~ H")
    assert any("minimal dua dimensi" in p for p in spec.problems())


def test_bootstrap_and_mga_run(hoc):
    spec, df = hoc
    boot = bootstrap(df, spec, n=20, seed=3)
    assert "Citra -> Quality" in boot.paths.index
    assert "Image <- Citra" in boot.loadings.index  # loading dimensi pada HOC
    assert "IMAG1 <- Image" in boot.loadings.index  # loading tahap 1
    assert np.isfinite(boot.paths["sd"]).all()
    d = df.assign(g=np.where(df["CUEX1"] < 8, "A", "B"))
    res = mga(d, spec, "g", ("A", "B"), n_boot=10, n_perm=10)
    assert "Citra" in res.micom.index
    assert res.paths.loc["Citra -> Quality", "beta_a"] == pytest.approx(
        estimate(d[d["g"] == "A"].reset_index(drop=True), spec).path_coefficients.loc[
            "Citra", "Quality"
        ]
    )


def test_predict_refuses_hoc(hoc):
    from semweb_engine import predict_pls

    spec, df = hoc
    with pytest.raises(ModelError, match="orde tinggi"):
        predict_pls(df, spec, k=5, reps=1)
