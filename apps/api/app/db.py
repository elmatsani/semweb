"""Basis data SEMWEB: pengguna, proyek, dan hasil analisis.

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
    inspect,
    text,
)
from sqlalchemy.engine import Engine

from .config import settings

metadata = MetaData()


def now() -> datetime:
    return datetime.now(UTC)


users = Table(
    "users",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("email", String(254), nullable=False, unique=True),
    Column("name", String(120), nullable=False),
    Column("institution", String(200)),
    Column("password_hash", String(255), nullable=False),
    # admin | user
    Column("role", String(10), nullable=False, default="user"),
    # Akun nonaktif tidak bisa masuk (diblokir admin atau menunggu persetujuan).
    Column("active", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now),
    Column("last_login_at", DateTime(timezone=True)),
)

# Token atur ulang kata sandi; yang disimpan hanya hash SHA-256 dari token.
password_resets = Table(
    "password_resets",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("user_id", String(32), nullable=False, index=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now),
)

projects = Table(
    "projects",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("name", String(200), nullable=False),
    # Pemilik proyek (users.id). Kosong hanya untuk data lama sebelum ada akun.
    Column("owner_id", String(32), index=True),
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
    Column("owner_id", String(32), index=True),
    Column("record", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, default=now, index=True),
)

# Antrean bootstrapping: status dan progres tiap pekerjaan.
jobs = Table(
    "jobs",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("kind", String(20), nullable=False),
    Column("owner_id", String(32), index=True),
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


# Kolom yang ditambahkan setelah tabel pertama kali dibuat (tanpa Alembic).
_ADDED_COLUMNS = {
    "projects": ["owner_id"],
    "analyses": ["owner_id"],
    "jobs": ["owner_id"],
}


def _migrate(eng: Engine) -> None:
    """Tambahkan kolom baru ke tabel lama. Aman dijalankan berulang; tidak ada data yang dihapus."""
    insp = inspect(eng)
    with eng.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            if not insp.has_table(table):
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for col in cols:
                if col not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} VARCHAR(32)"))
                    conn.execute(
                        text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{col} ON {table} ({col})")
                    )


def init_db(eng: Engine | None = None) -> None:
    eng = eng or engine
    _migrate(eng)
    metadata.create_all(eng)
