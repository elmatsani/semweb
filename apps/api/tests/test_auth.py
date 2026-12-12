from __future__ import annotations

import dataclasses
import json
import os
import re
import time

import pytest
from conftest import PASSWORD, login_client
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import auth, db, mailer, users
from app.main import app
from app.storage import DatasetStore


@pytest.fixture
def fresh_db(monkeypatch, tmp_path):
    """Basis data kosong (belum ada pengguna) khusus untuk satu tes."""
    eng = db.make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    db.init_db(eng)
    monkeypatch.setattr(db, "engine", eng)
    auth._failures.clear()
    return eng


def _settings(monkeypatch, **kw):
    s = dataclasses.replace(auth.settings, **kw)
    monkeypatch.setattr(auth, "settings", s)
    monkeypatch.setattr(users, "settings", s)
    return s


def test_requires_login(anon, mobi_csv):
    assert anon.get("/api/health").status_code == 200
    st = anon.get("/api/auth/status").json()
    assert st["authenticated"] is False and st["user"] is None
    r = anon.post("/api/datasets", files={"file": ("m.csv", mobi_csv, "text/csv")})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "perlu_login"
    assert anon.get("/api/projects").status_code == 401


def test_first_user_becomes_admin_and_gets_old_data(fresh_db, tmp_path):
    # Proyek lama dari masa sebelum ada akun (tanpa pemilik).
    with fresh_db.begin() as conn:
        conn.execute(db.projects.insert().values(id="a" * 32, name="Lama", state={}))
    c = TestClient(app)
    st = c.get("/api/auth/status").json()
    assert st["setup_required"] is True
    r = c.post(
        "/api/auth/register",
        json={"name": "Sani", "email": "Admin@Contoh.id", "password": "rahasia-123"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["authenticated"] and body["user"]["role"] == "admin"
    assert body["user"]["email"] == "admin@contoh.id"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert [p["name"] for p in c.get("/api/projects").json()] == ["Lama"]

    # Pengguna kedua adalah pengguna biasa dan tidak melihat proyek admin.
    c2 = TestClient(app)
    r = c2.post(
        "/api/auth/register",
        json={"name": "Budi", "email": "budi@contoh.id", "password": "rahasia-123"},
    )
    assert r.json()["user"]["role"] == "user"
    assert c2.get("/api/projects").json() == []
    assert c2.get(f"/api/projects/{'a' * 32}").status_code == 404
    dup = c2.post(
        "/api/auth/register",
        json={"name": "X", "email": "budi@contoh.id", "password": "rahasia-123"},
    )
    assert dup.status_code == 409


def test_migration_adds_owner_column(tmp_path):
    eng = db.make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE projects (id VARCHAR(32) PRIMARY KEY, name VARCHAR(200) NOT NULL,"
                " dataset_id VARCHAR(32), analysis_id VARCHAR(32), state JSON NOT NULL,"
                " created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO projects VALUES ('p1', 'Lama', NULL, NULL, '{}',"
                " '2026-01-01', '2026-01-01')"
            )
        )
    db.init_db(eng)
    db.init_db(eng)  # aman dijalankan ulang
    with eng.connect() as conn:
        row = conn.execute(text("SELECT name, owner_id FROM projects")).one()
    assert row.name == "Lama" and row.owner_id is None


def test_login_logout_and_wrong_password(anon):
    login_client("masuk@uji.id")
    r = anon.post("/api/auth/login", json={"email": "masuk@uji.id", "password": "salah-salah"})
    assert r.status_code == 401
    r = anon.post("/api/auth/login", json={"email": " MASUK@uji.id ", "password": PASSWORD})
    assert r.status_code == 200
    assert anon.get("/api/auth/me").json()["email"] == "masuk@uji.id"
    assert anon.get("/api/projects").status_code == 200
    anon.post("/api/auth/logout")
    assert anon.get("/api/auth/status").json()["authenticated"] is False


def test_bruteforce_limited(anon):
    login_client("brute@uji.id")
    auth._failures.clear()
    for _ in range(auth.MAX_FAILURES):
        anon.post("/api/auth/login", json={"email": "brute@uji.id", "password": "x"})
    r = anon.post("/api/auth/login", json={"email": "brute@uji.id", "password": PASSWORD})
    assert r.status_code == 429
    auth._failures.clear()


def test_data_isolated_between_users(mobi_csv, mobi_syntax):
    a = login_client("a@uji.id")
    b = login_client("b@uji.id")
    ds = a.post("/api/datasets", files={"file": ("m.csv", mobi_csv, "text/csv")}).json()["id"]
    spec = {"syntax": mobi_syntax}
    an = a.post("/api/analyses/pls", json={"dataset_id": ds, "model": spec}).json()["id"]
    pr = a.post(
        "/api/projects", json={"name": "Milik A", "state": {"dataset_id": ds, "analysis_id": an}}
    ).json()["id"]

    for url in (f"/api/datasets/{ds}", f"/api/analyses/{an}", f"/api/projects/{pr}"):
        assert a.get(url).status_code == 200, url
        assert b.get(url).status_code == 404, url
    assert b.delete(f"/api/datasets/{ds}").status_code == 404
    assert b.post("/api/analyses/pls", json={"dataset_id": ds, "model": spec}).status_code == 404
    assert (
        b.post("/api/projects", json={"name": "x", "state": {"dataset_id": ds}}).status_code == 404
    )
    assert all(p["id"] != pr for p in b.get("/api/projects").json())
    assert any(p["id"] == pr for p in a.get("/api/projects").json())


def test_forgot_and_reset_password(anon, monkeypatch):
    login_client("lupa@uji.id")
    sent: list[str] = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append(body) or True)
    r = anon.post("/api/auth/forgot", json={"email": "tidak-ada@uji.id"})
    assert r.status_code == 200 and not sent  # balasan sama, tanpa email
    r = anon.post(
        "/api/auth/forgot", json={"email": "lupa@uji.id"}, headers={"origin": "http://semweb.lokal"}
    )
    assert r.status_code == 200 and len(sent) == 1
    m = re.search(r"http://semweb\.lokal/reset-password\?token=(\S+)", sent[0])
    assert m, sent[0]
    token = m.group(1)

    assert (
        anon.post("/api/auth/reset", json={"token": token, "password": "pendek"}).status_code == 422
    )
    r = anon.post("/api/auth/reset", json={"token": token, "password": "sandi-baru-456"})
    assert r.status_code == 200 and r.json()["authenticated"]
    # Tautan hanya sekali pakai; sandi lama tidak berlaku lagi.
    assert (
        anon.post("/api/auth/reset", json={"token": token, "password": "lain-lagi-789"}).status_code
        == 400
    )
    auth._failures.clear()
    c = TestClient(app)
    assert (
        c.post("/api/auth/login", json={"email": "lupa@uji.id", "password": PASSWORD}).status_code
        == 401
    )
    assert (
        c.post(
            "/api/auth/login", json={"email": "lupa@uji.id", "password": "sandi-baru-456"}
        ).status_code
        == 200
    )
    auth._failures.clear()


def test_reset_link_expires(anon):
    login_client("kedaluwarsa@uji.id")
    row = users.by_email("kedaluwarsa@uji.id")
    link = auth.create_reset_link(row.id, "http://x")
    token = link.split("token=")[1]
    with db.engine.begin() as conn:
        conn.execute(
            db.password_resets.update()
            .where(db.password_resets.c.user_id == row.id)
            .values(expires_at=db.now().replace(year=2020))
        )
    r = anon.post("/api/auth/reset", json={"token": token, "password": "sandi-baru-456"})
    assert r.status_code == 400
    auth._failures.clear()


def test_forgot_without_smtp_logs_link(anon, caplog, monkeypatch):
    login_client("log@uji.id")
    monkeypatch.setattr(mailer, "settings", dataclasses.replace(mailer.settings, smtp_host=""))
    with caplog.at_level("WARNING"):
        r = anon.post("/api/auth/forgot", json={"email": "log@uji.id"})
    assert r.json()["email_enabled"] is False
    assert "reset-password?token=" in caplog.text
    auth._failures.clear()


def test_profile_and_change_password():
    c = login_client("profil@uji.id")
    r = c.put("/api/auth/me", json={"name": "  Dr.  Profil ", "institution": "BRIN"})
    assert r.json()["name"] == "Dr. Profil" and r.json()["institution"] == "BRIN"
    old_cookie = c.cookies.get(auth.COOKIE)
    r = c.post(
        "/api/auth/password", json={"current_password": "salah", "new_password": "baru-12345"}
    )
    assert r.status_code == 400
    r = c.post(
        "/api/auth/password", json={"current_password": PASSWORD, "new_password": "baru-12345"}
    )
    assert r.status_code == 200
    assert c.get("/api/projects").status_code == 200  # sesi baru tetap berlaku
    # Sesi lama (perangkat lain) berakhir setelah sandi diganti.
    other = TestClient(app, cookies={auth.COOKIE: old_cookie})
    assert other.get("/api/projects").status_code == 401
    auth._failures.clear()


def test_registration_closed_and_approval(monkeypatch, anon):
    login_client("ada@uji.id")  # sudah ada pengguna
    _settings(monkeypatch, registration="closed")
    body = {"name": "Baru", "email": "baru@uji.id", "password": "rahasia-123"}
    assert anon.post("/api/auth/register", json=body).status_code == 403
    _settings(monkeypatch, registration="approval")
    r = anon.post("/api/auth/register", json=body)
    assert r.status_code == 201 and r.json()["pending_approval"] is True
    assert r.json()["authenticated"] is False
    r = anon.post("/api/auth/login", json={"email": "baru@uji.id", "password": "rahasia-123"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "akun_nonaktif"


def test_admin_from_env(fresh_db, monkeypatch):
    _settings(monkeypatch, admin_email="root@uji.id", admin_password="rahasia-admin")
    users.bootstrap()
    row = users.by_email("root@uji.id")
    assert row.role == "admin"
    users.bootstrap()  # tidak membuat akun kedua
    assert users.count() == 1


def test_password_hash_roundtrip():
    from app.security import hash_password, verify_password

    h = hash_password("rahasia")
    assert h.startswith("scrypt$") and "rahasia" not in h
    assert verify_password("rahasia", h)
    assert not verify_password("Rahasia", h)
    assert not verify_password("rahasia", "bukan-hash")


def test_session_token_tamper():
    from app.security import make_session, read_session, session_matches

    now = time.time()
    tok = make_session("u" * 32, "hash", now)
    parts = read_session(tok, now)
    assert parts and session_matches(parts, "hash")
    assert not session_matches(parts, "hash-lain")
    assert read_session(tok, now + auth.settings.session_hours * 3600 + 1) is None
    assert read_session("abc.def", now) is None
    bad = read_session(tok[:-1] + ("0" if tok[-1] != "0" else "1"), now)
    assert bad and not session_matches(bad, "hash")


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
    assert json.loads((tmp_path / new.id / "meta.json").read_text())["owner_id"] is None
