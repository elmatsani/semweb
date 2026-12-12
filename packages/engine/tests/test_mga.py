"""Analisis multigrup: dibandingkan dengan seminr::estimate_pls_mga."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from conftest import FIXTURES, ref_frame

from semweb_engine import mga, parse_syntax
from semweb_engine.errors import DataError, ModelError
from semweb_engine.mga import henseler_p


@pytest.fixture(scope="module")
def fixture():
    with open(FIXTURES / "mobi_mga.json", encoding="utf-8") as fh:
        fx = json.load(fh)
    return fx, pd.read_csv(FIXTURES / "mobi_mga.csv")


@pytest.fixture(scope="module")
def result(fixture):
    fx, data = fixture
    return mga(data, parse_syntax(fx["syntax"]), "kelompok", ("A", "B"), n_boot=50, n_perm=50)


def test_group_estimates_match_seminr(fixture, result):
    fx, _ = fixture
    ours = result.paths.loc[fx["paths"]]
    np.testing.assert_allclose(ours["beta_a"], fx["group1_beta"], atol=1e-6)
    np.testing.assert_allclose(ours["beta_b"], fx["group2_beta"], atol=1e-6)
    np.testing.assert_allclose(ours["diff"], np.subtract(fx["group1_beta"], fx["group2_beta"]))
    r2a = ref_frame(fx["group1_r2"]).loc["Rsq"]
    np.testing.assert_allclose(result.r_squared["r2_a"], r2a[result.r_squared.index], atol=1e-6)
    lo = ref_frame(fx["group1_loadings"])
    for label, row in result.outer.iterrows():
        ind, con = label.split(" <- ")
        assert row["loading_a"] == pytest.approx(lo.loc[ind, con], abs=1e-6)


def test_henseler_p_matches_seminr_with_same_resamples(fixture):
    fx, _ = fixture
    b1, b2 = np.array(fx["boot1"]), np.array(fx["boot2"])
    for m, p in enumerate(fx["pls_mga_p"]):
        ours = henseler_p(fx["group1_beta_mean"][m], fx["group2_beta_mean"][m], b1[:, m], b2[:, m])
        assert ours == pytest.approx(p, abs=1e-12)


def test_tests_are_consistent(result):
    p = result.paths
    assert result.n[0] + result.n[1] == 250
    for col in ["p_henseler", "p_param", "p_welch", "p_perm", "p_a", "p_b"]:
        assert p[col].between(0, 1).all()
    np.testing.assert_allclose(
        p["p_henseler"], 2 * np.minimum(p["p_henseler_one"], 1 - p["p_henseler_one"])
    )
    # Uji Welch dan parametrik memakai SE bootstrap yang sama -> t hampir sama untuk n seimbang.
    assert np.sign(p["t_welch"]).equals(np.sign(p["diff"]))


def test_micom_table(result):
    m = result.micom
    assert list(m.index) == result.pooled.constructs
    assert m.loc["Complaints", "c"] == 1.0  # satu indikator: komposisi selalu invarian
    assert m["c"].between(-1, 1.0000001).all()
    assert set(m["invariance"]) <= {"full", "partial", "none"}


def test_deterministic_with_seed(fixture):
    fx, data = fixture
    spec = parse_syntax(fx["syntax"])
    a = mga(data, spec, "kelompok", ("A", "B"), n_boot=20, n_perm=20, seed=5)
    b = mga(data, spec, "kelompok", ("A", "B"), n_boot=20, n_perm=20, seed=5, n_workers=2)
    pd.testing.assert_frame_equal(a.paths, b.paths)
    pd.testing.assert_frame_equal(a.micom, b.micom)


def test_numeric_group_labels_and_errors(fixture):
    fx, data = fixture
    spec = parse_syntax(fx["syntax"])
    d = data.assign(g=np.where(data["kelompok"] == "A", 1.0, 2.0))
    r = mga(d, spec, "g", ("1", "2"), n_boot=10, n_perm=10)
    assert r.groups == ("1", "2")
    with pytest.raises(DataError, match="minimal"):
        mga(
            d.assign(g=[1.0] * 5 + [2.0] * (len(d) - 5)),
            spec,
            "g",
            ("1", "2"),
            n_boot=10,
            n_perm=10,
        )
    with pytest.raises(DataError, match="tidak ada"):
        mga(d, spec, "tidak_ada", ("1", "2"))
    with pytest.raises(DataError, match="indikator"):
        mga(d, spec, "CUEX1", ("1", "2"))
    mod = parse_syntax(
        "Image =~ IMAG1 + IMAG2\nValue =~ PERV1 + PERV2\nSatisfaction =~ CUSA1 + CUSA2\n"
        "Satisfaction ~ Image + Value + Image*Value"
    )
    with pytest.raises(ModelError, match="moderasi"):
        mga(d, mod, "g", ("1", "2"))


def test_progress_reports_total(fixture):
    fx, data = fixture
    seen = []
    mga(
        data,
        parse_syntax(fx["syntax"]),
        "kelompok",
        ("A", "B"),
        n_boot=10,
        n_perm=12,
        on_progress=seen.append,
    )
    assert seen[-1] == 32
    assert seen == sorted(seen)
