"""Moderasi: sintaks, simple slope, dan bootstrap."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import load_fixture

from semweb_engine import ModelError, ModelSpec, bootstrap, estimate, parse_syntax


@pytest.fixture(params=["two_stage", "product_indicator"])
def moderated(request):
    return load_fixture(f"mobi_moderation_{request.param}")


def test_syntax_roundtrip():
    spec = parse_syntax(
        "A =~ a1 + a2\nB =~ b1 + b2\nY =~ y1 + y2\nY ~ A + B + A*B\nA*B := product_indicator"
    )
    assert spec.interactions[0].method == "product_indicator"
    assert spec.antecedents("Y") == ["A", "B", "A*B"]
    assert [c.name for c in spec.blocks][-1] == "A*B"
    assert spec.blocks[-1].indicators == ("a1*b1", "a1*b2", "a2*b1", "a2*b2")
    assert parse_syntax(spec.to_syntax()) == spec
    assert ModelSpec.from_dict(spec.to_dict()) == spec
    two = parse_syntax("A =~ a1\nB =~ b1\nY =~ y1\nY ~ A + B + A*B")
    assert two.interactions[0].method == "two_stage"
    assert two.blocks[-1].indicators == ("A*B_intxn",)


def test_main_effects_required():
    spec = parse_syntax("A =~ a1\nB =~ b1\nY =~ y1\nY ~ A + A*B\nB ~ A")
    assert any("efek utama" in m for m in spec.problems())
    with pytest.raises(ModelError):
        spec.validate()
    bad = parse_syntax("A =~ a1\nY =~ y1\nY ~ A + A*Z")
    assert any("'Z'" in m for m in bad.problems())


def test_simple_slopes(moderated):
    fx, df = moderated
    r = estimate(df, parse_syntax(fx["syntax"]))
    s = r.simple_slopes.iloc[0]
    assert (s["iv"], s["moderator"], s["target"]) == ("Image", "Expectation", "Satisfaction")
    assert s["slope_mean"] == pytest.approx(s["b_iv"])
    assert s["slope_high"] - s["slope_low"] == pytest.approx(2 * s["b_int"])
    assert s["intercept_high"] == pytest.approx(s["b_mod"])


def test_bootstrap_moderation(moderated):
    fx, df = moderated
    res = bootstrap(df, parse_syntax(fx["syntax"]), n=30, seed=2)
    assert res.n_valid == 30
    row = res.paths.loc["Image*Expectation -> Satisfaction"]
    assert np.isfinite(row["sd"]) and row["sd"] > 0
