"""Konfigurasi API dari variabel lingkungan (awalan SEMWEB_)."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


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
    max_analyses_in_memory: int = field(default_factory=lambda: _int("SEMWEB_MAX_ANALYSES", 200))


settings = Settings()
