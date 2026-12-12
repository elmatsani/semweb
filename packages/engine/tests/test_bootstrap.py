"""Bootstrap: deterministik dengan seed, dan secara statistik dekat dengan seminr."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from conftest import FIXTURES, ref_frame

from semweb_engine import bootstrap, parse_syntax


def test_deterministic_and_worker_independent(mobi):
    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    a = bootstrap(df, spec, n=40, seed=7)
    b = bootstrap(df, spec, n=40, seed=7, n_workers=2)
    pd.testing.assert_frame_equal(a.paths, b.paths)
    c = bootstrap(df, spec, n=40, seed=8)
    assert not np.allclose(a.paths["sd"], c.paths["sd"])


def test_progress_callback(mobi):
    fx, df = mobi
    seen = []
    bootstrap(df, parse_syntax(fx["syntax"]), n=30, seed=1, on_progress=seen.append)
    assert seen[-1] == 30 and seen == sorted(seen)


def test_close_to_seminr(mobi):
    """RNG R dan NumPy berbeda, jadi dibandingkan secara statistik, bukan identik."""
    fx, df = mobi
    with open(FIXTURES / "mobi_ecsi_bootstrap.json", encoding="utf-8") as fh:
        ref = ref_frame(json.load(fh)["paths"])
    ref.index = [i.replace("  ->  ", " -> ") for i in ref.index]
    res = bootstrap(df, parse_syntax(fx["syntax"]), n=1000, seed=2024)
    ours = res.paths.reindex(ref.index)
    assert res.n_valid == 1000
    np.testing.assert_allclose(ours["original"], ref["Original Est."], atol=1e-6)
    # SD bootstrap dengan 1000 resampel: galat Monte Carlo relatif ~ 1/sqrt(2*1000) ≈ 2%
    np.testing.assert_allclose(ours["sd"], ref["Bootstrap SD"], rtol=0.15)
    np.testing.assert_allclose(ours["ci_lower"], ref["2.5% CI"], atol=0.05)
    np.testing.assert_allclose(ours["ci_upper"], ref["97.5% CI"], atol=0.05)
    # keputusan signifikansi pada alpha 5% sama
    assert ((ours["p"] < 0.05) == (np.abs(ref["T Stat."]) > 1.96)).all()


def test_summary_columns(mobi):
    fx, df = mobi
    res = bootstrap(df, parse_syntax(fx["syntax"]), n=20, seed=3)
    for table in (res.paths, res.loadings, res.weights):
        assert list(table.columns) == ["original", "mean", "sd", "t", "p", "ci_lower", "ci_upper"]
        assert ((table["p"] >= 0) & (table["p"] <= 1)).all()
    assert "IMAG1 <- Image" in res.loadings.index


@pytest.mark.parametrize("workers", [1, 2])
def test_progress_can_cancel(workers):
    rng = np.random.default_rng(0)
    z = rng.normal(size=(120, 1))
    df = pd.DataFrame(z + rng.normal(scale=0.5, size=(120, 4)), columns=["a1", "a2", "b1", "b2"])
    spec = parse_syntax("A =~ a1 + a2\nB =~ b1 + b2\nB ~ A")
    seen: list[int] = []

    class Stop(Exception):
        pass

    def progress(done: int) -> None:
        seen.append(done)
        if done >= 20:
            raise Stop

    with pytest.raises(Stop):
        bootstrap(df, spec, n=400, on_progress=progress, n_workers=workers)
    assert seen and seen[-1] < 400


def test_bootstrap_plsc_runs_and_differs():
    from conftest import load_fixture

    from semweb_engine import PLSSettings, parse_syntax

    fx, df = load_fixture("mobi_plsc")
    spec = parse_syntax(fx["syntax"])
    plain = bootstrap(df, spec, n=30, seed=2)
    plsc = bootstrap(df, spec, PLSSettings(consistent=True), n=30, seed=2)
    assert plsc.n_valid == 30
    # PLSc memperbesar jalur antar konstruk reflektif (koreksi atenuasi).
    a = plsc.paths.loc["Image -> Expectation", "original"]
    b = plain.paths.loc["Image -> Expectation", "original"]
    assert abs(a) > abs(b)


def test_htmt_and_r2_bootstrap(mobi):
    """HTMT dan R² per resampel sama dengan estimasi ulang pada data resampel itu."""
    from semweb_engine import estimate

    fx, df = mobi
    spec = parse_syntax(fx["syntax"])
    res = bootstrap(df, spec, n=20, seed=11)
    orig = res.original
    # Nilai asli sama dengan hasil estimasi.
    for label, row in res.htmt.iterrows():
        a, b = label.split(" <-> ")
        assert row["original"] == pytest.approx(orig.htmt.loc[a, b], abs=1e-12)
        assert row["ci_lower"] <= row["ci_upper"]
    k = len(orig.constructs)
    assert len(res.htmt) == k * (k - 1) // 2
    assert list(res.r_squared.index) == list(orig.r_squared.index)
    assert np.allclose(res.r_squared["original"], orig.r_squared["r2"])
    # Resampel pertama dihitung ulang secara mandiri.
    rng = np.random.default_rng(11)
    idx = rng.integers(0, len(df), size=(20, len(df)))[0]
    again = estimate(df.iloc[idx].reset_index(drop=True), spec)
    first = {
        f"{a} <-> {b}": again.htmt.loc[a, b]
        for i, a in enumerate(orig.constructs)
        for b in orig.constructs[i + 1 :]
    }
    assert np.allclose(res.samples["htmt"][0], [first[label] for label in res.htmt.index])
    assert np.allclose(res.samples["r_squared"][0], again.r_squared["r2"])
    assert res.htmt["sd"].gt(0).all() and res.r_squared["sd"].gt(0).all()


def test_htmt_bootstrap_skips_formative_and_hoc(mobi):
    fx, df = mobi
    spec = parse_syntax(fx["syntax"].replace("Image =~", "Image <~"))
    res = bootstrap(df, spec, n=5, seed=1)
    assert not any("Image" in label for label in res.htmt.index)
    hoc = parse_syntax(
        "A =~ IMAG1 + IMAG2 + IMAG3\nB =~ CUEX1 + CUEX2 + CUEX3\nH =~ A + B\n"
        "Loy =~ CUSL1 + CUSL2 + CUSL3\nLoy ~ H"
    )
    res = bootstrap(df, hoc, n=5, seed=1)
    assert res.htmt.empty and len(res.r_squared) == 1
