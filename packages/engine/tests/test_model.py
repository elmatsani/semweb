from __future__ import annotations

import pytest

from semweb_engine import Construct, ModelError, ModelSpec, Path, SyntaxModelError, parse_syntax

CONTOH = """
# outer model (reflektif)
Kepuasan  =~ KP1 + KP2 + KP3
Loyalitas =~ LY1 + LY2 + LY3
# inner model
Loyalitas ~ Kepuasan
"""


def test_parse_contoh_dokumen():
    spec = parse_syntax(CONTOH)
    assert spec.construct_names == ["Kepuasan", "Loyalitas"]
    assert spec.construct("Kepuasan").indicators == ("KP1", "KP2", "KP3")
    assert spec.paths == (Path("Kepuasan", "Loyalitas"),)
    assert spec.endogenous == ["Loyalitas"]
    assert spec.problems() == []


def test_parse_semicolon_and_merge_blocks():
    spec = parse_syntax("A =~ a1 + a2; A =~ a3\nB =~ b1; B ~ A")
    assert spec.construct("A").indicators == ("a1", "a2", "a3")


def test_roundtrip_syntax_and_dict():
    spec = parse_syntax(CONTOH)
    assert parse_syntax(spec.to_syntax()) == spec
    assert ModelSpec.from_dict(spec.to_dict()) == spec


def test_from_dict_with_ids():
    spec = ModelSpec.from_dict(
        {
            "constructs": [
                {"id": "c1", "name": "Kepuasan", "mode": "reflective", "indicators": ["KP1"]},
                {"id": "c2", "name": "Loyalitas", "indicators": ["LY1", "LY2"]},
            ],
            "paths": [{"from": "c1", "to": "c2"}],
        }
    )
    assert spec.paths == (Path("Kepuasan", "Loyalitas"),)


def test_syntax_error_reports_line():
    with pytest.raises(SyntaxModelError) as exc:
        parse_syntax("A =~ a1 + a2\nini bukan sintaks")
    assert "Baris 2" in exc.value.messages[0]


def test_invalid_name():
    with pytest.raises(SyntaxModelError):
        parse_syntax("Kepuasan Pelanggan =~ a1")


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("A =~ a1\nB =~ b1\nB ~ A\nA ~ B", "siklus"),
        ("A =~ a1\nB =~ b1\nC =~ c1\nB ~ A", "tidak terhubung"),
        ("A =~ a1\nB =~ a1\nB ~ A", "dua konstruk"),
        ("A =~ a1\nB =~ b1\nB ~ X", "tidak ada"),
        ("A =~ a1\nB =~ b1", "belum punya jalur"),
    ],
)
def test_validation_messages(text, fragment):
    spec = parse_syntax(text)
    msgs = spec.problems()
    assert any(fragment in m for m in msgs), msgs
    with pytest.raises(ModelError):
        spec.validate()


def test_missing_columns():
    spec = ModelSpec((Construct("A", ("a1",)), Construct("B", ("b1",))), (Path("A", "B"),))
    msgs = spec.problems(columns=["a1"])
    assert any("b1" in m for m in msgs)


def test_formative_is_supported():
    spec = parse_syntax("A <~ a1 + a2\nB =~ b1\nB ~ A")
    assert spec.problems() == []
    assert spec.constructs[0].mode == "formative"
