"""Aplikasi FastAPI SEMWEB.

Jalankan saat pengembangan (dari apps/api)::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import semweb_engine
from fastapi import FastAPI

from . import __version__ as api_version
from . import auth, db, errors, jobs, users
from .config import settings
from .routers import admin, analyses, datasets, models, projects
from .routers import jobs as jobs_router
from .storage import purge_expired


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    users.bootstrap()
    purge_expired()
    if not settings.redis_url:
        # Antrean lokal hilang saat API berhenti; pekerjaan Celery tetap di Redis.
        jobs.fail_interrupted(("queued", "running"))
    yield


app = FastAPI(
    lifespan=lifespan,
    title="SEMWEB API",
    description="API analisis SEM-PLS untuk SEMWEB.",
    version=api_version,
)
errors.install(app)
app.middleware("http")(auth.middleware)
app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(models.router)
app.include_router(analyses.router)
app.include_router(projects.router)
app.include_router(jobs_router.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["sistem"])
def health() -> dict[str, str]:
    """Cek bahwa API dan mesin PLS siap."""
    return {
        "status": "ok",
        "api_version": api_version,
        "engine_version": semweb_engine.__version__,
    }
