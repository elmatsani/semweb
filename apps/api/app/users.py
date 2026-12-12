"""Akun pengguna: pembuatan, pencarian, dan pemindahan data lama ke admin pertama."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from sqlalchemy import func, select

from . import db
from .config import settings
from .errors import ApiError
from .security import MIN_PASSWORD, hash_password

log = logging.getLogger("semweb.users")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise ApiError(422, "email_tidak_valid", "Alamat email tidak valid.")
    return email


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ApiError(422, "sandi_terlalu_pendek", f"Kata sandi minimal {MIN_PASSWORD} karakter.")
    if len(password) > 256:
        raise ApiError(422, "sandi_terlalu_panjang", "Kata sandi terlalu panjang.")


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ApiError(422, "nama_kosong", "Nama tidak boleh kosong.")
    return name[:120]


def count() -> int:
    with db.engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(db.users)).scalar_one()


def get(user_id: str):
    with db.engine.connect() as conn:
        return conn.execute(select(db.users).where(db.users.c.id == user_id)).first()


def by_email(email: str):
    with db.engine.connect() as conn:
        return conn.execute(select(db.users).where(db.users.c.email == email)).first()


def create(
    email: str,
    name: str,
    password: str,
    role: str = "user",
    active: bool = True,
    institution: str | None = None,
):
    email = normalize_email(email)
    check_password(password)
    if by_email(email) is not None:
        raise ApiError(409, "email_terdaftar", "Email ini sudah terdaftar. Silakan masuk.")
    user_id = uuid.uuid4().hex
    with db.engine.begin() as conn:
        conn.execute(
            db.users.insert().values(
                id=user_id,
                email=email,
                name=clean_name(name),
                institution=(institution or "").strip()[:200] or None,
                password_hash=hash_password(password),
                role=role,
                active=active,
            )
        )
    return get(user_id)


def public(row) -> dict[str, Any]:
    return {
        "id": row.id,
        "email": row.email,
        "name": row.name,
        "institution": row.institution,
        "role": row.role,
        "active": row.active,
        "created_at": row.created_at.isoformat(),
        "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
    }


def first_admin_id() -> str | None:
    with db.engine.connect() as conn:
        row = conn.execute(
            select(db.users.c.id)
            .where(db.users.c.role == "admin")
            .order_by(db.users.c.created_at)
            .limit(1)
        ).first()
    return row.id if row else None


def assign_orphans(admin_id: str) -> int:
    """Berikan data lama (sebelum ada akun) kepada admin pertama. Tidak ada data yang dihapus."""
    moved = 0
    with db.engine.begin() as conn:
        for table in (db.projects, db.analyses, db.jobs):
            res = conn.execute(
                table.update().where(table.c.owner_id.is_(None)).values(owner_id=admin_id)
            )
            moved += res.rowcount or 0
    root = settings.data_dir
    if root.exists():
        for meta in root.glob("*/meta.json"):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if data.get("owner_id"):
                continue
            data["owner_id"] = admin_id
            meta.write_text(json.dumps(data), encoding="utf-8")
            moved += 1
    if moved:
        log.info("%d data lama dipindahkan ke admin %s", moved, admin_id)
    return moved


def bootstrap() -> None:
    """Saat API mulai: buat admin dari .env bila belum ada pengguna, lalu rapikan data lama."""
    if count() == 0 and settings.admin_email and settings.admin_password:
        row = create(settings.admin_email, "Administrator", settings.admin_password, role="admin")
        log.warning("Akun admin pertama dibuat: %s", row.email)
    admin = first_admin_id()
    if admin:
        assign_orphans(admin)
