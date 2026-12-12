"""Pemusatan indikator per kelompok (analisis "within") dan bootstrap terstratifikasi."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from semweb_engine import DataError, PLSSettings, bootstrap, estimate, parse_syntax, prepare_data
from semweb_engine.bootstrap import _resample_index


def _grouped(mobi):
    fx, df = mobi
    df = df.copy()
    df["desa"] = np.where(
        np.arange(len(df)) % 3 == 0, "A", np.where(np.arange(len(df)) % 3 == 1, "B", "C")
    )
    return parse_syntax(fx["syntax"]), df


def test_center_equals_manual_centering(mobi):
    spec, df = _grouped(mobi)
    cols = list(dict.fromkeys(spec.indicators))
    manual = df[cols] - df.groupby("desa")[cols].transform("mean")
    a = estimate(df, spec, PLSSettings(center_by="desa"))
    b = estimate(manual, spec)
    np.testing.assert_allclose(a.core.paths, b.core.paths, atol=1e-12)
    assert a.data.center_by == "desa"
    # Statistik deskriptif tetap memakai data asli (tidak dipusatkan).
    pd.testing.assert_frame_equal(a.data.raw.reset_index(drop=True), df[cols].astype(float))


def test_group_shifts_do_not_change_within_result(mobi):
    spec, df = _grouped(mobi)
    cols = list(dict.fromkeys(spec.indicators))
    shifted = df.copy()
    shifted.loc[shifted["desa"] == "B", cols] += 3.0
    a = estimate(df, spec, PLSSettings(center_by="desa"))
    b = estimate(shifted, spec, PLSSettings(center_by="desa"))
    np.testing.assert_allclose(a.core.paths, b.core.paths, atol=1e-10)
    pooled = estimate(shifted, spec)
    assert not np.allclose(a.core.paths, pooled.core.paths)


def test_center_errors_and_missing_groups(mobi):
    spec, df = _grouped(mobi)
    with pytest.raises(DataError):
        prepare_data(df, spec, center_by="tidak_ada")
    one = df.assign(desa="A")
    with pytest.raises(DataError):
        prepare_data(one, spec, center_by="desa")
    df.loc[:4, "desa"] = None
    p = prepare_data(df, spec, center_by="desa")
    assert p.n == len(df) - 5 and len(p.groups) == p.n
    assert any("kelompok" in w for w in p.warnings)


def test_stratified_resampling_keeps_group_sizes():
    groups = np.array(["A"] * 5 + ["B"] * 3 + ["A"] * 2, dtype=object)
    idx = _resample_index(np.random.default_rng(1), 50, len(groups), groups)
    for row in idx:
        assert (groups[row] == "A").sum() == 7 and (groups[row] == "B").sum() == 3


def test_bootstrap_with_center_by(mobi):
    spec, df = _grouped(mobi)
    b = bootstrap(df, spec, PLSSettings(center_by="desa"), n=30, seed=3)
    assert b.n_valid == 30
    a = estimate(df, spec, PLSSettings(center_by="desa"))
    np.testing.assert_allclose(
        b.paths["original"].to_numpy(), a.core.paths[np.nonzero(a._st.inner)]
    )
