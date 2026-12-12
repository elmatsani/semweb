"""Konfigurasi API dari variabel lingkungan (awalan SEMWEB_)."""

from __future__ import annotations

import os
import secrets
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return value in ("1", "true", "ya", "yes") if value else default


def _secret_key(data_dir: Path) -> str:
    """Kunci penanda tangan sesi: dari env, atau dibuat sekali dan disimpan di data_dir.

    Disimpan agar pengguna tidak perlu masuk ulang setiap kali kontainer dijalankan ulang.
    """
    env = os.environ.get("SEMWEB_SECRET_KEY", "").strip()
    if env:
        return env
    path = data_dir / "secret_key"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(secrets.token_hex(32), encoding="utf-8")
            path.chmod(0o600)
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return secrets.token_hex(32)


def _int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    return int(value) if value else default


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get("SEMWEB_DATA_DIR", Path(tempfile.gettempdir()) / "semweb-data")
        )
    )
    max_upload_mb: int = field(default_factory=lambda: _int("SEMWEB_MAX_UPLOAD_MB", 20))
    max_rows: int = field(default_factory=lambda: _int("SEMWEB_MAX_ROWS", 50_000))
    max_columns: int = field(default_factory=lambda: _int("SEMWEB_MAX_COLUMNS", 500))
    # Batas bootstrap Fase 1 (tanpa antrean), lihat dokumen arsitektur.
    max_bootstrap: int = field(default_factory=lambda: _int("SEMWEB_MAX_BOOTSTRAP", 2000))
    max_bootstrap_rows: int = field(default_factory=lambda: _int("SEMWEB_MAX_BOOTSTRAP_ROWS", 2000))
    max_concurrent_bootstraps: int = field(
        default_factory=lambda: _int("SEMWEB_MAX_CONCURRENT_BOOTSTRAPS", 2)
    )
    bootstrap_workers: int = field(
        default_factory=lambda: _int("SEMWEB_BOOTSTRAP_WORKERS", os.cpu_count() or 1)
    )
    secret_key: str = ""
    session_hours: int = field(default_factory=lambda: _int("SEMWEB_SESSION_HOURS", 12))
    cookie_secure: bool = field(default_factory=lambda: _bool("SEMWEB_COOKIE_SECURE"))
    # Akun admin pertama dibuat otomatis saat API mulai bila belum ada pengguna sama sekali.
    admin_email: str = field(default_factory=lambda: os.environ.get("SEMWEB_ADMIN_EMAIL", ""))
    admin_password: str = field(default_factory=lambda: os.environ.get("SEMWEB_ADMIN_PASSWORD", ""))
    # Pendaftaran akun baru: open (siapa saja), approval (perlu disetujui admin), closed.
    registration: str = field(
        default_factory=lambda: (
            os.environ.get("SEMWEB_REGISTRATION", "open").strip().lower() or "open"
        )
    )
    # Alamat SEMWEB untuk tautan di email (mis. https://semweb.contoh.id). Kosong = dari browser.
    public_url: str = field(default_factory=lambda: os.environ.get("SEMWEB_PUBLIC_URL", ""))
    reset_minutes: int = field(default_factory=lambda: _int("SEMWEB_RESET_MINUTES", 60))
    # Email (SMTP) untuk tautan atur ulang kata sandi. Kosong = tautan ditulis ke log API.
    smtp_host: str = field(default_factory=lambda: os.environ.get("SEMWEB_SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: _int("SEMWEB_SMTP_PORT", 587))
    smtp_user: str = field(default_factory=lambda: os.environ.get("SEMWEB_SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("SEMWEB_SMTP_PASSWORD", ""))
    smtp_from: str = field(default_factory=lambda: os.environ.get("SEMWEB_SMTP_FROM", ""))
    # starttls (port 587), ssl (port 465), atau none.
    smtp_security: str = field(
        default_factory=lambda: os.environ.get("SEMWEB_SMTP_SECURITY", "starttls").strip().lower()
    )
    # Dataset yang tidak diakses lebih lama dari ini dihapus otomatis (0 = tidak pernah).
    retention_days: int = field(default_factory=lambda: _int("SEMWEB_RETENTION_DAYS", 30))
    # Kosong = SQLite di data_dir. Docker Compose memakai PostgreSQL.
    # Antrean bootstrap Celery. Kosong = antrean di dalam proses API (pengembangan/uji).
    redis_url: str = field(default_factory=lambda: os.environ.get("SEMWEB_REDIS_URL", ""))
    database_url: str = field(default_factory=lambda: os.environ.get("SEMWEB_DATABASE_URL", ""))
    # Draf narasi Laporan Model oleh AI: Claude (Anthropic) atau OpenAI. Tanpa kunci = mati.
    anthropic_api_key: str = field(
        default_factory=lambda: (
            os.environ.get("SEMWEB_ANTHROPIC_API_KEY", "").strip()
            or os.environ.get("ANTHROPIC_API_KEY", "").strip()
        )
    )
    openai_api_key: str = field(
        default_factory=lambda: (
            os.environ.get("SEMWEB_OPENAI_API_KEY", "").strip()
            or os.environ.get("OPENAI_API_KEY", "").strip()
        )
    )
    # auto (pilih dari kunci yang diisi), anthropic, atau openai.
    ai_provider: str = field(
        default_factory=lambda: os.environ.get("SEMWEB_AI_PROVIDER", "").strip().lower() or "auto"
    )
    # Kosong = model bawaan penyedia (lihat ai_draft.DEFAULT_MODELS).
    ai_model: str = field(default_factory=lambda: os.environ.get("SEMWEB_AI_MODEL", "").strip())
    # Khusus OpenAI: model utama (menggantikan SEMWEB_AI_MODEL) dan daftar model cadangan,
    # dipisah koma, yang dicoba berurutan bila model sebelumnya gagal.
    openai_model: str = field(
        default_factory=lambda: os.environ.get("SEMWEB_OPENAI_MODEL", "").strip()
    )
    openai_fallback_models: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            m.strip()
            for m in os.environ.get("SEMWEB_OPENAI_FALLBACK_MODEL", "").split(",")
            if m.strip()
        )
    )
    # low, medium, high, xhigh, max
    ai_effort: str = field(
        default_factory=lambda: os.environ.get("SEMWEB_AI_EFFORT", "").strip() or "medium"
    )

    def __post_init__(self) -> None:
        if not self.secret_key:
            object.__setattr__(self, "secret_key", _secret_key(self.data_dir))


settings = Settings()
