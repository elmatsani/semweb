from __future__ import annotations

import io

from docx import Document

from app.report.content import Bullets, Para, Table, build_report, num, pval


def _run(client, dataset_id, syntax, boot: bool):
    if boot:
        r = client.post(
            "/api/analyses/bootstrap",
            json={"dataset_id": dataset_id, "model": {"syntax": syntax}, "n_boot": 50, "seed": 3},
        )
    else:
        r = client.post(
            "/api/analyses/pls", json={"dataset_id": dataset_id, "model": {"syntax": syntax}}
        )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_number_format():
    assert num(0.50491) == "0,505"
    assert num(-1234.5, 1) == "-1.234,5"
    assert num(None) == "–"
    assert pval(0.0001) == "< 0,001"
    assert pval(0.0234) == "0,023"


def test_docx_report_with_bootstrap(client, dataset_id, mobi_syntax):
    aid = _run(client, dataset_id, mobi_syntax, boot=True)
    r = client.get(f"/api/analyses/{aid}/report.docx")
    assert r.status_code == 200
    assert "laporan-semweb" in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Laporan Analisis PLS-SEM" in text
    assert "Evaluasi model struktural" in text
    assert "bootstrapping dengan 50 resampel" in text
    # Tabel: konstruk, deskriptif, loading, reliabilitas, HTMT, Fornell-Larcker, cross loading,
    # jalur, R², korelasi variabel laten, VIF inner model, mediasi, efek total
    assert len(doc.tables) == 15  # + model fit, CI HTMT bootstrap
    assert "Interval kepercayaan HTMT" in text
    htmt_ci = doc.tables[5]
    assert htmt_ci.rows[0].cells[0].text == "Pasangan konstruk"
    assert len(htmt_ci.rows) == 1 + 21  # 7 konstruk -> 21 pasangan
    assert "Kecocokan model (model fit)" in text
    desc = doc.tables[1]
    assert desc.rows[0].cells[-1].text == "Kurtosis"
    assert [row.cells[0].text for row in desc.rows[1:4]] == ["IMAG1", "IMAG2", "IMAG3"]
    assert "Statistik deskriptif indikator" in text
    cross = doc.tables[7]
    assert len(cross.rows) == 1 + 24  # 24 indikator mobi
    assert "Korelasi antar variabel laten" in text
    corr = doc.tables[10]
    assert corr.rows[1].cells[1].text == "1,000"
    paths = doc.tables[8]
    assert "Analisis mediasi" in text
    med = doc.tables[13]
    assert med.rows[0].cells[-1].text == "Jenis mediasi"
    assert any(row.cells[0].text == "Image → Satisfaction → Loyalty" for row in med.rows)
    assert paths.rows[0].cells[-1].text == "Kesimpulan"
    # Koefisien jalur sama dengan hasil API (format koma desimal).
    assert any(
        row.cells[0].text == "Image → Expectation" and row.cells[1].text == "0,505"
        for row in paths.rows
    )


def test_pdf_report_without_bootstrap(client, dataset_id, mobi_syntax):
    aid = _run(client, dataset_id, mobi_syntax, boot=False)
    r = client.get(f"/api/analyses/{aid}/report.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert len(r.content) > 5000


def test_report_unknown_analysis(client):
    assert client.get("/api/analyses/tidakada/report.pdf").status_code == 404


def test_interpretation_flags_weak_items():
    record = {
        "dataset_filename": "x.csv",
        "result": {
            "n": 100,
            "n_original": 100,
            "iterations": 5,
            "converged": True,
            "warnings": [],
            "settings": {"weighting": "path", "missing": "mean"},
            "constructs": ["A", "B"],
            "model": {"constructs": []},
            "outer": [
                {"construct": "A", "indicator": "a1", "loading": 0.9, "weight": 0.5},
                {"construct": "A", "indicator": "a2", "loading": 0.6, "weight": 0.5},
                {"construct": "B", "indicator": "b1", "loading": 0.3, "weight": 1.0},
            ],
            "reliability": [
                {"construct": "A", "alpha": 0.6, "rho_a": 0.65, "rho_c": 0.68, "ave": 0.45},
                {"construct": "B", "alpha": 1.0, "rho_a": 1.0, "rho_c": 1.0, "ave": 1.0},
            ],
            "htmt": {
                "rows": ["A", "B"],
                "cols": ["A", "B"],
                "values": [[None, None], [0.93, None]],
            },
            "fornell_larcker": {
                "rows": ["A", "B"],
                "cols": ["A", "B"],
                "values": [[0.67, None], [0.7, 1.0]],
            },
            "paths": [{"from": "A", "to": "B", "coefficient": 0.4}],
            "r_squared": [{"construct": "B", "r2": 0.16, "r2_adj": 0.15}],
        },
    }
    rep = build_report(record)
    text = " ".join(
        b.text if isinstance(b, Para) else " ".join(b.items)
        for b in rep.blocks
        if isinstance(b, Para | Bullets)
    )
    assert "a2 memiliki loading antara 0,40 dan 0,708" in text
    assert "b1 memiliki loading di bawah 0,40" in text
    assert "A memiliki composite reliability di bawah 0,70" in text
    assert "HTMT ≥ 0,90" in text and "B – A" in text or "A – B" in text
    assert "sangat lemah" in text
    loading_table = [b for b in rep.blocks if isinstance(b, Table)][1]
    assert loading_table.flagged == {(1, 2), (2, 2)}


def test_report_with_layout_contains_diagram(client, dataset_id, mobi_syntax):
    aid = _run(client, dataset_id, mobi_syntax, boot=True)
    layout = {"Image": {"x": 0, "y": 0, "side": "top"}, "Loyalty": {"x": 900, "y": 300}}
    r = client.post(f"/api/analyses/{aid}/report.docx", json={"layout": layout})
    assert r.status_code == 200
    doc = Document(io.BytesIO(r.content))
    assert len(doc.inline_shapes) == 1
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Gambar 1. Diagram model hasil estimasi" in text

    r = client.post(f"/api/analyses/{aid}/report.pdf", json={"layout": layout})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    # Tanpa tata letak (GET) diagram tetap ada, memakai tata letak otomatis.
    r = client.get(f"/api/analyses/{aid}/report.docx")
    assert len(Document(io.BytesIO(r.content)).inline_shapes) == 1


def test_diagram_respects_indicator_side():
    from PIL import Image

    from app.report.diagram import render_diagram

    record = {
        "result": {
            "constructs": ["A", "B"],
            "outer": [
                {"construct": "A", "indicator": "a1", "loading": 0.9},
                {"construct": "A", "indicator": "a2", "loading": 0.5},
                {"construct": "B", "indicator": "b1", "loading": 0.8},
            ],
            "paths": [{"from": "A", "to": "B", "coefficient": 0.4}],
            "r_squared": [{"construct": "B", "r2": 0.16, "r2_adj": 0.15}],
        }
    }

    def size(layout):
        with Image.open(io.BytesIO(render_diagram(record, layout))) as im:
            return im.size

    side_by_side = size({"A": {"x": 0, "y": 0, "side": "left"}, "B": {"x": 340, "y": 0}})
    stacked = size({"A": {"x": 0, "y": 0, "side": "top"}, "B": {"x": 340, "y": 0}})
    # Indikator di atas membuat gambar lebih tinggi dan lebih sempit.
    assert stacked[1] > side_by_side[1]
    assert stacked[0] < side_by_side[0]


def test_formative_model_api_and_report(client):
    import json

    from conftest import FIXTURES

    fx = json.loads((FIXTURES / "corp_rep_formative.json").read_text())
    csv = (FIXTURES / "corp_rep_formative.csv").read_bytes()
    r = client.post("/api/datasets", files={"file": ("corp.csv", csv, "text/csv")})
    ds = r.json()["id"]
    body = {
        "dataset_id": ds,
        "model": {"syntax": fx["syntax"]},
        "settings": {"missing_value": -99},
        "n_boot": 50,
        "seed": 1,
    }
    r = client.post("/api/analyses/bootstrap", json=body)
    assert r.status_code == 201, r.text
    res = r.json()["result"]
    assert res["formative"] == ["QUAL", "PERF", "CSOR", "ATTR"]
    rel = {x["construct"]: x for x in res["reliability"]}
    assert rel["QUAL"]["ave"] is None and rel["COMP"]["ave"] is not None
    f2 = {(x["from"], x["to"]): x["f2"] for x in res["f_squared"]}
    ref = fx["f_square"]
    i, j = ref["rows"].index("QUAL"), ref["cols"].index("COMP")
    assert abs(f2[("QUAL", "COMP")] - ref["values"][i][j]) < 1e-6
    vif = {o["indicator"]: o["vif"] for o in res["outer"]}
    assert abs(vif["qual_3"] - fx["vif_items"]["QUAL"]["qual_3"]) < 1e-6

    aid = r.json()["id"]
    doc = Document(io.BytesIO(client.get(f"/api/analyses/{aid}/report.docx").content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Model pengukuran formatif" in text
    assert "Effect size (f²)" in text
    # Tabel loading/reliabilitas hanya memuat konstruk reflektif.
    rel_table = next(t for t in doc.tables if t.rows[0].cells[1].text == "Cronbach's alpha")
    assert {row.cells[0].text for row in rel_table.rows[1:]} == {"COMP", "LIKE", "CUSA", "CUSL"}
    assert client.get(f"/api/analyses/{aid}/report.pdf").status_code == 200
    assert client.get(f"/api/analyses/{aid}/export.xlsx").status_code == 200


def test_moderation_api_report_and_xlsx(client):
    import pathlib

    from openpyxl import load_workbook

    fx = pathlib.Path(__file__).parents[3] / "packages/engine/tests/fixtures"
    csv = (fx / "mobi_moderation_two_stage.csv").read_bytes()
    ds = client.post("/api/datasets", files={"file": ("mod.csv", csv, "text/csv")}).json()["id"]
    syntax = (
        "Image =~ IMAG1 + IMAG2 + IMAG3 + IMAG4 + IMAG5\n"
        "Expectation =~ CUEX1 + CUEX2 + CUEX3\nValue =~ PERV1 + PERV2\n"
        "Satisfaction =~ CUSA1 + CUSA2 + CUSA3\n"
        "Satisfaction ~ Image + Expectation + Value + Image*Expectation"
    )
    r = client.post(
        "/api/analyses/bootstrap",
        json={"dataset_id": ds, "model": {"syntax": syntax}, "n_boot": 30, "seed": 1},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    res = body["result"]
    assert res["interactions"][0]["name"] == "Image*Expectation"
    assert res["model"]["interactions"][0]["method"] == "two_stage"
    sl = res["simple_slopes"][0]
    assert sl["target"] == "Satisfaction" and sl["slope_high"] != sl["slope_low"]
    assert all(o["construct"] != "Image*Expectation" for o in res["outer"])
    assert any(p["from"] == "Image*Expectation" for p in body["bootstrap"]["paths"])
    assert res["model_fit"] is None  # model fit belum untuk moderasi

    d = client.get(f"/api/analyses/{body['id']}/report.docx")
    doc = Document(io.BytesIO(d.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Analisis moderasi" in text
    assert len(doc.inline_shapes) == 2  # diagram model + simple slope
    x = client.get(f"/api/analyses/{body['id']}/export.xlsx")
    assert "Moderasi" in load_workbook(io.BytesIO(x.content)).sheetnames
    p = client.get(f"/api/analyses/{body['id']}/report.pdf")
    assert p.status_code == 200


def test_higher_order_model_report(client):
    import json

    from conftest import FIXTURES

    from app.report import make_report
    from app.storage import analyses

    fx = json.loads((FIXTURES / "mobi_hoc_mode_b.json").read_text())
    csv = (FIXTURES / "mobi_hoc_mode_b.csv").read_bytes()
    ds = client.post("/api/datasets", files={"file": ("hoc.csv", csv, "text/csv")}).json()["id"]
    r = client.post(
        "/api/analyses/bootstrap",
        json={"dataset_id": ds, "model": {"syntax": fx["syntax"]}, "n_boot": 20},
    )
    assert r.status_code == 201, r.text
    a = r.json()
    hoc = a["result"]["higher_order"]
    assert hoc == [{"name": "Citra", "dimensions": ["Image", "Expectation"], "mode": "formative"}]
    assert any(
        o["indicator"] == "Image" and o["construct"] == "Citra" for o in a["result"]["outer"]
    )
    report = make_report(analyses.get(a["id"]), None)
    text = " ".join(getattr(b, "text", "") for b in report.blocks)
    assert "orde tinggi" in text
    for fmt in ("docx", "pdf"):
        assert client.get(f"/api/analyses/{a['id']}/report.{fmt}").status_code == 200
    assert client.get(f"/api/analyses/{a['id']}/export.xlsx").status_code == 200
