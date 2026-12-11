"""Aplikasi FastAPI SEMWEB.

Jalankan saat pengembangan (dari apps/api)::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

import semweb_engine
from fastapi import FastAPI

from . import __version__ as api_version
from . import errors
from .routers import analyses, datasets, models

app = FastAPI(
    title="SEMWEB API",
    description="API analisis SEM-PLS untuk SEMWEB.",
    version=api_version,
)
errors.install(app)
app.include_router(datasets.router)
app.include_router(models.router)
app.include_router(analyses.router)


@app.get("/api/health", tags=["sistem"])
def health() -> dict[str, str]:
    """Cek bahwa API dan mesin PLS siap."""
    return {
        "status": "ok",
        "api_version": api_version,
        "engine_version": semweb_engine.__version__,
    }
