"""Aplikasi FastAPI SEMWEB.

Jalankan saat pengembangan (dari apps/api)::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

import semweb_engine
from fastapi import FastAPI

from . import __version__ as api_version

app = FastAPI(
    title="SEMWEB API",
    description="API analisis SEM-PLS untuk SEMWEB.",
    version=api_version,
)


@app.get("/api/health", tags=["sistem"])
def health() -> dict[str, str]:
    """Cek bahwa API dan mesin PLS siap."""
    return {
        "status": "ok",
        "api_version": api_version,
        "engine_version": semweb_engine.__version__,
    }
