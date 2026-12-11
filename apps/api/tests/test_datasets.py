from __future__ import annotations


def test_upload_profile_preview(client, mobi_csv):
    r = client.post("/api/datasets", files={"file": ("mobi.csv", mobi_csv, "text/csv")})
    assert r.status_code == 201
    body = r.json()
    assert body["n_rows"] == 250
    assert "IMAG1" in body["columns"]
    assert len(body["preview"]["rows"]) == 20
    assert all(c["type"] == "numerik" for c in body["profile"])
    assert body["warnings"] == []


def test_semicolon_decimal_comma_and_identity_warning(client):
    csv = b"Nama;x1;x2\nAni;3,5;4\nBudi;2,0;5\nCici;4,5;1\n"
    r = client.post("/api/datasets", files={"file": ("indo.csv", csv, "text/csv")})
    assert r.status_code == 201, r.text
    body = r.json()
    prof = {c["name"]: c for c in body["profile"]}
    assert prof["x1"]["type"] == "numerik"
    assert prof["Nama"]["possible_identity"]
    assert "Pelindungan Data Pribadi" in body["warnings"][0]
    d = client.get(f"/api/datasets/{body['id']}/describe").json()
    i = d["rows"].index("x1")
    assert d["values"][i][d["cols"].index("mean")] == 10 / 3


def test_reject_non_csv_and_empty(client):
    r = client.post("/api/datasets", files={"file": ("a.xlsx", b"PK..", "application/zip")})
    assert r.status_code == 415
    r = client.post("/api/datasets", files={"file": ("a.csv", b"", "text/csv")})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "file_tidak_valid"


def test_delete(client, dataset_id):
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    r = client.get(f"/api/datasets/{dataset_id}")
    assert r.status_code == 404
    assert "tidak ditemukan" in r.json()["error"]["messages"][0]


def test_bad_id_is_404(client):
    assert client.get("/api/datasets/../../etc").status_code == 404
    assert client.get("/api/datasets/abc").status_code == 404
