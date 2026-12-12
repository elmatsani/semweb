"""IPMA: dicek terhadap perhitungan mandiri dengan regresi OLS pada skor 0-100."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import load_fixture

from semweb_engine import estimate, ipma, parse_syntax
from semweb_engine.errors import ModelError


@pytest.fixture(scope="module")
def ecsi():
    fx, df = load_fixture("mobi_ecsi")
    return estimate(df, parse_syntax(fx["syntax"]))


def _rescaled_scores(res, lo, hi):
    """Skor konstruk 0-100 dari bobot luar yang dinormalkan (tanpa memakai modul ipma)."""
    items = res.spec.indicators
    x = (res.data.frame[items].to_numpy(dtype=float) - lo) / (hi - lo) * 100
    w = res.outer_weights.loc[items, res.constructs].to_numpy()
    w = w / x.std(axis=0, ddof=1)[:, None]
    w = w / w.sum(axis=0)
    return x, x @ w


def _ols_total_effects(res, scores):
    """Efek total tak terstandar: regresi OLS tiap konstruk endogen pada prediktornya."""
    cons = res.constructs
    k = len(cons)
    b = np.zeros((k, k))
    for tgt in res.spec.endogenous:
        j = cons.index(tgt)
        preds = [cons.index(p.source) for p in res.spec.paths if p.target == tgt]
        design = np.column_stack([np.ones(len(scores)), scores[:, preds]])
        coef = np.linalg.lstsq(design, scores[:, j], rcond=None)[0]
        b[preds, j] = coef[1:]
    return np.linalg.inv(np.eye(k) - b) - np.eye(k)


@pytest.mark.parametrize("scale", [None, (1, 10)])
def test_matches_unstandardized_total_effects(ecsi, scale):
    items = ecsi.spec.indicators
    raw = ecsi.data.frame[items].to_numpy(dtype=float)
    lo, hi = (raw.min(axis=0), raw.max(axis=0)) if scale is None else scale
    x, scores = _rescaled_scores(ecsi, lo, hi)
    te = _ols_total_effects(ecsi, scores)
    t = ecsi.constructs.index("Loyalty")

    out = ipma(ecsi, "Loyalty", *(scale or (None, None)))
    assert set(out.constructs.index) == set(ecsi.constructs) - {"Loyalty"}
    for name, row in out.constructs.iterrows():
        i = ecsi.constructs.index(name)
        assert row["importance"] == pytest.approx(te[i, t], abs=1e-10)
        assert row["performance"] == pytest.approx(scores[:, i].mean(), abs=1e-10)
    assert out.target_performance == pytest.approx(scores[:, t].mean(), abs=1e-10)

    # Indikator: performa = rata-rata 0-100; kepentingan per konstruk berjumlah sama
    for ind, row in out.indicators.iterrows():
        assert row["performance"] == pytest.approx(x[:, items.index(ind)].mean(), abs=1e-10)
    by_c = out.indicators.groupby("construct")["importance"].sum()
    for name, total in by_c.items():
        assert total == pytest.approx(out.constructs.loc[name, "importance"], abs=1e-10)
    assert out.warnings == []


def test_constructs_without_effect_are_left_out():
    fx, df = load_fixture("mobi_ecsi")
    res = estimate(df, parse_syntax(fx["syntax"]))
    out = ipma(res, "Quality")
    assert sorted(out.constructs.index) == ["Expectation", "Image"]


def test_warns_on_values_outside_scale(ecsi):
    out = ipma(ecsi, "Loyalty", 1, 5)
    assert any("di luar rentang skala" in w for w in out.warnings)


@pytest.mark.parametrize(
    ("target", "lo", "hi", "error"),
    [
        ("Image", None, None, ModelError),
        ("Loyalty", 1, None, ValueError),
        ("Loyalty", 5, 1, ValueError),
    ],
)
def test_invalid_requests(ecsi, target, lo, hi, error):
    with pytest.raises(error):
        ipma(ecsi, target, lo, hi)


def test_refuses_higher_order():
    fx, df = load_fixture("mobi_hoc_mode_a")
    res = estimate(df, parse_syntax(fx["syntax"]))
    with pytest.raises(ModelError, match="orde tinggi"):
        ipma(res, "Loyalty")
