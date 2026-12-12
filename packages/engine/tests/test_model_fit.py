"""Model fit dibandingkan dengan cSEM (fixture dari tools/csem-oracle)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from semweb_engine import PLSSettings, estimate, model_fit, parse_syntax

FIXTURES = Path(__file__).parent / "fixtures"
FX = json.loads((FIXTURES / "mobi_model_fit.json").read_text())
TOL = 1e-6


@pytest.fixture(scope="module")
def mobi() -> pd.DataFrame:
    return pd.read_csv(FIXTURES / "mobi_ecsi.csv")


@pytest.mark.parametrize("case", sorted(FX["cases"]))
def test_matches_csem(mobi, case):
    c = FX["cases"][case]
    settings = PLSSettings(consistent=c["consistent"], tol=1e-12, max_iter=1000)
    fit = model_fit(estimate(mobi, parse_syntax(c["syntax"]), settings))
    for col in ("saturated", "estimated"):
        e = c[col]
        got = fit.table[col]
        assert got["srmr"] == pytest.approx(e["srmr"], abs=TOL)
        assert got["d_uls"] == pytest.approx(e["d_uls"], abs=TOL)
        # cSEM memakai log10; SEMWEB memakai ln seperti Dijkstra & Henseler (2015).
        assert got["d_g"] == pytest.approx(e["d_g_log10"] * math.log(10) ** 2, abs=TOL)
        assert got["chi2"] == pytest.approx(e["chi2"], rel=TOL)
    assert fit.table.loc["nfi", "estimated"] == pytest.approx(c["nfi_estimated"], abs=TOL)
    assert fit.n == c["n"] and fit.n_indicators == 24
    assert fit.srmr == fit.table.loc["srmr", "estimated"]


def test_saturated_fits_better_than_estimated(mobi):
    fit = model_fit(estimate(mobi, parse_syntax(FX["cases"]["reflective"]["syntax"])))
    t = fit.table
    assert t.loc["srmr", "saturated"] < t.loc["srmr", "estimated"]
    assert t.loc["nfi", "saturated"] > t.loc["nfi", "estimated"]
    assert np.isfinite(t.to_numpy()).all() and not fit.warnings


def test_refuses_moderation_and_hoc(mobi):
    mod = parse_syntax(
        "Image =~ IMAG1 + IMAG2 + IMAG3\nSat =~ CUSA1 + CUSA2 + CUSA3\n"
        "Loy =~ CUSL1 + CUSL2 + CUSL3\nLoy ~ Image + Sat + Image*Sat"
    )
    with pytest.raises(ValueError, match="moderasi"):
        model_fit(estimate(mobi, mod))
    hoc = parse_syntax(
        "A =~ IMAG1 + IMAG2 + IMAG3\nB =~ CUEX1 + CUEX2 + CUEX3\nH =~ A + B\n"
        "Loy =~ CUSL1 + CUSL2 + CUSL3\nLoy ~ H"
    )
    with pytest.raises(ValueError, match="orde tinggi"):
        model_fit(estimate(mobi, hoc))
