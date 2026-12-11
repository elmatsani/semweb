"""Membaca file CSV unggahan pengguna.

Mendukung ekspor Excel versi Indonesia (pemisah titik koma, desimal koma),
encoding UTF-8 (dengan/tanpa BOM) dan Latin-1.
"""

from __future__ import annotations

import csv
import io
import re

import pandas as pd

from .errors import ApiError

_IDENTITY_NAME = re.compile(
    r"(^|[_\s.-])(nama|name|email|e-?mail|surel|nik|ktp|nip|telepon|telp|phone|hp|"
    r"whatsapp|wa|alamat|address)([_\s.-]|$)",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ApiError(
        422, "file_tidak_valid", "Encoding file tidak dikenali. Simpan ulang sebagai CSV UTF-8."
    )


def _sniff(text: str) -> str:
    sample = "\n".join(text.splitlines()[:50])
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def read_csv_bytes(raw: bytes, max_rows: int, max_columns: int) -> pd.DataFrame:
    if not raw.strip():
        raise ApiError(422, "file_tidak_valid", "File kosong.")
    text = _decode(raw)
    sep = _sniff(text)
    decimal = "," if sep == ";" else "."
    try:
        frame = pd.read_csv(io.StringIO(text), sep=sep, decimal=decimal, skipinitialspace=True)
    except (pd.errors.ParserError, ValueError) as exc:
        raise ApiError(422, "file_tidak_valid", f"File CSV tidak bisa dibaca: {exc}") from exc

    frame.columns = [str(c).strip() for c in frame.columns]
    problems = []
    if frame.shape[1] < 2:
        problems.append(
            "File hanya punya satu kolom. Periksa pemisah kolom (koma atau titik koma)."
        )
    if frame.shape[1] > max_columns:
        problems.append(f"Jumlah kolom ({frame.shape[1]}) melebihi batas {max_columns}.")
    if len(frame) > max_rows:
        problems.append(f"Jumlah baris ({len(frame)}) melebihi batas {max_rows}.")
    if len(frame) == 0:
        problems.append("File tidak berisi baris data.")
    dupes = sorted({c for c in frame.columns if list(frame.columns).count(c) > 1})
    if dupes or any(c.startswith("Unnamed:") for c in frame.columns):
        problems.append("Setiap kolom harus punya nama unik di baris pertama (header).")
    if problems:
        raise ApiError(422, "file_tidak_valid", problems)
    return frame


def profile_columns(frame: pd.DataFrame) -> list[dict]:
    out = []
    for c in frame.columns:
        s = frame[c]
        numeric = pd.to_numeric(s, errors="coerce")
        is_numeric = bool(numeric.notna().sum() == s.notna().sum() and s.notna().any())
        looks_identity = bool(_IDENTITY_NAME.search(c))
        if not looks_identity and s.dtype == object:
            sample = s.dropna().astype(str).head(50)
            looks_identity = bool(len(sample)) and sample.str.match(_EMAIL).mean() > 0.5
        out.append(
            {
                "name": c,
                "type": "numerik" if is_numeric else "teks",
                "missing": int(s.isna().sum()),
                "unique": int(s.nunique(dropna=True)),
                "valid_name": bool(re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", c)),
                "possible_identity": looks_identity,
            }
        )
    return out
