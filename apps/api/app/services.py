"""Langkah bersama untuk menjalankan analisis (dipakai API sinkron dan antrean)."""

from __future__ import annotations

from typing import Any

from semweb_engine import ModelSpec, PLSSettings, prepare_data

from .config import settings
from .errors import ApiError
from .schemas import BootstrapRequest, PLSRequest, SettingsInput
from .storage import datasets


def prepare(req: PLSRequest):
    spec = req.model.to_spec()
    meta = datasets.meta(req.dataset_id)
    spec.validate(meta.columns)
    frame = datasets.load(req.dataset_id)
    eng = req.settings.to_engine()
    prepared = prepare_data(frame, spec, eng.missing, eng.missing_value)
    return spec, meta, eng, prepared


def check_bootstrap_limits(req: BootstrapRequest, n_rows: int) -> None:
    if req.n_boot > settings.max_bootstrap:
        raise ApiError(
            422,
            "melebihi_batas",
            f"Jumlah resampel maksimal {settings.max_bootstrap} pada versi ini.",
        )
    if n_rows > settings.max_bootstrap_rows:
        raise ApiError(
            422,
            "melebihi_batas",
            f"Bootstrapping dibatasi untuk data maksimal {settings.max_bootstrap_rows} baris "
            f"(data ini {n_rows} baris).",
        )


def from_record(record: dict[str, Any]) -> tuple[ModelSpec, PLSSettings]:
    """Model dan pengaturan mesin dari hasil analisis yang tersimpan."""
    res = record["result"]
    spec = ModelSpec.from_dict(res["model"])
    eng = SettingsInput(
        weighting=res["settings"]["weighting"],
        max_iter=res["settings"]["max_iter"],
        missing=res["settings"]["missing"],
        missing_value=res["settings"]["missing_value"],
        consistent=res["settings"].get("consistent", False),
    ).to_engine()
    return spec, eng
