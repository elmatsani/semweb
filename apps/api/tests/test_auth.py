from __future__ import annotations

import dataclasses
import os
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.storage import DatasetStore


@pytest.fixture
def locked(monkeypatch):
    s = dataclasses.replace(auth.settings, password="rahasia-uji", secret_key="k" * 32)
    monkeypatch.setattr(auth, "settings", s)
    auth._failures.clear()
    return TestClient(app)


def test_open_when_no_password(client):
    assert client.get("/api/auth/status").json() == {"required": False, "authenticated": True}


def test_login_flow(locked, mobi_csv):
    assert locked.get("/api/health").status_code == 200
    r = locked.post("/api/datasets", files={"file": ("m.csv", mobi_csv, "text/csv")})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "perlu_login"
    assert locked.get("/api/auth/status").json() == {"required": True, "authenticated": False}

    assert locked.post("/api/auth/login", json={"password": "salah"}).status_code == 401
    r = locked.post("/api/auth/login", json={"password": "rahasia-uji"})
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower()
    assert locked.get("/api/auth/status").json()["authenticated"]
    r = locked.post("/api/datasets", files={"file": ("m.csv", mobi_csv, "text/csv")})
    assert r.status_code == 201

    locked.post("/api/auth/logout")
    assert locked.get("/api/auth/status").json()["authenticated"] is False


def test_bruteforce_limited(locked):
    for _ in range(auth.MAX_FAILURES):
        locked.post("/api/auth/login", json={"password": "x"})
    r = locked.post("/api/auth/login", json={"password": "rahasia-uji"})
    assert r.status_code == 429


def test_tokens(locked):
    now = time.time()
    tok = auth.make_token(now)
    assert auth.valid_token(tok, now)
    assert not auth.valid_token(tok, now + auth.settings.session_hours * 3600 + 1)
    assert not auth.valid_token(tok[:-1] + ("0" if tok[-1] != "0" else "1"), now)
    assert not auth.valid_token("abc.def", now)
    assert not auth.valid_token(None, now)


def test_retention_purge(tmp_path):
    import pandas as pd

    store = DatasetStore(tmp_path)
    old = store.save(pd.DataFrame({"a": [1, 2]}), "lama.csv")
    new = store.save(pd.DataFrame({"a": [1, 2]}), "baru.csv")
    past = time.time() - 40 * 86400
    os.utime(tmp_path / old.id / "meta.json", (past, past))
    assert store.purge_older_than(30) == 1
    assert not (tmp_path / old.id).exists()
    assert (tmp_path / new.id).exists()
    assert store.purge_older_than(0) == 0
