from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Simpan dataset uji di folder sementara, set sebelum app diimpor.
os.environ.setdefault("SEMWEB_DATA_DIR", tempfile.mkdtemp(prefix="semweb-test-"))
os.environ.setdefault("SEMWEB_BOOTSTRAP_WORKERS", "1")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, db, users  # noqa: E402
from app.main import app  # noqa: E402

db.init_db()

PASSWORD = "sandi-uji-123"


def login_client(email: str, role: str = "user") -> TestClient:
    """TestClient yang sudah masuk sebagai ``email`` (akun dibuat bila belum ada)."""
    if users.by_email(email) is None:
        users.create(email, email.split("@")[0], PASSWORD, role=role)
    c = TestClient(app)
    auth._failures.clear()
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return c


FIXTURES = Path(__file__).resolve().parents[3] / "packages" / "engine" / "tests" / "fixtures"


@pytest.fixture
def client() -> TestClient:
    return login_client("peneliti@uji.id")


@pytest.fixture
def anon() -> TestClient:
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
