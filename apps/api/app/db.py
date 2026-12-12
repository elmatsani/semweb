"""Basis data SEMWEB: proyek dan hasil analisis.

Produksi memakai PostgreSQL (``SEMWEB_DATABASE_URL=postgresql+psycopg://...``).
Tanpa variabel itu, dipakai SQLite di ``SEMWEB_DATA_DIR`` (cukup untuk satu komputer
dan pengujian). Tabel dibuat otomatis saat aplikasi mulai.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine

from .config import settings

metadata = MetaData()


def now() -> datetime:
    return datetime.now(UTC)


projects = Table(
    "projects",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("name", String(200), nullable=False),
    # Dataset dan hasil terakhir; dataset yang dirujuk proyek tidak dihapus otomatis.
    Column("dataset_id", String(32), index=True),
    Column("analysis_id", String(32)),
    # Model, tata letak diagram, dan pengaturan analisis (JSON bebas dari frontend).
    Column("state", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now),
    Column("updated_at", DateTime(timezone=True), nullable=False, default=now, index=True),
)

analyses = Table(
    "analyses",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("dataset_id", String(32), index=True),
    Column("record", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now, index=True),
)

# Antrean bootstrapping: status dan progres tiap pekerjaan.
jobs = Table(
    "jobs",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("kind", String(20), nullable=False),
    # queued | running | done | failed | cancelled
    Column("status", String(12), nullable=False, index=True),
    Column("request", JSON, nullable=False),
    Column("done", Integer, nullable=False, default=0),
    Column("total", Integer, nullable=False),
    Column("cancel_requested", Boolean, nullable=False, default=False),
    Column("analysis_id", String(32)),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now, index=True),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
)


def _url() -> str:
    if settings.database_url:
        return settings.database_url
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{settings.data_dir / 'semweb.db'}"


def make_engine(url: str | None = None) -> Engine:
    url = url or _url()
    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(eng, "connect")
        def _pragma(conn, _):  # pragma: no cover - konfigurasi SQLite
            conn.execute("PRAGMA journal_mode=WAL")

        return eng
    return create_engine(url, pool_pre_ping=True)


engine = make_engine()


def init_db() -> None:
    metadata.create_all(engine)
