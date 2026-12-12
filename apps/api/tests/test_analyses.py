from __future__ import annotations

import io

import pytest
from docx import Document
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
        "Deskriptif",
        "Korelasi konstruk",
        "Skor variabel laten",
    } <= set(wb.sheetnames)
    res = body["result"]
    scores = wb["Skor variabel laten"]
    assert scores.max_row == 4 + res["n"]
    assert [c.value for c in scores[4]] == ["Observasi", *res["constructs"]]
    assert len(res["scores"]["values"]) == res["n"]
    assert {"Model fit", "Bootstrap HTMT", "Bootstrap R2"} <= set(wb.sheetnames)
    assert len(boot["htmt"]) == 21 and set(boot["htmt"][0]) >= {"a", "b", "ci_upper"}
    assert [r["construct"] for r in boot["r_squared"]] == [
        r["construct"] for r in body["result"]["r_squared"]
    ]
    fit = {m["measure"]: m for m in res["model_fit"]["measures"]}
    assert set(fit) == {"srmr", "d_uls", "d_g", "chi2", "nfi"}
    assert abs(fit["srmr"]["saturated"] - 0.0751322135298643) < 1e-5  # cSEM
    d = {x["indicator"]: x for x in res["descriptives"]}
    assert d["CUEX1"]["n"] == res["n"] and d["CUEX1"]["missing"] == 0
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


def test_predict_q2_and_plspredict(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    )
    aid = r.json()["id"]
    p = client.post(f"/api/analyses/{aid}/predict", json={"k": 5, "reps": 2})
    assert p.status_code == 200, p.text
    pred = p.json()["predict"]
    assert pred["k"] == 5 and pred["technique"] == "DA"
    assert {q["construct"] for q in pred["q2"]} == {
        "Expectation",
        "Quality",
        "Value",
        "Satisfaction",
        "Complaints",
        "Loyalty",
    }
    assert all(q["q2"] > 0 for q in pred["q2"])
    assert {"indicator", "construct", "q2_predict", "pls_rmse", "lm_rmse"} <= set(pred["items"][0])
    assert pred["summary"]["level"] in {"high", "medium", "low", "none"}
    # tersimpan bersama hasil analisis
    assert client.get(f"/api/analyses/{aid}").json()["predict"] == pred
    x = client.get(f"/api/analyses/{aid}/export.xlsx")
    assert "Prediksi" in load_workbook(io.BytesIO(x.content)).sheetnames
    d = client.get(f"/api/analyses/{aid}/report.docx")
    doc = Document(io.BytesIO(d.content))
    assert "PLSpredict" in "\n".join(par.text for par in doc.paragraphs)
    assert client.post(f"/api/analyses/{aid}/predict", json={"k": 1}).status_code == 422


def test_consistent_pls(client, dataset_id, mobi_syntax):
    body = {"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    plain = client.post("/api/analyses/pls", json=body).json()
    r = client.post("/api/analyses/pls", json={**body, "settings": {"consistent": True}})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["result"]["settings"]["consistent"] is True
    p0 = {(p["from"], p["to"]): p["coefficient"] for p in plain["result"]["paths"]}
    p1 = {(p["from"], p["to"]): p["coefficient"] for p in a["result"]["paths"]}
    assert p0 != p1
    pred = client.post(f"/api/analyses/{a['id']}/predict", json={"k": 5, "reps": 1})
    assert pred.status_code == 422
    assert "PLSc" in pred.text
    assert client.get(f"/api/analyses/{a['id']}/report.docx").status_code == 200


def test_ipma(client, dataset_id, mobi_syntax):
    body = {"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    a = client.post("/api/analyses/pls", json=body).json()
    r = client.post(
        f"/api/analyses/{a['id']}/ipma", json={"target": "Loyalty", "scale_min": 1, "scale_max": 10}
    )
    assert r.status_code == 200, r.text
    ip = r.json()["ipma"]
    assert ip["target"] == "Loyalty"
    assert {c["construct"] for c in ip["constructs"]} == {
        "Image",
        "Expectation",
        "Quality",
        "Value",
        "Satisfaction",
        "Complaints",
    }
    assert all(0 <= c["performance"] <= 100 for c in ip["constructs"])
    assert client.get(f"/api/analyses/{a['id']}").json()["ipma"]["target"] == "Loyalty"
    for fmt in ("docx", "pdf"):
        assert client.get(f"/api/analyses/{a['id']}/report.{fmt}").status_code == 200
    assert client.get(f"/api/analyses/{a['id']}/export.xlsx").status_code == 200
    bad = client.post(f"/api/analyses/{a['id']}/ipma", json={"target": "Image"})
    assert bad.status_code == 422
    bad = client.post(f"/api/analyses/{a['id']}/ipma", json={"target": "Loyalty", "scale_min": 5})
    assert bad.status_code == 422
