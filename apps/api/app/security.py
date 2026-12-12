"""Hash kata sandi (scrypt, pustaka standar) dan token sesi bertanda tangan HMAC."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time

from .config import settings

_N, _R, _P = 2**14, 8, 1
MIN_PASSWORD = 8


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    b64 = base64.b64encode
    return f"scrypt${_N}${_R}${_P}${b64(salt).decode()}${b64(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(dk)
        got = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, expected)


def _sign(payload: str) -> str:
    return hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _fingerprint(password_hash: str) -> str:
    # Sesi lama otomatis tidak berlaku setelah kata sandi diganti.
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def make_session(user_id: str, password_hash: str, now: float | None = None) -> str:
    expires = int((now or time.time()) + settings.session_hours * 3600)
    payload = f"{user_id}.{expires}"
    return f"{payload}.{_sign(payload + '.' + _fingerprint(password_hash))}"


def read_session(token: str | None, now: float | None = None) -> tuple[str, int, str] | None:
    """Pisahkan token menjadi (user_id, kedaluwarsa, tanda tangan) bila bentuknya benar."""
    if not token or token.count(".") != 2:
        return None
    user_id, expires, sig = token.split(".")
    if not expires.isdigit() or int(expires) <= (now or time.time()):
        return None
    return user_id, int(expires), sig


def session_matches(token_parts: tuple[str, int, str], password_hash: str) -> bool:
    user_id, expires, sig = token_parts
    expected = _sign(f"{user_id}.{expires}.{_fingerprint(password_hash)}")
    return hmac.compare_digest(sig, expected)


def new_reset_token() -> tuple[str, str]:
    """Token untuk tautan (dikirim ke pengguna) dan hash-nya (disimpan di basis data)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
