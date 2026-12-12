"""Ekspor hasil analisis ke XLSX, satu tabel per sheet, label berbahasa Indonesia."""

from __future__ import annotations

import io
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

NUM_FMT = "0.000"
P_FMT = "0.000"
HEADER_FILL = PatternFill("solid", fgColor="DCE6F1")
BOLD = Font(bold=True)
FIT_LABELS = {"srmr": "SRMR", "d_uls": "d_ULS", "d_g": "d_G", "chi2": "Chi²", "nfi": "NFI"}
SKEW_NOTE = (
    "Skewness dan excess kurtosis antara -1 dan +1 menunjukkan distribusi mendekati normal; "
    "PLS-SEM tidak mensyaratkan normalitas."
)


def _table(
    ws: Worksheet,
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    note: str | None = None,
) -> None:
    ws.append([title])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=12)
    if note:
        ws.append([note])
        ws.cell(row=ws.max_row, column=1).alignment = Alignment(wrap_text=False)
    ws.append([])
    ws.append(list(headers))
    for cell in ws[ws.max_row]:
        cell.font = BOLD
        cell.fill = HEADER_FILL
    for row in rows:
        ws.append(list(row))
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, float):
                cell.number_format = NUM_FMT
    for i, _ in enumerate(headers, start=1):
        letter = get_column_letter(i)
        width = max(len(str(c.value)) if c.value is not None else 0 for c in ws[letter])
        ws.column_dimensions[letter].width = min(max(10, width + 2), 45)


def _matrix_rows(m: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    headers = ["", *m["cols"]]
    rows = [[name, *vals] for name, vals in zip(m["rows"], m["values"], strict=True)]
    return headers, rows


def build_workbook(record: dict[str, Any]) -> bytes:
    res = record["result"]
    boot = record.get("bootstrap")
    wb = Workbook()

    ws = wb.active
    ws.title = "Ringkasan"
    s = res["settings"]
    info = [
        ("Aplikasi", "SEMWEB"),
        ("Dibuat", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Dataset", record.get("dataset_filename", "")),
        ("Jumlah observasi dipakai", res["n"]),
        ("Jumlah observasi awal", res["n_original"]),
        (
            "Skema bobot dalam",
            {"path": "Path weighting", "factor": "Factor", "centroid": "Centroid"}[s["weighting"]],
        ),
        (
            "Penanganan nilai hilang",
            {"mean": "Ganti rata-rata", "casewise": "Casewise deletion"}[s["missing"]],
        ),
        ("Metode", "Consistent PLS (PLSc)" if s.get("consistent") else "PLS-SEM"),
        ("Iterasi", res["iterations"]),
        ("Konvergen", "Ya" if res["converged"] else "Tidak"),
    ]
    if boot:
        info += [
            ("Resampel bootstrap (valid/diminta)", f"{boot['n_valid']}/{boot['n_requested']}"),
            ("Seed", boot["seed"]),
            ("Tingkat kepercayaan CI", boot["ci"]),
        ]
    _table(ws, "Ringkasan analisis PLS-SEM", ["Butir", "Nilai"], info)
    for w in res["warnings"] + (boot["warnings"] if boot else []):
        ws.append(["Peringatan", w])

    desc = res.get("descriptives")
    if desc:
        ws = wb.create_sheet("Deskriptif")
        _table(
            ws,
            "Statistik deskriptif indikator (data asli)",
            [
                "Indikator",
                "N",
                "Hilang",
                "Rata-rata",
                "Median",
                "Min",
                "Maks",
                "SD",
                "Kemencengan (skewness)",
                "Keruncingan (excess kurtosis)",
            ],
            [
                [
                    d["indicator"],
                    d["n"],
                    d["missing"],
                    d["mean"],
                    d["median"],
                    d["min"],
                    d["max"],
                    d["sd"],
                    d["skewness"],
                    d["kurtosis"],
                ]
                for d in desc
            ],
            SKEW_NOTE,
        )

    ws = wb.create_sheet("Outer model")
    _table(
        ws,
        "Outer loading, outer weight, dan VIF indikator",
        ["Konstruk", "Jenis", "Indikator", "Loading", "Weight", "VIF"],
        [
            [
                o["construct"],
                "Formatif" if o.get("mode") == "formative" else "Reflektif",
                o["indicator"],
                o["loading"],
                o["weight"],
                o.get("vif"),
            ]
            for o in res["outer"]
        ],
        "Reflektif: loading ≥ 0,708. Formatif: VIF < 5 dan weight signifikan (Hair et al.).",
    )

    ws = wb.create_sheet("Reliabilitas")
    _table(
        ws,
        "Reliabilitas dan validitas konvergen",
        ["Konstruk", "Cronbach's alpha", "rho_A", "Composite reliability (rho_C)", "AVE"],
        [
            [r["construct"], r["alpha"], r["rho_a"], r["rho_c"], r["ave"]]
            for r in res["reliability"]
        ],
        "Kriteria umum: alpha dan rho_C 0,70 sampai 0,95; AVE ≥ 0,50.",
    )

    ws = wb.create_sheet("HTMT")
    h, rows = _matrix_rows(res["htmt"])
    _table(
        ws,
        "Heterotrait-monotrait ratio (HTMT)",
        h,
        rows,
        "Kriteria umum: HTMT < 0,85 (atau < 0,90).",
    )

    ws = wb.create_sheet("Fornell-Larcker")
    h, rows = _matrix_rows(res["fornell_larcker"])
    _table(
        ws,
        "Kriteria Fornell-Larcker",
        h,
        rows,
        "Diagonal = akar AVE; di bawah diagonal = korelasi antar konstruk.",
    )

    ws = wb.create_sheet("Cross loading")
    h, rows = _matrix_rows(res["cross_loadings"])
    _table(ws, "Cross loading", h, rows)

    fit = res.get("model_fit")
    if fit:
        ws = wb.create_sheet("Model fit")
        _table(
            ws,
            "Kecocokan model (model fit)",
            ["Ukuran", "Model jenuh (saturated)", "Model estimasi (estimated)"],
            [[FIT_LABELS[m["measure"]], m["saturated"], m["estimated"]] for m in fit["measures"]],
            "SRMR < 0,08 dan NFI > 0,90 menandakan kecocokan baik (Henseler et al., 2016). "
            "Dihitung seperti cSEM; d_G memakai logaritma natural.",
        )

    ws = wb.create_sheet("Korelasi konstruk")
    h, rows = _matrix_rows(res["construct_correlations"])
    _table(ws, "Korelasi antar variabel laten", h, rows)

    ws = wb.create_sheet("Inner model")
    _table(
        ws,
        "Path coefficient",
        ["Dari", "Ke", "Koefisien"],
        [[p["from"], p["to"], p["coefficient"]] for p in res["paths"]],
    )
    ws.append([])
    _table(
        ws,
        "R²",
        ["Konstruk", "R²", "R² adjusted"],
        [[r["construct"], r["r2"], r["r2_adj"]] for r in res["r_squared"]],
    )

    if res.get("f_squared") is not None:
        ws = wb.create_sheet("f2 dan VIF")
        _table(
            ws,
            "Effect size f²",
            ["Dari", "Ke", "f²"],
            [[f["from"], f["to"], f["f2"]] for f in res["f_squared"]],
            "0,02 kecil; 0,15 sedang; 0,35 besar.",
        )
        ws.append([])
        _table(
            ws,
            "VIF inner model",
            ["Prediktor", "Konstruk tujuan", "VIF"],
            [[v["from"], v["to"], v["vif"]] for v in res.get("inner_vif", [])],
            "Kriteria: VIF < 5 (idealnya < 3).",
        )

    if res.get("total_effects") and not boot:
        ws = wb.create_sheet("Efek total")
        _table(
            ws,
            "Efek langsung, tidak langsung, dan total",
            ["Dari", "Ke", "Langsung", "Tidak langsung", "Total"],
            [
                [e["from"], e["to"], e["direct"], e["indirect"], e["total"]]
                for e in res["total_effects"]
            ],
        )
        if res.get("indirect_effects"):
            ws.append([])
            _table(
                ws,
                "Efek tidak langsung spesifik",
                ["Rute", "Efek"],
                [[e["route"], e["effect"]] for e in res["indirect_effects"]],
                "Jalankan bootstrapping untuk menguji signifikansi efek tidak langsung (mediasi).",
            )

    if boot:
        ci_lo = f"CI {(1 - boot['ci']) / 2:.1%}"
        ci_hi = f"CI {1 - (1 - boot['ci']) / 2:.1%}"
        cols = ["Sampel asli (O)", "Rata-rata (M)", "SD", "t", "p", ci_lo, ci_hi]
        keys = ["original", "mean", "sd", "t", "p", "ci_lower", "ci_upper"]
        ws = wb.create_sheet("Bootstrap jalur")
        _table(
            ws,
            "Bootstrapping: path coefficient",
            ["Dari", "Ke", *cols],
            [[p["from"], p["to"], *[p[k] for k in keys]] for p in boot["paths"]],
            "p dua arah dari distribusi t (df = resampel valid - 1); CI persentil.",
        )
        ws = wb.create_sheet("Bootstrap loading")
        _table(
            ws,
            "Bootstrapping: outer loading",
            ["Konstruk", "Indikator", *cols],
            [[r["construct"], r["indicator"], *[r[k] for k in keys]] for r in boot["loadings"]],
        )
        if res.get("formative"):
            ws = wb.create_sheet("Bootstrap weight")
            _table(
                ws,
                "Bootstrapping: outer weight (konstruk formatif)",
                ["Konstruk", "Indikator", *cols],
                [
                    [r["construct"], r["indicator"], *[r[k] for k in keys]]
                    for r in boot.get("weights", [])
                    if r["construct"] in res["formative"]
                ],
            )

        if boot.get("r_squared"):
            ws = wb.create_sheet("Bootstrap R2")
            _table(
                ws,
                "Bootstrapping: R²",
                ["Konstruk", *cols],
                [[r["construct"], *[r[k] for k in keys]] for r in boot["r_squared"]],
            )
        if boot.get("htmt"):
            ws = wb.create_sheet("Bootstrap HTMT")
            _table(
                ws,
                "Bootstrapping: HTMT",
                ["Konstruk 1", "Konstruk 2", "HTMT (O)", "Rata-rata (M)", "SD", ci_lo, ci_hi],
                [
                    [
                        r["a"],
                        r["b"],
                        *[r[k] for k in ("original", "mean", "sd")],
                        r["ci_lower"],
                        r["ci_upper"],
                    ]
                    for r in boot["htmt"]
                ],
                "Validitas diskriminan terpenuhi bila batas atas CI HTMT di bawah 1 "
                "(Henseler et al., 2015); kriteria lebih ketat: di bawah 0,90.",
            )

    if boot and boot.get("mediation"):
        ws = wb.create_sheet("Mediasi")
        _table(
            ws,
            "Bootstrapping: efek tidak langsung spesifik",
            ["Rute", *cols],
            [[r["route"], *[r[k] for k in keys]] for r in boot["indirect"]],
            "Efek tidak langsung signifikan bila CI tidak memuat nol.",
        )
        ws.append([])
        _table(
            ws,
            "Jenis mediasi (Zhao, Lynch & Chen, 2010)",
            ["Rute", "Efek tidak langsung", "Signifikan", "Efek langsung", "Signifikan", "Jenis"],
            [
                [
                    m["route"],
                    m["indirect"],
                    "Ya" if m["indirect_significant"] else "Tidak",
                    m["direct"] if m["direct"] is not None else "tidak ada jalur",
                    "-"
                    if m["direct_significant"] is None
                    else ("Ya" if m["direct_significant"] else "Tidak"),
                    m["type_label"],
                ]
                for m in boot["mediation"]
            ],
        )
    if boot and boot.get("total_effects"):
        ws = wb.create_sheet("Efek total")
        _table(
            ws,
            "Bootstrapping: efek tidak langsung total",
            ["Dari", "Ke", *cols],
            [[r["from"], r["to"], *[r[k] for k in keys]] for r in boot.get("total_indirect", [])],
        )
        ws.append([])
        _table(
            ws,
            "Bootstrapping: efek total",
            ["Dari", "Ke", *cols],
            [[r["from"], r["to"], *[r[k] for k in keys]] for r in boot["total_effects"]],
        )

    slopes = res.get("simple_slopes") or []
    if slopes:
        ws = wb.create_sheet("Moderasi")
        bp = {(p["from"], p["to"]): p for p in boot["paths"]} if boot else {}
        f2m = {(f["from"], f["to"]): f["f2"] for f in res.get("f_squared", [])}
        _table(
            ws,
            "Efek moderasi dan simple slope",
            [
                "Efek interaksi",
                "Metode",
                "Koefisien interaksi",
                "f²",
                "p (bootstrap)",
                "Slope -1 SD",
                "Slope rata-rata",
                "Slope +1 SD",
            ],
            [
                [
                    f"{sl['interaction']} -> {sl['target']}",
                    "Dua tahap" if sl["method"] == "two_stage" else "Product indicator",
                    sl["b_int"],
                    f2m.get((sl["interaction"], sl["target"])),
                    (bp.get((sl["interaction"], sl["target"])) or {}).get("p"),
                    sl["slope_low"],
                    sl["slope_mean"],
                    sl["slope_high"],
                ]
                for sl in slopes
            ],
            "Slope = pengaruh X terhadap Y pada moderator -1 SD, rata-rata, dan +1 SD. "
            "f² moderasi: 0,005 kecil; 0,01 sedang; 0,025 besar (Kenny, 2018).",
        )

    pred = record.get("predict")
    if pred:
        ws = wb.create_sheet("Prediksi")
        _table(
            ws,
            f"Q² blindfolding (jarak penghilangan D = {pred['omission_distance']})",
            ["Konstruk", "SSO", "SSE", "Q² (= 1 - SSE/SSO)"],
            [[q["construct"], q["sso"], q["sse"], q["q2"]] for q in pred["q2"]],
            "Q² > 0 berarti model punya relevansi prediktif untuk konstruk tersebut.",
        )
        ws.append([])
        _table(
            ws,
            f"PLSpredict ({pred['k']} lipatan × {pred['reps']} pengulangan, teknik "
            f"{pred['technique']})",
            ["Konstruk", "Indikator", "Q²predict", "RMSE PLS", "RMSE LM", "MAE PLS", "MAE LM"],
            [
                [
                    i["construct"],
                    i["indicator"],
                    i["q2_predict"],
                    i["pls_rmse"],
                    i["lm_rmse"],
                    i["pls_mae"],
                    i["lm_mae"],
                ]
                for i in pred["items"]
            ],
            "PLS lebih baik dari benchmark LM bila RMSE PLS < RMSE LM (Shmueli et al., 2019).",
        )

    ip = record.get("ipma")
    if ip:
        ws = wb.create_sheet("IPMA")
        _table(
            ws,
            f"IPMA konstruk, sasaran: {ip['target']} (performa sasaran "
            f"{ip['target_performance']:.1f})",
            ["Konstruk", "Kepentingan", "Performa (0-100)", "Efek total baku"],
            [
                [c["construct"], c["importance"], c["performance"], c["total_effect"]]
                for c in ip["constructs"]
            ],
            "Kepentingan = efek total tak terstandar; performa = rata-rata skor skala 0-100.",
        )
        ws.append([])
        _table(
            ws,
            "IPMA indikator",
            ["Indikator", "Konstruk", "Kepentingan", "Performa (0-100)", "Bobot ternormalisasi"],
            [
                [i["indicator"], i["construct"], i["importance"], i["performance"], i["weight"]]
                for i in ip["indicators"]
            ],
        )

    mga = record.get("mga")
    if mga:
        _mga_sheet(wb.create_sheet("Multigrup"), mga)

    scores = res.get("scores")
    if scores:
        _scores_sheet(wb.create_sheet("Skor variabel laten"), scores)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _scores_sheet(ws: Worksheet, scores: dict[str, Any]) -> None:
    ws.append(["Skor variabel laten (terstandardisasi)"])
    ws.cell(row=1, column=1).font = Font(bold=True, size=12)
    ws.append(["Satu baris per observasi yang dianalisis, urut seperti data."])
    ws.append([])
    ws.append(["Observasi", *scores["cols"]])
    for cell in ws[ws.max_row]:
        cell.font = BOLD
        cell.fill = HEADER_FILL
    for i, row in enumerate(scores["values"], start=1):
        ws.append([i, *row])
        for cell in ws[ws.max_row][1:]:
            cell.number_format = NUM_FMT
    for i, name in enumerate(["Observasi", *scores["cols"]], start=1):
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, len(name) + 2), 45)


def _mga_sheet(ws: Worksheet, m: dict[str, Any]) -> None:
    a, b = m["groups"]
    col = m["group_column"]
    _table(
        ws,
        f"Analisis multigrup: {col} = {a} (n = {m['n'][0]}) vs {col} = {b} (n = {m['n'][1]})",
        [
            "Jalur",
            f"Koef. {a}",
            f"Koef. {b}",
            f"Beda ({a} - {b})",
            f"p {a}",
            f"p {b}",
            "p Henseler (2 arah)",
            "p permutasi",
            "p Welch",
            "p parametrik",
        ],
        [
            [
                f"{r['from']} -> {r['to']}",
                r["beta_a"],
                r["beta_b"],
                r["diff"],
                r["p_a"],
                r["p_b"],
                r["p_henseler"],
                r["p_perm"],
                r["p_welch"],
                r["p_param"],
            ]
            for r in m["paths"]
        ],
        f"Bootstrap {m['n_boot']} resampel per kelompok, {m['n_perm']} permutasi, seed "
        f"{m['seed']}. Beda jalur signifikan bila p < 0,05.",
    )
    ws.append([])
    _table(
        ws,
        "R² per kelompok",
        ["Konstruk", f"R² {a}", f"R² {b}"],
        [[r["construct"], r["r2_a"], r["r2_b"]] for r in m["r_squared"]],
    )
    ws.append([])
    yes = {True: "Ya", False: "Tidak"}
    inv = {"full": "Penuh", "partial": "Parsial", "none": "Tidak"}
    _table(
        ws,
        "MICOM (invariansi pengukuran)",
        [
            "Konstruk",
            "c",
            "Kuantil 5% c",
            "Invarian komposisi",
            "Beda rata-rata",
            "Interval 95% rata-rata",
            "Rata-rata setara",
            "Beda log varians",
            "Interval 95% varians",
            "Varians setara",
            "Invariansi",
        ],
        [
            [
                r["construct"],
                r["c"],
                r["c_q05"],
                yes[r["compositional"]],
                r["mean_diff"],
                f"[{r['mean_lo']:.3f}; {r['mean_hi']:.3f}]",
                yes[r["equal_mean"]],
                r["var_diff"],
                f"[{r['var_lo']:.3f}; {r['var_hi']:.3f}]",
                yes[r["equal_var"]],
                inv[r["invariance"]],
            ]
            for r in m["micom"]
        ],
        "Langkah 2 (komposisi) wajib terpenuhi agar perbandingan jalur bermakna; "
        "invariansi penuh juga membolehkan data kelompok digabung (Henseler et al., 2016).",
    )
