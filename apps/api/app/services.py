"""Langkah bersama untuk menjalankan analisis (dipakai API sinkron dan antrean)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pandas as pd
from semweb_engine import ModelSpec, PLSSettings, bootstrap, estimate, prepare_data

from .config import settings
from .errors import ApiError
from .schemas import BootstrapRequest, PLSRequest, SettingsInput
from .serialize import _num
from .storage import datasets


def prepare(req: PLSRequest):
    spec = req.model.to_spec()
    meta = datasets.meta(req.dataset_id)
    spec.validate(meta.columns)
    frame = datasets.load(req.dataset_id)
    eng = req.settings.to_engine()
    prepared = prepare_data(frame, spec, eng.missing, eng.missing_value, eng.center_by)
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
        center_by=res["settings"].get("center_by"),
    ).to_engine()
    return spec, eng


def pooled_comparison(
    frame: pd.DataFrame,
    spec: ModelSpec,
    eng: PLSSettings,
    boot: BootstrapRequest | None = None,
    on_progress=None,
) -> dict[str, Any] | None:
    """Estimasi gabungan (tanpa pemusatan per kelompok) sebagai pembanding analisis within.

    Dengan ``boot`` jalur gabungan juga diuji dengan bootstrapping biasa (tidak terstratifikasi).
    """
    if not eng.center_by:
        return None
    plain = replace(eng, center_by=None)
    prepared = prepare_data(frame, spec, plain.missing, plain.missing_value)
    if boot is None:
        res = estimate(prepared, spec, plain)
        p_values: dict[tuple[str, str], float | None] = {}
    else:
        b = bootstrap(
            prepared,
            spec,
            plain,
            n=boot.n_boot,
            seed=boot.seed,
            ci=boot.ci,
            on_progress=on_progress,
            n_workers=settings.bootstrap_workers,
        )
        res = b.original
        p_values = {
            tuple(str(label).split(" -> ")): _num(row["p"]) for label, row in b.paths.iterrows()
        }
    return {
        "n": res.n,
        "paths": [
            {
                "from": p.source,
                "to": p.target,
                "coefficient": _num(res.path_coefficients.loc[p.source, p.target]),
                "p": p_values.get((p.source, p.target)),
            }
            for p in spec.paths
        ],
        "r_squared": [
            {"construct": str(c), "r2": _num(row["r2"])} for c, row in res.r_squared.iterrows()
        ],
        "bootstrapped": boot is not None,
    }
