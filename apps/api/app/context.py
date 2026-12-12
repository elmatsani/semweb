"""Pengguna yang sedang dilayani, untuk membatasi akses data ke pemiliknya.

Middleware login mengisi ``current_user`` untuk setiap permintaan API. Pekerjaan
antrean (bootstrap, MGA) menjalankan ``acting_as`` dengan pemilik pekerjaan.
Tanpa pengguna (mis. tugas sistem seperti penghapusan otomatis), tidak ada pembatasan.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Actor:
    id: str
    role: str = "user"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


current_user: ContextVar[Actor | None] = ContextVar("current_user", default=None)


def actor() -> Actor | None:
    return current_user.get()


def owner_id() -> str | None:
    a = current_user.get()
    return a.id if a else None


def can_access(owner: str | None) -> bool:
    """Data milik pengguna lain tidak terlihat. Data lama tanpa pemilik hanya untuk admin."""
    a = current_user.get()
    if a is None:
        return True
    if owner is None:
        return a.is_admin
    return owner == a.id


@contextmanager
def acting_as(a: Actor | None) -> Iterator[None]:
    token = current_user.set(a)
    try:
        yield
    finally:
        current_user.reset(token)
