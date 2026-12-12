"""Manajemen pengguna untuk admin: daftar, tambah, ubah peran/status, tautan reset, hapus."""

from __future__ import annotations

import shutil
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import db, mailer, users
from ..auth import _base_url, create_reset_link
from ..config import settings
from ..context import actor
from ..errors import ApiError, not_found
from ..storage import _ID_RE

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _require_admin() -> str:
    a = actor()
    if a is None or not a.is_admin:
        raise ApiError(403, "khusus_admin", "Halaman ini hanya untuk admin.")
    return a.id


def _user(user_id: str):
    row = users.get(user_id) if _ID_RE.match(user_id) else None
    if row is None:
        raise not_found("Pengguna")
    return row


def _project_counts() -> dict[str, int]:
    with db.engine.connect() as conn:
        rows = conn.execute(
            select(db.projects.c.owner_id, func.count()).group_by(db.projects.c.owner_id)
        ).all()
    return {r[0]: r[1] for r in rows if r[0]}


def _active_admins(exclude: str | None = None) -> int:
    q = (
        select(func.count())
        .select_from(db.users)
        .where(db.users.c.role == "admin", db.users.c.active.is_(True))
    )
    if exclude:
        q = q.where(db.users.c.id != exclude)
    with db.engine.connect() as conn:
        return conn.execute(q).scalar_one()


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    role: str = Field(default="user", pattern="^(admin|user)$")
    institution: str | None = Field(default=None, max_length=200)


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    institution: str | None = Field(default=None, max_length=200)
    role: str | None = Field(default=None, pattern="^(admin|user)$")
    active: bool | None = None


@router.get("/summary")
def summary() -> dict[str, Any]:
    _require_admin()
    with db.engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(db.users)).scalar_one()
        active = conn.execute(
            select(func.count()).select_from(db.users).where(db.users.c.active.is_(True))
        ).scalar_one()
        admins = conn.execute(
            select(func.count()).select_from(db.users).where(db.users.c.role == "admin")
        ).scalar_one()
        projects = conn.execute(select(func.count()).select_from(db.projects)).scalar_one()
    return {
        "users": total,
        "active": active,
        "inactive": total - active,
        "admins": admins,
        "projects": projects,
        "registration": settings.registration,
        "email_enabled": mailer.enabled(),
    }


@router.get("/users")
def list_users() -> list[dict[str, Any]]:
    _require_admin()
    counts = _project_counts()
    with db.engine.connect() as conn:
        rows = conn.execute(select(db.users).order_by(db.users.c.created_at.desc())).all()
    return [{**users.public(r), "projects": counts.get(r.id, 0)} for r in rows]


@router.post("/users", status_code=201)
def create_user(req: UserCreate) -> dict[str, Any]:
    _require_admin()
    row = users.create(
        req.email, req.name, req.password, role=req.role, institution=req.institution
    )
    return {**users.public(row), "projects": 0}


@router.patch("/users/{user_id}")
def update_user(user_id: str, req: UserUpdate) -> dict[str, Any]:
    me = _require_admin()
    row = _user(user_id)
    values: dict[str, Any] = {}
    if req.name is not None:
        values["name"] = users.clean_name(req.name)
    if req.institution is not None:
        values["institution"] = req.institution.strip()[:200] or None
    losing_admin = (req.role == "user" and row.role == "admin") or (
        req.active is False and row.role == "admin"
    )
    if user_id == me and (losing_admin or req.active is False):
        raise ApiError(
            422,
            "tidak_bisa_diri_sendiri",
            "Anda tidak bisa menonaktifkan atau menurunkan akun sendiri.",
        )
    if losing_admin and _active_admins(exclude=user_id) == 0:
        raise ApiError(422, "admin_terakhir", "Harus ada setidaknya satu admin yang aktif.")
    if req.role is not None:
        values["role"] = req.role
    if req.active is not None:
        values["active"] = req.active
    if values:
        with db.engine.begin() as conn:
            conn.execute(db.users.update().where(db.users.c.id == user_id).values(**values))
    return {**users.public(_user(user_id)), "projects": _project_counts().get(user_id, 0)}


@router.post("/users/{user_id}/reset-link")
def reset_link(user_id: str, request: Request) -> dict[str, Any]:
    """Buat tautan atur ulang kata sandi untuk diberikan ke pengguna (dan kirim bila ada SMTP)."""
    _require_admin()
    row = _user(user_id)
    link = create_reset_link(row.id, _base_url(request))
    sent = mailer.enabled() and mailer.send(
        row.email,
        "Atur ulang kata sandi SEMWEB",
        f"Halo {row.name},\n\nAdmin SEMWEB membuat tautan untuk mengatur ulang kata sandi Anda.\n"
        f"Buka dalam {settings.reset_minutes} menit:\n\n{link}\n",
    )
    return {"link": link, "emailed": bool(sent), "expires_minutes": settings.reset_minutes}


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: str) -> None:
    """Hapus pengguna beserta semua proyek, dataset, dan hasil analisisnya."""
    me = _require_admin()
    row = _user(user_id)
    if user_id == me:
        raise ApiError(422, "tidak_bisa_diri_sendiri", "Anda tidak bisa menghapus akun sendiri.")
    if row.role == "admin" and row.active and _active_admins(exclude=user_id) == 0:
        raise ApiError(422, "admin_terakhir", "Harus ada setidaknya satu admin yang aktif.")
    with db.engine.begin() as conn:
        for table in (db.projects, db.analyses, db.jobs):
            conn.execute(table.delete().where(table.c.owner_id == user_id))
        conn.execute(db.password_resets.delete().where(db.password_resets.c.user_id == user_id))
        conn.execute(db.users.delete().where(db.users.c.id == user_id))
    _delete_datasets(user_id)


def _delete_datasets(user_id: str) -> None:
    import json

    root = settings.data_dir
    if not root.exists():
        return
    for meta in root.glob("*/meta.json"):
        try:
            owner = json.loads(meta.read_text(encoding="utf-8")).get("owner_id")
        except (OSError, ValueError):
            continue
        if owner == user_id:
            shutil.rmtree(meta.parent, ignore_errors=True)
