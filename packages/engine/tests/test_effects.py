"""Efek tidak langsung, efek total, dan klasifikasi mediasi."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from conftest import FIXTURES, ref_frame

from semweb_engine import bootstrap, estimate, parse_syntax
from semweb_engine.effects import indirect_routes, mediation_type, total_effects


def test_routes_and_total_effects_small_chain():
    b = np.zeros((4, 4))
    b[0, 1], b[1, 2], b[0, 2], b[2, 3] = 0.5, 0.4, 0.3, 0.6
    routes = indirect_routes((b != 0).astype(float))
    assert [r.nodes for r in routes] == [(0, 1, 2), (0, 2, 3), (0, 1, 2, 3), (1, 2, 3)]
    t = total_effects(b)
    assert t[0, 2] == pytest.approx(0.3 + 0.5 * 0.4)
    assert t[0, 3] == pytest.approx((0.3 + 0.5 * 0.4) * 0.6)
    # jumlah efek spesifik + langsung = efek total
    assert sum(float(r.effect(b)) for r in routes if r.target == 3 and r.source == 0) == (
        pytest.approx(t[0, 3])
    )


@pytest.mark.parametrize(
    ("ind", "ind_sig", "direct", "direct_sig", "expected"),
    [
        (0.2, True, None, False, "indirect_only"),
        (0.2, True, 0.1, False, "indirect_only"),
        (0.2, True, 0.3, True, "complementary"),
        (0.2, True, -0.3, True, "competitive"),
        (0.01, False, 0.3, True, "direct_only"),
        (0.01, False, 0.02, False, "no_effect"),
        (0.01, False, None, False, "no_effect"),
    ],
)
def test_mediation_type(ind, ind_sig, direct, direct_sig, expected):
    assert mediation_type(ind, ind_sig, direct, direct_sig) == expected


def test_specific_effects_sum_to_total_indirect(mobi):
    fx, df = mobi
    r = estimate(df, parse_syntax(fx["syntax"]))
    sp = r.specific_indirect_effects
    sums = sp.groupby(["from", "to"])["effect"].sum()
    for (a, b), v in sums.items():
        assert v == pytest.approx(r.total_indirect_effects.loc[a, b], abs=1e-12)
    assert "Image -> Satisfaction -> Loyalty" in sp.index


def _seminr_frame(m: dict) -> pd.DataFrame:
    ref = ref_frame(m)
    ref.index = [" -> ".join(part.strip() for part in i.split("->")) for i in ref.index]
    return ref


@pytest.fixture(scope="module")
def mobi_boot():
    from conftest import load_fixture

    fx, df = load_fixture("mobi_ecsi")
    with open(FIXTURES / "mobi_ecsi_bootstrap.json", encoding="utf-8") as fh:
        ref = json.load(fh)
    return bootstrap(df, parse_syntax(fx["syntax"]), n=1000, seed=2024), ref


@pytest.mark.parametrize(
    ("ours_attr", "ref_key"),
    [
        ("indirect", "specific_indirect"),
        ("total_indirect", "total_indirect"),
        ("total_effects", "total_paths"),
    ],
)
def test_bootstrap_effects_close_to_seminr(mobi_boot, ours_attr, ref_key):
    """RNG berbeda: estimasi asli identik, SD/CI dibandingkan secara statistik."""
    res, ref_json = mobi_boot
    ref = _seminr_frame(ref_json[ref_key])
    ours = getattr(res, ours_attr).reindex(ref.index)
    assert not ours["original"].isna().any()
    np.testing.assert_allclose(ours["original"], ref["Original Est."], atol=1e-6)
    np.testing.assert_allclose(ours["sd"], ref["Bootstrap SD"], rtol=0.15, atol=0.003)
    np.testing.assert_allclose(ours["ci_lower"], ref["2.5% CI"], atol=0.04)
    np.testing.assert_allclose(ours["ci_upper"], ref["97.5% CI"], atol=0.04)


def test_mediation_table(mobi_boot):
    res, _ = mobi_boot
    med = res.mediation.set_index("route")
    row = med.loc["Image -> Satisfaction -> Loyalty"]
    assert row["direct"] == pytest.approx(res.paths.loc["Image -> Loyalty", "original"])
    assert row["type"] in {"complementary", "competitive", "indirect_only"}
    # rute tanpa jalur langsung X -> Y
    row = med.loc["Expectation -> Satisfaction -> Loyalty"]
    assert row["direct"] is None or np.isnan(row["direct"])
    assert set(med.columns) >= {"from", "through", "to", "indirect", "type", "type_label"}
