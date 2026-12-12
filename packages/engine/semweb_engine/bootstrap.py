"""Bootstrapping sederhana untuk uji signifikansi.

Baris data diresampel dengan pengembalian, model diestimasi ulang, lalu dihitung
SD bootstrap, t = estimasi asli / SD, p dua arah (distribusi t, df = jumlah resampel - 1,
seperti SmartPLS), dan CI persentil.

Indeks resampel dibuat sekaligus dari satu ``seed`` sehingga hasilnya sama persis
berapa pun jumlah proses paralel yang dipakai.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from .data import PreparedData, prepare_data
from .errors import EstimationError
from .estimate import PLSResult, PLSSettings, _Structure, estimate, estimate_core
from .model import ModelSpec

SUMMARY_COLUMNS = ["original", "mean", "sd", "t", "p", "ci_lower", "ci_upper"]


@dataclass
class BootstrapResult:
    original: PLSResult
    n_requested: int
    n_valid: int
    seed: int
    ci: float
    paths: pd.DataFrame
    loadings: pd.DataFrame
    weights: pd.DataFrame
    samples: dict[str, np.ndarray] = field(repr=False, default_factory=dict)

    @property
    def n_failed(self) -> int:
        return self.n_requested - self.n_valid

    @property
    def warnings(self) -> list[str]:
        msgs = []
        if self.n_failed:
            msgs.append(
                f"{self.n_failed} dari {self.n_requested} resampel gagal diestimasi "
                "dan tidak diikutkan."
            )
        return msgs


def _run_chunk(
    raw: np.ndarray, st: _Structure, settings: PLSSettings, index: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    path_pos = np.nonzero(st.inner)
    mask = st.outer_mask.astype(bool)
    m = index.shape[0]
    n_paths = len(path_pos[0])
    p = raw.shape[1]
    paths = np.full((m, n_paths), np.nan)
    loads = np.full((m, p), np.nan)
    weights = np.full((m, p), np.nan)
    ok = np.zeros(m, dtype=bool)
    for r in range(m):
        try:
            core = estimate_core(raw[index[r]], st, settings)
        except EstimationError:
            continue
        paths[r] = core.paths[path_pos]
        loads[r] = core.loadings[mask]
        weights[r] = core.weights[mask]
        ok[r] = True
    return paths, loads, weights, ok


def _summary(
    original: np.ndarray, samples: np.ndarray, labels: list[str], ci: float
) -> pd.DataFrame:
    n = samples.shape[0]
    mean = samples.mean(axis=0)
    sd = samples.std(axis=0, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = original / sd
    p = 2 * stats.t.sf(np.abs(t), df=n - 1)
    alpha = 1 - ci
    lo = np.quantile(samples, alpha / 2, axis=0)
    hi = np.quantile(samples, 1 - alpha / 2, axis=0)
    return pd.DataFrame(
        np.column_stack([original, mean, sd, t, p, lo, hi]),
        index=labels,
        columns=SUMMARY_COLUMNS,
    )


def bootstrap(
    data: pd.DataFrame | PreparedData,
    spec: ModelSpec,
    settings: PLSSettings | None = None,
    n: int = 500,
    seed: int = 1,
    on_progress: Callable[[int], None] | None = None,
    ci: float = 0.95,
    n_workers: int = 1,
) -> BootstrapResult:
    """Jalankan bootstrapping ``n`` resampel.

    ``on_progress`` dipanggil dengan jumlah resampel yang sudah selesai. Bila ``on_progress``
    melempar exception, bootstrapping berhenti dan exception itu diteruskan (pembatalan).
    ``n_workers > 1`` membagi resampel ke beberapa proses.
    """
    if n < 2:
        raise ValueError("Jumlah resampel minimal 2.")
    if not 0 < ci < 1:
        raise ValueError("Tingkat kepercayaan harus di antara 0 dan 1.")
    settings = settings or PLSSettings()
    spec.validate(None if isinstance(data, PreparedData) else data.columns)
    prepared = (
        data
        if isinstance(data, PreparedData)
        else prepare_data(data, spec, settings.missing, settings.missing_value)
    )
    original = estimate(prepared, spec, settings)
    st = original._st
    raw = prepared.frame[st.indicators].to_numpy(dtype=float)
    rows = raw.shape[0]

    rng = np.random.default_rng(seed)
    index = rng.integers(0, rows, size=(n, rows))

    chunk_size = max(1, min(50, -(-n // max(1, n_workers * 4))))
    chunks = [index[i : i + chunk_size] for i in range(0, n, chunk_size)]
    results: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = [None] * len(chunks)  # type: ignore[list-item]
    done = 0
    if n_workers > 1 and len(chunks) > 1:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futures = {
                pool.submit(_run_chunk, raw, st, settings, c): k for k, c in enumerate(chunks)
            }
            try:
                for fut in as_completed(futures):
                    k = futures[fut]
                    results[k] = fut.result()
                    done += len(chunks[k])
                    if on_progress:
                        on_progress(done)
            except BaseException:
                # on_progress boleh melempar exception untuk membatalkan: hentikan sisa chunk.
                for f in futures:
                    f.cancel()
                raise
    else:
        for k, c in enumerate(chunks):
            results[k] = _run_chunk(raw, st, settings, c)
            done += len(c)
            if on_progress:
                on_progress(done)

    paths = np.vstack([r[0] for r in results])
    loads = np.vstack([r[1] for r in results])
    weights = np.vstack([r[2] for r in results])
    ok = np.concatenate([r[3] for r in results])
    if ok.sum() < 2:
        raise EstimationError("Hampir semua resampel bootstrap gagal diestimasi.")
    paths, loads, weights = paths[ok], loads[ok], weights[ok]

    path_pos = np.nonzero(st.inner)
    path_labels = [
        f"{st.constructs[i]} -> {st.constructs[j]}" for i, j in zip(*path_pos, strict=True)
    ]
    mask = st.outer_mask.astype(bool)
    mm_pos = np.nonzero(mask)
    mm_labels = [f"{st.indicators[i]} <- {st.constructs[j]}" for i, j in zip(*mm_pos, strict=True)]

    return BootstrapResult(
        original=original,
        n_requested=n,
        n_valid=int(ok.sum()),
        seed=seed,
        ci=ci,
        paths=_summary(original.core.paths[path_pos], paths, path_labels, ci),
        loadings=_summary(original.core.loadings[mask], loads, mm_labels, ci),
        weights=_summary(original.core.weights[mask], weights, mm_labels, ci),
        samples={"paths": paths, "loadings": loads, "weights": weights},
    )
