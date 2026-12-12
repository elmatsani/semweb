from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Simpan dataset uji di folder sementara, set sebelum app diimpor.
os.environ.setdefault("SEMWEB_DATA_DIR", tempfile.mkdtemp(prefix="semweb-test-"))
os.environ.setdefault("SEMWEB_BOOTSTRAP_WORKERS", "1")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402

db.init_db()

FIXTURES = Path(__file__).resolve().parents[3] / "packages" / "engine" / "tests" / "fixtures"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def mobi_csv() -> bytes:
    return (FIXTURES / "mobi_ecsi.csv").read_bytes()


@pytest.fixture
def mobi_syntax() -> str:
    import json

    return json.loads((FIXTURES / "mobi_ecsi.json").read_text())["syntax"]


@pytest.fixture
def dataset_id(client, mobi_csv) -> str:
    r = client.post("/api/datasets", files={"file": ("mobi.csv", mobi_csv, "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()["id"]
