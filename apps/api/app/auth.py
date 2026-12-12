"""Akun pengguna: daftar, masuk, keluar, lupa/atur ulang kata sandi, dan profil.

Sesi disimpan di cookie bertanda tangan HMAC yang berlaku ``SEMWEB_SESSION_HOURS`` jam.
Setiap permintaan API (kecuali /api/health dan /api/auth/*) harus membawa sesi yang sah;
pengguna yang sedang dilayani dicatat di ``context.current_user`` sehingga setiap
pengguna hanya melihat proyek, dataset, dan hasil miliknya sendiri.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import db, mailer, users
from .config import settings
from .context import Actor, acting_as
from .errors import ApiError
from .security import (
    hash_password,
    hash_token,
    make_session,
    new_reset_token,
    read_session,
    session_matches,
    verify_password,
)

log = logging.getLogger("semweb.auth")

COOKIE = "semweb_session"
PUBLIC_PATHS = ("/api/health", "/api/auth/")
MAX_FAILURES = 10
FAILURE_WINDOW_S = 15 * 60

router = APIRouter(prefix="/api/auth", tags=["akun"])
_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def session_user(request: Request):
    """Pengguna aktif dari cookie sesi, atau None."""
    parts = read_session(request.cookies.get(COOKIE))
    if parts is None:
        return None
    row = users.get(parts[0])
    if row is None or not row.active or not session_matches(parts, row.password_hash):
        return None
    return row


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        {"error": {"code": "perlu_login", "messages": ["Silakan masuk terlebih dahulu."]}},
        status_code=401,
    )


async def middleware(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or path.startswith(PUBLIC_PATHS):
        return await call_next(request)
    row = session_user(request)
    if row is None:
        return _unauthorized()
    with acting_as(Actor(row.id, row.role)):
        return await call_next(request)


def require_user(request: Request):
    row = session_user(request)
    if row is None:
        raise ApiError(401, "perlu_login", "Silakan masuk terlebih dahulu.")
    return row


# ---- Pembatas percobaan (per alamat IP) ----
def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


def _check_rate(request: Request, now: float) -> None:
    ip = _client(request)
    with _lock:
        q = _failures[ip]
        while q and q[0] < now - FAILURE_WINDOW_S:
            q.popleft()
        if len(q) >= MAX_FAILURES:
            raise ApiError(
                429,
                "terlalu_banyak_percobaan",
                "Terlalu banyak percobaan. Coba lagi 15 menit lagi.",
            )


def _record_failure(request: Request, now: float) -> None:
    with _lock:
        _failures[_client(request)].append(now)


def _set_session(response: Response, row) -> None:
    response.set_cookie(
        COOKIE,
        make_session(row.id, row.password_hash),
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def _status(row) -> dict:
    return {
        "authenticated": row is not None,
        "user": users.public(row) if row is not None else None,
        "setup_required": users.count() == 0,
        "registration": settings.registration,
        "email_enabled": mailer.enabled(),
    }


# ---- Endpoint ----
class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    institution: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class ForgotRequest(BaseModel):
    email: str = Field(max_length=254)


class ResetRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=256)


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    institution: str | None = Field(default=None, max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


@router.get("/status")
def status(request: Request) -> dict:
    return _status(session_user(request))


@router.post("/register", status_code=201)
def register(req: RegisterRequest, request: Request, response: Response) -> dict:
    """Daftar akun baru. Pengguna pertama otomatis menjadi admin."""
    first = users.count() == 0
    if not first and settings.registration == "closed":
        raise ApiError(
            403, "pendaftaran_ditutup", "Pendaftaran akun ditutup. Hubungi admin SEMWEB."
        )
    _check_rate(request, time.time())
    approval = not first and settings.registration == "approval"
    row = users.create(
        req.email,
        req.name,
        req.password,
        role="admin" if first else "user",
        active=not approval,
        institution=req.institution,
    )
    if first:
        users.assign_orphans(row.id)
    if approval:
        return {**_status(None), "pending_approval": True}
    with db.engine.begin() as conn:
        conn.execute(
            db.users.update().where(db.users.c.id == row.id).values(last_login_at=db.now())
        )
    row = users.get(row.id)
    _set_session(response, row)
    return _status(row)


@router.post("/login")
def login(req: LoginRequest, request: Request, response: Response) -> dict:
    now = time.time()
    _check_rate(request, now)
    row = users.by_email(req.email.strip().lower())
    if row is None or not verify_password(req.password, row.password_hash):
        _record_failure(request, now)
        raise ApiError(401, "login_gagal", "Email atau kata sandi salah.")
    if not row.active:
        raise ApiError(
            403,
            "akun_nonaktif",
            "Akun Anda belum aktif atau sedang dinonaktifkan. Hubungi admin SEMWEB.",
        )
    with db.engine.begin() as conn:
        conn.execute(
            db.users.update().where(db.users.c.id == row.id).values(last_login_at=db.now())
        )
    _set_session(response, row)
    return _status(users.get(row.id))


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/")
    return _status(None)


def _base_url(request: Request) -> str:
    if settings.public_url:
        return settings.public_url.rstrip("/")
    origin = request.headers.get("origin")
    if origin:
        return origin.rstrip("/")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{proto}://{request.headers.get('host', request.url.netloc)}"


def create_reset_link(user_id: str, base_url: str) -> str:
    token, digest = new_reset_token()
    with db.engine.begin() as conn:
        conn.execute(
            db.password_resets.insert().values(
                token_hash=digest,
                user_id=user_id,
                expires_at=db.now() + timedelta(minutes=settings.reset_minutes),
            )
        )
    return f"{base_url}/reset-password?token={token}"


@router.post("/forgot")
def forgot(req: ForgotRequest, request: Request) -> dict:
    """Kirim tautan atur ulang kata sandi. Balasan sama, terdaftar atau tidak."""
    now = time.time()
    _check_rate(request, now)
    _record_failure(request, now)  # dihitung agar tidak bisa dipakai untuk membanjiri email
    try:
        email = users.normalize_email(req.email)
    except ApiError:
        email = ""
    row = users.by_email(email) if email else None
    if row is not None and row.active:
        link = create_reset_link(row.id, _base_url(request))
        body = (
            f"Halo {row.name},\n\n"
            "Kami menerima permintaan untuk mengatur ulang kata sandi akun SEMWEB Anda.\n"
            f"Buka tautan berikut dalam {settings.reset_minutes} menit:\n\n{link}\n\n"
            "Abaikan email ini bila Anda tidak memintanya; kata sandi Anda tidak berubah.\n"
        )
        if not mailer.send(row.email, "Atur ulang kata sandi SEMWEB", body):
            log.warning("Tautan atur ulang kata sandi untuk %s: %s", row.email, link)
    return {"ok": True, "email_enabled": mailer.enabled()}


@router.post("/reset")
def reset(req: ResetRequest, request: Request, response: Response) -> dict:
    users.check_password(req.password)
    digest = hash_token(req.token)
    with db.engine.connect() as conn:
        tok = conn.execute(
            select(db.password_resets).where(db.password_resets.c.token_hash == digest)
        ).first()
    expired = tok is None or tok.used_at is not None or _aware(tok.expires_at) < db.now()
    if expired:
        _record_failure(request, time.time())
        raise ApiError(
            400,
            "tautan_tidak_berlaku",
            "Tautan atur ulang sudah tidak berlaku. Silakan minta tautan baru.",
        )
    with db.engine.begin() as conn:
        conn.execute(
            db.users.update()
            .where(db.users.c.id == tok.user_id)
            .values(password_hash=hash_password(req.password))
        )
        # Semua tautan lain milik pengguna ini ikut dibatalkan.
        conn.execute(
            db.password_resets.update()
            .where(
                db.password_resets.c.user_id == tok.user_id, db.password_resets.c.used_at.is_(None)
            )
            .values(used_at=db.now())
        )
    row = users.get(tok.user_id)
    if row is None or not row.active:
        return _status(None)
    _set_session(response, row)
    return _status(row)


def _aware(dt):
    # SQLite mengembalikan waktu tanpa zona; semua waktu disimpan dalam UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=db.now().tzinfo)


@router.get("/me")
def me(request: Request) -> dict:
    return users.public(require_user(request))


@router.put("/me")
def update_me(req: ProfileUpdate, request: Request) -> dict:
    row = require_user(request)
    values: dict = {}
    if req.name is not None:
        values["name"] = users.clean_name(req.name)
    if req.institution is not None:
        values["institution"] = req.institution.strip()[:200] or None
    if values:
        with db.engine.begin() as conn:
            conn.execute(db.users.update().where(db.users.c.id == row.id).values(**values))
    return users.public(users.get(row.id))


@router.post("/password")
def change_password(req: PasswordChange, request: Request, response: Response) -> dict:
    row = require_user(request)
    if not verify_password(req.current_password, row.password_hash):
        _record_failure(request, time.time())
        raise ApiError(400, "sandi_lama_salah", "Kata sandi saat ini salah.")
    users.check_password(req.new_password)
    with db.engine.begin() as conn:
        conn.execute(
            db.users.update()
            .where(db.users.c.id == row.id)
            .values(password_hash=hash_password(req.new_password))
        )
    row = users.get(row.id)
    _set_session(response, row)  # sesi di perangkat lain otomatis berakhir
    return users.public(row)
