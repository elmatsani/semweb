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
    # Pemusatan per kelompok (analisis "within", setara efek tetap kelompok): nama kolom
    # kelompok dan label kelompok tiap baris ``frame``. Dipakai juga untuk bootstrap
    # terstratifikasi.
    center_by: str | None = None
    groups: np.ndarray | None = field(default=None, repr=False)

    @property
    def n(self) -> int:
        return len(self.frame)


def group_labels(values: pd.Series) -> pd.Series:
    """Label kelompok sebagai teks; angka bulat ditulis tanpa ``.0``."""

    def fmt(v: object) -> str:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).strip()

    return values.map(fmt)


def prepare_data(
    data: pd.DataFrame,
    spec: ModelSpec,
    missing: MissingMethod = "mean",
    missing_value: float | None = None,
    center_by: str | None = None,
) -> PreparedData:
    """Ambil kolom indikator model dari ``data`` dan tangani nilai hilang.

    * ``missing="mean"``: ganti nilai hilang dengan rata-rata kolom (bawaan seminr/SmartPLS).
    * ``missing="casewise"``: buang baris yang punya nilai hilang pada indikator model.
    * ``missing_value``: kode angka yang berarti hilang (mis. ``-99``), selain sel kosong.
    * ``center_by``: kolom kelompok (mis. desa). Setiap indikator dikurangi rata-rata
      kelompoknya setelah nilai hilang ditangani, sehingga yang dianalisis hanya variasi di
      dalam kelompok (setara efek tetap kelompok). Baris tanpa label kelompok dibuang.
    """
    cols = list(dict.fromkeys(spec.indicators))
    absent = [c for c in cols if c not in data.columns]
    if absent:
        raise DataError("Kolom tidak ditemukan di data: " + ", ".join(absent) + ".")

    group_warnings: list[str] = []
    labels: pd.Series | None = None
    if center_by is not None:
        if center_by not in data.columns:
            raise DataError(f"Kolom kelompok '{center_by}' tidak ditemukan di data.")
        if center_by in cols:
            raise DataError(
                f"Kolom kelompok '{center_by}' tidak boleh sekaligus menjadi indikator."
            )
        present = data[center_by].notna() & (data[center_by].astype(str).str.strip() != "")
        if not present.all():
            group_warnings.append(
                f"{int((~present).sum())} baris tanpa nilai kolom kelompok '{center_by}' dibuang."
            )
            data = data[present]
        labels = group_labels(data[center_by])
        if labels.nunique() < 2:
            raise DataError(
                f"Pemusatan per kelompok memerlukan minimal 2 kelompok di kolom '{center_by}'."
            )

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
    warnings: list[str] = list(group_warnings)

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

    groups: np.ndarray | None = None
    if labels is not None:
        lab = labels.loc[frame.index]
        sizes = lab.value_counts()
        single = sorted(sizes[sizes < 2].index)
        if single:
            warnings.append(
                "Kelompok dengan hanya 1 baris tidak menyumbang variasi setelah pemusatan: "
                + ", ".join(single)
                + "."
            )
        frame = frame - frame.groupby(lab).transform("mean")
        groups = lab.to_numpy(dtype=object)

    n = len(frame)
    if n < 3:
        raise DataError(f"Data terlalu sedikit untuk analisis ({n} baris).")

    sd = frame.std(ddof=1)
    flat = [c for c in cols if not np.isfinite(sd[c]) or sd[c] < 1e-12]
    if flat and center_by is not None:
        raise DataError(
            "Setelah dipusatkan per kelompok, kolom berikut tidak punya variasi di dalam "
            "kelompok: " + ", ".join(flat) + "."
        )
    if flat:
        raise DataError(
            "Kolom tanpa variasi (semua nilainya sama) tidak bisa dianalisis: "
            + ", ".join(flat)
            + "."
        )

    frame = frame.reset_index(drop=True)
    return PreparedData(frame, n_original, missing_counts, warnings, raw, center_by, groups)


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
