"""Penyimpanan dataset dan hasil analisis.

Dataset disimpan sebagai CSV ternormalisasi (UTF-8, koma) di ``SEMWEB_DATA_DIR``;
hasil analisis dan proyek disimpan di basis data (lihat ``db.py``).
"""

from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import delete, select

from . import db
from .config import settings
from .context import can_access, owner_id
from .errors import not_found

_ID_RE = re.compile(r"^[0-9a-f]{32}$")


@dataclass
class DatasetMeta:
    id: str
    filename: str
    n_rows: int
    columns: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "filename": self.filename,
            "n_rows": self.n_rows,
            "columns": self.columns,
        }


class DatasetStore:
    def __init__(self, root: Path):
        self.root = root

    def _dir(self, dataset_id: str) -> Path:
        if not _ID_RE.match(dataset_id):
            raise not_found("Dataset")
        return self.root / dataset_id

    def save(self, frame: pd.DataFrame, filename: str) -> DatasetMeta:
        dataset_id = uuid.uuid4().hex
        d = self.root / dataset_id
        d.mkdir(parents=True, exist_ok=False)
        frame.to_csv(d / "data.csv", index=False)
        meta = DatasetMeta(dataset_id, filename, len(frame), [str(c) for c in frame.columns])
        stored = {**meta.to_dict(), "owner_id": owner_id()}
        (d / "meta.json").write_text(json.dumps(stored), encoding="utf-8")
        return meta

    def _read(self, dataset_id: str) -> dict[str, Any]:
        """Baca meta.json; dataset milik pengguna lain dianggap tidak ada."""
        p = self._dir(dataset_id) / "meta.json"
        if not p.exists():
            raise not_found("Dataset")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not can_access(data.pop("owner_id", None)):
            raise not_found("Dataset")
        return data

    def meta(self, dataset_id: str) -> DatasetMeta:
        data = self._read(dataset_id)
        (self._dir(dataset_id) / "meta.json").touch()  # waktu akses untuk penghapusan otomatis
        return DatasetMeta(**data)

    def load(self, dataset_id: str) -> pd.DataFrame:
        self._read(dataset_id)
        p = self._dir(dataset_id) / "data.csv"
        if not p.exists():
            raise not_found("Dataset")
        return pd.read_csv(p)

    def delete(self, dataset_id: str) -> None:
        self._read(dataset_id)
        shutil.rmtree(self._dir(dataset_id))

    def purge_older_than(
        self, days: int, now: float | None = None, keep: set[str] | None = None
    ) -> int:
        """Hapus dataset yang tidak diakses lebih dari ``days`` hari, kecuali ``keep``."""
        if days <= 0 or not self.root.exists():
            return 0
        keep = keep or set()
        cutoff = (now or time.time()) - days * 86400
        removed = 0
        for d in self.root.iterdir():
            meta = d / "meta.json"
            if d.is_dir() and _ID_RE.match(d.name) and d.name not in keep:
                last = meta.stat().st_mtime if meta.exists() else d.stat().st_mtime
                if last < cutoff:
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
        return removed


class AnalysisStore:
    """Hasil analisis di basis data, sehingga tetap ada setelah server dinyalakan ulang."""

    def put(self, record: dict[str, Any]) -> str:
        analysis_id = uuid.uuid4().hex
        with db.engine.begin() as conn:
            conn.execute(
                db.analyses.insert().values(
                    id=analysis_id,
                    dataset_id=record.get("dataset_id"),
                    owner_id=owner_id(),
                    record=record,
                )
            )
        return analysis_id

    def get(self, analysis_id: str) -> dict[str, Any]:
        if not _ID_RE.match(analysis_id):
            raise not_found("Hasil analisis")
        with db.engine.connect() as conn:
            row = conn.execute(
                select(db.analyses.c.record, db.analyses.c.owner_id).where(
                    db.analyses.c.id == analysis_id
                )
            ).first()
        if row is None or not can_access(row.owner_id):
            raise not_found("Hasil analisis")
        return row.record

    def update(self, analysis_id: str, record: dict[str, Any]) -> None:
        """Simpan ulang hasil (mis. setelah menambah PLSpredict)."""
        self.get(analysis_id)
        with db.engine.begin() as conn:
            conn.execute(
                db.analyses.update().where(db.analyses.c.id == analysis_id).values(record=record)
            )

    def purge_older_than(self, days: int) -> int:
        """Hapus hasil lama yang tidak menjadi hasil terakhir sebuah proyek."""
        if days <= 0:
            return 0
        cutoff = db.now() - timedelta(days=days)
        kept = select(db.projects.c.analysis_id).where(db.projects.c.analysis_id.is_not(None))
        with db.engine.begin() as conn:
            res = conn.execute(
                delete(db.analyses).where(
                    db.analyses.c.created_at < cutoff, db.analyses.c.id.not_in(kept)
                )
            )
        return res.rowcount or 0


def project_dataset_ids() -> set[str]:
    """Dataset yang dipakai proyek: tidak ikut dihapus otomatis."""
    with db.engine.connect() as conn:
        rows = conn.execute(
            select(db.projects.c.dataset_id).where(db.projects.c.dataset_id.is_not(None))
        )
        return {r.dataset_id for r in rows}


datasets = DatasetStore(settings.data_dir)
analyses = AnalysisStore()


def purge_expired() -> None:
    """Penghapusan otomatis sesuai ``SEMWEB_RETENTION_DAYS``; data milik proyek tetap disimpan."""
    datasets.purge_older_than(settings.retention_days, keep=project_dataset_ids())
    analyses.purge_older_than(settings.retention_days)
