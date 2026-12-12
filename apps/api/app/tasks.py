"""Worker Celery untuk antrean bootstrapping.

Jalankan (Docker Compose melakukannya otomatis)::

    celery -A app.tasks worker --pool threads --concurrency 2

Pool ``threads`` dipakai karena tiap bootstrap membuat process pool sendiri untuk memakai
semua core; proses anak tidak boleh dibuat dari worker prefork Celery (daemon).
"""

from __future__ import annotations

from celery import Celery
from celery.signals import worker_ready

from . import db, jobs
from .config import settings

celery_app = Celery("semweb", broker=settings.redis_url or "redis://localhost:6379/0")
celery_app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@celery_app.task(name="semweb.bootstrap")
def run_bootstrap_task(job_id: str) -> None:
    jobs.run_job(job_id)


@worker_ready.connect
def _on_ready(**_):
    db.init_db()
    # Pekerjaan yang sedang berjalan saat worker berhenti tidak bisa dilanjutkan.
    jobs.fail_interrupted(("running",))
