"""PLSpredict: identik dengan seminr::predict_pls bila lipatannya sama."""

from __future__ import annotations

import json

import numpy as np
import pytest
from conftest import FIXTURES, ref_frame

from semweb_engine import parse_syntax
from semweb_engine.predict import make_folds, predict_pls


@pytest.fixture(scope="module")
def ref():
    with open(FIXTURES / "mobi_ecsi_predict.json", encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("technique", ["DA", "EA"])
def test_matches_seminr(mobi, ref, technique):
    fx, df = mobi
    r = ref[technique]
    res = predict_pls(
        df, parse_syntax(fx["syntax"]), technique=technique, folds=np.array(r["folds"])
    )
    pls = ref_frame(r["pls_oos"]).T
    lm = ref_frame(r["lm_oos"]).T
    items = res.items.reindex(pls.index)
    np.testing.assert_allclose(items["pls_rmse"], pls["RMSE"], atol=1e-6)
    np.testing.assert_allclose(items["pls_mae"], pls["MAE"], atol=1e-6)
    np.testing.assert_allclose(items["lm_rmse"], lm["RMSE"], atol=1e-6)
    np.testing.assert_allclose(items["lm_mae"], lm["MAE"], atol=1e-6)
    head = ref_frame(r["pls_pred_head"])
    np.testing.assert_allclose(res.predictions[head.columns].head(5), head, atol=1e-6)


def test_folds_balanced_and_deterministic(mobi):
    folds = make_folds(250, 10, np.random.default_rng(1))
    assert np.bincount(folds).tolist() == [25] * 10
    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    a = predict_pls(df, spec, k=5, reps=2, seed=4)
    b = predict_pls(df, spec, k=5, reps=2, seed=4)
    assert a.items.equals(b.items)
    assert (a.items["q2_predict"] > 0).all()
    assert a.summary["level"] in {"high", "medium", "low", "none"}
    assert set(a.items["construct"]) == set(spec.endogenous)


def test_progress(mobi):
    fx, df = mobi
    seen = []
    predict_pls(df, parse_syntax(fx["syntax"]), k=4, reps=2, on_progress=seen.append)
    assert seen == list(range(1, 9))


def test_blindfolding_properties(golden):
    from semweb_engine import PLSSettings, estimate
    from semweb_engine.predict import blindfolding

    fx, df = golden
    spec = parse_syntax(fx["syntax"])
    if spec.interactions or spec.higher_order:
        pytest.skip("blindfolding belum untuk model moderasi/HOC")
    settings = PLSSettings(missing_value=fx["missing_value"])
    bf = blindfolding(df, spec, settings)
    r2 = estimate(df, spec, settings).r_squared["r2"]
    q2 = bf.constructs["q2"]
    assert list(q2.index) == list(r2.index)
    # Model dengan anteseden kuat: Q² positif, dan (redundansi silang) tidak melebihi R²
    assert (q2 > 0).all()
    assert (q2 <= r2 + 1e-9).all()
    # SSO = jumlah kuadrat data baku = (n - 1) × jumlah indikator
    n = len(df)
    for c in spec.endogenous:
        k = len(spec.construct(c).indicators)
        assert bf.constructs.loc[c, "sso"] == pytest.approx((n - 1) * k)


def test_blindfolding_distance(mobi):
    from semweb_engine.predict import blindfolding

    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    a = blindfolding(df, spec, omission_distance=7)
    b = blindfolding(df, spec, omission_distance=9)
    np.testing.assert_allclose(a.constructs["q2"], b.constructs["q2"], atol=0.03)
    assert blindfolding(df.iloc[:245], spec, omission_distance=7).warnings
    with pytest.raises(ValueError):
        blindfolding(df, spec, omission_distance=2)
