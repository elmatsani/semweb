"""Golden test: hasil semweb_engine harus sama dengan seminr (toleransi 1e-6).

Fixture dibuat oleh tools/seminr-oracle/generate_fixtures.R.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import ref_frame

from semweb_engine import PLSSettings, estimate, parse_syntax

TOL = 1e-6


def _run(golden):
    fx, df = golden
    spec = parse_syntax(fx["syntax"])
    return fx, estimate(
        df,
        spec,
        PLSSettings(missing_value=fx["missing_value"], consistent=fx.get("consistent", False)),
    )


def _reflective(fx, frame: pd.DataFrame, cols: bool = False) -> pd.DataFrame:
    """Buang konstruk formatif dan interaksi: reliabilitas/HTMT/FL hanya untuk reflektif."""
    skip = set(fx.get("formative", [])) | {c for c in frame.index if "*" in c}
    keep = [c for c in frame.index if c not in skip]
    frame = frame.loc[keep]
    return frame[keep] if cols else frame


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
    _assert_close(r.reliability, _reflective(fx, ref))
    for c in [*fx.get("formative", []), *r.interaction_constructs]:
        assert r.reliability.loc[c].isna().all()


def test_htmt(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["htmt"])
    # seminr mengisi satu segitiga; kita simetris dengan diagonal kosong
    full = ref.combine_first(ref.T)
    _assert_close(r.htmt, _reflective(fx, full, cols=True))


def test_fornell_larcker(golden):
    fx, r = _run(golden)
    ref = _reflective(fx, ref_frame(fx["fornell_larcker"]), cols=True)
    ours = r.fornell_larcker.reindex(index=ref.index, columns=ref.columns)
    # Urutan konstruk bisa berbeda (model HOC), jadi bandingkan matriks yang disimetrikan.
    _assert_close(ours.combine_first(ours.T), ref.combine_first(ref.T))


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


def test_f_squared(golden):
    fx, r = _run(golden)
    ref = ref_frame(fx["f_square"])
    for _, row in r.f_squared.iterrows():
        expected = ref.loc[row["from"], row["to"]]
        if np.isnan(expected):
            assert np.isnan(row["f2"])
        else:
            assert row["f2"] == pytest.approx(expected, abs=TOL)


def test_outer_vif(golden):
    fx, r = _run(golden)
    for _construct, items in fx["vif_items"].items():
        for item, ref in items.items():
            assert r.outer_vif[item] == pytest.approx(ref, abs=TOL)


def test_inner_vif(golden):
    fx, r = _run(golden)
    ours = {(row["from"], row["to"]): row["vif"] for _, row in r.inner_vif.iterrows()}
    for target, ante in fx["vif_antecedents"].items():
        for source, ref in ante.items():
            # seminr memberi NA untuk satu prediktor; kita memakai 1 (definisi VIF).
            expected = 1.0 if ref is None else ref
            assert ours[(source, target)] == pytest.approx(expected, abs=TOL)


def test_total_effects(golden):
    fx, r = _run(golden)
    _assert_close(r.total_effects, ref_frame(fx["total_effects"]))


def test_total_indirect_effects(golden):
    fx, r = _run(golden)
    _assert_close(r.total_indirect_effects, ref_frame(fx["total_indirect_effects"]))
