"""Laporan Lengkap (analisis berbantuan AI) dan analisis dengan pemusatan per kelompok."""

from __future__ import annotations

import io

import pandas as pd
import pytest
from docx import Document

from app.report.content import Bullets, Heading, Numbered, Para, Table
from app.report.full_report import text_blocks


@pytest.fixture
def grouped_id(client, mobi_csv) -> str:
    df = pd.read_csv(io.BytesIO(mobi_csv))
    df["desa"] = [f"D{i % 4}" for i in range(len(df))]
    r = client.post(
        "/api/datasets",
        files={"file": ("desa.csv", df.to_csv(index=False).encode(), "text/csv")},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _boot(client, dataset_id, syntax, **settings):
    r = client.post(
        "/api/analyses/bootstrap",
        json={
            "dataset_id": dataset_id,
            "model": {"syntax": syntax},
            "n_boot": 40,
            "seed": 2,
            "settings": settings,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _text(content: bytes) -> tuple[str, Document]:
    doc = Document(io.BytesIO(content))
    return "\n".join(p.text for p in doc.paragraphs), doc


def test_text_blocks_light_markup():
    blocks = text_blocks(
        "Paragraf satu\nsambungan.\n\n- butir a\n- butir b\n\n1. satu\n   lanjut\n2. dua\n\n"
        "### Subjudul\n| Pihak | Peran |\n|---|---|\n| Desa | Memimpin |"
    )
    assert isinstance(blocks[0], Para) and blocks[0].text == "Paragraf satu sambungan."
    assert isinstance(blocks[1], Bullets) and blocks[1].items == ["butir a", "butir b"]
    assert isinstance(blocks[2], Numbered) and blocks[2].items == ["satu lanjut", "dua"]
    assert isinstance(blocks[3], Heading) and blocks[3].text == "Subjudul"
    assert isinstance(blocks[4], Table)
    assert blocks[4].headers == ["Pihak", "Peran"] and blocks[4].rows == [["Desa", "Memimpin"]]


def test_template_endpoint(client):
    r = client.get("/api/models/report-template")
    assert r.status_code == 200
    keys = [x["key"] for x in r.json()["sections"]]
    assert keys[0] == "ringkasan" and "analisis_struktural" in keys and "pembahasan" in keys


def test_sections_per_analysis(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    )
    keys = [
        x["key"]
        for x in client.get(f"/api/analyses/{r.json()['id']}/full-report/sections").json()[
            "sections"
        ]
    ]
    assert "analisis_lanjutan" not in keys  # tanpa hasil lanjutan
    assert "analisis_deskriptif" in keys


def test_center_by_bootstrap_and_pooled(client, grouped_id, mobi_syntax):
    a = _boot(client, grouped_id, mobi_syntax, center_by="desa")
    assert a["result"]["settings"]["center_by"] == "desa"
    assert a["result"]["n_groups"] == 4
    pooled = a["pooled"]
    assert pooled["bootstrapped"] and len(pooled["paths"]) == len(a["result"]["paths"])
    assert all(p["p"] is not None for p in pooled["paths"])
    plain = _boot(client, grouped_id, mobi_syntax)
    assert plain["pooled"] is None
    assert [p["coefficient"] for p in pooled["paths"]] == pytest.approx(
        [p["coefficient"] for p in plain["result"]["paths"]]
    )
    # Laporan biasa memuat perbandingan within vs gabungan.
    r = client.get(f"/api/analyses/{a['id']}/report.docx")
    text, _ = _text(r.content)
    assert "dipusatkan per kelompok 'desa'" in text
    assert "Perbandingan dengan model gabungan" in text


def test_center_by_unknown_column(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/pls",
        json={
            "dataset_id": dataset_id,
            "model": {"syntax": mobi_syntax},
            "settings": {"center_by": "tidak_ada"},
        },
    )
    assert r.status_code == 422


def test_mga_blocked_and_ipma_uncentered(client, grouped_id, mobi_syntax):
    a = _boot(client, grouped_id, mobi_syntax, center_by="desa")
    r = client.post(
        "/api/jobs/mga",
        json={"analysis_id": a["id"], "group_column": "desa", "groups": ["D0", "D1"]},
    )
    assert r.status_code == 422
    r = client.post(
        f"/api/analyses/{a['id']}/ipma", json={"target": "Loyalty", "scale_min": 1, "scale_max": 10}
    )
    assert r.status_code == 200, r.text
    perf = r.json()["ipma"]["target_performance"]
    assert 0 < perf < 100  # data asli, bukan data yang dipusatkan


def test_full_report_docx(client, grouped_id, mobi_syntax):
    a = _boot(client, grouped_id, mobi_syntax, center_by="desa")
    first = a["result"]["paths"][0]
    info = {
        "title": "Kepuasan Pelanggan Seluler",
        "authors": "Peneliti Uji",
        "background": "Latar belakang uji.",
        "constructs": [{"code": "Image", "name": "Citra perusahaan", "definition": "Persepsi."}],
        "hypotheses": [{"label": "H1", "from": first["from"], "to": first["to"]}],
        "sections": {
            "analisis_struktural": "Analisis jalur uji.",
            "kesimpulan": "1. Kesimpulan pertama\n2. Kesimpulan kedua",
        },
    }
    r = client.post(f"/api/analyses/{a['id']}/full-report.docx", json={"info": info})
    assert r.status_code == 200, r.text
    assert "laporan-lengkap" in r.headers["content-disposition"]
    text, doc = _text(r.content)
    for expected in [
        "LAPORAN LENGKAP ANALISIS SEM-PLS",
        "Kepuasan Pelanggan Seluler",
        "Ringkasan Eksekutif",
        "1. Pendahuluan",
        "3. Hasil dan Analisis",
        "Analisis jalur uji.",
        "Kesimpulan pertama",
        "Analisis Lanjutan",  # perbandingan model gabungan
        "Daftar Pustaka",
        "H1: Citra perusahaan (Image) berpengaruh positif",
        "[Belum diisi",
    ]:
        assert expected in text, expected
    assert "OR TKPEKM" not in text and "BAB I" not in text
    hyp = next(t for t in doc.tables if t.rows[0].cells[0].text == "H")
    assert [c.text for c in hyp.rows[0].cells] == [
        "H",
        "Jalur",
        "β within",
        "t",
        "p",
        "Status",
        "β gabungan",
    ]
    assert len(hyp.rows) == 2  # hanya hipotesis yang diisi
    cons = next(t for t in doc.tables if t.rows[0].cells[0].text == "Kode")
    assert any(r.cells[1].text == "Citra perusahaan" for r in cons.rows)
    r = client.post(f"/api/analyses/{a['id']}/full-report.pdf", json={"info": info})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_full_report_defaults_and_validation(client, dataset_id, mobi_syntax):
    r = client.post(
        "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": mobi_syntax}}
    )
    aid = r.json()["id"]
    n_paths = len(r.json()["result"]["paths"])
    r = client.post(f"/api/analyses/{aid}/full-report.docx", json={})
    assert r.status_code == 200, r.text
    text, doc = _text(r.content)
    assert "Laporan Analisis SEM-PLS" in text
    hyp = next(t for t in doc.tables if t.rows[0].cells[0].text == "H")
    assert len(hyp.rows) == 1 + n_paths and hyp.rows[1].cells[5].text == "–"  # tanpa bootstrap
    r = client.post(
        f"/api/analyses/{aid}/full-report.docx", json={"info": {"sections": {"asal": "x"}}}
    )
    assert r.status_code == 422
