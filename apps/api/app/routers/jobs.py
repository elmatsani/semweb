"""Antrean pekerjaan panjang (saat ini: bootstrapping)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .. import jobs
from ..schemas import BootstrapRequest

router = APIRouter(prefix="/api/jobs", tags=["antrean"])


@router.post("/bootstrap", status_code=202)
def submit_bootstrap(req: BootstrapRequest) -> dict[str, Any]:
    """Masukkan bootstrapping ke antrean. Pantau dengan GET /api/jobs/{id}."""
    return jobs.submit_bootstrap(req)


@router.get("/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    """Status: queued, running, done (lihat analysis_id), failed (lihat error), cancelled."""
    return jobs.public(job_id)


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    return jobs.cancel(job_id)
