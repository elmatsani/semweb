"""Konfigurasi API dari variabel lingkungan (awalan SEMWEB_)."""

from __future__ import annotations

import os
import secrets
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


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
    # Login sederhana: kosong = tanpa login (hanya untuk komputer pribadi/jaringan tertutup).
    password: str = field(default_factory=lambda: os.environ.get("SEMWEB_PASSWORD", ""))
    secret_key: str = field(
        default_factory=lambda: os.environ.get("SEMWEB_SECRET_KEY", "") or secrets.token_hex(32)
    )
    session_hours: int = field(default_factory=lambda: _int("SEMWEB_SESSION_HOURS", 12))
    cookie_secure: bool = field(
        default_factory=lambda: (
            os.environ.get("SEMWEB_COOKIE_SECURE", "0").lower() in ("1", "true", "ya", "yes")
        )
    )
    # Dataset yang tidak diakses lebih lama dari ini dihapus otomatis (0 = tidak pernah).
    retention_days: int = field(default_factory=lambda: _int("SEMWEB_RETENTION_DAYS", 30))
    # Kosong = SQLite di data_dir. Docker Compose memakai PostgreSQL.
    # Antrean bootstrap Celery. Kosong = antrean di dalam proses API (pengembangan/uji).
    redis_url: str = field(default_factory=lambda: os.environ.get("SEMWEB_REDIS_URL", ""))
    database_url: str = field(default_factory=lambda: os.environ.get("SEMWEB_DATABASE_URL", ""))


settings = Settings()
