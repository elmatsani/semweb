"""Laporan Lengkap hasil SEM-PLS dengan analisis berbantuan AI.

Tabel dan angka disusun otomatis dari hasil analisis SEMWEB. Teks analisis tiap bagian
(pendahuluan, metode, analisis hasil, pembahasan, kesimpulan, dan seterusnya) ditulis AI dari
ringkasan hasil dan informasi penelitian yang diisi pengguna saat mengunggah data, lalu dapat
disunting pengguna sebelum diunduh.

Teks bagian memakai format ringan: baris kosong memisahkan paragraf, baris berawalan ``- ``
menjadi butir, ``1. `` menjadi daftar bernomor, ``### `` menjadi subjudul, dan baris
berawalan ``|`` menjadi tabel (baris pertama = judul kolom).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from . import content as c
from .content import (
    ALPHA,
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
    num,
    pval,
)


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    hint: str
    # Urutan penulisan AI: tahap 1 bahan dasar, tahap 2 memakai tahap 1, tahap 3 ringkasan.
    phase: int = 1


SECTIONS: list[Section] = [
    Section(
        "ringkasan",
        "Ringkasan Eksekutif",
        "Ringkasan 200–300 kata: tujuan, data, metode, temuan utama (hipotesis yang didukung "
        "dan tidak), serta implikasi utama.",
        3,
    ),
    Section(
        "pendahuluan",
        "Latar Belakang dan Tujuan",
        "Konteks dan masalah penelitian, pertanyaan penelitian, tujuan, dan manfaat, "
        "berdasarkan informasi penelitian yang diisi.",
    ),
    Section(
        "metode",
        "Metode Penelitian",
        "Desain penelitian, populasi dan sampel, pengumpulan data, instrumen, serta alasan "
        "dan prosedur PLS-SEM (evaluasi model pengukuran, model struktural, bootstrapping).",
    ),
    Section(
        "analisis_deskriptif",
        "Analisis Statistik Deskriptif",
        "Tafsiran statistik deskriptif indikator: tingkat rata-rata per konstruk, indikator "
        "tertinggi dan terendah, sebaran, dan catatan normalitas.",
    ),
    Section(
        "analisis_pengukuran",
        "Analisis Model Pengukuran",
        "Tafsiran reliabilitas indikator, reliabilitas konsistensi internal, validitas "
        "konvergen, dan validitas diskriminan; indikator atau konstruk yang bermasalah dan "
        "akibatnya.",
    ),
    Section(
        "analisis_struktural",
        "Analisis Model Struktural dan Uji Hipotesis",
        "Tafsiran kolinearitas, koefisien jalur, hasil uji tiap hipotesis, f², R², dan "
        "kecocokan model; urutkan pengaruh dari yang terkuat.",
    ),
    Section(
        "analisis_lanjutan",
        "Analisis Lanjutan",
        "Tafsiran hasil analisis tambahan yang tersedia (mediasi, moderasi, daya prediksi, "
        "IPMA, multigrup, perbandingan model gabungan).",
    ),
    Section(
        "pembahasan",
        "Pembahasan",
        "Makna temuan dikaitkan dengan konteks dan tujuan penelitian; jelaskan temuan yang "
        "sesuai dan tidak sesuai harapan; implikasi teoretis dan praktis.",
        2,
    ),
    Section("kesimpulan", "Kesimpulan", "Daftar bernomor yang menjawab tujuan penelitian.", 2),
    Section(
        "rekomendasi",
        "Rekomendasi",
        "Rekomendasi praktis atau kebijakan yang bersumber dari temuan, diurutkan menurut "
        "prioritas (gunakan hasil IPMA bila ada).",
        2,
    ),
    Section(
        "keterbatasan",
        "Keterbatasan dan Penelitian Lanjutan",
        "Keterbatasan data, sampel, dan metode, serta saran penelitian berikutnya.",
        2,
    ),
]
SECTION_KEYS = {s.key for s in SECTIONS}
_BY_KEY = {s.key: s for s in SECTIONS}


def has_advanced(record: dict[str, Any]) -> bool:
    res = record["result"]
    boot = record.get("bootstrap") or {}
    return bool(
        res.get("interactions")
        or boot.get("mediation")
        or record.get("predict")
        or record.get("ipma")
        or record.get("mga")
        or record.get("pooled")
    )


def sections_for(record: dict[str, Any] | None = None) -> list[Section]:
    """Bagian yang berlaku untuk sebuah analisis (analisis lanjutan hanya bila ada)."""
    out = list(SECTIONS)
    if record is not None:
        if not has_advanced(record):
            out = [s for s in out if s.key != "analisis_lanjutan"]
        if not record["result"].get("descriptives"):
            out = [s for s in out if s.key != "analisis_deskriptif"]
    return out


def template(record: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"sections": [asdict(s) for s in sections_for(record)]}


# ---------- teks berformat ringan -> blok ----------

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


def section_text(info: dict[str, Any], key: str) -> str:
    return ((info.get("sections") or {}).get(key) or "").strip()


def _ai_text(info: dict[str, Any], key: str) -> list[Block]:
    text = section_text(info, key)
    if text:
        return text_blocks(text)
    return [
        Para(
            "[Belum diisi: tekan “Susun laporan dengan AI” di SEMWEB atau tulis bagian ini.]",
            italic=True,
        )
    ]


# ---------- konstruk dan hipotesis ----------


def _names(info: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {
        x["code"]: {"name": x.get("name") or "", "definition": x.get("definition") or ""}
        for x in info.get("constructs") or []
        if x.get("code")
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


def within_note(record: dict[str, Any]) -> str | None:
    res = record["result"]
    col = (res.get("settings") or {}).get("center_by")
    if not col:
        return None
    text = (
        f"Model diestimasi di dalam kelompok '{col}' ({res.get('n_groups') or '–'} kelompok): "
        "setiap indikator dipusatkan pada rata-rata kelompoknya (setara efek tetap kelompok), "
        "sehingga koefisien mencerminkan hubungan di dalam kelompok"
    )
    if record.get("bootstrap"):
        text += f"; bootstrapping diambil terstratifikasi per {col}"
    return text + ". Hasilnya dibandingkan dengan model gabungan tanpa pemusatan."


def _construct_table(info: dict[str, Any], res: dict[str, Any]) -> list[Block]:
    names = _names(info)
    counts: dict[str, int] = {}
    for o in res["outer"]:
        counts[o["construct"]] = counts.get(o["construct"], 0) + 1
    skip = {i["name"] for i in res.get("interactions") or []}
    rows = [
        [
            code,
            names.get(code, {}).get("name") or "–",
            names.get(code, {}).get("definition") or "–",
            str(counts.get(code, 0)),
        ]
        for code in res["constructs"]
        if code not in skip
    ]
    return [
        Table(
            ["Kode", "Konstruk", "Definisi", "Indikator"],
            rows,
            caption="Konstruk dalam model penelitian",
            col_weights=[0.8, 1.8, 3.4, 0.9],
        )
    ]


# ---------- blok hasil dari laporan statistik SEMWEB ----------


def _sub(blocks: list[Block]) -> list[Block]:
    """Blok dari laporan statistik: judul bab dibuang, subjudul jadi tingkat 3 tanpa nomor."""
    out: list[Block] = []
    for b in blocks:
        if isinstance(b, Heading):
            if b.level == 1:
                continue
            out.append(Heading(re.sub(r"^\d+(\.\d+)*\.?\s+", "", b.text), 3))
        else:
            out.append(b)
    return out


def _measurement_blocks(record: dict[str, Any]) -> list[Block]:
    res = record["result"]
    boot = record.get("bootstrap")
    refl = c._only_reflective(c._mask_hoc_pairs(res))
    blocks: list[Block] = []
    if refl["constructs"]:
        blocks += c._outer(refl, boot)
        blocks += c._reliability(refl)
        blocks += c._formative(res, boot)
        if len(refl["constructs"]) > 1:
            blocks += c._discriminant(refl, boot)
    else:
        blocks += c._formative(res, boot)
    return _sub(blocks)


def _structural_blocks(info: dict[str, Any], record: dict[str, Any], diagram) -> list[Block]:
    res = record["result"]
    boot = record.get("bootstrap")
    blocks: list[Block] = []
    if diagram:
        blocks.append(c._figure(diagram, boot))
        blocks[-1].caption = "Diagram model hasil estimasi"
    note = within_note(record)
    if note:
        blocks.append(Para(note))
    blocks += _hypothesis_table(info, record)
    blocks += _sub(c._inner(res, boot) + c._f2_and_vif(res) + c._model_fit(res))
    return blocks


def _advanced_blocks(record: dict[str, Any], slope_pngs, ipma_png) -> list[Block]:
    res = record["result"]
    boot = record.get("bootstrap")
    return _sub(
        c._pooled(record)
        + c._moderation(res, boot, slope_pngs)
        + c._mediation(res, boot)
        + c._prediction(record.get("predict"))
        + c._ipma(record.get("ipma"), ipma_png)
        + c._mga(record.get("mga"))
    )


def statistics_blocks(record: dict[str, Any], info: dict[str, Any]) -> dict[str, list[Block]]:
    """Blok hasil per kelompok bahasan, tanpa gambar; dipakai juga sebagai bahan AI."""
    res = record["result"]
    return {
        "ringkasan_analisis": _sub(c._summary(record) + c._model(res)),
        "deskriptif": _sub(c._descriptives(res)),
        "pengukuran": _measurement_blocks(record),
        "struktural": _structural_blocks(info, record, None),
        "lanjutan": _advanced_blocks(record, None, None) if has_advanced(record) else [],
    }


# ---------- susunan laporan ----------


def _cover(info: dict[str, Any], now: datetime) -> list[Block]:
    title = (info.get("title") or "").strip() or "Laporan Analisis SEM-PLS"
    lines = [("LAPORAN LENGKAP ANALISIS SEM-PLS", "label"), (title, "title")]
    for key in ("authors", "institution"):
        v = (info.get(key) or "").strip()
        if v:
            lines.append((v.replace("\n", ", "), "normal"))
    lines.append(((info.get("year") or "").strip() or str(now.year), "normal"))
    return [Cover(lines), PageBreak()]


def _number(blocks: list[Block]) -> None:
    """Bab 1., subbab 1.1, tabel dan gambar bernomor urut. Judul tanpa nomor dibiarkan."""
    chapter = sub = tables = figures = 0
    for b in blocks:
        if isinstance(b, Heading) and b.level == 1 and re.match(r"^\d+\. ", b.text):
            chapter = int(b.text.split(".")[0])
            sub = 0
        elif isinstance(b, Heading) and b.level == 2 and chapter:
            sub += 1
            b.text = f"{chapter}.{sub} {b.text}"
        elif isinstance(b, Table) and b.caption:
            tables += 1
            b.caption = f"Tabel {tables}. " + re.sub(r"^Tabel \d+\.\s*", "", b.caption)
        elif isinstance(b, Figure) and b.caption:
            figures += 1
            b.caption = f"Gambar {figures}. " + re.sub(r"^Gambar( \d+)?\.\s*", "", b.caption)


def _references(info: dict[str, Any]) -> list[Block]:
    own = [
        re.sub(r"^\s*[-*•]\s+", "", line).strip()
        for line in (info.get("references") or "").splitlines()
        if line.strip()
    ]
    method = next(b for b in c._closing() if isinstance(b, Bullets)).items
    seen: set[str] = set()
    items = [x for x in own + method if not (x in seen or seen.add(x))]
    return [Heading("Daftar Pustaka", 1), Bullets(sorted(items, key=str.lower))]


def build_full_report(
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
    keys = {s.key for s in sections_for(record)}
    blocks: list[Block] = _cover(info, now)

    blocks += [Heading("Ringkasan Eksekutif", 1), *_ai_text(info, "ringkasan"), PageBreak()]

    blocks += [Heading("1. Pendahuluan", 1), Heading("Latar Belakang dan Tujuan", 2)]
    blocks += _ai_text(info, "pendahuluan")
    blocks += [Heading("Model Penelitian dan Hipotesis", 2)]
    blocks += _construct_table(info, res)
    blocks += _hypothesis_list(info, res)

    blocks += [Heading("2. Metode Penelitian", 1), Heading("Data dan Prosedur", 2)]
    blocks += _ai_text(info, "metode")
    blocks += [Heading("Pengaturan Analisis", 2)]
    blocks += _sub(c._summary(record))

    blocks += [Heading("3. Hasil dan Analisis", 1)]
    if "analisis_deskriptif" in keys:
        blocks += [Heading("Statistik Deskriptif", 2), *_sub(c._descriptives(res))]
        blocks += [Heading("Analisis", 3), *_ai_text(info, "analisis_deskriptif")]
    blocks += [Heading("Evaluasi Model Pengukuran", 2), *_measurement_blocks(record)]
    blocks += [Heading("Analisis", 3), *_ai_text(info, "analisis_pengukuran")]
    blocks += [Heading("Evaluasi Model Struktural dan Uji Hipotesis", 2)]
    blocks += _structural_blocks(info, record, diagram_png)
    blocks += [Heading("Analisis", 3), *_ai_text(info, "analisis_struktural")]
    if "analisis_lanjutan" in keys:
        blocks += [Heading("Analisis Lanjutan", 2), *_advanced_blocks(record, slope_pngs, ipma_png)]
        blocks += [Heading("Analisis", 3), *_ai_text(info, "analisis_lanjutan")]

    blocks += [Heading("4. Pembahasan", 1), *_ai_text(info, "pembahasan")]
    blocks += [Heading("5. Kesimpulan dan Rekomendasi", 1)]
    for key in ("kesimpulan", "rekomendasi", "keterbatasan"):
        blocks += [Heading(_BY_KEY[key].title, 2), *_ai_text(info, key)]

    blocks.append(PageBreak())
    blocks += _references(info)
    blocks.append(
        Para(
            "Angka dan tabel dihitung oleh SEMWEB (mesin PLS yang divalidasi terhadap paket R "
            "seminr) pada " + now.strftime("%d-%m-%Y %H:%M") + ". Teks analisis disusun dengan "
            "bantuan AI dari ringkasan hasil tersebut dan tetap perlu diperiksa peneliti.",
            italic=True,
        )
    )
    _number(blocks)
    title = (info.get("title") or "").strip() or "Laporan Analisis SEM-PLS"
    return Report(title=title, subtitle="Laporan Lengkap", blocks=blocks)
