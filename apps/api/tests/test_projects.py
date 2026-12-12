from __future__ import annotations

import os
import time

from app import db, storage


def _pls(client, dataset_id, syntax) -> str:
    r = client.post(
        "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": syntax}}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_project_roundtrip(client, dataset_id, mobi_syntax):
    analysis_id = _pls(client, dataset_id, mobi_syntax)
    state = {
        "dataset_id": dataset_id,
        "analysis_id": analysis_id,
        "spec": {"constructs": [], "paths": []},
        "layout": {"IMAG": {"x": 10, "y": 20, "side": "top"}},
        "settings": {"weighting": "path", "missing": "mean", "missing_value": None},
    }
    r = client.post("/api/projects", json={"name": "  Survei   kepuasan ", "state": state})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["name"] == "Survei kepuasan"
    assert p["dataset"]["filename"] == "mobi.csv"
    assert p["state"]["layout"]["IMAG"]["side"] == "top"

    listing = client.get("/api/projects").json()
    assert any(x["id"] == p["id"] for x in listing)
    assert "state" not in listing[0]

    r = client.put(f"/api/projects/{p['id']}", json={"name": "Survei 2026"})
    assert r.json()["name"] == "Survei 2026"
    assert r.json()["state"]["analysis_id"] == analysis_id

    got = client.get(f"/api/projects/{p['id']}").json()
    assert got["state"]["settings"]["weighting"] == "path"
    # Hasil analisis tersimpan di basis data dan bisa dibuka lagi.
    assert client.get(f"/api/analyses/{analysis_id}").status_code == 200

    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert client.get(f"/api/projects/{p['id']}").status_code == 404
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert client.get(f"/api/analyses/{analysis_id}").status_code == 404


def test_project_validation(client):
    assert client.post("/api/projects", json={"name": "   "}).status_code == 422
    r = client.post("/api/projects", json={"name": "x", "state": {"dataset_id": "0" * 32}})
    assert r.status_code == 404
    assert client.get("/api/projects/bukan-id").status_code == 404
    assert client.put("/api/projects/" + "0" * 32, json={"name": "y"}).status_code == 404


def test_project_keeps_dataset_from_purge(client, dataset_id, mobi_syntax):
    r = client.post("/api/projects", json={"name": "Simpan", "state": {"dataset_id": dataset_id}})
    pid = r.json()["id"]
    meta = storage.datasets.root / dataset_id / "meta.json"
    past = time.time() - 400 * 86400
    os.utime(meta, (past, past))
    storage.purge_expired()
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 200
    # Hasil lama yang bukan milik proyek ikut dibersihkan.
    old = _pls(client, dataset_id, mobi_syntax)
    with db.engine.begin() as conn:
        conn.execute(
            db.analyses.update()
            .where(db.analyses.c.id == old)
            .values(created_at=db.now().replace(year=2020))
        )
    storage.purge_expired()
    assert client.get(f"/api/analyses/{old}").status_code == 404
    client.delete(f"/api/projects/{pid}")


def test_missing_dataset_is_reported(client, dataset_id):
    r = client.post(
        "/api/projects", json={"name": "Data hilang", "state": {"dataset_id": dataset_id}}
    )
    pid = r.json()["id"]
    client.delete(f"/api/datasets/{dataset_id}")
    got = client.get(f"/api/projects/{pid}").json()
    assert got["dataset"] is None and got["state"]["dataset_id"] is None
    client.delete(f"/api/projects/{pid}")
