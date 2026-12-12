"""Laporan Model berformat Panduan OR TKPEKM (BRIN) dari hasil analisis SEMWEB.

Bagian statistik (BAB III, tabel dimensi, tabel hipotesis, lampiran hasil lengkap) disusun
otomatis dari hasil analisis. Bagian narasi (pendahuluan, landasan, tata kelola, kesimpulan,
dan seterusnya) diisi pengguna; bagian yang masih kosong ditandai ``[Lengkapi: ...]`` agar
mudah dilengkapi di Word.

Teks narasi memakai format ringan: baris kosong memisahkan paragraf, baris berawalan ``- ``
menjadi butir, ``1. `` menjadi daftar bernomor, ``### `` menjadi subjudul, dan baris
berawalan ``|`` menjadi tabel (baris pertama = judul kolom).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .content import (
    ALPHA,
    AVE_MIN,
    HTMT_MAX,
    LOADING_MIN,
    REL_MIN,
    VIF_MAX,
    Block,
    Bullets,
    Cover,
    Figure,
    Heading,
    Numbered,
    PageBreak,
    Para,
    Report,
    Table,
    _figure,
    _q2_label,
    _r2_label,
    build_report,
    num,
    pval,
)


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    hint: str


# Urutan dan petunjuk isi tiap bagian narasi. Dipakai juga oleh formulir web dan draf AI.
FRONT = [
    Section(
        "kata_pengantar",
        "Kata Pengantar",
        "Pengantar singkat: keluaran kegiatan apa, sumber data, dan ucapan terima kasih.",
    ),
    Section(
        "abstrak",
        "Abstraksi",
        "Ringkasan 150–250 kata: masalah, data, metode, temuan utama model, dan implikasi.",
    ),
    Section("kata_kunci", "Kata kunci", "3–5 kata kunci, dipisahkan koma."),
]
CHAPTERS: list[tuple[str, list[Section]]] = [
    (
        "BAB I Pendahuluan",
        [
            Section(
                "latar_belakang",
                "A. Latar Belakang",
                "Konteks masalah, data pendukung, dan landasan kebijakan.",
            ),
            Section(
                "permasalahan",
                "B. Permasalahan Utama",
                "Daftar bernomor permasalahan yang dijawab model.",
            ),
            Section(
                "lingkup_tujuan",
                "C. Lingkup, Tujuan, dan Manfaat",
                "Jenis model, lingkup (lokasi, responden, waktu survei), tujuan, dan manfaat.",
            ),
        ],
    ),
    (
        "BAB II Landasan Konseptual",
        [
            Section(
                "landasan_teori",
                "A. Kerangka Teori, Empiris, dan Regulasi",
                "Teori yang dipakai, bukti empiris terdahulu, dan regulasi terkait.",
            ),
            Section(
                "kerangka_berpikir",
                "B. Kerangka Berpikir Penyusunan Model",
                "Logika hubungan antar dimensi dan alur penyusunan model. Tabel dimensi dan "
                "daftar hipotesis ditambahkan otomatis.",
            ),
        ],
    ),
    (
        "BAB III Struktur Model",
        [
            Section(
                "konstruksi_model",
                "A. Konstruksi Model",
                "Komponen model dan keputusan metodologis. Diagram model ditambahkan otomatis.",
            ),
            Section(
                "pembahasan_model",
                "B. Komponen Model",
                "Pembahasan hasil PLS-SEM. Kualitas pengukuran, tabel hipotesis, R², dan Q² "
                "ditambahkan otomatis di atas teks ini.",
            ),
            Section(
                "unsur_model",
                "C. Pendorong, Pendukung, Sistem Pendukung, Sumber Daya, dan Monev",
                "Unsur model beserta dasar empirisnya (boleh berupa tabel).",
            ),
            Section(
                "pemangku_kepentingan",
                "D. Relasi Pemangku Kepentingan",
                "Pihak-pihak yang terlibat dan perannya (boleh berupa tabel).",
            ),
        ],
    ),
    (
        "BAB IV Tata Kelola Operasional Model",
        [
            Section(
                "tata_kelola",
                "",
                "Sistem tata kelola, prinsip operasional, siklus/tahapan, paket intervensi, dan "
                "indikator pemantauan. Gunakan ### untuk subjudul A, B, C.",
            ),
        ],
    ),
    (
        "BAB V Kesimpulan dan Rekomendasi",
        [
            Section("kesimpulan", "A. Kesimpulan", "Daftar bernomor kesimpulan utama."),
            Section("rekomendasi", "B. Rekomendasi", "Rekomendasi per sasaran (boleh tabel)."),
            Section("keterbatasan", "C. Keterbatasan Model", "Keterbatasan data dan metode."),
            Section("langkah_lanjut", "D. Langkah ke Depan", "Rencana tindak lanjut."),
        ],
    ),
]
BACK = [
    Section(
        "ucapan_terima_kasih",
        "Ucapan Terima Kasih",
        "Pihak yang membantu, lembaga pemberi dana, dan nomor kontrak.",
    ),
    Section("daftar_pustaka", "Daftar Pustaka", "Satu rujukan per baris, diawali '- '."),
    Section(
        "lampiran",
        "Lampiran",
        "Bukti publikasi model, panduan penggunaan, dokumen pendukung, kontak.",
    ),
]
SECTIONS: list[Section] = FRONT + [s for _, ss in CHAPTERS for s in ss] + BACK
SECTION_KEYS = {s.key for s in SECTIONS}


def template() -> dict[str, Any]:
    """Daftar bagian untuk formulir web."""
    return {
        "front": [s.__dict__ for s in FRONT],
        "chapters": [{"title": t, "sections": [s.__dict__ for s in ss]} for t, ss in CHAPTERS],
        "back": [s.__dict__ for s in BACK],
    }


# ---------- teks narasi -> blok ----------

_BULLET = re.compile(r"^\s*[-*•]\s+")
_NUMBER = re.compile(r"^\s*\d+[.)]\s+")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}")


def _table_cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def text_blocks(text: str) -> list[Block]:
    """Ubah teks narasi berformat ringan menjadi blok laporan."""
    blocks: list[Block] = []
    kind: str | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal kind, buf
        if not buf:
            kind = None
            return
        if kind == "para":
            blocks.append(Para(" ".join(x.strip() for x in buf)))
        elif kind == "bullet":
            blocks.append(Bullets(list(buf)))
        elif kind == "number":
            blocks.append(Numbered(list(buf)))
        elif kind == "table":
            rows = [_table_cells(x) for x in buf if not _TABLE_SEP.match(x)]
            if rows:
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                head, body = rows[0], rows[1:]
                blocks.append(Table(head, body, col_weights=[1.0] * width))
        kind, buf = None, []

    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        if line.lstrip().startswith("#"):
            flush()
            blocks.append(Heading(line.lstrip("# ").strip(), 3))
            continue
        if line.lstrip().startswith("|"):
            new = "table"
            item = line
        elif _BULLET.match(line):
            new, item = "bullet", _BULLET.sub("", line)
        elif _NUMBER.match(line):
            new, item = "number", _NUMBER.sub("", line)
        else:
            # Baris lanjutan butir/daftar disambung ke butir sebelumnya.
            if kind in ("bullet", "number") and raw.startswith((" ", "\t")):
                buf[-1] += " " + line.strip()
                continue
            new, item = "para", line
        if new != kind:
            flush()
            kind = new
        buf.append(item.strip() if new != "table" else item)
    flush()
    return blocks


def _placeholder(section: Section) -> Para:
    return Para(f"[Lengkapi: {section.hint}]", italic=True)


def _section_text(info: dict[str, Any], section: Section) -> list[Block]:
    text = (info.get("sections") or {}).get(section.key, "")
    return text_blocks(text) if text and text.strip() else [_placeholder(section)]


# ---------- bagian otomatis dari hasil analisis ----------


def _names(info: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {
        c["code"]: {"name": c.get("name") or "", "layer": c.get("layer") or ""}
        for c in info.get("constructs") or []
        if c.get("code")
    }


def default_hypotheses(res: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"label": f"H{k}", "from": p["from"], "to": p["to"], "sign": "positif"}
        for k, p in enumerate(res["paths"], 1)
    ]


def _hypotheses(info: dict[str, Any], res: dict[str, Any]) -> list[dict[str, Any]]:
    known = {(p["from"], p["to"]) for p in res["paths"]}
    hyp = [h for h in info.get("hypotheses") or [] if (h.get("from"), h.get("to")) in known]
    return hyp or default_hypotheses(res)


def _dimension_table(info: dict[str, Any], res: dict[str, Any]) -> list[Block]:
    names = _names(info)
    counts: dict[str, int] = {}
    for o in res["outer"]:
        counts[o["construct"]] = counts.get(o["construct"], 0) + 1
    rows = [
        [
            c,
            names.get(c, {}).get("name") or "[Lengkapi]",
            names.get(c, {}).get("layer") or "",
            str(counts.get(c, 0)),
        ]
        for c in res["constructs"]
        if c not in {i["name"] for i in res.get("interactions") or []}
    ]
    return [
        Table(
            ["Kode", "Dimensi", "Lapis", "Indikator"],
            rows,
            caption="Dimensi model",
            col_weights=[0.8, 3.2, 1.8, 0.9],
        )
    ]


def _hypothesis_list(info: dict[str, Any], res: dict[str, Any]) -> list[Block]:
    names = _names(info)

    def label(code: str) -> str:
        n = names.get(code, {}).get("name")
        return f"{n} ({code})" if n else code

    items = []
    for h in _hypotheses(info, res):
        sign = h.get("sign") or "positif"
        verb = "berpengaruh negatif" if sign == "negatif" else "berpengaruh positif"
        items.append(f"{h['label']}: {label(h['from'])} {verb} terhadap {label(h['to'])}.")
    return [Para("Hipotesis yang diuji:"), Bullets(items)]


def _within_note(record: dict[str, Any]) -> str | None:
    res = record["result"]
    col = (res.get("settings") or {}).get("center_by")
    if not col:
        return None
    boot = record.get("bootstrap")
    text = (
        f"Model struktural diestimasi di dalam kelompok '{col}' ({res.get('n_groups') or '–'} "
        "kelompok): setiap indikator dipusatkan pada rata-rata kelompoknya, setara dengan efek "
        "tetap kelompok, sehingga koefisien mencerminkan hubungan di dalam kelompok"
    )
    if boot:
        text += (
            f"; signifikansi diuji dengan bootstrapping {boot['n_requested']:,} resampel".replace(
                ",", "."
            )
            + f" terstratifikasi per {col}"
        )
    text += ". Hasilnya dibandingkan dengan model gabungan tanpa pemusatan."
    return text


def _measurement(res: dict[str, Any]) -> list[Block]:
    formative = set(res.get("formative") or [])
    skip = formative | {i["name"] for i in res.get("interactions") or []}
    skip |= {h["name"] for h in res.get("higher_order") or []}
    loads = [
        o["loading"]
        for o in res["outer"]
        if o["construct"] not in skip and o["loading"] is not None
    ]
    rel = [r for r in res["reliability"] if r["construct"] not in skip]
    if not loads or not rel:
        return []
    rc = [r["rho_c"] for r in rel if r.get("rho_c") is not None]
    ave = [r["ave"] for r in rel if r.get("ave") is not None]
    refl = [r["construct"] for r in rel]
    htmt = res["htmt"]
    hv = [
        htmt["values"][i][j]
        for i, a in enumerate(htmt["rows"])
        for j, b in enumerate(htmt["cols"])
        if i > j and a in refl and b in refl and htmt["values"][i][j] is not None
    ]
    vif = [v["vif"] for v in res.get("inner_vif") or [] if v.get("vif") is not None]
    parts = [f"muatan (loading) {num(min(loads))}–{num(max(loads))}"]
    if rc:
        parts.append(f"composite reliability (rho_C) {num(min(rc))}–{num(max(rc))}")
    if ave:
        parts.append(f"AVE {num(min(ave))}–{num(max(ave))}")
    if hv:
        parts.append(f"HTMT maksimum {num(max(hv))}")
    if vif:
        parts.append(f"VIF inner maksimum {num(max(vif))}")
    ok = (
        min(loads) >= LOADING_MIN - 0.1
        and (not rc or min(rc) >= REL_MIN)
        and (not ave or min(ave) >= AVE_MIN)
        and (not hv or max(hv) < HTMT_MAX)
        and (not vif or max(vif) < VIF_MAX)
    )
    verdict = (
        "Kualitas pengukuran memadai"
        if ok
        else "Sebagian kriteria kualitas pengukuran belum terpenuhi (rincian di lampiran)"
    )
    blocks: list[Block] = [
        Para(
            f"{verdict}: {'; '.join(parts)}. Kriteria: loading ≥ 0,708 (0,40–0,708 dapat "
            "dipertahankan bila reliabilitas memadai), rho_C ≥ 0,70, AVE ≥ 0,50, HTMT < 0,90, "
            "dan VIF < 5 (Hair et al., 2022)."
        )
    ]
    by_c: dict[str, list[float]] = {}
    for o in res["outer"]:
        if o["construct"] in refl and o["loading"] is not None:
            by_c.setdefault(o["construct"], []).append(o["loading"])
    rows, flagged = [], set()
    for i, r in enumerate(rel):
        ls = by_c.get(r["construct"], [])
        rows.append(
            [
                r["construct"],
                str(len(ls)),
                f"{num(min(ls))}–{num(max(ls))}" if ls else "–",
                num(r.get("alpha")),
                num(r.get("rho_c")),
                num(r.get("ave")),
            ]
        )
        if r.get("rho_c") is not None and r["rho_c"] < REL_MIN:
            flagged.add((i, 4))
        if r.get("ave") is not None and r["ave"] < AVE_MIN:
            flagged.add((i, 5))
    blocks.append(
        Table(
            ["Konstruk", "Indikator", "Loading", "Cronbach's alpha", "rho_C", "AVE"],
            rows,
            caption="Kualitas model pengukuran",
            note="Sel bertanda * di bawah kriteria (rho_C ≥ 0,70; AVE ≥ 0,50).",
            flagged=flagged,
            col_weights=[1.2, 1, 1.5, 1.3, 1, 1],
        )
    )
    return blocks


def _stars(p: float | None) -> str:
    if p is None:
        return ""
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


def _status(coef: float | None, p: float | None, sign: str) -> str:
    if coef is None or p is None:
        return "–"
    if p >= ALPHA:
        return "Tidak didukung"
    expected = -1 if sign == "negatif" else 1
    return "Didukung" if coef * expected > 0 else "Tidak didukung (arah berlawanan)"


def _hypothesis_table(info: dict[str, Any], record: dict[str, Any]) -> list[Block]:
    res = record["result"]
    boot = record.get("bootstrap")
    pooled = record.get("pooled")
    within = bool((res.get("settings") or {}).get("center_by"))
    coef = {(p["from"], p["to"]): p["coefficient"] for p in res["paths"]}
    bp = {(p["from"], p["to"]): p for p in (boot or {}).get("paths", [])}
    pp = {(p["from"], p["to"]): p for p in (pooled or {}).get("paths", [])}
    beta = "β within" if within else "β"
    headers = ["H", "Jalur", beta, "t", "p", "Status"]
    if pooled:
        headers.append("β gabungan")
    rows, bold = [], set()
    for i, h in enumerate(_hypotheses(info, res)):
        key = (h["from"], h["to"])
        b = bp.get(key, {})
        row = [
            h["label"],
            f"{h['from']} → {h['to']}",
            num(coef.get(key)),
            num(b.get("t")) if b else "–",
            pval(b.get("p")) if b else "–",
            _status(coef.get(key), b.get("p"), h.get("sign") or "positif") if b else "–",
        ]
        if pooled:
            q = pp.get(key, {})
            row.append(num(q.get("coefficient")) + _stars(q.get("p")))
        if b and b.get("p") is not None and b["p"] < ALPHA:
            bold.add(i)
        rows.append(row)
    note = "Uji dua arah, signifikan bila p < 0,05 (baris tebal)."
    if not boot:
        note = (
            "Nilai t, p, dan status hipotesis memerlukan bootstrapping. Jalankan bootstrapping "
            "lalu buat ulang laporan ini."
        )
    if pooled:
        note += " β gabungan = model tanpa pemusatan per kelompok"
        note += "; * p < 0,05, ** p < 0,01, *** p < 0,001." if pooled.get("bootstrapped") else "."
    weights = [0.6, 1.6, 1, 0.8, 0.9, 1.7] + ([1.1] if pooled else [])
    return [
        Table(
            headers,
            rows,
            caption="Hasil uji hipotesis",
            note=note,
            bold_rows=bold,
            col_weights=weights,
        )
    ]


def _r2_q2(record: dict[str, Any]) -> list[Block]:
    res = record["result"]
    r2 = res.get("r_squared") or []
    if not r2:
        return []
    within = bool((res.get("settings") or {}).get("center_by"))
    text = f"R²{' within' if within else ''}: " + "; ".join(
        f"{x['construct']} {num(x['r2'], 2)} ({_r2_label(x['r2'])})" for x in r2
    )
    text += "."
    pred = record.get("predict")
    if pred and pred.get("q2"):
        text += " Q² blindfolding: " + "; ".join(
            f"{q['construct']} {num(q['q2'], 2)} ({_q2_label(q['q2'])})" for q in pred["q2"]
        )
        text += "."
        q2p = [it.get("q2_predict") for it in pred.get("items") or []]
        q2p = [v for v in q2p if v is not None]
        if q2p:
            positive = sum(v > 0 for v in q2p)
            text += (
                f" Q²predict positif pada {positive} dari {len(q2p)} indikator "
                f"(PLSpredict, {pred['k']} lipatan)."
            )
    return [Para(text)]


def _pooled_r2(record: dict[str, Any]) -> list[Block]:
    pooled = record.get("pooled")
    if not pooled or not pooled.get("r_squared"):
        return []
    return [
        Para(
            "R² model gabungan: "
            + "; ".join(f"{x['construct']} {num(x['r2'], 2)}" for x in pooled["r_squared"])
            + "."
        )
    ]


def _ipma_summary(record: dict[str, Any], ipma_png: bytes | None) -> list[Block]:
    ip = record.get("ipma")
    if not ip:
        return []
    rows = [
        [c["construct"], num(c["importance"]), num(c["performance"], 1)]
        for c in sorted(ip["constructs"], key=lambda c: -(c["importance"] or 0))
    ]
    blocks: list[Block] = [
        Para(
            f"Importance-performance map analysis (IPMA) untuk {ip['target']} (kinerja "
            f"{num(ip.get('target_performance'), 1)} dari 100) menunjukkan konstruk yang paling "
            "penting tetapi kinerjanya masih rendah sebagai prioritas perbaikan."
        ),
        Table(
            ["Konstruk", "Kepentingan (total effect)", "Kinerja (0–100)"],
            rows,
            caption=f"Kepentingan dan kinerja terhadap {ip['target']}",
            col_weights=[1.4, 1.6, 1.3],
        ),
    ]
    if ipma_png:
        f = _figure(ipma_png, None)
        f.caption = f"Peta kepentingan-kinerja {ip['target']}"
        f.note = None
        blocks.append(f)
    return blocks


def _mediation_summary(record: dict[str, Any]) -> list[Block]:
    boot = record.get("bootstrap")
    if not boot:
        return []
    sig = [m for m in boot.get("mediation") or [] if m.get("indirect_significant")]
    if not sig:
        return []
    items = [
        f"{m['from']} → {' → '.join(m['through'])} → {m['to']}: efek tidak langsung "
        f"{num(m['indirect'])} ({m['type_label']})."
        for m in sig
    ]
    return [
        Para("Efek tidak langsung yang signifikan (CI bootstrap tidak memuat nol):"),
        Bullets(items),
    ]


def _appendix(record: dict[str, Any], diagram_png, slope_pngs, ipma_png) -> list[Block]:
    """Laporan statistik lengkap SEMWEB sebagai lampiran, judulnya diturunkan satu tingkat."""
    full = build_report(record, diagram_png=diagram_png, slope_pngs=slope_pngs, ipma_png=ipma_png)
    out: list[Block] = []
    for b in full.blocks:
        if isinstance(b, Heading):
            out.append(Heading(b.text, min(b.level + 1, 3)))
        else:
            if isinstance(b, Table | Figure) and b.caption:
                b.caption = re.sub(r"^(Tabel|Gambar) (\d+)\.", r"\1 L.\2.", b.caption)
            out.append(b)
    return out


# ---------- susunan laporan ----------


def _cover(info: dict[str, Any]) -> list[Block]:
    def val(key: str, fallback: str) -> str:
        v = (info.get(key) or "").strip()
        return v or f"[Lengkapi: {fallback}]"

    lines = [
        ("LAPORAN MODEL", "label"),
        (val("title", "judul model"), "title"),
    ]
    if (info.get("program") or "").strip():
        lines.append((info["program"].strip(), "normal"))
    lines.append((val("organization", "organisasi riset"), "normal"))
    inst = (info.get("institution") or "").strip() or "Badan Riset dan Inovasi Nasional"
    year = (info.get("year") or "").strip()
    lines.append((f"{inst}, Tahun Anggaran {year}" if year else inst, "normal"))
    team = [m for m in info.get("team") or [] if any((m.get(k) or "").strip() for k in m)]
    rows = [
        [m.get("role") or "", m.get("name") or "[Lengkapi]", m.get("affiliation") or ""]
        for m in team
    ] or [["Ketua", "[Lengkapi]", "[Lengkapi]"], ["Anggota", "[Lengkapi]", "[Lengkapi]"]]
    return [
        Cover(lines),
        Heading("Tim Penyusun", 2),
        Table(
            ["Peran", "Nama", "Pusat Riset / Instansi / Lembaga"],
            rows,
            col_weights=[1, 2, 3],
        ),
        PageBreak(),
    ]


def _front(info: dict[str, Any]) -> list[Block]:
    blocks: list[Block] = [Heading(FRONT[0].title, 1), *_section_text(info, FRONT[0])]
    city = (info.get("city") or "").strip() or "[Lengkapi: kota]"
    date = (info.get("date") or "").strip() or "[Lengkapi: tanggal]"
    blocks.append(Para(f"{city}, {date} — Tim Penyusun"))
    blocks += [Heading(FRONT[1].title, 1), *_section_text(info, FRONT[1])]
    kw = ((info.get("sections") or {}).get("kata_kunci") or "").strip()
    blocks.append(Para(f"Kata kunci: {kw or '[Lengkapi]'}", italic=True))
    blocks.append(Heading("Daftar Isi", 1))
    blocks.append(
        Bullets(
            ["Halaman Judul, Kata Pengantar, Abstraksi"]
            + [t for t, _ in CHAPTERS]
            + ["Ucapan Terima Kasih, Daftar Pustaka, Lampiran"]
        )
    )
    blocks.append(PageBreak())
    return blocks


def _number_chapters(blocks: list[Block]) -> None:
    """Tabel dan gambar diberi nomor per bab (Tabel 3.1, Gambar 3.2, ...)."""
    chapter = 0
    tables = figures = 0
    for b in blocks:
        if isinstance(b, Heading) and b.level == 1:
            m = re.match(r"BAB ([IVX]+)\b", b.text)
            if m:
                chapter = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}.get(m.group(1), chapter)
                tables = figures = 0
            elif b.text.startswith("Lampiran"):
                chapter = -1
        elif chapter > 0 and isinstance(b, Table) and b.caption:
            tables += 1
            b.caption = f"Tabel {chapter}.{tables} {b.caption}"
        elif chapter > 0 and isinstance(b, Figure) and b.caption:
            figures += 1
            b.caption = f"Gambar {chapter}.{figures} {b.caption}"


def build_model_report(
    record: dict[str, Any],
    info: dict[str, Any] | None = None,
    now: datetime | None = None,
    diagram_png: bytes | None = None,
    slope_pngs: list[bytes] | None = None,
    ipma_png: bytes | None = None,
) -> Report:
    info = info or {}
    res = record["result"]
    now = now or datetime.now()
    blocks: list[Block] = []
    blocks += _cover(info)
    blocks += _front(info)

    for title, sections in CHAPTERS:
        blocks.append(Heading(title, 1))
        for s in sections:
            if s.title:
                blocks.append(Heading(s.title, 2))
            if s.key == "pembahasan_model":
                note = _within_note(record)
                if note:
                    blocks.append(Para(note))
                blocks += _measurement(res)
                blocks += _hypothesis_table(info, record)
                blocks += _r2_q2(record)
                blocks += _pooled_r2(record)
                blocks += _mediation_summary(record)
                blocks += _ipma_summary(record, ipma_png)
                text = (info.get("sections") or {}).get(s.key, "")
                if text and text.strip():
                    blocks += text_blocks(text)
                else:
                    blocks.append(
                        Para("[Lengkapi: pembahasan dan makna temuan di atas.]", italic=True)
                    )
                continue
            blocks += _section_text(info, s)
            if s.key == "kerangka_berpikir":
                blocks += _dimension_table(info, res)
                blocks += _hypothesis_list(info, res)
            if s.key == "konstruksi_model" and diagram_png:
                f = _figure(diagram_png, record.get("bootstrap"))
                f.caption = "Model struktural hasil estimasi SEMWEB"
                blocks.append(f)
        if title.startswith("BAB V"):
            blocks.append(PageBreak())

    for s in BACK:
        blocks.append(Heading(s.title, 1))
        blocks += _section_text(info, s)
    if info.get("include_appendix", True):
        blocks.append(Heading("Lampiran Hasil Analisis SEMWEB", 1))
        blocks.append(
            Para(
                "Hasil lengkap analisis PLS-SEM yang mendasari BAB III, dibuat otomatis oleh "
                f"SEMWEB pada {now.strftime('%d-%m-%Y %H:%M')}."
            )
        )
        blocks += _appendix(record, diagram_png, slope_pngs, ipma_png)

    _number_chapters(blocks)
    title = (info.get("title") or "").strip() or "Laporan Model"
    return Report(title=title, subtitle="Laporan Model", blocks=blocks)
