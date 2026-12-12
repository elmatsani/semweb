"""Isi laporan analisis PLS-SEM dalam Bahasa Indonesia, terlepas dari format berkas.

Laporan disusun sebagai daftar blok sederhana (judul, paragraf, butir, tabel) yang
kemudian ditulis ke DOCX atau PDF oleh modul lain, sehingga isi kedua format sama.
Ambang interpretasi mengikuti Hair et al. (2022) dan Henseler et al. (2015).
"""

from __future__ import annotations

import io
import re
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
NORMAL_MAX = 1.0
VIF_MAX = 5.0
VIF_IDEAL = 3.0
F2_SMALL, F2_MEDIUM, F2_LARGE = 0.02, 0.15, 0.35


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
    # Lebar relatif tiap kolom; None = kolom pertama lebih lebar, sisanya sama.
    col_weights: list[float] | None = None


@dataclass
class Figure:
    png: bytes
    width_px: int
    height_px: int
    caption: str | None = None
    note: str | None = None


@dataclass
class Numbered:
    items: list[str]


@dataclass
class PageBreak:
    pass


@dataclass
class Cover:
    """Halaman judul: baris teks di tengah halaman, tiap baris punya gaya
    ``label`` (huruf kapital kecil), ``title`` (besar, tebal), ``normal``, atau ``small``."""

    lines: list[tuple[str, str]]


Block = Heading | Para | Bullets | Numbered | Table | Figure | PageBreak | Cover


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


def _f2_label(f2: float | None) -> str:
    if f2 is None:
        return "–"
    if f2 >= F2_LARGE:
        return "besar"
    if f2 >= F2_MEDIUM:
        return "sedang"
    if f2 >= F2_SMALL:
        return "kecil"
    return "tidak berarti"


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
    if s.get("consistent"):
        blocks.append(
            Para(
                "Estimasi memakai Consistent PLS (PLSc; Dijkstra & Henseler, 2015): konstruk "
                "reflektif diperlakukan sebagai common factor, sehingga korelasi antar konstruk "
                "dikoreksi dengan reliabilitas rho_A. Koefisien jalur, R², dan outer loading "
                "konstruk reflektif adalah nilai terkoreksi; konstruk formatif tidak dikoreksi."
            )
        )
    if s.get("center_by"):
        blocks.append(
            Para(
                f"Indikator dipusatkan per kelompok '{s['center_by']}' "
                f"({res.get('n_groups') or '–'} kelompok): setiap nilai dikurangi rata-rata "
                "kelompoknya sehingga hasil mencerminkan hubungan di dalam kelompok (setara efek "
                "tetap kelompok). Bootstrapping diambil terstratifikasi per kelompok. Statistik "
                "deskriptif tetap dihitung dari data asli."
            )
        )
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
    hoc = {h["name"]: h for h in res.get("higher_order") or []}

    def kind(c: str) -> str:
        base = "Reflektif" if modes.get(c, "reflective") == "reflective" else "Formatif"
        return f"Orde tinggi, {base.lower()}" if c in hoc else base

    rows = [[c, kind(c), ", ".join(i)] for c, i in by_construct.items()]
    paths = [f"{p['from']} → {p['to']}" for p in res["paths"]]
    blocks: list[Block] = [
        Heading("2. Spesifikasi model"),
        Table(
            ["Konstruk", "Jenis", "Indikator / dimensi"],
            rows,
            caption="Tabel 1. Konstruk dan indikator",
        ),
    ]
    if hoc:
        items = [f"{h} dibentuk oleh dimensi {_join(v['dimensions'])}" for h, v in hoc.items()]
        blocks.append(
            Para(
                "Model memuat konstruk orde tinggi (higher-order construct): "
                + "; ".join(items)
                + ". Konstruk ini diestimasi dengan pendekatan dua tahap (Becker et al., 2012; "
                "Sarstedt et al., 2019). Pada tahap 1 dimensi menggantikan konstruk orde tinggi "
                "di model struktural; skor dimensi tahap 1 lalu menjadi indikator konstruk orde "
                "tinggi pada tahap 2. Loading dan reliabilitas dimensi diambil dari tahap 1, "
                "sedangkan konstruk orde tinggi dinilai dari loading/bobot dimensinya."
            )
        )
    blocks += [Para("Jalur struktural (inner model) yang diuji:"), Bullets(paths)]
    blocks += _descriptives(res)
    return blocks


def _descriptives(res: dict[str, Any]) -> list[Block]:
    desc = res.get("descriptives") or []
    if not desc:
        return []
    rows = [
        [
            d["indicator"],
            str(d["n"]),
            str(d["missing"]),
            num(d["mean"]),
            num(d["median"]),
            num(d["min"]),
            num(d["max"]),
            num(d["sd"]),
            num(d["skewness"]),
            num(d["kurtosis"]),
        ]
        for d in desc
    ]
    flagged = {
        (i, j)
        for i, d in enumerate(desc)
        for j, key in ((8, "skewness"), (9, "kurtosis"))
        if d[key] is not None and abs(d[key]) > NORMAL_MAX
    }
    blocks: list[Block] = [
        Heading("2.1 Statistik deskriptif indikator", 2),
        Table(
            [
                "Indikator",
                "N",
                "Hilang",
                "Rata-rata",
                "Median",
                "Min",
                "Maks",
                "SD",
                "Skewness",
                "Kurtosis",
            ],
            rows,
            caption="Tabel 1. Statistik deskriptif indikator",
            note="Dihitung dari data asli sebelum penanganan nilai hilang. Kurtosis = excess "
            "kurtosis. Sel bertanda * berada di luar rentang -1 sampai +1.",
            flagged=flagged,
            col_weights=[1.3, 0.7, 0.9, 1.25, 1.2, 0.9, 0.9, 0.9, 1.35, 1.3],
        ),
    ]
    off = sorted(
        {desc[i]["indicator"] for i, _ in flagged}, key=[d["indicator"] for d in desc].index
    )
    if off:
        blocks.append(
            Para(
                f"Indikator {_join(off)} memiliki skewness atau kurtosis di luar rentang -1 "
                "sampai +1, artinya distribusinya cukup jauh dari normal. Hal ini tidak menjadi "
                "masalah bagi PLS-SEM karena metode ini tidak mensyaratkan data berdistribusi "
                "normal, dan signifikansi diuji dengan bootstrapping (Hair et al., 2022)."
            )
        )
    else:
        blocks.append(
            Para(
                "Skewness dan kurtosis semua indikator berada di antara -1 dan +1, sehingga "
                "distribusinya mendekati normal. PLS-SEM sendiri tidak mensyaratkan normalitas."
            )
        )
    return blocks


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


def _discriminant(res: dict[str, Any], boot: dict[str, Any] | None = None) -> list[Block]:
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
    blocks += _htmt_inference(res, boot)
    fl = res["fornell_larcker"]
    blocks.append(
        _matrix_table(
            fl,
            "Tabel 5. Kriteria Fornell-Larcker",
            "Diagonal = akar AVE; di bawah diagonal = korelasi antar konstruk.",
            lambda i, j, v: i > j and v >= min(fl["values"][i][i] or 0, fl["values"][j][j] or 0),
        )
    )
    cl = res.get("cross_loadings")
    if cl:
        cl = _cross_subset(cl, res)
        own = {o["indicator"]: o["construct"] for o in res["outer"]}
        cols = cl["cols"]

        def not_highest(i: int, j: int, v: float) -> bool:
            c = own.get(cl["rows"][i])
            if c not in cols or cols[j] == c:
                return False
            mine = cl["values"][i][cols.index(c)]
            return mine is not None and v >= mine

        table = _matrix_table(
            cl,
            "Tabel 6. Cross loading",
            "Loading indikator pada konstruknya sendiri sebaiknya lebih tinggi daripada pada "
            "konstruk lain. Sel bertanda * menyamai atau melebihi loading pada konstruknya.",
            not_highest,
        )
        blocks.append(table)
        if table.flagged:
            bad = sorted({cl["rows"][i] for i, _ in table.flagged})
            blocks.append(
                Para(
                    f"Indikator {_join(bad)} memiliki loading pada konstruk lain yang menyamai "
                    "atau melebihi loading pada konstruknya sendiri, sehingga perlu ditinjau."
                )
            )
        else:
            blocks.append(
                Para(
                    "Setiap indikator memiliki loading tertinggi pada konstruknya sendiri, "
                    "sehingga kriteria cross loading terpenuhi."
                )
            )
    return blocks


def _htmt_inference(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    """Interval kepercayaan HTMT dari bootstrapping (Henseler et al., 2015)."""
    if not boot or not boot.get("htmt"):
        return []
    h = res["htmt"]
    names = h["rows"]

    def shown(a: str, b: str) -> bool:
        if a not in names or b not in names:
            return False
        i, j = names.index(a), names.index(b)
        return h["values"][i][j] is not None  # pasangan HOC-dimensi sudah dikosongkan

    items = [r for r in boot["htmt"] if shown(r["a"], r["b"])]
    if not items:
        return []
    lo = (1 - boot["ci"]) / 2
    rows = [
        [
            f"{r['a']} – {r['b']}",
            num(r["original"]),
            num(r["mean"]),
            num(r["ci_lower"]),
            num(r["ci_upper"]),
        ]
        for r in items
    ]
    flagged = {
        (i, 4) for i, r in enumerate(items) if r["ci_upper"] is not None and r["ci_upper"] >= 1
    }
    blocks: list[Block] = [
        Table(
            [
                "Pasangan konstruk",
                "HTMT",
                "Rata-rata bootstrap",
                f"CI {num(lo * 100, 1)}%",
                f"CI {num((1 - lo) * 100, 1)}%",
            ],
            rows,
            caption="Interval kepercayaan HTMT (bootstrapping)",
            note="Kriteria HTMT inference: batas atas CI < 1; kriteria lebih ketat: < 0,90. "
            "Sel bertanda * tidak memenuhi kriteria.",
            flagged=flagged,
            col_weights=[2.2, 1, 1.2, 1, 1],
        )
    ]
    over = [
        f"{r['a']} – {r['b']}" for r in items if r["ci_upper"] is not None and r["ci_upper"] >= 1
    ]
    strict = [
        f"{r['a']} – {r['b']}"
        for r in items
        if r["ci_upper"] is not None and HTMT_MAX <= r["ci_upper"] < 1
    ]
    if over:
        text = (
            f"Batas atas interval kepercayaan HTMT untuk {_join(over)} mencapai 1 atau lebih, "
            "sehingga validitas diskriminan pasangan tersebut tidak dapat dipastikan."
        )
    else:
        text = (
            "Batas atas interval kepercayaan HTMT semua pasangan konstruk di bawah 1, sehingga "
            "validitas diskriminan didukung secara statistik (Henseler et al., 2015)."
        )
        if strict:
            text += f" Pasangan {_join(strict)} memiliki batas atas di atas 0,90."
    blocks.append(Para(text))
    return blocks


def _cross_subset(cl: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    """Cross loading hanya untuk indikator dan konstruk yang dinilai di bagian ini."""
    keep_rows = [o["indicator"] for o in res["outer"]]
    keep_cols = [c for c in res["constructs"] if c in cl["cols"]]
    ri = [cl["rows"].index(r) for r in keep_rows if r in cl["rows"]]
    ci = [cl["cols"].index(c) for c in keep_cols]
    return {
        "rows": [cl["rows"][i] for i in ri],
        "cols": keep_cols,
        "values": [[cl["values"][i][j] for j in ci] for i in ri],
    }


def _inner(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    blocks: list[Block] = [Heading("4. Evaluasi model struktural (inner model)")]
    bp = {(p["from"], p["to"]): p for p in boot["paths"]} if boot else {}
    f2 = {(f["from"], f["to"]): f["f2"] for f in res.get("f_squared", [])}
    headers = ["Jalur", "Koefisien", "f²"]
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
        row: list[Any] = [label, num(p["coefficient"]), num(f2.get((p["from"], p["to"])))]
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
                "Signifikan bila p < 0,05 (uji dua arah); baris tebal = signifikan. "
                if boot
                else "Jalankan bootstrapping untuk menguji signifikansi. "
            )
            + "f² (effect size): 0,02 kecil; 0,15 sedang; 0,35 besar.",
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
    br2 = {r["construct"]: r for r in (boot or {}).get("r_squared") or []}
    r2rows = []
    for r in res["r_squared"]:
        row = [r["construct"], num(r["r2"]), num(r["r2_adj"])]
        if br2:
            b = br2.get(r["construct"])
            row += [num(b["t"]), pval(b["p"])] if b else ["–", "–"]
        r2rows.append([*row, _r2_label(r["r2"])])
    blocks.append(
        Table(
            ["Konstruk endogen", "R²", "R² adjusted", *(["t", "p"] if br2 else []), "Kategori"],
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
    corr = res.get("construct_correlations")
    if corr and len(corr["rows"]) > 1:
        blocks.append(Heading("4.3 Korelasi antar variabel laten", 2))
        blocks.append(
            _matrix_table(
                corr,
                "Tabel 8. Korelasi antar variabel laten",
                "Korelasi Pearson antar skor variabel laten. Skor lengkap per responden ada "
                "di ekspor Excel (sheet Skor variabel laten).",
                lambda i, j, v: False,
            )
        )
    return blocks


def _pooled(record: dict[str, Any]) -> list[Block]:
    """Perbandingan koefisien within (dipusatkan per kelompok) dengan model gabungan."""
    pooled = record.get("pooled")
    if not pooled:
        return []
    res = record["result"]
    boot = record.get("bootstrap")
    bp = {(p["from"], p["to"]): p.get("p") for p in (boot or {}).get("paths", [])}
    rows = []
    for p, q in zip(res["paths"], pooled["paths"], strict=False):
        key = (p["from"], p["to"])
        rows.append(
            [
                f"{p['from']} → {p['to']}",
                num(p["coefficient"]),
                pval(bp.get(key)) if boot else "–",
                num(q["coefficient"]),
                pval(q.get("p")) if pooled.get("bootstrapped") else "–",
            ]
        )
    col = res["settings"].get("center_by")
    return [
        Heading("Perbandingan dengan model gabungan", 2),
        Para(
            f"Koefisien di dalam kelompok '{col}' dibandingkan dengan model gabungan (tanpa "
            "pemusatan). Selisih yang besar menandakan sebagian hubungan terjadi antar "
            "kelompok, bukan di dalam kelompok."
        ),
        Table(
            ["Jalur", "β within", "p within", "β gabungan", "p gabungan"],
            rows,
            caption="Koefisien jalur within dan gabungan",
        ),
    ]


def _f2_and_vif(res: dict[str, Any]) -> list[Block]:
    blocks: list[Block] = []
    f2 = [f for f in res.get("f_squared", []) if f["f2"] is not None]
    if f2:
        blocks.append(Heading("Effect size (f²)", 2))
        groups: dict[str, list[str]] = {}
        for f in f2:
            groups.setdefault(_f2_label(f["f2"]), []).append(
                f"{f['from']} → {f['to']} ({num(f['f2'])})"
            )
        lines = [
            f"Pengaruh {label}: {_join(items)}."
            for label in ("besar", "sedang", "kecil", "tidak berarti")
            if (items := groups.get(label))
        ]
        blocks.append(
            Para(
                "f² menunjukkan seberapa besar R² konstruk tujuan turun bila satu prediktor "
                "dikeluarkan dari model, yaitu sumbangan masing-masing prediktor."
            )
        )
        blocks.append(Bullets(lines))

    vif = res.get("inner_vif", [])
    multi = [v for v in vif if sum(1 for w in vif if w["to"] == v["to"]) > 1]
    if multi:
        blocks.append(Heading("Kolinearitas antar prediktor (VIF inner model)", 2))
        flagged = {
            (i, 2) for i, v in enumerate(multi) if v["vif"] is not None and v["vif"] >= VIF_MAX
        }
        blocks.append(
            Table(
                ["Prediktor", "Konstruk tujuan", "VIF"],
                [[v["from"], v["to"], num(v["vif"])] for v in multi],
                caption="VIF inner model",
                note="Kriteria: VIF < 5 (idealnya < 3). Sel bertanda * berada di atas batas.",
                flagged=flagged,
            )
        )
        high = [f"{v['from']} → {v['to']}" for v in multi if v["vif"] and v["vif"] >= VIF_MAX]
        if high:
            blocks.append(
                Para(
                    f"Ada kolinearitas tinggi pada {_join(high)} (VIF ≥ 5): prediktor saling "
                    "tumpang tindih sehingga koefisien jalurnya bisa bias. Pertimbangkan "
                    "menggabungkan atau menghapus konstruk yang mirip."
                )
            )
        else:
            blocks.append(
                Para(
                    "Semua VIF antar prediktor di bawah 5, sehingga kolinearitas inner model "
                    "tidak menjadi masalah."
                )
            )
    return blocks


SRMR_MAX = 0.08
NFI_MIN = 0.90


def _model_fit(res: dict[str, Any]) -> list[Block]:
    fit = res.get("model_fit")
    if not fit:
        return []
    labels = {"srmr": "SRMR", "d_uls": "d_ULS", "d_g": "d_G", "chi2": "Chi²", "nfi": "NFI"}
    m = {x["measure"]: x for x in fit["measures"]}
    rows = [
        [labels[x["measure"]], num(x["saturated"]), num(x["estimated"])] for x in fit["measures"]
    ]
    flagged: set[tuple[int, int]] = set()
    for i, x in enumerate(fit["measures"]):
        for j, key in ((1, "saturated"), (2, "estimated")):
            v = x[key]
            if v is None:
                continue
            if (x["measure"] == "srmr" and v >= SRMR_MAX) or (
                x["measure"] == "nfi" and v < NFI_MIN
            ):
                flagged.add((i, j))
    blocks: list[Block] = [
        Heading("4.9 Kecocokan model (model fit)", 2),
        Table(
            ["Ukuran", "Model jenuh (saturated)", "Model estimasi (estimated)"],
            rows,
            caption="Kecocokan model",
            note="Kriteria: SRMR < 0,08; NFI > 0,90. d_ULS dan d_G dipakai untuk "
            "membandingkan model (makin kecil makin baik). Sel bertanda * di luar kriteria.",
            flagged=flagged,
            col_weights=[1.4, 1, 1],
        ),
    ]
    srmr = m["srmr"]["estimated"]
    sat = m["srmr"]["saturated"]
    nfi = m["nfi"]["estimated"]
    if srmr is not None:
        if srmr < SRMR_MAX:
            text = (
                f"SRMR model estimasi sebesar {num(srmr)} berada di bawah 0,08, sehingga "
                "kecocokan model tergolong baik (Henseler et al., 2016)."
            )
        else:
            text = (
                f"SRMR model estimasi sebesar {num(srmr)} berada di atas 0,08"
                + (
                    f", sedangkan SRMR model jenuh {num(sat)} di bawah 0,08. Artinya model "
                    "pengukuran sudah cocok, tetapi ada hubungan antarkonstruk yang tidak "
                    "dimodelkan; pertimbangkan jalur yang mungkin terlewat"
                    if sat is not None and sat < SRMR_MAX
                    else ", sehingga kecocokan model belum memenuhi kriteria"
                )
                + "."
            )
        if nfi is not None:
            text += (
                f" NFI sebesar {num(nfi)}"
                + (" memenuhi" if nfi >= NFI_MIN else " belum memenuhi")
                + " batas 0,90."
            )
        blocks.append(Para(text))
    blocks.append(
        Para(
            "Catatan: PLS-SEM terutama ditujukan untuk prediksi, sehingga ukuran kecocokan "
            "model sebaiknya dibaca sebagai pelengkap, bukan syarat utama (Hair et al., 2022).",
            italic=True,
        )
    )
    return blocks


def _route(names: list[str]) -> str:
    return " → ".join(names)


def _mediation(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    """Efek tidak langsung spesifik dan jenis mediasi (Zhao, Lynch & Chen, 2010)."""
    indirect = res.get("indirect_effects") or []
    if not indirect:
        return []
    blocks: list[Block] = [Heading("Analisis mediasi (efek tidak langsung)", 2)]
    blocks.append(
        Para(
            "Efek tidak langsung spesifik adalah pengaruh satu konstruk terhadap konstruk lain "
            "melalui konstruk perantara (mediator), dihitung sebagai hasil kali koefisien jalur "
            "di sepanjang rute tersebut."
        )
    )
    med = (boot or {}).get("mediation") or []
    if not med:
        blocks.append(
            Table(
                ["Rute", "Efek tidak langsung"],
                [[_route([e["from"], *e["through"], e["to"]]), num(e["effect"])] for e in indirect],
                caption="Tabel 9. Efek tidak langsung spesifik",
                note="Jalankan bootstrapping untuk menguji signifikansi efek tidak langsung.",
            )
        )
        return blocks

    lo = (1 - boot["ci"]) / 2
    bi = {r["route"]: r for r in boot.get("indirect", [])}
    rows: list[list[Any]] = []
    bold: set[int] = set()
    for i, m in enumerate(med):
        b = bi.get(m["route"], {})
        if m["indirect_significant"]:
            bold.add(i)
        rows.append(
            [
                _route([m["from"], *m["through"], m["to"]]),
                num(m["indirect"]),
                num(b.get("t")),
                pval(b.get("p")),
                num(b.get("ci_lower")),
                num(b.get("ci_upper")),
                "–" if m["direct"] is None else num(m["direct"]),
                m["type_label"],
            ]
        )
    blocks.append(
        Table(
            [
                "Rute",
                "Efek tidak langsung",
                "t",
                "p",
                f"CI {num(lo * 100, 1)}%",
                f"CI {num((1 - lo) * 100, 1)}%",
                "Efek langsung",
                "Jenis mediasi",
            ],
            rows,
            caption="Tabel 9. Efek tidak langsung spesifik dan jenis mediasi",
            col_weights=[3.0, 1.3, 0.9, 1.3, 0.95, 0.95, 1.3, 2.3],
            note=(
                "Efek tidak langsung signifikan bila CI bootstrap tidak memuat nol (baris tebal). "
                "Efek langsung '–' berarti model tidak punya jalur langsung antara kedua konstruk. "
                "Jenis mediasi mengikuti Zhao, Lynch & Chen (2010)."
            ),
            bold_rows=bold,
        )
    )
    lines = []
    for m in med:
        x, y, via = m["from"], m["to"], _join(m["through"])
        if m["type"] == "indirect_only":
            extra = (
                "tanpa jalur langsung dalam model"
                if m["direct"] is None
                else "sedangkan efek langsungnya tidak signifikan"
            )
            lines.append(
                f"{via} memediasi penuh pengaruh {x} terhadap {y}: efek tidak langsungnya "
                f"signifikan ({num(m['indirect'])}), {extra}."
            )
        elif m["type"] == "complementary":
            lines.append(
                f"{via} memediasi sebagian pengaruh {x} terhadap {y} (mediasi komplementer): "
                f"efek tidak langsung ({num(m['indirect'])}) dan efek langsung "
                f"({num(m['direct'])}) sama-sama signifikan dan searah."
            )
        elif m["type"] == "competitive":
            lines.append(
                f"{via} memediasi sebagian pengaruh {x} terhadap {y} (mediasi kompetitif): "
                f"efek tidak langsung ({num(m['indirect'])}) dan efek langsung "
                f"({num(m['direct'])}) signifikan tetapi berlawanan arah."
            )
        elif m["type"] == "direct_only":
            lines.append(
                f"{via} tidak memediasi pengaruh {x} terhadap {y}: hanya efek langsungnya yang "
                "signifikan."
            )
        else:
            lines.append(
                f"Tidak ada efek {x} terhadap {y} melalui {via}: efek tidak langsung maupun "
                "langsungnya tidak signifikan."
            )
    blocks.append(Para("Interpretasi:"))
    blocks.append(Bullets(lines))

    total = boot.get("total_effects") or []
    if total:
        blocks.append(Heading("Efek total", 2))
        tind = {(r["from"], r["to"]): r for r in boot.get("total_indirect", [])}
        direct = {(p["from"], p["to"]): p["coefficient"] for p in res["paths"]}
        trows = []
        tbold: set[int] = set()
        for i, r in enumerate(total):
            ti = tind.get((r["from"], r["to"]))
            if r["p"] is not None and r["p"] < ALPHA:
                tbold.add(i)
            trows.append(
                [
                    f"{r['from']} → {r['to']}",
                    "–"
                    if (r["from"], r["to"]) not in direct
                    else num(direct[(r["from"], r["to"])]),
                    "–" if ti is None else num(ti["original"]),
                    num(r["original"]),
                    num(r["t"]),
                    pval(r["p"]),
                ]
            )
        blocks.append(
            Table(
                ["Hubungan", "Langsung", "Tidak langsung total", "Total", "t", "p"],
                trows,
                caption="Tabel 10. Efek total",
                note=(
                    "Efek total = efek langsung + semua efek tidak langsung; '–' berarti tidak "
                    "ada jalur langsung atau rute tidak langsung. t dan p untuk efek total; "
                    "baris tebal = signifikan (p < 0,05)."
                ),
                bold_rows=tbold,
            )
        )
    return blocks


PRED_LEVELS = {
    "high": "tinggi: semua indikator diprediksi lebih akurat oleh PLS daripada benchmark LM",
    "medium": "sedang: sebagian besar indikator diprediksi lebih akurat oleh PLS daripada LM",
    "low": "rendah: hanya sebagian kecil indikator diprediksi lebih akurat oleh PLS daripada LM",
    "none": "tidak memadai: Q²predict tidak positif atau PLS tidak lebih akurat daripada LM",
}


def _q2_label(q2: float | None) -> str:
    if q2 is None or q2 <= 0:
        return "tidak relevan"
    if q2 >= 0.50:
        return "besar"
    if q2 >= 0.25:
        return "sedang"
    return "kecil"


def _prediction(pred: dict[str, Any] | None) -> list[Block]:
    """Q² blindfolding dan PLSpredict (Hair et al., 2017; Shmueli et al., 2019)."""
    if not pred:
        return []
    blocks: list[Block] = [Heading("Relevansi dan kekuatan prediksi (Q² dan PLSpredict)", 2)]
    blocks.append(
        Para(
            "Q² Stone-Geisser dihitung dengan blindfolding (jarak penghilangan D = "
            f"{pred['omission_distance']}): sebagian data indikator konstruk endogen "
            "disembunyikan bergiliran lalu ditebak kembali dari model. Q² > 0 menandakan model "
            "punya relevansi prediktif."
        )
    )
    blocks.append(
        Table(
            ["Konstruk endogen", "SSO", "SSE", "Q²", "Relevansi prediktif"],
            [
                [
                    q["construct"],
                    num(q["sso"], 1),
                    num(q["sse"], 1),
                    num(q["q2"]),
                    _q2_label(q["q2"]),
                ]
                for q in pred["q2"]
            ],
            caption="Tabel 11. Q² blindfolding",
            note="Q² = 1 - SSE/SSO. Patokan (Hair et al., 2019): > 0 relevan; 0,25 sedang; "
            "0,50 besar.",
        )
    )
    flagged = {
        (i, 3)
        for i, it in enumerate(pred["items"])
        if it["pls_rmse"] is not None
        and it["lm_rmse"] is not None
        and it["pls_rmse"] >= it["lm_rmse"]
    }
    flagged |= {
        (i, 2)
        for i, it in enumerate(pred["items"])
        if it["q2_predict"] is None or it["q2_predict"] <= 0
    }
    blocks.append(
        Para(
            f"PLSpredict menguji prediksi di luar sampel: data dibagi menjadi {pred['k']} "
            f"lipatan (diulang {pred['reps']} kali); model diestimasi tanpa satu lipatan lalu "
            "dipakai menebak indikator konstruk endogen pada lipatan tersebut. Hasilnya "
            "dibandingkan dengan regresi linear sederhana (LM) sebagai pembanding."
        )
    )
    blocks.append(
        Table(
            ["Konstruk", "Indikator", "Q²predict", "RMSE PLS", "RMSE LM", "MAE PLS", "MAE LM"],
            [
                [
                    it["construct"],
                    it["indicator"],
                    num(it["q2_predict"]),
                    num(it["pls_rmse"]),
                    num(it["lm_rmse"]),
                    num(it["pls_mae"]),
                    num(it["lm_mae"]),
                ]
                for it in pred["items"]
            ],
            caption="Tabel 12. PLSpredict",
            note="Sel bertanda * : Q²predict ≤ 0 atau RMSE PLS tidak lebih kecil dari RMSE LM.",
            flagged=flagged,
        )
    )
    sm = pred["summary"]
    relevant = [q["construct"] for q in pred["q2"] if q["q2"] is not None and q["q2"] > 0]
    lines = []
    if len(relevant) == len(pred["q2"]):
        lines.append(
            "Semua konstruk endogen memiliki Q² > 0, sehingga model relevan secara prediktif."
        )
    elif relevant:
        lines.append(f"Q² > 0 hanya pada {_join(relevant)}.")
    else:
        lines.append("Tidak ada konstruk endogen dengan Q² > 0.")
    lines.append(
        f"PLS lebih akurat daripada LM pada {sm['better_than_lm']} dari {sm['items']} indikator; "
        f"kekuatan prediksi model {PRED_LEVELS[sm['level']]} (Shmueli et al., 2019)."
    )
    blocks.append(Bullets(lines))
    return blocks


def _ipma(ip: dict[str, Any] | None, png: bytes | None) -> list[Block]:
    """Importance-Performance Map Analysis (Ringle & Sarstedt, 2016)."""
    if not ip:
        return []
    target = ip["target"]
    scale = (
        f"rentang skala {num(ip['scale_min'], 0)}-{num(ip['scale_max'], 0)}"
        if ip.get("scale_min") is not None
        else "nilai terkecil dan terbesar yang teramati"
    )
    blocks: list[Block] = [Heading(f"Peta kepentingan-kinerja (IPMA) untuk {target}", 2)]
    blocks.append(
        Para(
            f"IPMA membandingkan kepentingan (importance) setiap konstruk bagi {target}, yaitu "
            "efek total tak terstandar, dengan performanya, yaitu rata-rata skor konstruk pada "
            f"skala 0-100 (indikator diskalakan ulang memakai {scale}). Konstruk dengan "
            "kepentingan tinggi tetapi performa rendah adalah prioritas perbaikan. Performa "
            f"{target} sendiri = {num(ip['target_performance'], 1)}."
        )
    )
    cons = ip["constructs"]
    blocks.append(
        Table(
            ["Konstruk", "Kepentingan", "Performa (0-100)"],
            [[c["construct"], num(c["importance"]), num(c["performance"], 1)] for c in cons],
            caption="Tabel 15. IPMA konstruk",
            note="Kepentingan = perubahan performa sasaran bila performa konstruk naik 1 poin.",
        )
    )
    if png:
        with Image.open(io.BytesIO(png)) as im:
            w, h = im.size
        blocks.append(
            Figure(
                png,
                w,
                h,
                caption="Gambar. Peta kepentingan-kinerja (IPMA)",
                note="Garis putus-putus = rata-rata kepentingan dan rata-rata performa.",
            )
        )
    if cons:
        mi = sum(c["importance"] or 0 for c in cons) / len(cons)
        mp = sum(c["performance"] or 0 for c in cons) / len(cons)
        prio = [
            c["construct"]
            for c in sorted(cons, key=lambda c: -(c["importance"] or 0))
            if (c["importance"] or 0) >= mi and (c["performance"] or 0) < mp
        ]
        top = max(cons, key=lambda c: c["importance"] or 0)
        lines = [
            f"Konstruk paling penting bagi {target} adalah {top['construct']} (kepentingan "
            f"{num(top['importance'])}): kenaikan 1 poin performanya menaikkan performa "
            f"{target} sekitar {num(top['importance'], 2)} poin."
        ]
        if prio:
            lines.append(
                f"Prioritas perbaikan (kepentingan di atas rata-rata, performa di bawah "
                f"rata-rata): {_join(prio)}."
            )
        else:
            lines.append(
                "Tidak ada konstruk yang kepentingannya di atas rata-rata sekaligus performanya "
                "di bawah rata-rata."
            )
        blocks.append(Bullets(lines))
    if ip["warnings"]:
        blocks.append(Bullets(ip["warnings"]))
    return blocks


def _mga(m: dict[str, Any] | None) -> list[Block]:
    """Analisis multigrup dan MICOM (Henseler et al., 2009, 2016; Hair et al., 2024)."""
    if not m:
        return []
    a, b = m["groups"]
    col = m["group_column"]
    na, nb = m["n"]
    blocks: list[Block] = [Heading(f"Analisis multigrup ({col}: {a} vs {b})", 2)]
    blocks.append(
        Para(
            f"Model diestimasi terpisah untuk kelompok {col} = {a} (n = {na}) dan {col} = {b} "
            f"(n = {nb}). Sebelum membandingkan koefisien jalur, invariansi pengukuran diperiksa "
            f"dengan prosedur MICOM ({m['n_perm']} permutasi). Langkah 2 (invariansi komposisi) "
            "harus terpenuhi agar perbandingan jalur bermakna."
        )
    )
    inv = {"full": "penuh", "partial": "parsial", "none": "tidak terpenuhi"}
    yes = {True: "ya", False: "tidak"}
    micom = m["micom"]
    blocks.append(
        Table(
            ["Konstruk", "c", "Kuantil 5%", "Komposisi", "Rata-rata", "Varians", "Invariansi"],
            [
                [
                    r["construct"],
                    num(r["c"], 4),
                    num(r["c_q05"], 4),
                    yes[r["compositional"]],
                    yes[r["equal_mean"]],
                    yes[r["equal_var"]],
                    inv[r["invariance"]],
                ]
                for r in micom
            ],
            caption="Tabel 13. MICOM (invariansi pengukuran)",
            note="Komposisi invarian bila c ≥ kuantil 5% permutasi. Rata-rata/varians setara bila "
            "bedanya berada di dalam interval permutasi 95%.",
            flagged={(i, 3) for i, r in enumerate(micom) if not r["compositional"]},
        )
    )
    paths = m["paths"]
    sig = [
        i for i, r in enumerate(paths) if r["p_henseler"] is not None and r["p_henseler"] < ALPHA
    ]
    blocks.append(
        Table(
            ["Jalur", f"Koef. {a}", f"Koef. {b}", "Beda", "p Henseler", "p permutasi", "p Welch"],
            [
                [
                    f"{r['from']} -> {r['to']}",
                    num(r["beta_a"]) + ("*" if r["p_a"] is not None and r["p_a"] < ALPHA else ""),
                    num(r["beta_b"]) + ("*" if r["p_b"] is not None and r["p_b"] < ALPHA else ""),
                    num(r["diff"]),
                    pval(r["p_henseler"]),
                    pval(r["p_perm"]),
                    pval(r["p_welch"]),
                ]
                for r in paths
            ],
            caption="Tabel 14. Perbandingan koefisien jalur antar kelompok",
            note=f"* = signifikan di kelompok itu (bootstrap {m['n_boot']} resampel, p < 0,05). "
            "Beda = koefisien kelompok pertama - kelompok kedua; p dua arah. Baris tebal: beda "
            "signifikan menurut PLS-MGA Henseler.",
            bold_rows=set(sig),
            col_weights=[2.4, 1, 1, 1, 1, 1, 1],
        )
    )
    lines = []
    full = [r["construct"] for r in micom if r["invariance"] == "full"]
    none = [r["construct"] for r in micom if r["invariance"] == "none"]
    if not none:
        if len(full) == len(micom):
            lines.append(
                "Invariansi pengukuran penuh tercapai untuk semua konstruk, sehingga perbandingan "
                "jalur antar kelompok sah dan data kedua kelompok juga boleh dianalisis gabungan."
            )
        else:
            lines.append(
                "Invariansi komposisi terpenuhi untuk semua konstruk (invariansi minimal parsial), "
                "sehingga koefisien jalur antar kelompok dapat dibandingkan."
            )
    else:
        lines.append(
            f"Invariansi komposisi tidak terpenuhi untuk {_join(none)}; perbandingan jalur yang "
            "melibatkan konstruk tersebut perlu ditafsirkan dengan hati-hati."
        )
    if sig:
        for i in sig:
            r = paths[i]
            hi = a if r["diff"] > 0 else b
            lines.append(
                f"Pengaruh {r['from']} terhadap {r['to']} berbeda signifikan antar kelompok "
                f"(beda = {num(r['diff'])}, p = {pval(r['p_henseler'])}); pengaruhnya lebih kuat "
                f"pada kelompok {col} = {hi}."
            )
    else:
        lines.append(
            "Tidak ada koefisien jalur yang berbeda signifikan antar kelompok menurut PLS-MGA "
            "Henseler (p < 0,05); hubungan antar konstruk relatif sama pada kedua kelompok."
        )
    blocks.append(Bullets(lines))
    return blocks


def _f2_moderation_label(f2: float | None) -> str:
    """Patokan f² efek moderasi (Kenny, 2018; dipakai Hair et al., 2022)."""
    if f2 is None:
        return "–"
    if f2 >= 0.025:
        return "besar"
    if f2 >= 0.01:
        return "sedang"
    if f2 >= 0.005:
        return "kecil"
    return "sangat kecil"


METHOD_LABEL = {"two_stage": "dua tahap (two-stage)", "product_indicator": "product indicator"}


def _moderation(
    res: dict[str, Any], boot: dict[str, Any] | None, slope_pngs: list[bytes] | None
) -> list[Block]:
    slopes = res.get("simple_slopes") or []
    if not slopes:
        return []
    blocks: list[Block] = [Heading("Analisis moderasi", 2)]
    methods = sorted({METHOD_LABEL.get(s["method"], s["method"]) for s in slopes})
    blocks.append(
        Para(
            "Efek moderasi diuji dengan konstruk interaksi (X × M) memakai pendekatan "
            f"{_join(methods)}. Koefisien interaksi menunjukkan seberapa besar pengaruh X "
            "terhadap Y berubah setiap kali moderator M naik satu simpangan baku."
        )
    )
    f2 = {(f["from"], f["to"]): f["f2"] for f in res.get("f_squared", [])}
    bp = {(p["from"], p["to"]): p for p in boot["paths"]} if boot else {}
    headers = ["Efek interaksi", "Koefisien", "f²", "Besar efek"]
    if boot:
        headers += ["t", "p", "Kesimpulan"]
    rows: list[list[Any]] = []
    bold: set[int] = set()
    for i, sl in enumerate(slopes):
        key = (sl["interaction"], sl["target"])
        row: list[Any] = [
            f"{sl['iv']} × {sl['moderator']} → {sl['target']}",
            num(sl["b_int"]),
            num(f2.get(key)),
            _f2_moderation_label(f2.get(key)),
        ]
        if boot:
            b = bp.get(key)
            sig = bool(b and b["p"] is not None and b["p"] < ALPHA)
            row += [num(b["t"]) if b else "–", pval(b["p"]) if b else "–"]
            row.append("Signifikan" if sig else "Tidak signifikan")
            if sig:
                bold.add(i)
        rows.append(row)
    blocks.append(
        Table(
            headers,
            rows,
            caption="Tabel 13. Efek moderasi",
            note="Patokan f² efek moderasi (Kenny, 2018): 0,005 kecil; 0,01 sedang; 0,025 besar."
            + (" Baris tebal = signifikan (p < 0,05)." if boot else ""),
            bold_rows=bold,
        )
    )
    blocks.append(
        Table(
            ["Moderator", "Tingkat moderator", "Pengaruh X terhadap Y (slope)"],
            [
                [sl["moderator"], lvl, num(sl[f"slope_{key}"])]
                for sl in slopes
                for key, lvl in (("low", "-1 SD"), ("mean", "rata-rata"), ("high", "+1 SD"))
            ],
            caption="Tabel 14. Simple slope",
            note="Slope = koefisien jalur X → Y + koefisien interaksi × tingkat moderator "
            "(skor baku).",
        )
    )
    lines = []
    for sl in slopes:
        b = bp.get((sl["interaction"], sl["target"]))
        x, m, y = sl["iv"], sl["moderator"], sl["target"]
        if boot and not (b and b["p"] is not None and b["p"] < ALPHA):
            lines.append(
                f"{m} tidak memoderasi pengaruh {x} terhadap {y} secara signifikan "
                f"(koefisien interaksi {num(sl['b_int'])}"
                + (f", p {pval(b['p'])})." if b else ").")
            )
            continue
        arah = "memperkuat" if sl["b_int"] * (sl["b_iv"] or 1) > 0 else "memperlemah"
        lines.append(
            f"{m} {arah} pengaruh {x} terhadap {y}: pada {m} rendah (-1 SD) pengaruhnya "
            f"{num(sl['slope_low'])}, pada {m} tinggi (+1 SD) menjadi {num(sl['slope_high'])}."
            + ("" if boot else " Jalankan bootstrapping untuk menguji signifikansinya.")
        )
    blocks.append(Para("Interpretasi:"))
    blocks.append(Bullets(lines))
    for k, (sl, png) in enumerate(zip(slopes, slope_pngs or [], strict=False), start=2):
        with Image.open(io.BytesIO(png)) as im:
            w, h = im.size
        blocks.append(
            Figure(
                png,
                w,
                h,
                caption=f"Gambar {k}. Simple slope: {sl['moderator']} memoderasi "
                f"{sl['iv']} → {sl['target']}",
                note="Garis menunjukkan prediksi Y (skor baku) menurut X pada tiga tingkat "
                "moderator.",
            )
        )
    return blocks


def _formative(res: dict[str, Any], boot: dict[str, Any] | None) -> list[Block]:
    formative = res.get("formative") or []
    if not formative:
        return []
    bw = {(w["construct"], w["indicator"]): w for w in boot.get("weights", [])} if boot else {}
    headers = ["Konstruk", "Indikator", "Weight", "Loading", "VIF"]
    if boot:
        headers += ["t (weight)", "p (weight)"]
    rows: list[list[Any]] = []
    flagged: set[tuple[int, int]] = set()
    items = [o for o in res["outer"] if o["construct"] in formative]
    high_vif, not_sig_keep, not_sig_drop = [], [], []
    for i, o in enumerate(items):
        row: list[Any] = [o["construct"], o["indicator"], num(o["weight"]), num(o["loading"])]
        row.append(num(o.get("vif")))
        if o.get("vif") is not None and o["vif"] >= VIF_MAX:
            flagged.add((i, 4))
            high_vif.append(o["indicator"])
        if boot:
            b = bw.get((o["construct"], o["indicator"]))
            row += [num(b["t"]) if b else "–", pval(b["p"]) if b else "–"]
            if b and b["p"] is not None and b["p"] >= ALPHA:
                flagged.add((i, 6))
                (not_sig_keep if (o["loading"] or 0) >= 0.5 else not_sig_drop).append(
                    o["indicator"]
                )
        rows.append(row)
    blocks: list[Block] = [
        Heading("Model pengukuran formatif", 2),
        Para(
            f"Konstruk {_join(formative)} diukur secara formatif (Mode B): indikator membentuk "
            "konstruk, bukan cerminan dari konstruk. Karena itu yang dievaluasi adalah "
            "kolinearitas indikator (VIF) serta besar dan signifikansi bobot (weight), bukan "
            "reliabilitas atau AVE."
        ),
        Table(
            headers,
            rows,
            caption="Bobot, loading, dan VIF indikator formatif",
            note=(
                "Kriteria: VIF < 5 (idealnya < 3); weight signifikan bila p < 0,05. "
                "Sel bertanda * berada di luar kriteria."
            ),
            flagged=flagged,
        ),
    ]
    if high_vif:
        blocks.append(
            Para(
                f"Indikator {_join(high_vif)} memiliki VIF ≥ 5, artinya sangat tumpang tindih "
                "dengan indikator lain di konstruknya. Pertimbangkan menghapus atau "
                "menggabungkan indikator tersebut."
            )
        )
    else:
        blocks.append(
            Para("Semua VIF indikator formatif di bawah 5, sehingga kolinearitas tidak bermasalah.")
        )
    if boot:
        if not_sig_keep:
            blocks.append(
                Para(
                    f"Bobot {_join(not_sig_keep)} tidak signifikan, tetapi loading-nya ≥ 0,50, "
                    "sehingga indikator tetap dipertahankan karena sumbangan absolutnya penting "
                    "(Hair et al., 2022)."
                )
            )
        if not_sig_drop:
            blocks.append(
                Para(
                    f"Bobot {_join(not_sig_drop)} tidak signifikan dan loading-nya < 0,50. "
                    "Indikator ini bisa dipertimbangkan untuk dihapus bila tidak penting secara "
                    "teori."
                )
            )
        if not not_sig_keep and not not_sig_drop:
            blocks.append(Para("Semua bobot indikator formatif signifikan (p < 0,05)."))
    else:
        blocks.append(
            Para(
                "Jalankan bootstrapping untuk menguji signifikansi bobot indikator formatif.",
                italic=True,
            )
        )
    return blocks


def _mask_hoc_pairs(res: dict[str, Any]) -> dict[str, Any]:
    """Kosongkan HTMT/Fornell-Larcker antara konstruk orde tinggi dan dimensinya sendiri.

    Keduanya memang berkorelasi tinggi karena skor dimensi adalah indikator HOC; validitas
    diskriminan HOC dinilai terhadap konstruk lain saja (Sarstedt et al., 2019).
    """
    pairs = {
        frozenset((h["name"], d)) for h in res.get("higher_order") or [] for d in h["dimensions"]
    }
    if not pairs:
        return res

    def mask(m: dict[str, Any]) -> dict[str, Any]:
        values = [
            [None if frozenset((r, c)) in pairs else v for c, v in zip(m["cols"], row, strict=True)]
            for r, row in zip(m["rows"], m["values"], strict=True)
        ]
        return {**m, "values": values}

    return {**res, "htmt": mask(res["htmt"]), "fornell_larcker": mask(res["fornell_larcker"])}


def _only_reflective(res: dict[str, Any]) -> dict[str, Any]:
    """Salinan hasil yang hanya memuat konstruk reflektif (untuk reliabilitas, HTMT, dll.)."""
    formative = set(res.get("formative") or []) | {i["name"] for i in res.get("interactions") or []}
    if not formative:
        return res
    keep = [c for c in res["constructs"] if c not in formative]

    def sub(m: dict[str, Any]) -> dict[str, Any]:
        idx = [m["rows"].index(c) for c in keep if c in m["rows"]]
        return {
            "rows": [m["rows"][i] for i in idx],
            "cols": [m["cols"][i] for i in idx],
            "values": [[m["values"][i][j] for j in idx] for i in idx],
        }

    return {
        **res,
        "constructs": keep,
        "outer": [o for o in res["outer"] if o["construct"] not in formative],
        "reliability": [r for r in res["reliability"] if r["construct"] not in formative],
        "htmt": sub(res["htmt"]),
        "fornell_larcker": sub(res["fornell_larcker"]),
    }


def _number(blocks: list[Block]) -> list[Block]:
    """Beri nomor tabel, gambar, dan subbagian (3.1, 3.2, ...) secara berurutan."""
    table_no = 0
    figure_no = 0
    section = ""
    sub_no = 0
    for b in blocks:
        if isinstance(b, Table) and b.caption:
            table_no += 1
            b.caption = f"Tabel {table_no}. " + re.sub(r"^Tabel \d+\.\s*", "", b.caption)
        elif isinstance(b, Figure) and b.caption:
            figure_no += 1
            b.caption = f"Gambar {figure_no}. " + re.sub(r"^Gambar( \d+)?\.\s*", "", b.caption)
        elif isinstance(b, Heading):
            if b.level == 1:
                section = b.text.split(".", 1)[0]
                sub_no = 0
            else:
                sub_no += 1
                b.text = f"{section}.{sub_no} " + re.sub(r"^\d+\.\d+\s*", "", b.text)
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
                "Becker, J.-M., Klein, K., & Wetzels, M. (2012). Hierarchical latent variable "
                "models in PLS-SEM: Guidelines for using reflective-formative type models. Long "
                "Range Planning, 45(5–6), 359–394.",
                "Dijkstra, T. K., & Henseler, J. (2015). Consistent partial least squares path "
                "modeling. MIS Quarterly, 39(2), 297–316.",
                "Henseler, J., Ringle, C. M., & Sarstedt, M. (2015). A new criterion for assessing "
                "discriminant validity in variance-based structural equation modeling. Journal of "
                "the Academy of Marketing Science, 43(1), 115–135.",
                "Henseler, J., Ringle, C. M., & Sarstedt, M. (2016). Testing measurement "
                "invariance of composites using partial least squares. International Marketing "
                "Review, 33(3), 405–431.",
                "Henseler, J., Hubona, G., & Ray, P. A. (2016). Using PLS path modeling in new "
                "technology research: Updated guidelines. Industrial Management & Data Systems, "
                "116(1), 2–20.",
                "Henseler, J., Ringle, C. M., & Sinkovics, R. R. (2009). The use of partial least "
                "squares path modeling in international marketing. Advances in International "
                "Marketing, 20, 277–319.",
                "Kenny, D. A. (2018). Moderation. http://davidakenny.net/cm/moderation.htm",
                "Sarstedt, M., Hair, J. F., Cheah, J.-H., Becker, J.-M., & Ringle, C. M. (2019). "
                "How to specify, estimate, and validate higher-order constructs in PLS-SEM. "
                "Australasian Marketing Journal, 27(3), 197–211.",
                "Ringle, C. M., & Sarstedt, M. (2016). Gain more insight from your PLS-SEM "
                "results: The importance-performance map analysis. Industrial Management & Data "
                "Systems, 116(9), 1865–1886.",
                "Shmueli, G., Sarstedt, M., Hair, J. F., Cheah, J.-H., Ting, H., Vaithilingam, S., "
                "& Ringle, C. M. (2019). Predictive model assessment in PLS-SEM: Guidelines for "
                "using PLSpredict. European Journal of Marketing, 53(11), 2322–2347.",
                "Zhao, X., Lynch, J. G., & Chen, Q. (2010). Reconsidering Baron and Kenny: Myths "
                "and truths about mediation analysis. Journal of Consumer Research, 37(2), "
                "197–206.",
                "Ray, S., Danks, N. P., & Calero Valdez, A. (2022). seminr: Building and "
                "Estimating Structural Equation Models. R package.",
            ]
        ),
    ]


def _figure(png: bytes, boot: dict[str, Any] | None) -> Figure:
    with Image.open(io.BytesIO(png)) as im:
        w, h = im.size
    note = (
        "Angka di panah indikator = outer loading (merah bila < 0,708), atau outer weight "
        "untuk konstruk formatif (panah dari indikator ke konstruk); di panah antar "
        "konstruk = path coefficient"
        + (" dan nilai p dari bootstrapping" if boot else "")
        + "; di dalam elips = R²."
    )
    return Figure(png, w, h, caption="Gambar 1. Diagram model hasil estimasi", note=note)


def build_report(
    record: dict[str, Any],
    now: datetime | None = None,
    diagram_png: bytes | None = None,
    slope_pngs: list[bytes] | None = None,
    ipma_png: bytes | None = None,
) -> Report:
    res = record["result"]
    boot = record.get("bootstrap")
    now = now or datetime.now()
    blocks: list[Block] = []
    blocks += _summary(record)
    blocks += _model(res)
    if diagram_png:
        blocks.append(_figure(diagram_png, boot))
    refl = _only_reflective(_mask_hoc_pairs(res))
    if refl["constructs"]:
        blocks += _outer(refl, boot)
        blocks += _reliability(refl)
        blocks += _formative(res, boot)
        if len(refl["constructs"]) > 1:
            blocks += _discriminant(refl, boot)
    else:
        blocks.append(Heading("3. Evaluasi model pengukuran (outer model)"))
        blocks += _formative(res, boot)
    blocks += _inner(res, boot)
    blocks += _pooled(record)
    blocks += _f2_and_vif(res)
    blocks += _model_fit(res)
    blocks += _moderation(res, boot, slope_pngs)
    blocks += _mediation(res, boot)
    blocks += _prediction(record.get("predict"))
    blocks += _ipma(record.get("ipma"), ipma_png)
    blocks += _mga(record.get("mga"))
    blocks += _closing()
    _number(blocks)
    return Report(
        title="Laporan Analisis PLS-SEM",
        subtitle=f"Dibuat dengan SEMWEB pada {now.strftime('%d-%m-%Y %H:%M')}",
        blocks=blocks,
    )
