"""Galat yang dilempar mesin. Pesan ditulis dalam bahasa Indonesia agar bisa
langsung ditampilkan ke pengguna."""

from __future__ import annotations


class SemwebError(Exception):
    """Galat dasar semweb_engine."""


class ModelError(SemwebError):
    """Spesifikasi model tidak valid. ``messages`` berisi semua masalah yang ditemukan."""

    def __init__(self, messages: list[str] | str):
        if isinstance(messages, str):
            messages = [messages]
        self.messages = list(messages)
        super().__init__("; ".join(self.messages))


class SyntaxModelError(ModelError):
    """Sintaks teks model tidak bisa dibaca."""


class DataError(SemwebError):
    """Data tidak cocok untuk analisis (kolom hilang, bukan angka, tanpa variasi, dsb.)."""

    def __init__(self, messages: list[str] | str):
        if isinstance(messages, str):
            messages = [messages]
        self.messages = list(messages)
        super().__init__("; ".join(self.messages))


class EstimationError(SemwebError):
    """Algoritma PLS gagal dihitung (mis. matriks singular)."""
