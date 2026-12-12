"""Draf narasi Laporan Model oleh AI (Claude API).

Yang dikirim ke AI hanya ringkasan hasil statistik (koefisien, p, R², kualitas pengukuran,
IPMA) beserta isian pengguna (identitas, nama konstruk, hipotesis, dan teks bagian lain).
Data mentah responden tidak pernah dikirim. Draf selalu perlu diperiksa peneliti.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import anthropic

from .config import settings
from .errors import ApiError
from .report.content import Block, Bullets, Heading, Numbered, Para, Table
from .report.model_report import (
    SECTIONS,
    _hypothesis_list,
    _hypothesis_table,
    _ipma_summary,
    _measurement,
    _mediation_summary,
    _pooled_r2,
    _r2_q2,
    _within_note,
)

log = logging.getLogger(__name__)

_SECTIONS = {s.key: s for s in SECTIONS}
_slots = threading.BoundedSemaphore(4)
_client: anthropic.Anthropic | None = None

SYSTEM = """Anda membantu peneliti BRIN menyusun Laporan Model berformat Panduan OR TKPEKM \
(Organisasi Riset Tata Kelola Pemerintahan, Ekonomi, dan Kesejahteraan Masyarakat). \
Model dalam laporan diuji dengan PLS-SEM di aplikasi SEMWEB.

Tulis dalam Bahasa Indonesia baku yang lugas, gaya laporan riset kebijakan: kalimat aktif, \
padat, tanpa basa-basi. Tulis hanya isi bagian yang diminta, tanpa judul bagian itu sendiri.

Aturan isi:
- Angka statistik hanya boleh diambil dari ringkasan hasil yang diberikan. Jangan mengarang \
angka, nama tempat, tanggal, jumlah responden, atau kutipan pustaka yang tidak ada di bahan.
- Bila sebuah fakta penting tidak tersedia di bahan, tulis penanda [Lengkapi: ...] yang \
menjelaskan apa yang perlu diisi peneliti.
- Rujukan pustaka hanya boleh berupa karya metodologi yang umum dan nyata (misalnya Hair et \
al., 2022 untuk PLS-SEM); selain itu beri penanda [Lengkapi: rujukan].
- Selaraskan istilah dengan nama konstruk dan hipotesis yang diberikan, dan dengan bagian lain \
yang sudah ditulis peneliti.
- Hipotesis yang tidak didukung dibahas jujur; jangan menyebutnya didukung.

Format keluaran (teks polos, bukan Markdown penuh): baris kosong memisahkan paragraf; baris \
berawalan "- " untuk butir; "1. " untuk daftar bernomor; "### " untuk subjudul; tabel ditulis \
sebagai baris berawalan "|" dengan baris pertama sebagai judul kolom. Jangan memakai huruf \
tebal, miring, atau tanda ** dan _."""


def enabled() -> bool:
    return bool(settings.anthropic_api_key)


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2)
    return _client


def _plain(blocks: list[Block]) -> str:
    out: list[str] = []
    for b in blocks:
        if isinstance(b, Heading):
            out.append(f"### {b.text}")
        elif isinstance(b, Para):
            out.append(b.text)
        elif isinstance(b, Bullets):
            out.extend(f"- {i}" for i in b.items)
        elif isinstance(b, Numbered):
            out.extend(f"{k}. {i}" for k, i in enumerate(b.items, 1))
        elif isinstance(b, Table):
            if b.caption:
                out.append(b.caption)
            out.append("| " + " | ".join(b.headers) + " |")
            out.extend("| " + " | ".join(str(c) for c in r) + " |" for r in b.rows)
            if b.note:
                out.append(b.note)
    return "\n".join(out)


def statistics_summary(record: dict[str, Any], info: dict[str, Any]) -> str:
    """Ringkasan hasil analisis (tanpa data mentah) untuk bahan AI."""
    res = record["result"]
    s = res["settings"]
    lines = [
        f"Metode: PLS-SEM, {res['n']} observasi, {len(res['constructs'])} konstruk, "
        f"{len(res['outer'])} indikator, {len(res['paths'])} jalur struktural"
        + (", Consistent PLS (PLSc)" if s.get("consistent") else "")
        + "."
    ]
    boot = record.get("bootstrap")
    if boot:
        lines.append(f"Bootstrapping: {boot['n_valid']} resampel valid.")
    note = _within_note(record)
    if note:
        lines.append(note)
    blocks: list[Block] = []
    blocks += _hypothesis_list(info, res)
    blocks += _measurement(res)
    blocks += _hypothesis_table(info, record)
    blocks += _r2_q2(record)
    blocks += _pooled_r2(record)
    blocks += _mediation_summary(record)
    blocks += _ipma_summary(record, None)
    return "\n".join(lines) + "\n\n" + _plain(blocks)


def _identity(info: dict[str, Any]) -> str:
    keys = [
        ("title", "Judul model"),
        ("program", "Kegiatan"),
        ("organization", "Organisasi riset"),
        ("institution", "Lembaga"),
        ("year", "Tahun"),
    ]
    rows = [f"{label}: {info.get(k)}" for k, label in keys if (info.get(k) or "").strip()]
    cons = [
        f"- {c['code']}: {c.get('name') or '(belum dinamai)'}"
        + (f" (lapis: {c['layer']})" if c.get("layer") else "")
        for c in info.get("constructs") or []
    ]
    if cons:
        rows.append("Konstruk:\n" + "\n".join(cons))
    return "\n".join(rows) or "(identitas belum diisi)"


def _other_sections(info: dict[str, Any], key: str, limit: int = 40_000) -> str:
    parts: list[str] = []
    used = 0
    for s in SECTIONS:
        text = ((info.get("sections") or {}).get(s.key) or "").strip()
        if s.key == key or not text:
            continue
        chunk = f"## {s.title or s.key}\n{text}"
        if used + len(chunk) > limit:
            break
        parts.append(chunk)
        used += len(chunk)
    return "\n\n".join(parts) or "(belum ada bagian lain yang ditulis)"


def build_prompt(
    record: dict[str, Any], info: dict[str, Any], key: str, instruction: str = ""
) -> str:
    section = _SECTIONS[key]
    current = ((info.get("sections") or {}).get(key) or "").strip()
    parts = [
        "<identitas>\n" + _identity(info) + "\n</identitas>",
        "<hasil_analisis>\n" + statistics_summary(record, info) + "\n</hasil_analisis>",
        "<bagian_lain>\n" + _other_sections(info, key) + "\n</bagian_lain>",
    ]
    if current:
        parts.append(
            "<draf_saat_ini>\n" + current + "\n</draf_saat_ini>\n"
            "Perbaiki dan lengkapi draf ini; pertahankan fakta yang ditulis peneliti."
        )
    task = (
        f"Tulis bagian '{section.title or section.key}' untuk Laporan Model ini.\n"
        f"Isi yang diharapkan: {section.hint}"
    )
    if instruction.strip():
        task += f"\nArahan tambahan dari peneliti: {instruction.strip()}"
    parts.append(task)
    return "\n\n".join(parts)


def draft_section(
    record: dict[str, Any], info: dict[str, Any], key: str, instruction: str = ""
) -> dict[str, Any]:
    if not enabled():
        raise ApiError(
            503,
            "ai_tidak_aktif",
            "Draf AI belum diaktifkan di server ini. Admin perlu mengisi SEMWEB_ANTHROPIC_API_KEY.",
        )
    if key not in _SECTIONS:
        raise ApiError(422, "bagian_tidak_dikenal", f"Bagian laporan tidak dikenal: {key}.")
    if not _slots.acquire(blocking=False):
        raise ApiError(429, "server_sibuk", "Sedang banyak permintaan draf AI. Coba lagi sebentar.")
    try:
        response = _get_client().beta.messages.create(
            model=settings.ai_model,
            max_tokens=16000,
            system=SYSTEM,
            thinking={"type": "adaptive"},
            output_config={"effort": settings.ai_effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": build_prompt(record, info, key, instruction)}],
        )
    except anthropic.AuthenticationError as exc:
        log.warning("Kunci API AI ditolak: %s", exc)
        raise ApiError(502, "ai_gagal", "Kunci API AI di server ditolak. Hubungi admin.") from exc
    except anthropic.RateLimitError as exc:
        raise ApiError(429, "ai_sibuk", "Layanan AI sedang sibuk. Coba lagi nanti.") from exc
    except anthropic.APIStatusError as exc:
        log.warning("Draf AI gagal (%s): %s", exc.status_code, exc.message)
        raise ApiError(502, "ai_gagal", "Layanan AI mengembalikan galat. Coba lagi.") from exc
    except anthropic.APIConnectionError as exc:
        raise ApiError(502, "ai_gagal", "Server SEMWEB tidak bisa menghubungi layanan AI.") from exc
    finally:
        _slots.release()

    if response.stop_reason == "refusal":
        raise ApiError(422, "ai_menolak", "AI tidak bersedia menulis bagian ini. Tulis manual.")
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise ApiError(502, "ai_gagal", "AI tidak menghasilkan teks. Coba lagi.")
    warnings = []
    if response.stop_reason == "max_tokens":
        warnings.append("Draf terpotong karena terlalu panjang; periksa bagian akhirnya.")
    return {"section": key, "text": text, "model": response.model, "warnings": warnings}
