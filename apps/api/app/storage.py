"""Penyimpanan dataset dan hasil analisis Fase 1.

Dataset disimpan sebagai CSV ternormalisasi (UTF-8, koma) di ``SEMWEB_DATA_DIR``;
hasil analisis disimpan di memori proses (LRU). Fase berikutnya memindahkan metadata
ke PostgreSQL dan file ke penyimpanan terenkripsi.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .config import settings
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
        (d / "meta.json").write_text(json.dumps(meta.to_dict()), encoding="utf-8")
        return meta

    def meta(self, dataset_id: str) -> DatasetMeta:
        p = self._dir(dataset_id) / "meta.json"
        if not p.exists():
            raise not_found("Dataset")
        p.touch()  # catat waktu akses terakhir untuk penghapusan otomatis
        return DatasetMeta(**json.loads(p.read_text(encoding="utf-8")))

    def load(self, dataset_id: str) -> pd.DataFrame:
        p = self._dir(dataset_id) / "data.csv"
        if not p.exists():
            raise not_found("Dataset")
        return pd.read_csv(p)

    def delete(self, dataset_id: str) -> None:
        d = self._dir(dataset_id)
        if not d.exists():
            raise not_found("Dataset")
        shutil.rmtree(d)

    def purge_older_than(self, days: int, now: float | None = None) -> int:
        """Hapus dataset yang tidak diakses lebih dari ``days`` hari. Kembalikan jumlahnya."""
        if days <= 0 or not self.root.exists():
            return 0
        cutoff = (now or time.time()) - days * 86400
        removed = 0
        for d in self.root.iterdir():
            meta = d / "meta.json"
            if d.is_dir() and _ID_RE.match(d.name):
                last = meta.stat().st_mtime if meta.exists() else d.stat().st_mtime
                if last < cutoff:
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
        return removed


class AnalysisStore:
    """Hasil analisis di memori (LRU), cukup untuk Fase 1 tanpa basis data."""

    def __init__(self, capacity: int):
        self.capacity = capacity
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, record: dict[str, Any]) -> str:
        analysis_id = uuid.uuid4().hex
        with self._lock:
            self._items[analysis_id] = record
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)
        return analysis_id

    def get(self, analysis_id: str) -> dict[str, Any]:
        with self._lock:
            if analysis_id not in self._items:
                raise not_found("Hasil analisis")
            self._items.move_to_end(analysis_id)
            return self._items[analysis_id]


datasets = DatasetStore(settings.data_dir)
analyses = AnalysisStore(settings.max_analyses_in_memory)
