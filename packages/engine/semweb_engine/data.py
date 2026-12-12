"""Persiapan data: memilih kolom indikator, menangani nilai hilang, statistik deskriptif."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from .errors import DataError
from .model import ModelSpec

MissingMethod = Literal["mean", "casewise"]


@dataclass
class PreparedData:
    """Data indikator yang siap diestimasi (tanpa nilai hilang)."""

    frame: pd.DataFrame
    n_original: int
    missing_counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # Data indikator asli (sudah berupa angka, kode hilang -> NaN) sebelum penanganan nilai hilang;
    # dipakai untuk statistik deskriptif indikator.
    raw: pd.DataFrame | None = field(default=None, repr=False)

    @property
    def n(self) -> int:
        return len(self.frame)


def prepare_data(
    data: pd.DataFrame,
    spec: ModelSpec,
    missing: MissingMethod = "mean",
    missing_value: float | None = None,
) -> PreparedData:
    """Ambil kolom indikator model dari ``data`` dan tangani nilai hilang.

    * ``missing="mean"``: ganti nilai hilang dengan rata-rata kolom (bawaan seminr/SmartPLS).
    * ``missing="casewise"``: buang baris yang punya nilai hilang pada indikator model.
    * ``missing_value``: kode angka yang berarti hilang (mis. ``-99``), selain sel kosong.
    """
    cols = list(dict.fromkeys(spec.indicators))
    absent = [c for c in cols if c not in data.columns]
    if absent:
        raise DataError("Kolom tidak ditemukan di data: " + ", ".join(absent) + ".")

    frame = data[cols].copy()
    errors: list[str] = []
    for c in cols:
        converted = pd.to_numeric(frame[c], errors="coerce")
        bad = converted.isna() & frame[c].notna() & (frame[c].astype(str).str.strip() != "")
        if bad.any():
            sample = frame.loc[bad, c].astype(str).iloc[0]
            errors.append(f"Kolom '{c}' berisi nilai bukan angka (contoh: '{sample}').")
        frame[c] = converted.astype(float)
    if errors:
        raise DataError(errors)

    if missing_value is not None:
        frame = frame.mask(frame == missing_value)
    raw = frame.copy()

    n_original = len(frame)
    missing_counts = {c: int(v) for c, v in frame.isna().sum().items() if v > 0}
    warnings: list[str] = []

    if missing_counts:
        if missing == "mean":
            for c, k in missing_counts.items():
                share = k / n_original
                if share > 0.05:
                    warnings.append(
                        f"{share:.1%} data indikator '{c}' hilang. Penggantian dengan rata-rata "
                        "bisa mengurangi variasi data (aturan praktis Hair et al.: maks 5%)."
                    )
            frame = frame.fillna(frame.mean())
        elif missing == "casewise":
            frame = frame.dropna()
            dropped = n_original - len(frame)
            if dropped:
                warnings.append(f"{dropped} baris dengan nilai hilang dibuang.")
        else:
            raise DataError(f"Metode penanganan nilai hilang tidak dikenal: {missing}.")

    if frame.isna().any().any():
        empty = [c for c in cols if frame[c].isna().all()]
        raise DataError("Kolom tidak punya nilai sama sekali: " + ", ".join(empty) + ".")

    n = len(frame)
    if n < 3:
        raise DataError(f"Data terlalu sedikit untuk analisis ({n} baris).")

    sd = frame.std(ddof=1)
    flat = [c for c in cols if not np.isfinite(sd[c]) or sd[c] == 0]
    if flat:
        raise DataError(
            "Kolom tanpa variasi (semua nilainya sama) tidak bisa dianalisis: "
            + ", ".join(flat)
            + "."
        )

    frame = frame.reset_index(drop=True)
    return PreparedData(frame, n_original, missing_counts, warnings, raw)


def describe(data: pd.DataFrame) -> pd.DataFrame:
    """Statistik deskriptif per kolom numerik.

    Kolom: ``n`` (nilai terisi), ``missing``, ``mean``, ``sd`` (n-1), ``min``, ``median``,
    ``max``, ``skewness`` dan ``kurtosis`` (excess, estimator sampel yang sama dengan Excel/SPSS).
    Kolom yang tidak bisa diubah ke angka dilewati.
    """
    rows = {}
    for c in data.columns:
        s = pd.to_numeric(data[c], errors="coerce")
        if s.notna().sum() == 0:
            continue
        rows[c] = {
            "n": int(s.notna().sum()),
            "missing": int(s.isna().sum()),
            "mean": s.mean(),
            "sd": s.std(ddof=1),
            "min": s.min(),
            "median": s.median(),
            "max": s.max(),
            "skewness": s.skew(),
            "kurtosis": s.kurt(),
        }
    return pd.DataFrame.from_dict(rows, orient="index")
