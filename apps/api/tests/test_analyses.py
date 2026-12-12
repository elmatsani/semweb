from __future__ import annotations

import io

import pytest
from openpyxl import load_workbook


def test_parse_and_validate(client, dataset_id, mobi_syntax):
    r = client.post("/api/models/parse", json={"syntax": mobi_syntax})
    assert r.status_code == 200
    spec = r.json()["spec"]
    r = client.post(
        "/api/models/validate", json={"model": {"spec": spec}, "dataset_id": dataset_id}
    )
    assert r.json() == {"valid": True, "problems": [], "spec": spec}

    r = client.post(
        "/api/models/validate",
        json={"model": {"syntax": "A =~ TIDAKADA\nB =~ IMAG1\nB ~ A"}, "dataset_id": dataset_id},
    )
    body = r.json()
    assert not body["valid"]
    assert any("TIDAKADA" in p for p in body["problems"])

    r = client.post("/api/models/validate", json={"model": {"syntax": "bukan sintaks"}})
    assert not r.json()["valid"]


def test_pls_matches_engine(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    )
    assert r.status_code == 201, r.text
    res = r.json()["result"]
    assert res["converged"]
    assert res["n"] == 250
    paths = {(p["from"], p["to"]): p["coefficient"] for p in res["paths"]}
    # nilai seminr 2.6.0
    assert paths[("Image", "Expectation")] == pytest.approx(0.50491393362921, abs=1e-9)
    assert {r["construct"] for r in res["reliability"]} == set(res["constructs"])
    assert res["htmt"]["values"][0][0] is None  # diagonal kosong -> null

    again = client.get(f"/api/analyses/{r.json()['id']}")
    assert again.json()["result"] == res


def test_invalid_model_returns_422(client, dataset_id):
    r = client.post(
        "/api/analyses/pls",
        json={
            "dataset_id": dataset_id,
            "model": {"syntax": "A =~ IMAG1\nB =~ CUEX1\nB ~ A\nA ~ B"},
        },
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "model_tidak_valid"
    assert "siklus" in r.json()["error"]["messages"][0]


def test_bootstrap_and_xlsx(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/bootstrap",
        json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}, "n_boot": 50, "seed": 3},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    boot = body["bootstrap"]
    assert boot["n_valid"] == 50
    first = boot["paths"][0]
    assert set(first) == {"from", "to", "original", "mean", "sd", "t", "p", "ci_lower", "ci_upper"}

    x = client.get(f"/api/analyses/{body['id']}/export.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert {
        "Ringkasan",
        "Outer model",
        "Reliabilitas",
        "HTMT",
        "Fornell-Larcker",
        "Inner model",
        "Bootstrap jalur",
        "Bootstrap loading",
        "Mediasi",
        "Efek total",
    } <= set(wb.sheetnames)
    med = {m["route"]: m for m in boot["mediation"]}
    assert med["Image -> Satisfaction -> Loyalty"]["direct"] is not None
    assert med["Expectation -> Satisfaction -> Loyalty"]["direct"] is None
    assert {i["route"] for i in boot["indirect"]} == set(med)
    assert body["result"]["indirect_effects"][0]["through"]


def test_bootstrap_limit(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/bootstrap",
        json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}, "n_boot": 100_000},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "melebihi_batas"


def test_unknown_analysis(client):
    assert client.get("/api/analyses/" + "0" * 32).status_code == 404
