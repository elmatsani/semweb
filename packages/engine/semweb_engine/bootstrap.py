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
from .discriminant import htmt_layout, htmt_values
from .effects import MEDIATION_TYPES, indirect_routes, mediation_type, total_effects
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
    # Efek tidak langsung spesifik (indeks "X -> M -> Y"), tidak langsung total dan total
    # (indeks "X -> Y"), dan klasifikasi mediasi per rute spesifik.
    indirect: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=SUMMARY_COLUMNS))
    total_indirect: pd.DataFrame = field(
        default_factory=lambda: pd.DataFrame(columns=SUMMARY_COLUMNS)
    )
    total_effects: pd.DataFrame = field(
        default_factory=lambda: pd.DataFrame(columns=SUMMARY_COLUMNS)
    )
    mediation: pd.DataFrame = field(default_factory=pd.DataFrame)
    # Ringkasan bootstrap R² (index = konstruk endogen) dan HTMT (index = "A <-> B").
    r_squared: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=SUMMARY_COLUMNS))
    htmt: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=SUMMARY_COLUMNS))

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


_Chunk = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]


def _run_chunk(
    raw: np.ndarray,
    st: _Structure,
    settings: PLSSettings,
    index: np.ndarray,
    htmt_plan: tuple[list[list[int]], list[bool], tuple[np.ndarray, np.ndarray]] | None = None,
) -> _Chunk:
    path_pos = np.nonzero(st.inner)
    mask = st.outer_mask.astype(bool)
    m = index.shape[0]
    n_paths = len(path_pos[0])
    p = int(mask.sum())  # termasuk indikator buatan konstruk interaksi
    paths = np.full((m, n_paths), np.nan)
    loads = np.full((m, p), np.nan)
    weights = np.full((m, p), np.nan)
    r2 = np.full((m, len(st.endogenous)), np.nan)
    n_pairs = len(htmt_plan[2][0]) if htmt_plan else 0
    htmt = np.full((m, n_pairs), np.nan)
    ok = np.zeros(m, dtype=bool)
    for r in range(m):
        try:
            core = estimate_core(raw[index[r]], st, settings)
        except EstimationError:
            continue
        paths[r] = core.paths[path_pos]
        loads[r] = core.loadings[mask]
        weights[r] = core.weights[mask]
        r2[r] = core.r2
        if htmt_plan:
            blocks, formative, pairs = htmt_plan
            htmt[r] = htmt_values(core.x, blocks, formative)[pairs]
        ok[r] = True
    return paths, loads, weights, ok, r2, htmt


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


def _resample_index(
    rng: np.random.Generator, n: int, rows: int, groups: np.ndarray | None
) -> np.ndarray:
    """Indeks baris tiap resampel. Dengan ``groups`` resampel diambil terstratifikasi:
    setiap kelompok mempertahankan jumlah barisnya (dipakai pada pemusatan per kelompok)."""
    if groups is None:
        return rng.integers(0, rows, size=(n, rows))
    index = np.empty((n, rows), dtype=np.int64)
    start = 0
    for g in dict.fromkeys(groups.tolist()):
        members = np.flatnonzero(groups == g)
        m = len(members)
        index[:, start : start + m] = members[rng.integers(0, m, size=(n, m))]
        start += m
    return index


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
        else prepare_data(data, spec, settings.missing, settings.missing_value, settings.center_by)
    )
    original = estimate(prepared, spec, settings)
    st = original._st
    raw = prepared.frame[st.base_indicators].to_numpy(dtype=float)
    rows = raw.shape[0]

    rng = np.random.default_rng(seed)
    index = _resample_index(rng, n, rows, prepared.groups)

    chunk_size = max(1, min(50, -(-n // max(1, n_workers * 4))))
    chunks = [index[i : i + chunk_size] for i in range(0, n, chunk_size)]
    results: list[_Chunk] = [None] * len(chunks)  # type: ignore[list-item]
    plan = _htmt_plan(original)
    done = 0
    if n_workers > 1 and len(chunks) > 1:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futures = {
                pool.submit(_run_chunk, raw, st, settings, c, plan): k for k, c in enumerate(chunks)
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
            results[k] = _run_chunk(raw, st, settings, c, plan)
            done += len(c)
            if on_progress:
                on_progress(done)

    paths = np.vstack([r[0] for r in results])
    loads = np.vstack([r[1] for r in results])
    weights = np.vstack([r[2] for r in results])
    ok = np.concatenate([r[3] for r in results])
    r2 = np.vstack([r[4] for r in results])
    htmt_s = np.vstack([r[5] for r in results])
    if ok.sum() < 2:
        raise EstimationError("Hampir semua resampel bootstrap gagal diestimasi.")
    paths, loads, weights, r2, htmt_s = paths[ok], loads[ok], weights[ok], r2[ok], htmt_s[ok]

    path_pos = np.nonzero(st.inner)
    path_labels = [
        f"{st.constructs[i]} -> {st.constructs[j]}" for i, j in zip(*path_pos, strict=True)
    ]
    mask = st.outer_mask.astype(bool)
    mm_pos = np.nonzero(mask)
    mm_labels = [f"{st.indicators[i]} <- {st.constructs[j]}" for i, j in zip(*mm_pos, strict=True)]

    effects = _effects(original, paths, ci)

    return BootstrapResult(
        original=original,
        n_requested=n,
        n_valid=int(ok.sum()),
        seed=seed,
        ci=ci,
        paths=_summary(original.core.paths[path_pos], paths, path_labels, ci),
        loadings=_summary(original.core.loadings[mask], loads, mm_labels, ci),
        weights=_summary(original.core.weights[mask], weights, mm_labels, ci),
        r_squared=_summary(original.core.r2, r2, [st.constructs[j] for j in st.endogenous], ci),
        htmt=_htmt_summary(original, plan, htmt_s, ci),
        samples={
            "paths": paths,
            "loadings": loads,
            "weights": weights,
            "r_squared": r2,
            "htmt": htmt_s,
        },
        **effects,
    )


def _htmt_plan(
    original: PLSResult,
) -> tuple[list[list[int]], list[bool], tuple[np.ndarray, np.ndarray]] | None:
    """Rencana HTMT per resampel; None untuk model orde tinggi (skor dimensi berubah tiap
    resampel sehingga HTMT konstruk orde tinggi tidak didefinisikan dari indikator)."""
    if original.spec.higher_order:
        return None
    blocks, formative = htmt_layout(original)
    # Konstruk interaksi (moderasi) tidak dinilai validitas diskriminannya.
    inter = {i.name for i in original.spec.interactions}
    formative = [f or c.name in inter for f, c in zip(formative, original.blocks, strict=True)]
    k = len(blocks)
    iu = np.triu_indices(k, k=1)
    keep = [m for m in range(len(iu[0])) if not (formative[iu[0][m]] or formative[iu[1][m]])]
    if not keep:
        return None
    return blocks, formative, (iu[0][keep], iu[1][keep])


def _htmt_summary(original: PLSResult, plan, samples: np.ndarray, ci: float) -> pd.DataFrame:
    if plan is None or samples.shape[1] == 0:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    blocks, formative, pairs = plan
    names = original.constructs
    labels = [f"{names[i]} <-> {names[j]}" for i, j in zip(*pairs, strict=True)]
    orig = htmt_values(original.core.x, blocks, formative)[pairs]
    return _summary(orig, samples, labels, ci)


def _excludes_zero(row: pd.Series) -> bool:
    return bool(row["ci_lower"] > 0 or row["ci_upper"] < 0)


def _effects(original: PLSResult, path_samples: np.ndarray, ci: float) -> dict[str, pd.DataFrame]:
    """Ringkasan bootstrap efek tidak langsung/total dan klasifikasi mediasi."""
    st = original._st
    names = st.constructs
    k = len(names)
    path_pos = np.nonzero(st.inner)
    m = path_samples.shape[0]
    b = np.zeros((m, k, k))
    b[:, path_pos[0], path_pos[1]] = path_samples
    b0 = original.core.paths

    routes = indirect_routes(st.inner)
    if routes:
        orig = np.array([float(r.effect(b0)) for r in routes])
        samp = np.column_stack([r.effect(b) for r in routes])
        indirect = _summary(orig, samp, [r.label(names) for r in routes], ci)
    else:
        indirect = pd.DataFrame(columns=SUMMARY_COLUMNS)

    # Pasangan yang terhubung lewat rute (langsung/tidak langsung), urut seperti daftar konstruk.
    reach = st.inner.copy()
    for _ in range(k):
        reach = ((reach + reach @ st.inner) > 0).astype(float)
    pairs = [(i, j) for i in range(k) for j in range(k) if reach[i, j]]
    ind_pairs = sorted({(r.source, r.target) for r in routes})
    t0 = total_effects(b0)
    ts = total_effects(b)
    total = _summary(
        np.array([t0[i, j] for i, j in pairs]),
        np.column_stack([ts[:, i, j] for i, j in pairs]),
        [f"{names[i]} -> {names[j]}" for i, j in pairs],
        ci,
    )
    if ind_pairs:
        total_ind = _summary(
            np.array([t0[i, j] - b0[i, j] for i, j in ind_pairs]),
            np.column_stack([ts[:, i, j] - b[:, i, j] for i, j in ind_pairs]),
            [f"{names[i]} -> {names[j]}" for i, j in ind_pairs],
            ci,
        )
    else:
        total_ind = pd.DataFrame(columns=SUMMARY_COLUMNS)

    direct = {}
    for (i, j), col in zip(zip(*path_pos, strict=True), path_samples.T, strict=True):
        direct[(int(i), int(j))] = _summary(np.array([b0[i, j]]), col[:, None], ["d"], ci).iloc[0]
    rows = []
    for r, (label, row) in zip(routes, indirect.iterrows(), strict=True):
        d = direct.get((r.source, r.target))
        code = mediation_type(
            float(row["original"]),
            _excludes_zero(row),
            None if d is None else float(d["original"]),
            False if d is None else _excludes_zero(d),
        )
        rows.append(
            {
                "route": label,
                "from": names[r.source],
                "through": ", ".join(names[i] for i in r.through),
                "to": names[r.target],
                "indirect": float(row["original"]),
                "indirect_significant": _excludes_zero(row),
                "direct": None if d is None else float(d["original"]),
                "direct_significant": None if d is None else _excludes_zero(d),
                "type": code,
                "type_label": MEDIATION_TYPES[code],
            }
        )
    mediation = pd.DataFrame(rows)
    return {
        "indirect": indirect,
        "total_indirect": total_ind,
        "total_effects": total,
        "mediation": mediation,
    }
