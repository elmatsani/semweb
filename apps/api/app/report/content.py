"""Isi laporan analisis PLS-SEM dalam Bahasa Indonesia, terlepas dari format berkas.

Laporan disusun sebagai daftar blok sederhana (judul, paragraf, butir, tabel) yang
kemudian ditulis ke DOCX atau PDF oleh modul lain, sehingga isi kedua format sama.
Ambang interpretasi mengikuti Hair et al. (2022) dan Henseler et al. (2015).
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from PIL import Image

LOADING_MIN = 0.708
LOADING_DROP = 0.40
REL_MIN = 0.70
REL_MAX = 0.95
AVE_MIN = 0.50
HTMT_STRICT = 0.85
HTMT_MAX = 0.90
ALPHA = 0.05


@dataclass
class Heading:
    text: str
    level: int = 1


@dataclass
class Para:
    text: str
    italic: bool = False


@dataclass
class Bullets:
    items: list[str]


@dataclass
class Table:
    headers: list[str]
    rows: list[list[Any]]
    caption: str | None = None
    note: str | None = None
    # Sel yang perlu ditandai (baris, kolom) karena di luar kriteria.
    flagged: set[tuple[int, int]] = field(default_factory=set)
    # Baris yang dicetak tebal (mis. jalur signifikan).
    bold_rows: set[int] = field(default_factory=set)


@dataclass
class Figure:
    png: bytes
    width_px: int
    height_px: int
    caption: str | None = None
    note: str | None = None


Block = Heading | Para | Bullets | Table | Figure


@dataclass
class Report:
    title: str
    subtitle: str
    blocks: list[Block]


# ---------- format angka gaya Indonesia ----------


def num(v: float | None, digits: int = 3) -> str:
    if v is None:
        return "–"
    s = f"{v:,.{digits}f}"
    return s.replace(",", "\u0000").replace(".", ",").replace("\u0000", ".")


def pval(p: float | None) -> str:
    if p is None:
        return "–"
    return "< 0,001" if p < 0.001 else num(p)


def _join(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " dan " + names[-1]


def _r2_label(r2: float) -> str:
    if r2 >= 0.75:
        return "kuat (substansial)"
    if r2 >= 0.50:
        return "sedang (moderat)"
    if r2 >= 0.25:
        return "lemah"
    return "sangat lemah"


WEIGHTING = {"path": "path weighting", "factor": "factor weighting", "centroid": "centroid"}
MISSING = {
    "mean": "diganti dengan rata-rata kolom",
    "casewise": "baris yang memuat nilai hilang dibuang (casewise deletion)",
}


# ---------- bagian-bagian laporan ----------


def _summary(record: dict[str, Any]) -> list[Block]:
    res = record["result"]
    boot = record.get("bootstrap")
    s = res["settings"]
    n_c = len(res["constructs"])
    n_i = len(res["outer"])
    n_p = len(res["paths"])
    blocks: list[Block] = [Heading("1. Ringkasan analisis")]
    text = (
        f"Analisis memakai metode PLS-SEM (Partial Least Squares Structural Equation "
        f"Modeling) dengan {n_c} konstruk, {n_i} indikator, dan {n_p} jalur struktural. "
        f"Data berasal dari berkas “{record.get('dataset_filename', '-')}” dengan "
        f"{res['n']} observasi yang dipakai"
    )
    if res["n_original"] != res["n"]:
        text += f" (dari {res['n_original']} baris awal)"
    text += (
        f". Skema bobot dalam: {WEIGHTING.get(s['weighting'], s['weighting'])}; nilai hilang "
        f"{MISSING.get(s['missing'], s['missing'])}. Algoritma "
        + (
            f"konvergen setelah {res['iterations']} iterasi."
            if res["converged"]
            else f"belum konvergen setelah {res['iterations']} iterasi, sehingga hasil perlu "
            "ditafsirkan dengan hati-hati."
        )
    )
    blocks.append(Para(text))
    if boot:
        lo = (1 - boot["ci"]) / 2
        blocks.append(
            Para(
                f"Uji signifikansi memakai bootstrapping dengan {boot['n_valid']} resampel valid "
                f"(dari {boot['n_requested']} yang diminta, seed {boot['seed']}). Nilai p dua arah "
                f"dihitung dari distribusi t, dan selang kepercayaan memakai metode persentil "
                f"{num(lo * 100, 1)}% sampai {num((1 - lo) * 100, 1)}%."
            )
        )
    else:
        blocks.append(
            Para(
                "Bootstrapping belum dijalankan, sehingga laporan ini belum memuat uji "
                "signifikansi (nilai t dan p). Jalankan bootstrapping untuk menguji hipotesis.",
                italic=True,
            )
        )
    warnings = res["warnings"] + (boot["warnings"] if boot else [])
    if warnings:
        blocks.append(Para("Peringatan dari perhitungan:"))
        blocks.append(Bullets(warnings))
    return blocks


def _model(res: dict[str, Any]) -> list[Block]:
    by_construct: dict[str, list[str]] = {}
    for o in res["outer"]:
        by_construct.setdefault(o["construct"], []).append(o["indicator"])
    modes = {c["name"]: c["mode"] for c in res.get("model", {}).get("constructs", [])}
    rows = [
        [c, "Reflektif" if modes.get(c, "reflective") == "reflective" else "Formatif", ", ".join(i)]
        for c, i in by_construct.items()
    ]
    paths = [f"{p['from']} → {p['to']}" for p in res["paths"]]
    return [
        Heading("2. Spesifikasi model"),
        Table(["Konstruk", "Jenis", "Indikator"], rows, caption="Tabel 1. Konstruk dan indikator"),
        Para("Jalur struktural (inner model) yang diuji:"),
        Bullets(paths),
    ]


def _outer(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    blocks: list[Block] = [
        Heading("3. Evaluasi model pengukuran (outer model)"),
        Heading("3.1 Outer loading (reliabilitas indikator)", 2),
    ]
    bl = {(r["construct"], r["indicator"]): r for r in boot["loadings"]} if boot else {}
    headers = ["Konstruk", "Indikator", "Loading"]
    if boot:
        headers += ["t", "p"]
    rows: list[list[Any]] = []
    flagged: set[tuple[int, int]] = set()
    for i, o in enumerate(res["outer"]):
        row: list[Any] = [o["construct"], o["indicator"], num(o["loading"])]
        if boot:
            b = bl.get((o["construct"], o["indicator"]))
            row += [num(b["t"]) if b else "–", pval(b["p"]) if b else "–"]
        rows.append(row)
        if o["loading"] is not None and o["loading"] < LOADING_MIN:
            flagged.add((i, 2))
    blocks.append(
        Table(
            headers,
            rows,
            caption="Tabel 2. Outer loading",
            note="Kriteria: loading ≥ 0,708. Sel bertanda * berada di bawah kriteria.",
            flagged=flagged,
        )
    )
    low = [o for o in res["outer"] if o["loading"] is not None and o["loading"] < LOADING_MIN]
    very_low = [o["indicator"] for o in low if o["loading"] < LOADING_DROP]
    mid = [o["indicator"] for o in low if o["loading"] >= LOADING_DROP]
    if not low:
        blocks.append(
            Para(
                "Semua indikator memiliki loading minimal 0,708. Artinya setiap indikator "
                "menjelaskan lebih dari separuh variansnya melalui konstruknya, sehingga "
                "reliabilitas indikator terpenuhi."
            )
        )
    else:
        if mid:
            blocks.append(
                Para(
                    f"Indikator {_join(mid)} memiliki loading antara 0,40 dan 0,708. Menurut "
                    "Hair et al. (2022), indikator seperti ini sebaiknya dipertimbangkan untuk "
                    "dihapus hanya bila penghapusannya menaikkan composite reliability atau AVE "
                    "melewati ambang, dengan tetap memperhatikan validitas isi."
                )
            )
        if very_low:
            blocks.append(
                Para(
                    f"Indikator {_join(very_low)} memiliki loading di bawah 0,40 dan umumnya "
                    "disarankan untuk dihapus dari model."
                )
            )
    return blocks


def _reliability(res: dict[str, Any]) -> list[Block]:
    rows: list[list[Any]] = []
    flagged: set[tuple[int, int]] = set()
    for i, r in enumerate(res["reliability"]):
        rows.append(
            [r["construct"], num(r["alpha"]), num(r["rho_a"]), num(r["rho_c"]), num(r["ave"])]
        )
        for j, key in ((1, "alpha"), (2, "rho_a"), (3, "rho_c")):
            v = r[key]
            if v is not None and (v < REL_MIN or v > REL_MAX):
                flagged.add((i, j))
        if r["ave"] is not None and r["ave"] < AVE_MIN:
            flagged.add((i, 4))
    blocks: list[Block] = [
        Heading("3.2 Reliabilitas konsistensi internal dan validitas konvergen", 2),
        Table(
            ["Konstruk", "Cronbach's alpha", "rho_A", "Composite reliability (rho_C)", "AVE"],
            rows,
            caption="Tabel 3. Reliabilitas dan validitas konvergen",
            note="Kriteria: alpha, rho_A, dan rho_C antara 0,70 dan 0,95; AVE ≥ 0,50.",
            flagged=flagged,
        ),
    ]
    rel = res["reliability"]
    weak = [r["construct"] for r in rel if r["rho_c"] is not None and r["rho_c"] < REL_MIN]
    high = [r["construct"] for r in rel if r["rho_c"] is not None and r["rho_c"] > REL_MAX]
    low_ave = [r["construct"] for r in rel if r["ave"] is not None and r["ave"] < AVE_MIN]
    if not weak and not high:
        blocks.append(
            Para(
                "Composite reliability (rho_C) semua konstruk berada pada rentang 0,70 sampai "
                "0,95, sehingga reliabilitas konsistensi internal terpenuhi."
            )
        )
    if weak:
        blocks.append(
            Para(
                f"Konstruk {_join(weak)} memiliki composite reliability di bawah 0,70, artinya "
                "indikator-indikatornya belum cukup konsisten mengukur konstruk yang sama."
            )
        )
    if high:
        blocks.append(
            Para(
                f"Konstruk {_join(high)} memiliki composite reliability di atas 0,95. Nilai "
                "yang terlalu tinggi bisa menandakan indikator yang redundan (butir pertanyaan "
                "yang hampir sama)."
            )
        )
    if low_ave:
        blocks.append(
            Para(
                f"AVE konstruk {_join(low_ave)} di bawah 0,50, sehingga validitas konvergennya "
                "belum terpenuhi: konstruk menjelaskan kurang dari separuh varians indikatornya."
            )
        )
    else:
        blocks.append(
            Para(
                "AVE semua konstruk minimal 0,50, sehingga validitas konvergen terpenuhi: setiap "
                "konstruk menjelaskan rata-rata lebih dari separuh varians indikatornya."
            )
        )
    return blocks


def _matrix_table(m: dict[str, Any], caption: str, note: str, flag) -> Table:
    rows: list[list[Any]] = []
    flagged: set[tuple[int, int]] = set()
    for i, (name, vals) in enumerate(zip(m["rows"], m["values"], strict=True)):
        rows.append([name, *[num(v) if v is not None else "" for v in vals]])
        for j, v in enumerate(vals):
            if v is not None and flag(i, j, v):
                flagged.add((i, j + 1))
    return Table(["", *m["cols"]], rows, caption=caption, note=note, flagged=flagged)


def _discriminant(res: dict[str, Any]) -> list[Block]:
    h = res["htmt"]
    pairs = []
    vals = h["values"]
    for i, a in enumerate(h["rows"]):
        for j in range(i + 1, len(h["rows"])):
            v = vals[i][j] if vals[i][j] is not None else vals[j][i]
            if v is not None:
                pairs.append((a, h["rows"][j], v))
    over = [f"{a} – {b} ({num(v)})" for a, b, v in pairs if v >= HTMT_MAX]
    border = [f"{a} – {b} ({num(v)})" for a, b, v in pairs if HTMT_STRICT <= v < HTMT_MAX]
    blocks: list[Block] = [
        Heading("3.3 Validitas diskriminan", 2),
        Para(
            "Validitas diskriminan menunjukkan bahwa setiap konstruk benar-benar berbeda dari "
            "konstruk lain. Kriteria utama yang dianjurkan adalah HTMT (Henseler et al., 2015)."
        ),
        _matrix_table(
            h,
            "Tabel 4. Heterotrait-monotrait ratio (HTMT)",
            "Kriteria: HTMT < 0,90 (atau < 0,85 untuk konstruk yang secara konsep berbeda jelas).",
            lambda i, j, v: i != j and v >= HTMT_MAX,
        ),
    ]
    if over:
        blocks.append(
            Para(
                "Pasangan konstruk dengan HTMT ≥ 0,90 (validitas diskriminan belum "
                f"terpenuhi): {_join(over)}. Pertimbangkan apakah kedua konstruk itu memang "
                "berbeda secara konsep, atau ada indikator yang tumpang tindih."
            )
        )
    elif border:
        blocks.append(
            Para(
                "Semua nilai HTMT di bawah 0,90, sehingga validitas diskriminan terpenuhi. "
                f"Pasangan {_join(border)} berada di antara 0,85 dan 0,90, sehingga belum "
                "memenuhi kriteria yang lebih ketat."
            )
        )
    else:
        blocks.append(
            Para(
                "Semua nilai HTMT di bawah 0,85, sehingga validitas diskriminan terpenuhi "
                "bahkan dengan kriteria yang ketat."
            )
        )
    fl = res["fornell_larcker"]
    blocks.append(
        _matrix_table(
            fl,
            "Tabel 5. Kriteria Fornell-Larcker",
            "Diagonal = akar AVE; di bawah diagonal = korelasi antar konstruk.",
            lambda i, j, v: i > j and v >= min(fl["values"][i][i] or 0, fl["values"][j][j] or 0),
        )
    )
    return blocks


def _inner(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    blocks: list[Block] = [Heading("4. Evaluasi model struktural (inner model)")]
    bp = {(p["from"], p["to"]): p for p in boot["paths"]} if boot else {}
    headers = ["Jalur", "Koefisien"]
    if boot:
        lo = (1 - boot["ci"]) / 2
        headers += [
            "t",
            "p",
            f"CI {num(lo * 100, 1)}%",
            f"CI {num((1 - lo) * 100, 1)}%",
            "Kesimpulan",
        ]
    rows: list[list[Any]] = []
    bold: set[int] = set()
    supported, rejected = [], []
    for i, p in enumerate(res["paths"]):
        label = f"{p['from']} → {p['to']}"
        row: list[Any] = [label, num(p["coefficient"])]
        b = bp.get((p["from"], p["to"]))
        if boot:
            if b:
                sig = b["p"] is not None and b["p"] < ALPHA
                row += [num(b["t"]), pval(b["p"]), num(b["ci_lower"]), num(b["ci_upper"])]
                row.append("Signifikan" if sig else "Tidak signifikan")
                if sig:
                    bold.add(i)
                    supported.append((p, b))
                else:
                    rejected.append((p, b))
            else:
                row += ["–"] * 5
        rows.append(row)
    blocks.append(Heading("4.1 Koefisien jalur", 2))
    blocks.append(
        Table(
            headers,
            rows,
            caption="Tabel 6. Koefisien jalur" + (" dan uji signifikansi" if boot else ""),
            note=(
                "Signifikan bila p < 0,05 (uji dua arah); baris tebal = signifikan."
                if boot
                else "Jalankan bootstrapping untuk menguji signifikansi."
            ),
            bold_rows=bold,
        )
    )
    if boot:
        lines = []
        for p, b in supported:
            arah = "positif" if p["coefficient"] > 0 else "negatif"
            makin = "tinggi" if arah == "positif" else "rendah"
            lines.append(
                f"{p['from']} berpengaruh {arah} dan signifikan terhadap {p['to']} "
                f"(koefisien {num(p['coefficient'])}, p {pval(b['p'])}). Artinya, makin tinggi "
                f"{p['from']}, {p['to']} cenderung makin {makin}."
            )
        for p, b in rejected:
            lines.append(
                f"Pengaruh {p['from']} terhadap {p['to']} tidak signifikan (koefisien "
                f"{num(p['coefficient'])}, p {pval(b['p'])}), sehingga hipotesis ini tidak "
                "didukung data."
            )
        if lines:
            blocks.append(Para("Interpretasi:"))
            blocks.append(Bullets(lines))
    else:
        strongest = max(res["paths"], key=lambda p: abs(p["coefficient"] or 0), default=None)
        if strongest:
            blocks.append(
                Para(
                    f"Jalur terkuat adalah {strongest['from']} → {strongest['to']} "
                    f"(koefisien {num(strongest['coefficient'])}). Signifikansinya belum diuji."
                )
            )

    blocks.append(Heading("4.2 Koefisien determinasi (R²)", 2))
    r2rows = [
        [r["construct"], num(r["r2"]), num(r["r2_adj"]), _r2_label(r["r2"])]
        for r in res["r_squared"]
    ]
    blocks.append(
        Table(
            ["Konstruk endogen", "R²", "R² adjusted", "Kategori"],
            r2rows,
            caption="Tabel 7. R²",
            note="Kategori (Hair et al., 2022): 0,75 kuat; 0,50 sedang; 0,25 lemah.",
        )
    )
    lines = [
        f"{num(r['r2'] * 100, 1)}% variasi {r['construct']} dapat dijelaskan oleh konstruk yang "
        f"memengaruhinya dalam model (kategori {_r2_label(r['r2'])})."
        for r in res["r_squared"]
        if r["r2"] is not None
    ]
    if lines:
        blocks.append(Bullets(lines))
    return blocks


def _closing() -> list[Block]:
    return [
        Heading("5. Catatan metode dan rujukan"),
        Para(
            "Perhitungan dilakukan dengan mesin PLS SEMWEB yang divalidasi terhadap paket R "
            "seminr. Interpretasi otomatis dalam laporan ini adalah panduan awal berdasarkan "
            "ambang umum; keputusan akhir tetap memerlukan pertimbangan teori dan substansi "
            "penelitian."
        ),
        Bullets(
            [
                "Hair, J. F., Hult, G. T. M., Ringle, C. M., & Sarstedt, M. (2022). A Primer on "
                "Partial Least Squares Structural Equation Modeling (PLS-SEM) (3rd ed.). Sage.",
                "Henseler, J., Ringle, C. M., & Sarstedt, M. (2015). A new criterion for assessing "
                "discriminant validity in variance-based structural equation modeling. Journal of "
                "the Academy of Marketing Science, 43(1), 115–135.",
                "Ray, S., Danks, N. P., & Calero Valdez, A. (2022). seminr: Building and "
                "Estimating Structural Equation Models. R package.",
            ]
        ),
    ]


def _figure(png: bytes, boot: dict[str, Any] | None) -> Figure:
    with Image.open(io.BytesIO(png)) as im:
        w, h = im.size
    note = (
        "Angka di panah indikator = outer loading (merah bila < 0,708); di panah antar "
        "konstruk = path coefficient"
        + (" dan nilai p dari bootstrapping" if boot else "")
        + "; di dalam elips = R²."
    )
    return Figure(png, w, h, caption="Gambar 1. Diagram model hasil estimasi", note=note)


def build_report(
    record: dict[str, Any], now: datetime | None = None, diagram_png: bytes | None = None
) -> Report:
    res = record["result"]
    boot = record.get("bootstrap")
    now = now or datetime.now()
    blocks: list[Block] = []
    blocks += _summary(record)
    blocks += _model(res)
    if diagram_png:
        blocks.append(_figure(diagram_png, boot))
    blocks += _outer(res, boot)
    blocks += _reliability(res)
    blocks += _discriminant(res)
    blocks += _inner(res, boot)
    blocks += _closing()
    return Report(
        title="Laporan Analisis PLS-SEM",
        subtitle=f"Dibuat dengan SEMWEB pada {now.strftime('%d-%m-%Y %H:%M')}",
        blocks=blocks,
    )
