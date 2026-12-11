"""Login sederhana dengan satu kata sandi bersama (SEMWEB_PASSWORD).

Cocok untuk uji coba di server lokal atau VPS pribadi. Bila kata sandi kosong,
semua endpoint terbuka. Sesi disimpan di cookie bertanda tangan HMAC (tanpa
basis data) yang berlaku ``SEMWEB_SESSION_HOURS`` jam.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import settings
from .errors import ApiError

COOKIE = "semweb_session"
PUBLIC_PATHS = ("/api/health", "/api/auth/")
MAX_FAILURES = 10
FAILURE_WINDOW_S = 15 * 60

router = APIRouter(prefix="/api/auth", tags=["login"])
_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def required() -> bool:
    return bool(settings.password)


def _sign(payload: str) -> str:
    return hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_token(now: float | None = None) -> str:
    expires = int((now or time.time()) + settings.session_hours * 3600)
    return f"{expires}.{_sign(str(expires))}"


def valid_token(token: str | None, now: float | None = None) -> bool:
    if not token or "." not in token:
        return False
    expires, sig = token.split(".", 1)
    if not expires.isdigit() or not hmac.compare_digest(sig, _sign(expires)):
        return False
    return int(expires) > (now or time.time())


def is_authenticated(request: Request) -> bool:
    return not required() or valid_token(request.cookies.get(COOKIE))


async def middleware(request: Request, call_next):
    path = request.url.path
    if (
        required()
        and path.startswith("/api/")
        and not path.startswith(PUBLIC_PATHS)
        and not valid_token(request.cookies.get(COOKIE))
    ):
        return JSONResponse(
            {"error": {"code": "perlu_login", "messages": ["Silakan masuk terlebih dahulu."]}},
            status_code=401,
        )
    return await call_next(request)


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


def _too_many(ip: str, now: float) -> bool:
    with _lock:
        q = _failures[ip]
        while q and q[0] < now - FAILURE_WINDOW_S:
            q.popleft()
        return len(q) >= MAX_FAILURES


def _record_failure(ip: str, now: float) -> None:
    with _lock:
        _failures[ip].append(now)


class LoginRequest(BaseModel):
    password: str


@router.get("/status")
def status(request: Request) -> dict[str, bool]:
    return {"required": required(), "authenticated": is_authenticated(request)}


@router.post("/login")
def login(req: LoginRequest, request: Request, response: Response) -> dict[str, bool]:
    if not required():
        return {"required": False, "authenticated": True}
    ip, now = _client(request), time.time()
    if _too_many(ip, now):
        raise ApiError(
            429,
            "terlalu_banyak_percobaan",
            "Terlalu banyak percobaan masuk. Coba lagi 15 menit lagi.",
        )
    if not hmac.compare_digest(req.password.encode(), settings.password.encode()):
        _record_failure(ip, now)
        raise ApiError(401, "kata_sandi_salah", "Kata sandi salah.")
    response.set_cookie(
        COOKIE,
        make_token(now),
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return {"required": True, "authenticated": True}


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(COOKIE, path="/")
    return {"required": required(), "authenticated": not required()}
