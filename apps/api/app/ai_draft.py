"""Analisis AI untuk Laporan Lengkap SEM-PLS (Claude API atau OpenAI API).

Yang dikirim ke AI hanya hasil statistik agregat dari laporan SEMWEB (statistik deskriptif per
indikator, loading, reliabilitas, koefisien, p, R², dan seterusnya) beserta informasi
penelitian yang diisi pengguna. Data mentah responden tidak pernah dikirim. Hasil AI selalu
perlu diperiksa peneliti.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import anthropic

from .config import settings
from .errors import ApiError
from .report.content import Block, Bullets, Figure, Heading, Numbered, Para, Table
from .report.full_report import SECTIONS, sections_for, statistics_blocks, within_note

log = logging.getLogger(__name__)

_SECTIONS = {s.key: s for s in SECTIONS}
_slots = threading.BoundedSemaphore(6)
_client: anthropic.Anthropic | None = None
_openai_client = None

SYSTEM = """Anda adalah analis statistik yang membantu peneliti menyusun laporan lengkap \
hasil analisis PLS-SEM (SEM-PLS) dari aplikasi SEMWEB. Tugas Anda menulis satu bagian laporan: \
menganalisis dan menafsirkan hasil, bukan sekadar menyalin angka.

Tulis dalam Bahasa Indonesia baku yang lugas, gaya laporan ilmiah: kalimat aktif, padat, tanpa \
basa-basi. Tulis hanya isi bagian yang diminta, tanpa judul bagian itu sendiri.

Aturan isi:
- Angka statistik hanya boleh diambil dari hasil analisis yang diberikan; sebut angka kunci \
untuk mendukung tafsiran. Jangan mengarang angka, nama tempat, tanggal, jumlah responden, atau \
kutipan pustaka yang tidak ada di bahan.
- Tafsirkan dengan kriteria PLS-SEM yang lazim (Hair et al., 2022): loading ≥ 0,708, rho_C \
dan alpha 0,70–0,95, AVE ≥ 0,50, HTMT < 0,85/0,90, VIF < 3–5, f² 0,02/0,15/0,35, R² \
0,25/0,50/0,75, Q²predict > 0, p < 0,05.
- Kaitkan tafsiran dengan nama dan definisi konstruk, konteks, dan tujuan penelitian yang \
diberikan, serta dengan bagian lain yang sudah ditulis.
- Hipotesis yang tidak didukung dibahas jujur; jangan menyebutnya didukung.
- Bila fakta penting tidak tersedia di bahan, tulis penanda [Lengkapi: ...] yang menjelaskan apa \
yang perlu diisi peneliti.
- Rujukan pustaka hanya boleh berupa karya yang tercantum di daftar pustaka peneliti atau karya \
metodologi PLS-SEM yang umum dan nyata; selain itu beri penanda [Lengkapi: rujukan].

Format keluaran (teks polos, bukan Markdown penuh): baris kosong memisahkan paragraf; baris \
berawalan "- " untuk butir; "1. " untuk daftar bernomor; "### " untuk subjudul; tabel ditulis \
sebagai baris berawalan "|" dengan baris pertama sebagai judul kolom. Jangan memakai huruf \
tebal, miring, atau tanda ** dan _."""


DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openai": "gpt-6.3-astra"}


def provider() -> str | None:
    """Penyedia AI yang dipakai, atau None bila tidak ada kunci yang cocok.

    ``auto`` memilih dari kunci yang diisi. Kunci OpenAI (``sk-...`` tanpa ``sk-ant-``) yang
    tertulis di SEMWEB_ANTHROPIC_API_KEY tetap dikenali sebagai OpenAI.
    """
    choice = settings.ai_provider
    ant, oai = settings.anthropic_api_key, settings.openai_api_key
    if choice == "anthropic":
        return "anthropic" if ant else None
    if choice == "openai":
        return "openai" if (oai or _looks_openai(ant)) else None
    if ant and not _looks_openai(ant):
        return "anthropic"
    if oai or _looks_openai(ant):
        return "openai"
    return None


def _looks_openai(key: str) -> bool:
    return key.startswith("sk-") and not key.startswith("sk-ant-")


def _openai_key() -> str:
    return settings.openai_api_key or settings.anthropic_api_key


def model_name() -> str | None:
    p = provider()
    if p == "openai" and settings.openai_model:
        return settings.openai_model
    return (settings.ai_model or DEFAULT_MODELS[p]) if p else None


def openai_models() -> list[str]:
    """Model utama OpenAI lalu model cadangan, tanpa duplikat, sesuai urutan."""
    return [m for m in dict.fromkeys([model_name() or "", *settings.openai_fallback_models]) if m]


def enabled() -> bool:
    return provider() is not None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2)
    return _client


def _get_openai():
    global _openai_client
    if _openai_client is None:
        import openai

        _openai_client = openai.OpenAI(api_key=_openai_key(), max_retries=2)
    return _openai_client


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
        elif isinstance(b, Figure):
            continue
    return "\n".join(out)


_GROUP_TITLES = {
    "ringkasan_analisis": "Ringkasan dan spesifikasi model",
    "deskriptif": "Statistik deskriptif indikator",
    "pengukuran": "Evaluasi model pengukuran",
    "struktural": "Evaluasi model struktural dan uji hipotesis",
    "lanjutan": "Analisis lanjutan",
}
# Bagian analisis mendapat hasil kelompoknya secara utuh; bagian lain mendapat semuanya.
_FOCUS = {
    "analisis_deskriptif": "deskriptif",
    "analisis_pengukuran": "pengukuran",
    "analisis_struktural": "struktural",
    "analisis_lanjutan": "lanjutan",
}
_STATS_LIMIT = 90_000


def statistics_summary(record: dict[str, Any], info: dict[str, Any], key: str = "") -> str:
    """Hasil analisis (statistik agregat, tanpa data mentah) sebagai bahan AI."""
    groups = statistics_blocks(record, info)
    focus = _FOCUS.get(key)
    order = [focus] if focus else []
    order += ["ringkasan_analisis"] + [g for g in _GROUP_TITLES if g not in order]
    parts: list[str] = []
    note = within_note(record)
    if note:
        parts.append(note)
    used = 0
    for g in dict.fromkeys(order):
        text = _plain(groups.get(g) or [])
        if not text:
            continue
        chunk = f"## {_GROUP_TITLES[g]}\n{text}"
        if used + len(chunk) > _STATS_LIMIT:
            chunk = chunk[: max(0, _STATS_LIMIT - used)] + "\n[... dipotong]"
        parts.append(chunk)
        used += len(chunk)
        if used >= _STATS_LIMIT:
            break
    return "\n\n".join(parts)


def _research_info(info: dict[str, Any]) -> str:
    fields = [
        ("title", "Judul penelitian"),
        ("authors", "Peneliti"),
        ("institution", "Lembaga"),
        ("year", "Tahun"),
        ("background", "Latar belakang dan masalah"),
        ("objectives", "Tujuan dan pertanyaan penelitian"),
        ("data_description", "Data dan sampel"),
        ("indicator_labels", "Butir pernyataan indikator"),
        ("references", "Daftar pustaka peneliti"),
    ]
    rows = [
        f"{label}:\n{(info.get(k) or '').strip()}"
        for k, label in fields
        if (info.get(k) or "").strip()
    ]
    cons = [
        f"- {x['code']}: {x.get('name') or '(belum dinamai)'}"
        + (f" — {x['definition']}" if x.get("definition") else "")
        for x in info.get("constructs") or []
        if x.get("code")
    ]
    if cons:
        rows.append("Konstruk:\n" + "\n".join(cons))
    return "\n\n".join(rows) or "(informasi penelitian belum diisi)"


def _other_sections(info: dict[str, Any], key: str, limit: int = 40_000) -> str:
    parts: list[str] = []
    used = 0
    for s in SECTIONS:
        text = ((info.get("sections") or {}).get(s.key) or "").strip()
        if s.key == key or not text:
            continue
        chunk = f"## {s.title}\n{text}"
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
        "<informasi_penelitian>\n" + _research_info(info) + "\n</informasi_penelitian>",
        "<hasil_analisis>\n" + statistics_summary(record, info, key) + "\n</hasil_analisis>",
        "<bagian_lain>\n" + _other_sections(info, key) + "\n</bagian_lain>",
    ]
    if current:
        parts.append(
            "<draf_saat_ini>\n" + current + "\n</draf_saat_ini>\n"
            "Perbaiki dan lengkapi draf ini; pertahankan fakta yang ditulis peneliti."
        )
    task = (
        f"Tulis bagian '{section.title}' untuk Laporan Lengkap ini.\n"
        f"Isi yang diharapkan: {section.hint}"
    )
    notes = (info.get("ai_notes") or "").strip()
    if notes:
        task += f"\nArahan umum dari peneliti untuk seluruh laporan: {notes}"
    if instruction.strip():
        task += f"\nArahan tambahan untuk bagian ini: {instruction.strip()}"
    parts.append(task)
    return "\n\n".join(parts)


def draft_section(
    record: dict[str, Any], info: dict[str, Any], key: str, instruction: str = ""
) -> dict[str, Any]:
    if not enabled():
        raise ApiError(
            503,
            "ai_tidak_aktif",
            "Analisis AI belum diaktifkan di server ini. Admin perlu mengisi SEMWEB_OPENAI_API_KEY "
            "atau SEMWEB_ANTHROPIC_API_KEY.",
        )
    if key not in {s.key for s in sections_for(record)}:
        raise ApiError(422, "bagian_tidak_dikenal", f"Bagian laporan tidak dikenal: {key}.")
    if not _slots.acquire(timeout=120):
        raise ApiError(429, "server_sibuk", "Sedang banyak permintaan ke AI. Coba lagi sebentar.")
    prompt = build_prompt(record, info, key, instruction)
    try:
        if provider() == "openai":
            text, model, warnings = _call_openai(prompt)
        else:
            text, model, warnings = _call_anthropic(prompt)
    finally:
        _slots.release()
    if not text:
        raise ApiError(502, "ai_gagal", "AI tidak menghasilkan teks. Coba lagi.")
    return {"section": key, "text": text, "model": model, "warnings": warnings}


def _call_anthropic(prompt: str) -> tuple[str, str, list[str]]:
    try:
        response = _get_client().beta.messages.create(
            model=model_name(),
            max_tokens=16000,
            system=SYSTEM,
            thinking={"type": "adaptive"},
            output_config={"effort": settings.ai_effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError as exc:
        log.warning("Kunci API Anthropic ditolak: %s", exc)
        raise ApiError(502, "ai_gagal", "Kunci API AI di server ditolak. Hubungi admin.") from exc
    except anthropic.RateLimitError as exc:
        raise ApiError(429, "ai_sibuk", "Layanan AI sedang sibuk. Coba lagi nanti.") from exc
    except anthropic.APIStatusError as exc:
        log.warning("Draf AI gagal (%s): %s", exc.status_code, exc.message)
        raise ApiError(502, "ai_gagal", "Layanan AI mengembalikan galat. Coba lagi.") from exc
    except anthropic.APIConnectionError as exc:
        raise ApiError(502, "ai_gagal", "Server SEMWEB tidak bisa menghubungi layanan AI.") from exc
    if response.stop_reason == "refusal":
        raise ApiError(422, "ai_menolak", "AI tidak bersedia menulis bagian ini. Tulis manual.")
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    warnings = []
    if response.stop_reason == "max_tokens":
        warnings.append("Draf terpotong karena terlalu panjang; periksa bagian akhirnya.")
    return text, response.model, warnings


def _openai_once(client, params: dict[str, Any]):
    import openai

    try:
        return client.responses.create(**params)
    except openai.BadRequestError as exc:
        # Model tanpa penalaran menolak parameter reasoning: ulangi tanpa parameter itu.
        if "reasoning" not in params or "reasoning" not in str(exc).lower():
            raise
        return client.responses.create(**{k: v for k, v in params.items() if k != "reasoning"})


def _call_openai(prompt: str) -> tuple[str, str, list[str]]:
    """Panggil OpenAI; bila model gagal (tidak ada, kuota/sibuk, galat server), coba model
    cadangan berikutnya dari SEMWEB_OPENAI_FALLBACK_MODEL."""
    import openai

    client = _get_openai()
    models = openai_models()
    last: Exception | None = None
    for k, model in enumerate(models):
        params: dict[str, Any] = {
            "model": model,
            "instructions": SYSTEM,
            "input": prompt,
            "max_output_tokens": 16000,
            "store": False,
        }
        if settings.ai_effort:
            params["reasoning"] = {"effort": settings.ai_effort}
        try:
            response = _openai_once(client, params)
        except openai.AuthenticationError as exc:
            log.warning("Kunci API OpenAI ditolak: %s", exc)
            raise ApiError(
                502, "ai_gagal", "Kunci API AI di server ditolak. Hubungi admin."
            ) from exc
        except (openai.APIStatusError, openai.APIConnectionError) as exc:
            log.warning("Model OpenAI %s gagal: %s", model, exc)
            last = exc
            continue
        warnings = []
        if k > 0:
            warnings.append(f"Model utama gagal; draf ditulis dengan model cadangan {model}.")
        if getattr(response, "status", None) == "incomplete":
            warnings.append("Draf terpotong karena terlalu panjang; periksa bagian akhirnya.")
        return (response.output_text or "").strip(), response.model, warnings
    if isinstance(last, openai.RateLimitError):
        raise ApiError(
            429, "ai_sibuk", "Layanan AI sedang sibuk atau kuota habis. Coba lagi nanti."
        )
    if isinstance(last, openai.APIConnectionError):
        raise ApiError(502, "ai_gagal", "Server SEMWEB tidak bisa menghubungi layanan AI.")
    raise ApiError(
        502,
        "ai_gagal",
        "Layanan AI mengembalikan galat untuk semua model ("
        + ", ".join(models)
        + "). Periksa nama model di pengaturan server.",
    )
