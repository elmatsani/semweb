from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from semweb_engine import DataError, describe, estimate, parse_syntax, prepare_data

SPEC = parse_syntax("A =~ a1 + a2\nB =~ b1 + b2\nB ~ A")


def _df():
    rng = np.random.default_rng(0)
    a = rng.normal(size=50)
    b = 0.5 * a + rng.normal(size=50)
    return pd.DataFrame(
        {
            "a1": a + rng.normal(scale=0.5, size=50),
            "a2": a + rng.normal(scale=0.5, size=50),
            "b1": b + rng.normal(scale=0.5, size=50),
            "b2": b + rng.normal(scale=0.5, size=50),
            "nama": [f"R{i}" for i in range(50)],
        }
    )


def test_mean_replacement_and_casewise():
    df = _df()
    df.loc[[1, 2], "a1"] = np.nan
    m = prepare_data(df, SPEC, "mean")
    assert m.n == 50 and m.missing_counts == {"a1": 2}
    assert m.frame.loc[1, "a1"] == pytest.approx(df["a1"].mean())
    c = prepare_data(df, SPEC, "casewise")
    assert c.n == 48
    assert estimate(df, SPEC).converged


def test_missing_value_code():
    df = _df()
    df.loc[0, "b2"] = -99
    p = prepare_data(df, SPEC, missing_value=-99)
    assert p.missing_counts == {"b2": 1}


def test_non_numeric_column_rejected():
    df = _df()
    df["a1"] = df["a1"].astype(object)
    df.loc[3, "a1"] = "x"
    with pytest.raises(DataError, match="bukan angka"):
        prepare_data(df, SPEC)


def test_constant_column_rejected():
    df = _df()
    df["b1"] = 3.0
    with pytest.raises(DataError, match="tanpa variasi"):
        prepare_data(df, SPEC)


def test_describe_skips_text():
    d = describe(_df())
    assert "nama" not in d.index
    assert set(d.columns) >= {"mean", "sd", "skewness", "kurtosis"}
    assert d.loc["a1", "n"] == 50


def test_raw_keeps_missing_before_treatment():
    df = _df()
    df.loc[3, "a1"] = -99
    df.loc[5, "b2"] = np.nan
    prep = prepare_data(df, SPEC, "mean", missing_value=-99)
    assert prep.frame.isna().sum().sum() == 0
    assert prep.raw is not None
    assert np.isnan(prep.raw.loc[3, "a1"]) and np.isnan(prep.raw.loc[5, "b2"])
    d = describe(prep.raw)
    assert d.loc["a1", "missing"] == 1 and d.loc["a1", "n"] == 49
    # Casewise: raw tetap berisi semua baris asli.
    prep = prepare_data(df, SPEC, "casewise", missing_value=-99)
    assert len(prep.raw) == 50 and prep.n == 48
