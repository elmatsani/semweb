"""Antrean pekerjaan panjang: bootstrapping dan analisis multigrup."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .. import jobs
from ..schemas import BootstrapRequest, MGARequest

router = APIRouter(prefix="/api/jobs", tags=["antrean"])


@router.post("/bootstrap", status_code=202)
def submit_bootstrap(req: BootstrapRequest) -> dict[str, Any]:
    """Masukkan bootstrapping ke antrean. Pantau dengan GET /api/jobs/{id}."""
    return jobs.submit_bootstrap(req)


@router.post("/mga", status_code=202)
def submit_mga(req: MGARequest) -> dict[str, Any]:
    """Analisis multigrup ke antrean; hasil disimpan di analisis ``analysis_id`` (kunci ``mga``)."""
    return jobs.submit_mga(req)


@router.get("/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    """Status: queued, running, done (lihat analysis_id), failed (lihat error), cancelled."""
    return jobs.public(job_id)


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    return jobs.cancel(job_id)
