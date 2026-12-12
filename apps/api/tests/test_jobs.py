from __future__ import annotations

import time

from conftest import FIXTURES

from app import db, jobs


def _wait(client, job_id: str, timeout: float = 60) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.1)
    raise AssertionError("pekerjaan tidak selesai")


def test_bootstrap_job_runs_and_matches_sync(client, dataset_id, mobi_syntax):
    body = {"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}, "n_boot": 60, "seed": 7}
    r = client.post("/api/jobs/bootstrap", json=body)
    assert r.status_code == 202, r.text
    j = _wait(client, r.json()["id"])
    assert j["status"] == "done" and j["done"] == j["total"] == 60
    queued = client.get(f"/api/analyses/{j['analysis_id']}").json()
    direct = client.post("/api/analyses/bootstrap", json=body).json()
    assert queued["bootstrap"]["paths"] == direct["bootstrap"]["paths"]


def test_job_validation_is_immediate(client, dataset_id):
    r = client.post(
        "/api/jobs/bootstrap",
        json={"dataset_id": dataset_id, "model": {"syntax": "A =~ tidak_ada\nB =~ x\nB ~ A"}},
    )
    assert r.status_code == 422
    r = client.post(
        "/api/jobs/bootstrap",
        json={"dataset_id": dataset_id, "model": {"syntax": "A =~ x"}, "n_boot": 999999},
    )
    assert r.status_code == 422
    assert client.get("/api/jobs/bukan-id").status_code == 404


def test_cancel_running_job(client, dataset_id, mobi_syntax, monkeypatch):
    monkeypatch.setattr(jobs, "PROGRESS_INTERVAL", 0.0)
    body = {"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}, "n_boot": 2000}
    job_id = client.post("/api/jobs/bootstrap", json=body).json()["id"]
    while client.get(f"/api/jobs/{job_id}").json()["status"] == "queued":
        time.sleep(0.02)
    assert client.post(f"/api/jobs/{job_id}/cancel").json()["cancel_requested"]
    j = _wait(client, job_id)
    assert j["status"] == "cancelled" and j["analysis_id"] is None and j["done"] < 2000


def test_cancel_queued_job_and_interrupted(client, dataset_id, mobi_syntax):
    # Pekerjaan yang dibatalkan sebelum mulai tidak dijalankan.
    body = {"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}, "n_boot": 20}
    job_id = "f" * 32
    with db.engine.begin() as conn:
        conn.execute(
            db.jobs.insert().values(
                id=job_id,
                kind="bootstrap",
                owner_id=client.get("/api/auth/me").json()["id"],
                status="queued",
                request=body,
                done=0,
                total=20,
                cancel_requested=True,
            )
        )
    jobs.run_job(job_id)
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "cancelled"
    with db.engine.begin() as conn:
        conn.execute(db.jobs.update().where(db.jobs.c.id == job_id).values(status="running"))
    assert jobs.fail_interrupted(("running",)) >= 1
    j = client.get(f"/api/jobs/{job_id}").json()
    assert j["status"] == "failed" and "dijalankan ulang" in j["error"]


def test_mga_job_and_group_columns(client, mobi_syntax):
    csv = (FIXTURES / "mobi_mga.csv").read_bytes()
    ds = client.post("/api/datasets", files={"file": ("mga.csv", csv, "text/csv")}).json()["id"]
    groups = client.get(f"/api/datasets/{ds}/groups").json()
    kel = next(g for g in groups if g["column"] == "kelompok")
    assert [v["value"] for v in kel["values"]] == ["A", "B"]
    body = {"dataset_id": ds, "model": {"syntax": mobi_syntax}}
    analysis_id = client.post("/api/analyses/pls", json=body).json()["id"]
    req = {
        "analysis_id": analysis_id,
        "group_column": "kelompok",
        "groups": ["A", "B"],
        "n_boot": 20,
        "n_perm": 20,
    }
    r = client.post("/api/jobs/mga", json=req)
    assert r.status_code == 202, r.text
    j = _wait(client, r.json()["id"])
    assert j["status"] == "done", j
    assert j["total"] == 60 and j["analysis_id"] == analysis_id
    a = client.get(f"/api/analyses/{analysis_id}").json()
    m = a["mga"]
    assert m["groups"] == ["A", "B"] and sum(m["n"]) == 250
    assert {"beta_a", "beta_b", "p_henseler", "p_perm", "p_welch"} <= set(m["paths"][0])
    assert isinstance(m["micom"][0]["compositional"], bool)
    # Ekspor dan laporan menyertakan MGA.
    assert client.get(f"/api/analyses/{analysis_id}/export.xlsx").status_code == 200
    assert client.get(f"/api/analyses/{analysis_id}/report.docx").status_code == 200
    assert client.get(f"/api/analyses/{analysis_id}/report.pdf").status_code == 200

    bad = {**req, "group_column": "tidak_ada"}
    assert client.post("/api/jobs/mga", json=bad).status_code == 422
    bad = {**req, "groups": ["A", "Z"]}
    j = _wait(client, client.post("/api/jobs/mga", json=bad).json()["id"])
    assert j["status"] == "failed" and "minimal" in j["error"]
