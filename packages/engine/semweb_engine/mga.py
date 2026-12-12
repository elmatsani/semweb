"""Analisis multigrup (MGA): membandingkan model PLS antar dua kelompok responden.

Langkah (Hair et al. 2024, *Advanced Issues in PLS-SEM*, bab 4; Henseler et al. 2016):

1. Model diestimasi terpisah untuk kelompok A dan B (data sudah disiapkan bersama, mis.
   penggantian nilai hilang dengan rata-rata seluruh data, seperti ``seminr``).
2. Bootstrapping di tiap kelompok memberi SE, t, p, dan CI koefisien jalur per kelompok.
3. Uji beda koefisien jalur (A - B):

   * **PLS-MGA Henseler** (Henseler et al. 2009), rumus sama dengan
     ``seminr::estimate_pls_mga``; ``seminr`` melaporkan p satu arah (H1: A > B), di sini
     juga diberi p dua arah = 2 · min(p, 1 - p).
   * **Uji t parametrik** (Keil et al. 2000), mengasumsikan varians sama.
   * **Uji t Welch-Satterthwaite**, tanpa asumsi varians sama.
   * **Uji permutasi** (Chin & Dibbern 2010): label kelompok diacak ulang; p = proporsi
     beda permutasi yang |beda| >= |beda asli|.

4. **MICOM** (Henseler et al. 2016) dari permutasi yang sama:

   * Langkah 2 (invariansi komposisi): c = korelasi skor konstruk (data gabungan) memakai
     bobot kelompok A dan bobot kelompok B; terpenuhi bila c >= kuantil 5% permutasi.
   * Langkah 3 (kesetaraan rata-rata dan varians): skor dari model data gabungan; beda rata-rata
     dan beda log varians A - B dibandingkan dengan interval permutasi 2,5%-97,5%.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from .bootstrap import bootstrap
from .data import PreparedData, prepare_data
from .errors import DataError, EstimationError, ModelError
from .estimate import PLSResult, PLSSettings, _Structure, estimate, estimate_core
from .model import ModelSpec

MIN_GROUP_SIZE = 10


@dataclass
class MGAResult:
    group_column: str
    groups: tuple[str, str]
    n: tuple[int, int]
    n_boot: int
    n_perm: int
    seed: int
    pooled: PLSResult
    group_results: tuple[PLSResult, PLSResult]
    # Indeks "X -> Y". Kolom: from, to, overall, beta_a, beta_b, diff, se_a, se_b, t_a, t_b,
    # p_a, p_b, p_henseler, p_henseler_one, t_param, p_param, t_welch, df_welch, p_welch, p_perm.
    paths: pd.DataFrame
    # Indeks nama konstruk. Kolom: r2_a, r2_b (konstruk endogen saja).
    r_squared: pd.DataFrame
    # Indeks "indikator <- konstruk". Kolom: loading_a, loading_b, weight_a, weight_b.
    outer: pd.DataFrame
    # Indeks konstruk. Kolom: c, c_q05, compositional, mean_diff, mean_lo, mean_hi, p_mean,
    # equal_mean, var_diff, var_lo, var_hi, p_var, equal_var, invariance ("full"/"partial"/"none").
    micom: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


def group_labels(values: pd.Series) -> pd.Series:
    """Label kelompok sebagai teks; angka bulat ditulis tanpa ``.0``."""

    def fmt(v: object) -> str:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).strip()

    return values.map(fmt)


def split_groups(
    data: pd.DataFrame,
    spec: ModelSpec,
    group_column: str,
    groups: tuple[str, str],
    settings: PLSSettings,
) -> tuple[PreparedData, np.ndarray]:
    """Siapkan data gabungan (hanya baris kedua kelompok) dan vektor boolean kelompok A."""
    if group_column not in data.columns:
        raise DataError(f"Kolom kelompok '{group_column}' tidak ada di data.")
    if group_column in spec.indicators:
        raise DataError(f"Kolom kelompok '{group_column}' dipakai sebagai indikator model.")
    a, b = (str(g).strip() for g in groups)
    if a == b:
        raise DataError("Pilih dua kelompok yang berbeda.")
    labels = group_labels(data[group_column].dropna())
    frame = data.loc[labels.index]
    labels = labels.loc[frame.index]
    keep = labels.isin([a, b])
    frame, labels = frame[keep], labels[keep]
    if settings.missing == "casewise":
        num = frame[list(spec.indicators)].apply(pd.to_numeric, errors="coerce")
        if settings.missing_value is not None:
            num = num.mask(num == settings.missing_value)
        complete = num.notna().all(axis=1)
        frame, labels = frame[complete], labels[complete]
    in_a = (labels == a).to_numpy()
    for name, count in ((a, int(in_a.sum())), (b, int((~in_a).sum()))):
        if count < MIN_GROUP_SIZE:
            raise DataError(
                f"Kelompok '{name}' hanya punya {count} responden; MGA butuh minimal "
                f"{MIN_GROUP_SIZE} per kelompok (disarankan jauh lebih banyak)."
            )
    prepared = prepare_data(frame, spec, settings.missing, settings.missing_value)
    return prepared, in_a


def _subset(prepared: PreparedData, rows: np.ndarray) -> PreparedData:
    return PreparedData(prepared.frame[rows].reset_index(drop=True), int(rows.sum()))


def henseler_p(beta_a_mean: float, beta_b_mean: float, boot_a: np.ndarray, boot_b: np.ndarray):
    """p PLS-MGA Henseler satu arah (H1: A > B), rumus ``seminr::estimate_pls_mga``."""
    j = min(len(boot_a), len(boot_b))
    a, b = boot_a[:j], boot_b[:j]
    comp = (2 * beta_a_mean - a - 2 * beta_b_mean)[:, None] + b[None, :]
    return 1 - float((comp > 0).sum()) / j**2


def _perm_chunk(
    raw: np.ndarray,
    st: _Structure,
    settings: PLSSettings,
    perms: np.ndarray,
    x_pooled: np.ndarray,
    scores_pooled: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Untuk tiap permutasi (baris boolean "masuk kelompok A"): beda jalur, c, beda mean/var."""
    path_pos = np.nonzero(st.inner)
    m, k = perms.shape[0], len(st.constructs)
    diffs = np.full((m, len(path_pos[0])), np.nan)
    cs = np.full((m, k), np.nan)
    means = np.full((m, k), np.nan)
    vars_ = np.full((m, k), np.nan)
    ok = np.zeros(m, dtype=bool)
    for r in range(m):
        in_a = perms[r]
        try:
            ca = estimate_core(raw[in_a], st, settings)
            cb = estimate_core(raw[~in_a], st, settings)
        except EstimationError:
            continue
        diffs[r] = ca.paths[path_pos] - cb.paths[path_pos]
        cs[r] = _composite_corr(x_pooled, ca.weights, cb.weights)
        means[r], vars_[r] = _mean_var_diff(scores_pooled, in_a)
        ok[r] = True
    return diffs, cs, means, vars_, ok


def _composite_corr(x: np.ndarray, wa: np.ndarray, wb: np.ndarray) -> np.ndarray:
    sa, sb = x @ wa, x @ wb
    sa = sa - sa.mean(axis=0)
    sb = sb - sb.mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (sa * sb).sum(axis=0) / np.sqrt((sa * sa).sum(axis=0) * (sb * sb).sum(axis=0))


def _mean_var_diff(scores: np.ndarray, in_a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a, b = scores[in_a], scores[~in_a]
    mean = a.mean(axis=0) - b.mean(axis=0)
    var = np.log(a.var(axis=0, ddof=1)) - np.log(b.var(axis=0, ddof=1))
    return mean, var


def mga(
    data: pd.DataFrame,
    spec: ModelSpec,
    group_column: str,
    groups: tuple[str, str],
    settings: PLSSettings | None = None,
    n_boot: int = 500,
    n_perm: int = 500,
    seed: int = 1,
    on_progress: Callable[[int], None] | None = None,
    n_workers: int = 1,
) -> MGAResult:
    """Analisis multigrup dua kelompok.

    ``groups`` berisi dua label kelompok sebagaimana tertulis di kolom ``group_column``
    (angka bulat ditulis tanpa ``.0``, mis. ``("1", "2")``). ``on_progress`` menerima jumlah
    langkah selesai dari total ``2 * n_boot + n_perm``.
    """
    settings = settings or PLSSettings()
    if spec.interactions:
        raise ModelError(
            "Analisis multigrup belum mendukung model dengan efek moderasi. "
            "Hapus konstruk interaksi terlebih dahulu."
        )
    if n_boot < 10 or n_perm < 10:
        raise ValueError("Jumlah bootstrap dan permutasi minimal 10.")
    spec.validate(data.columns)
    prepared, in_a = split_groups(data, spec, group_column, groups, settings)
    names = (str(groups[0]).strip(), str(groups[1]).strip())

    done = 0

    def step(base: int) -> Callable[[int], None]:
        def cb(k: int) -> None:
            if on_progress:
                on_progress(base + k)

        return cb

    pooled = estimate(prepared, spec, settings)
    results = []
    boots = []
    for g, rows in enumerate((in_a, ~in_a)):
        sub = _subset(prepared, rows)
        try:
            res = estimate(sub, spec, settings)
            boot = bootstrap(
                sub,
                spec,
                settings,
                n=n_boot,
                seed=seed + g,
                on_progress=step(done),
                n_workers=n_workers,
            )
        except EstimationError as exc:
            raise EstimationError(f"Kelompok '{names[g]}': {exc}") from exc
        results.append(res)
        boots.append(boot)
        done += n_boot

    st = pooled._st
    raw = prepared.frame[st.base_indicators].to_numpy(dtype=float)
    x_pooled = pooled.core.x  # termasuk skor dimensi HOC (tahap 1) bila ada
    scores_pooled = pooled.core.scores
    rng = np.random.default_rng(seed + 7919)
    perms = np.array([rng.permutation(in_a) for _ in range(n_perm)])
    chunk_size = max(1, min(25, -(-n_perm // max(1, n_workers * 4))))
    chunks = [perms[i : i + chunk_size] for i in range(0, n_perm, chunk_size)]
    outs: list = [None] * len(chunks)
    if n_workers > 1 and len(chunks) > 1:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futures = [
                pool.submit(_perm_chunk, raw, st, settings, c, x_pooled, scores_pooled)
                for c in chunks
            ]
            try:
                for k, fut in enumerate(futures):
                    outs[k] = fut.result()
                    done += len(chunks[k])
                    step(0)(done)
            except BaseException:
                for f in futures:
                    f.cancel()
                raise
    else:
        for k, c in enumerate(chunks):
            outs[k] = _perm_chunk(raw, st, settings, c, x_pooled, scores_pooled)
            done += len(c)
            step(0)(done)
    p_diffs, p_c, p_mean, p_var, ok = (np.concatenate([o[i] for o in outs]) for i in range(5))
    p_diffs, p_c, p_mean, p_var = p_diffs[ok], p_c[ok], p_mean[ok], p_var[ok]
    warnings: list[str] = []
    if not ok.all():
        warnings.append(f"{int((~ok).sum())} dari {n_perm} permutasi gagal diestimasi.")
    if ok.sum() < 2:
        raise EstimationError("Hampir semua permutasi gagal diestimasi.")

    ra, rb = results
    ba, bb = boots
    na, nb = int(in_a.sum()), int((~in_a).sum())
    path_pos = np.nonzero(st.inner)
    rows = []
    labels = []
    for m, (i, j) in enumerate(zip(*path_pos, strict=True)):
        src, dst = st.constructs[i], st.constructs[j]
        label = f"{src} -> {dst}"
        b1, b2 = float(ra.core.paths[i, j]), float(rb.core.paths[i, j])
        sa = ba.paths.loc[label]
        sb = bb.paths.loc[label]
        se1, se2 = float(sa["sd"]), float(sb["sd"])
        diff = b1 - b2
        p_one = henseler_p(
            float(sa["mean"]),
            float(sb["mean"]),
            ba.samples["paths"][:, m],
            bb.samples["paths"][:, m],
        )
        pooled_se = np.sqrt(
            (na - 1) ** 2 / (na + nb - 2) * se1**2 + (nb - 1) ** 2 / (na + nb - 2) * se2**2
        ) * np.sqrt(1 / na + 1 / nb)
        t_param = diff / pooled_se
        p_param = 2 * stats.t.sf(abs(t_param), df=na + nb - 2)
        welch_se = np.sqrt(se1**2 + se2**2)
        t_welch = diff / welch_se
        df_welch = (se1**2 + se2**2) ** 2 / (se1**4 / (na - 1) + se2**4 / (nb - 1))
        p_welch = 2 * stats.t.sf(abs(t_welch), df=df_welch)
        p_perm = float(np.mean(np.abs(p_diffs[:, m]) >= abs(diff) - 1e-12))
        rows.append(
            {
                "from": src,
                "to": dst,
                "overall": float(pooled.core.paths[i, j]),
                "beta_a": b1,
                "beta_b": b2,
                "diff": diff,
                "se_a": se1,
                "se_b": se2,
                "t_a": float(sa["t"]),
                "t_b": float(sb["t"]),
                "p_a": float(sa["p"]),
                "p_b": float(sb["p"]),
                "p_henseler": 2 * min(p_one, 1 - p_one),
                "p_henseler_one": p_one,
                "t_param": float(t_param),
                "p_param": float(p_param),
                "t_welch": float(t_welch),
                "df_welch": float(df_welch),
                "p_welch": float(p_welch),
                "p_perm": p_perm,
            }
        )
        labels.append(label)
    paths = pd.DataFrame(rows, index=labels)

    r2 = pd.DataFrame(
        {"r2_a": ra.r_squared["r2"], "r2_b": rb.r_squared["r2"]}, index=ra.r_squared.index
    )
    outer_rows = {}
    for c in spec.constructs:
        for ind in c.indicators:
            outer_rows[f"{ind} <- {c.name}"] = {
                "loading_a": float(ra.outer_loadings.loc[ind, c.name]),
                "loading_b": float(rb.outer_loadings.loc[ind, c.name]),
                "weight_a": float(ra.outer_weights.loc[ind, c.name]),
                "weight_b": float(rb.outer_weights.loc[ind, c.name]),
            }
    outer = pd.DataFrame.from_dict(outer_rows, orient="index")

    c0 = _composite_corr(x_pooled, ra.core.weights, rb.core.weights)
    m0, v0 = _mean_var_diff(scores_pooled, in_a)
    micom_rows = {}
    for k, name in enumerate(st.constructs):
        c_q05 = float(np.quantile(p_c[:, k], 0.05))
        mean_lo, mean_hi = np.quantile(p_mean[:, k], [0.025, 0.975])
        var_lo, var_hi = np.quantile(p_var[:, k], [0.025, 0.975])
        single = len(spec.construct(name).indicators) == 1
        comp = bool(single or c0[k] >= c_q05 - 1e-12)
        eq_mean = bool(mean_lo <= m0[k] <= mean_hi)
        eq_var = bool(var_lo <= v0[k] <= var_hi)
        micom_rows[name] = {
            "c": 1.0 if single else float(c0[k]),
            "c_q05": 1.0 if single else c_q05,
            "p_c": 1.0 if single else float(np.mean(p_c[:, k] <= c0[k] + 1e-12)),
            "compositional": comp,
            "mean_diff": float(m0[k]),
            "mean_lo": float(mean_lo),
            "mean_hi": float(mean_hi),
            "p_mean": float(np.mean(np.abs(p_mean[:, k]) >= abs(m0[k]) - 1e-12)),
            "equal_mean": eq_mean,
            "var_diff": float(v0[k]),
            "var_lo": float(var_lo),
            "var_hi": float(var_hi),
            "p_var": float(np.mean(np.abs(p_var[:, k]) >= abs(v0[k]) - 1e-12)),
            "equal_var": eq_var,
            "invariance": "full" if comp and eq_mean and eq_var else "partial" if comp else "none",
        }
    micom = pd.DataFrame.from_dict(micom_rows, orient="index")
    if (micom["invariance"] == "none").any():
        bad = ", ".join(micom.index[micom["invariance"] == "none"])
        warnings.append(
            f"Invariansi komposisi (MICOM langkah 2) tidak terpenuhi untuk: {bad}. "
            "Perbandingan jalur yang melibatkan konstruk ini perlu ditafsirkan hati-hati."
        )
    warnings += [w for w in ba.warnings + bb.warnings]
    for name, count in zip(names, (na, nb), strict=True):
        if count < 30:
            warnings.append(f"Kelompok '{name}' hanya {count} responden; hasil MGA kurang stabil.")

    return MGAResult(
        group_column=group_column,
        groups=names,
        n=(na, nb),
        n_boot=n_boot,
        n_perm=n_perm,
        seed=seed,
        pooled=pooled,
        group_results=(ra, rb),
        paths=paths,
        r_squared=r2,
        outer=outer,
        micom=micom,
        warnings=warnings,
    )
