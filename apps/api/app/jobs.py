"""Antrean bootstrapping.

Dengan ``SEMWEB_REDIS_URL`` pekerjaan dikirim ke worker Celery (kontainer terpisah, lihat
``tasks.py``). Tanpa Redis, pekerjaan dijalankan di thread dalam proses API, cukup untuk
pengembangan dan pengujian. Status dan progres selalu disimpan di tabel ``jobs``.
"""

from __future__ import annotations

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from semweb_engine import bootstrap, mga
from semweb_engine.errors import DataError, EstimationError, ModelError
from sqlalchemy import func, select

from . import db
from .config import settings
from .context import Actor, acting_as, can_access, owner_id
from .errors import ApiError, not_found
from .schemas import BootstrapRequest, MGARequest
from .serialize import bootstrap_result, mga_result, pls_result
from .services import check_bootstrap_limits, from_record, pooled_comparison, prepare
from .storage import _ID_RE, analyses, datasets

log = logging.getLogger(__name__)

ACTIVE = ("queued", "running")
PROGRESS_INTERVAL = 0.5  # detik antar-penulisan progres ke basis data

_local_pool: ThreadPoolExecutor | None = None


class Cancelled(Exception):
    pass


def _update(job_id: str, **values: Any) -> None:
    with db.engine.begin() as conn:
        conn.execute(db.jobs.update().where(db.jobs.c.id == job_id).values(**values))


def _get(job_id: str):
    if not _ID_RE.match(job_id):
        raise not_found("Pekerjaan")
    with db.engine.connect() as conn:
        row = conn.execute(select(db.jobs).where(db.jobs.c.id == job_id)).first()
    if row is None or not can_access(row.owner_id):
        raise not_found("Pekerjaan")
    return row


def submit_bootstrap(req: BootstrapRequest) -> dict[str, Any]:
    """Periksa permintaan, catat pekerjaan, lalu masukkan ke antrean."""
    _, _, eng, prepared = prepare(req)  # kesalahan model/data langsung dilaporkan
    check_bootstrap_limits(req, prepared.n)
    # Dengan pemusatan per kelompok, model gabungan juga di-bootstrap sebagai pembanding.
    total = req.n_boot * (2 if eng.center_by else 1)
    return _enqueue("bootstrap", req.model_dump(mode="json"), total)


def _check_mga(req: MGARequest):
    record = analyses.get(req.analysis_id)
    spec, eng = from_record(record)
    if eng.center_by:
        raise ApiError(
            422,
            "tidak_didukung",
            "Analisis multigrup belum bisa dipakai bersama pemusatan per kelompok. Jalankan "
            "analisis tanpa pemusatan untuk membandingkan kelompok.",
        )
    if spec.interactions:
        raise ApiError(
            422,
            "tidak_didukung",
            "Analisis multigrup belum mendukung model dengan efek moderasi.",
        )
    for n in (req.n_boot, req.n_perm):
        if n > settings.max_bootstrap:
            raise ApiError(
                422,
                "melebihi_batas",
                f"Jumlah resampel/permutasi maksimal {settings.max_bootstrap} pada versi ini.",
            )
    frame = datasets.load(record["dataset_id"])
    if len(frame) > settings.max_bootstrap_rows:
        raise ApiError(
            422,
            "melebihi_batas",
            f"Analisis multigrup dibatasi untuk data maksimal {settings.max_bootstrap_rows} baris.",
        )
    if req.group_column not in frame.columns:
        raise ApiError(422, "kolom_tidak_ada", f"Kolom '{req.group_column}' tidak ada di data.")
    return record, spec, eng, frame


def submit_mga(req: MGARequest) -> dict[str, Any]:
    """Analisis multigrup lewat antrean (bootstrap dua kelompok + permutasi)."""
    _check_mga(req)
    return _enqueue("mga", req.model_dump(mode="json"), 2 * req.n_boot + req.n_perm)


def _enqueue(kind: str, request: dict[str, Any], total: int) -> dict[str, Any]:
    job_id = uuid.uuid4().hex
    with db.engine.begin() as conn:
        conn.execute(
            db.jobs.insert().values(
                id=job_id,
                kind=kind,
                owner_id=owner_id(),
                status="queued",
                request=request,
                done=0,
                total=total,
            )
        )
    _dispatch(job_id)
    return public(job_id)


def _dispatch(job_id: str) -> None:
    global _local_pool
    if settings.redis_url:
        from .tasks import run_bootstrap_task

        run_bootstrap_task.delay(job_id)
        return
    if _local_pool is None:
        _local_pool = ThreadPoolExecutor(
            max_workers=settings.max_concurrent_bootstraps, thread_name_prefix="bootstrap"
        )
    _local_pool.submit(run_job, job_id)


def run_job(job_id: str) -> None:
    """Jalankan satu pekerjaan (bootstrap atau MGA) di worker Celery atau thread lokal."""
    row = _get(job_id)
    if row.status != "queued":
        return
    if row.cancel_requested:
        _update(job_id, status="cancelled", finished_at=db.now())
        return
    _update(job_id, status="running", started_at=db.now())
    last = 0.0

    def progress(done: int) -> None:
        nonlocal last
        now = time.monotonic()
        if now - last < PROGRESS_INTERVAL and done < row.total:
            return
        last = now
        with db.engine.begin() as conn:
            conn.execute(db.jobs.update().where(db.jobs.c.id == job_id).values(done=done))
            cancel = conn.execute(
                select(db.jobs.c.cancel_requested).where(db.jobs.c.id == job_id)
            ).scalar_one()
        if cancel:
            raise Cancelled

    # Hasil dicatat atas nama pemilik pekerjaan (worker tidak membawa sesi login).
    owner = Actor(row.owner_id) if row.owner_id else None
    try:
        with acting_as(owner):
            if row.kind == "mga":
                analysis_id = _run_mga(MGARequest.model_validate(row.request), progress)
            else:
                req = BootstrapRequest.model_validate(row.request)
                analysis_id = _run_bootstrap(req, progress)
        _update(
            job_id,
            status="done",
            done=row.total,
            analysis_id=analysis_id,
            finished_at=db.now(),
        )
    except Cancelled:
        _update(job_id, status="cancelled", finished_at=db.now())
    except (ApiError, ModelError, DataError) as e:
        _update(job_id, status="failed", error="; ".join(e.messages), finished_at=db.now())
    except (EstimationError, ValueError) as e:
        _update(job_id, status="failed", error=str(e), finished_at=db.now())
    except Exception:
        log.exception("Pekerjaan %s gagal", job_id)
        _update(
            job_id,
            status="failed",
            error="Terjadi kesalahan saat menghitung. Coba lagi atau hubungi admin.",
            finished_at=db.now(),
        )


def _run_bootstrap(req: BootstrapRequest, progress) -> str:
    spec, meta, eng, prepared = prepare(req)
    boot = bootstrap(
        prepared,
        spec,
        eng,
        n=req.n_boot,
        seed=req.seed,
        ci=req.ci,
        on_progress=progress,
        n_workers=settings.bootstrap_workers,
    )
    record = {
        "type": "bootstrap",
        "dataset_id": meta.id,
        "dataset_filename": meta.filename,
        "result": pls_result(boot.original),
        "bootstrap": bootstrap_result(boot),
        "pooled": pooled_comparison(
            datasets.load(meta.id),
            spec,
            eng,
            req,
            on_progress=lambda done: progress(req.n_boot + done),
        ),
    }
    return analyses.put(record)


def _run_mga(req: MGARequest, progress) -> str:
    record, spec, eng, frame = _check_mga(req)
    res = mga(
        frame,
        spec,
        req.group_column,
        req.groups,
        eng,
        n_boot=req.n_boot,
        n_perm=req.n_perm,
        seed=req.seed,
        on_progress=progress,
        n_workers=settings.bootstrap_workers,
    )
    analyses.update(req.analysis_id, {**analyses.get(req.analysis_id), "mga": mga_result(res)})
    return req.analysis_id


def cancel(job_id: str) -> dict[str, Any]:
    row = _get(job_id)
    if row.status in ACTIVE:
        # Yang sedang berjalan berhenti di laporan progres berikutnya; yang masih antre
        # dibatalkan saat gilirannya tiba.
        _update(job_id, cancel_requested=True)
    return public(job_id)


def public(job_id: str) -> dict[str, Any]:
    row = _get(job_id)
    out: dict[str, Any] = {
        "id": row.id,
        "status": row.status,
        "done": row.done,
        "total": row.total,
        "analysis_id": row.analysis_id,
        "error": row.error,
        "cancel_requested": row.cancel_requested,
        "queue_position": None,
    }
    if row.status == "queued":
        with db.engine.connect() as conn:
            out["queue_position"] = conn.execute(
                select(func.count())
                .select_from(db.jobs)
                .where(db.jobs.c.status == "queued", db.jobs.c.created_at < row.created_at)
            ).scalar_one()
    return out


def fail_interrupted(statuses: tuple[str, ...]) -> int:
    """Tandai pekerjaan yang terputus (server/worker dijalankan ulang) sebagai gagal."""
    with db.engine.begin() as conn:
        res = conn.execute(
            db.jobs.update()
            .where(db.jobs.c.status.in_(statuses))
            .values(
                status="failed",
                error="Pekerjaan terhenti karena server dijalankan ulang. Silakan jalankan lagi.",
                finished_at=db.now(),
            )
        )
    return res.rowcount or 0
