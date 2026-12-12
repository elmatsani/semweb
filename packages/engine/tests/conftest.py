from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = [
    "corp_rep_simple",
    "mobi_ecsi",
    "corp_rep_formative",
    "mobi_moderation_two_stage",
    "mobi_moderation_product_indicator",
    "mobi_hoc_mode_a",
    "mobi_hoc_mode_b",
    "mobi_plsc",
    "corp_rep_formative_plsc",
    "mobi_hoc_plsc",
]


def load_fixture(name: str) -> tuple[dict, pd.DataFrame]:
    with open(FIXTURES / f"{name}.json", encoding="utf-8") as fh:
        fx = json.load(fh)
    return fx, pd.read_csv(FIXTURES / f"{name}.csv")


def ref_frame(m: dict) -> pd.DataFrame:
    # jsonlite menulis vektor satu elemen sebagai skalar
    m = {k: ([v] if k in ("rows", "cols") and isinstance(v, str) else v) for k, v in m.items()}
    values = np.array(
        [[np.nan if v is None else v for v in row] for row in m["values"]], dtype=float
    )
    return pd.DataFrame(values, index=m["rows"], columns=m["cols"])


@pytest.fixture(params=GOLDEN)
def golden(request):
    return load_fixture(request.param)


@pytest.fixture
def mobi():
    return load_fixture("mobi_ecsi")
