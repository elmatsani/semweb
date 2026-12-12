from __future__ import annotations

from conftest import PASSWORD, login_client

from app import auth, users


def _admin():
    return login_client("kepala@uji.id", role="admin")


def test_non_admin_forbidden(client):
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/admin/summary").status_code == 403


def test_list_create_update_and_reset_link(anon):
    adm = _admin()
    r = adm.post(
        "/api/admin/users",
        json={"name": "Citra", "email": "citra@uji.id", "password": "awal-12345"},
    )
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    listed = {u["email"]: u for u in adm.get("/api/admin/users").json()}
    assert listed["citra@uji.id"]["projects"] == 0
    assert adm.get("/api/admin/summary").json()["users"] >= 2

    # Nonaktifkan: tidak bisa masuk; aktifkan lagi: bisa.
    assert adm.patch(f"/api/admin/users/{uid}", json={"active": False}).json()["active"] is False
    r = anon.post("/api/auth/login", json={"email": "citra@uji.id", "password": "awal-12345"})
    assert r.status_code == 403
    adm.patch(f"/api/admin/users/{uid}", json={"active": True, "role": "admin"})
    assert users.get(uid).role == "admin"

    link = adm.post(f"/api/admin/users/{uid}/reset-link").json()["link"]
    token = link.split("token=")[1]
    r = anon.post("/api/auth/reset", json={"token": token, "password": "dari-admin-1"})
    assert r.status_code == 200 and r.json()["user"]["email"] == "citra@uji.id"
    auth._failures.clear()


def test_cannot_lock_out_self(anon):
    adm = _admin()
    me = adm.get("/api/auth/me").json()["id"]
    assert adm.patch(f"/api/admin/users/{me}", json={"active": False}).status_code == 422
    assert adm.patch(f"/api/admin/users/{me}", json={"role": "user"}).status_code == 422
    assert adm.delete(f"/api/admin/users/{me}").status_code == 422


def test_delete_user_removes_their_data(mobi_csv):
    adm = _admin()
    victim = login_client("hapus@uji.id")
    ds = victim.post("/api/datasets", files={"file": ("m.csv", mobi_csv, "text/csv")}).json()["id"]
    victim.post("/api/projects", json={"name": "P", "state": {"dataset_id": ds}})
    uid = victim.get("/api/auth/me").json()["id"]
    assert adm.delete(f"/api/admin/users/{uid}").status_code == 204
    assert users.get(uid) is None
    assert victim.get("/api/projects").status_code == 401
    r = adm.post("/api/auth/login", json={"email": "hapus@uji.id", "password": PASSWORD})
    assert r.status_code == 401
    auth._failures.clear()
