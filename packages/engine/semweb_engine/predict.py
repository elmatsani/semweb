"""PLSpredict: evaluasi kemampuan prediksi di luar sampel (Shmueli et al., 2016; 2019).

Data dibagi menjadi ``k`` lipatan (fold). Untuk tiap lipatan, model diestimasi pada
lipatan lain (data latih), lalu indikator konstruk endogen di lipatan uji diprediksi:

1. data uji distandardisasi dengan rata-rata dan SD data latih,
2. skor konstruk = X · W (bobot luar data latih),
3. skor konstruk endogen diprediksi dari antesedennya dengan koefisien jalur:
   ``DA`` (direct antecedents, bawaan seminr) atau ``EA`` (earliest antecedents),
4. indikator = skor prediksi · loading, lalu dikembalikan ke skala asli.

Sebagai pembanding (benchmark) dipakai regresi linear (LM) setiap indikator endogen pada
indikator konstruk anteseden. Langkah dan hasil RMSE/MAE sama dengan
``seminr::predict_pls`` bila memakai pembagian lipatan yang sama.

Q²predict = 1 - SSE(PLS) / SSE(rata-rata data latih); > 0 berarti prediksi PLS lebih baik
daripada sekadar menebak rata-rata.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from .data import PreparedData, prepare_data
from .errors import EstimationError, ModelError
from .estimate import PLSSettings, _Structure, estimate_core
from .model import ModelSpec

Technique = Literal["DA", "EA"]


@dataclass
class PredictResult:
    k: int
    reps: int
    seed: int
    technique: Technique
    n: int
    # Satu baris per indikator endogen: construct, rmse/mae PLS dan LM, q2_predict.
    items: pd.DataFrame
    # Prediksi PLS di luar sampel (rata-rata antar pengulangan), skala asli.
    predictions: pd.DataFrame

    @property
    def summary(self) -> dict[str, object]:
        """Kekuatan prediksi menurut Shmueli et al. (2019), dibandingkan dengan LM (RMSE)."""
        items = self.items
        q2_ok = bool((items["q2_predict"] > 0).all())
        better = int((items["pls_rmse"] < items["lm_rmse"]).sum())
        total = len(items)
        if not q2_ok:
            level = "none"
        elif better == total:
            level = "high"
        elif better > total / 2:
            level = "medium"
        elif better > 0:
            level = "low"
        else:
            level = "none"
        return {"level": level, "better_than_lm": better, "items": total, "q2_all_positive": q2_ok}


def _order(st: _Structure) -> list[int]:
    """Urutan topologis konstruk endogen (anteseden selalu lebih dulu)."""
    done = {j for j in range(len(st.constructs)) if j not in st.endogenous}
    order: list[int] = []
    pending = list(st.endogenous)
    while pending:
        for j in pending:
            if all(a in done for a in st.antecedents[j]):
                order.append(j)
                done.add(j)
                pending.remove(j)
                break
        else:  # pragma: no cover - model sudah divalidasi tanpa siklus
            raise EstimationError("Model memuat siklus.")
    return order


def _predict_scores(
    scores: np.ndarray, paths: np.ndarray, st: _Structure, technique: Technique
) -> np.ndarray:
    out = scores.copy()
    if technique == "DA":
        for j in st.endogenous:
            out[:, j] = scores @ paths[:, j]
        return out
    for j in st.endogenous:
        out[:, j] = 0.0
    for j in _order(st):
        out[:, j] = out @ paths[:, j]
    return out


def _lm_predict(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> np.ndarray:
    xt = np.column_stack([np.ones(len(x_train)), x_train])
    beta = np.linalg.lstsq(xt, y_train, rcond=None)[0]
    return np.column_stack([np.ones(len(x_test)), x_test]) @ beta


def make_folds(n: int, k: int, rng: np.random.Generator) -> np.ndarray:
    """Nomor lipatan (0..k-1) tiap baris: baris diacak lalu dibagi ``k`` bagian berurutan."""
    order = rng.permutation(n)
    folds = np.empty(n, dtype=int)
    folds[order] = np.arange(n) * k // n
    return folds


def predict_pls(
    data: pd.DataFrame | PreparedData,
    spec: ModelSpec,
    settings: PLSSettings | None = None,
    k: int = 10,
    reps: int = 10,
    seed: int = 1,
    technique: Technique = "DA",
    folds: np.ndarray | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> PredictResult:
    """Jalankan PLSpredict dengan ``k`` lipatan diulang ``reps`` kali.

    ``folds`` (nomor lipatan tiap baris) dipakai untuk satu pengulangan dengan pembagian
    tertentu, misalnya agar sama dengan seminr. ``on_progress`` menerima jumlah lipatan selesai.
    """
    if technique not in ("DA", "EA"):
        raise ValueError("Teknik prediksi harus 'DA' atau 'EA'.")
    settings = settings or PLSSettings()
    spec.validate(None if isinstance(data, PreparedData) else data.columns)
    prepared = (
        data
        if isinstance(data, PreparedData)
        else prepare_data(data, spec, settings.missing, settings.missing_value, settings.center_by)
    )
    if spec.interactions:
        raise ModelError("PLSpredict belum tersedia untuk model dengan efek moderasi.")
    if spec.higher_order:
        raise ModelError("PLSpredict belum tersedia untuk model dengan konstruk orde tinggi.")
    if settings.consistent:
        raise ModelError("PLSpredict belum tersedia untuk Consistent PLS (PLSc).")
    st = _Structure.from_spec(spec)
    raw = prepared.frame[st.indicators].to_numpy(dtype=float)
    n, p = raw.shape
    if folds is not None:
        fold_sets = [np.asarray(folds) - np.min(folds)]
        k = int(fold_sets[0].max()) + 1
        reps = 1
    else:
        if not 2 <= k <= n:
            raise ValueError(f"Jumlah lipatan harus antara 2 dan {n}.")
        if reps < 1:
            raise ValueError("Jumlah pengulangan minimal 1.")
        rng = np.random.default_rng(seed)
        fold_sets = [make_folds(n, k, rng) for _ in range(reps)]
    if n // k < 2:
        raise ValueError("Data terlalu sedikit untuk jumlah lipatan ini.")

    endo_items = [i for j in st.endogenous for i in np.nonzero(st.outer_mask[:, j])[0]]
    endo_owner = {i: j for j in st.endogenous for i in np.nonzero(st.outer_mask[:, j])[0]}
    exo = [j for j in range(len(st.constructs)) if j not in st.endogenous]

    pls_pred = np.zeros((reps, n, p))
    lm_pred = np.zeros((reps, n, p))
    naive = np.zeros((reps, n, p))
    done = 0
    for r, fold in enumerate(fold_sets):
        for f in range(k):
            test = fold == f
            train = ~test
            xtr, xte = raw[train], raw[test]
            core = estimate_core(xtr, st, settings)
            mean = xtr.mean(axis=0)
            sd = xtr.std(axis=0, ddof=1)
            scores = ((xte - mean) / sd) @ core.weights
            pred = _predict_scores(scores, core.paths, st, technique)
            pls_pred[r][test] = (pred @ core.loadings.T) * sd + mean
            naive[r][test] = mean
            for j in st.endogenous:
                ante = st.antecedents[j] if technique == "DA" else exo
                xi = [i for a in ante for i in np.nonzero(st.outer_mask[:, a])[0]]
                yi = list(np.nonzero(st.outer_mask[:, j])[0])
                lm_pred[r][np.ix_(test, yi)] = _lm_predict(xtr[:, xi], xtr[:, yi], xte[:, xi])
            done += 1
            if on_progress:
                on_progress(done)

    pls_mean = pls_pred.mean(axis=0)
    lm_mean = lm_pred.mean(axis=0)
    naive_mean = naive.mean(axis=0)
    rows = []
    for i in endo_items:
        y = raw[:, i]
        e_pls = y - pls_mean[:, i]
        e_lm = y - lm_mean[:, i]
        e_naive = y - naive_mean[:, i]
        sse_naive = float(e_naive @ e_naive)
        rows.append(
            {
                "construct": st.constructs[endo_owner[i]],
                "indicator": st.indicators[i],
                "pls_rmse": float(np.sqrt(np.mean(e_pls**2))),
                "pls_mae": float(np.mean(np.abs(e_pls))),
                "lm_rmse": float(np.sqrt(np.mean(e_lm**2))),
                "lm_mae": float(np.mean(np.abs(e_lm))),
                "q2_predict": 1 - float(e_pls @ e_pls) / sse_naive if sse_naive > 0 else np.nan,
            }
        )
    items = pd.DataFrame(rows).set_index("indicator")
    predictions = pd.DataFrame(
        pls_mean[:, endo_items], columns=[st.indicators[i] for i in endo_items]
    )
    return PredictResult(k, reps, seed, technique, n, items, predictions)


@dataclass
class BlindfoldResult:
    omission_distance: int
    # Per konstruk endogen: sso, sse, q2 (construct cross-validated redundancy).
    constructs: pd.DataFrame
    warnings: list[str]


def blindfolding(
    data: pd.DataFrame | PreparedData,
    spec: ModelSpec,
    settings: PLSSettings | None = None,
    omission_distance: int = 7,
) -> BlindfoldResult:
    """Q² Stone-Geisser dengan blindfolding (construct cross-validated redundancy).

    Untuk tiap konstruk endogen, titik data indikatornya dinomori kolom demi kolom
    (indikator 1 kasus 1..n, lalu indikator 2 kasus 1..n, ...) lalu pada
    putaran ``d`` setiap titik ke-``D`` mulai dari ``d`` dihilangkan dan diganti rata-rata.
    Model diestimasi ulang, dan titik yang dihilangkan diprediksi dari skor konstruk
    anteseden: x̂ = loading × Σ(koefisien jalur × skor anteseden), dalam satuan baku.
    Q² = 1 - ΣSSE / ΣSSO (Hair et al., 2017, bab 6).
    """
    settings = settings or PLSSettings()
    if not 5 <= omission_distance <= 25:
        raise ValueError("Jarak penghilangan (omission distance) harus antara 5 dan 25.")
    spec.validate(None if isinstance(data, PreparedData) else data.columns)
    prepared = (
        data
        if isinstance(data, PreparedData)
        else prepare_data(data, spec, settings.missing, settings.missing_value, settings.center_by)
    )
    if spec.interactions:
        raise ModelError("Blindfolding belum tersedia untuk model dengan efek moderasi.")
    if spec.higher_order:
        raise ModelError("Blindfolding belum tersedia untuk model dengan konstruk orde tinggi.")
    if settings.consistent:
        raise ModelError("Blindfolding belum tersedia untuk Consistent PLS (PLSc).")
    st = _Structure.from_spec(spec)
    raw = prepared.frame[st.indicators].to_numpy(dtype=float)
    n = raw.shape[0]
    d_max = omission_distance
    xstd = (raw - raw.mean(axis=0)) / raw.std(axis=0, ddof=1)
    warnings = []
    if n % d_max == 0:
        warnings.append(
            f"Jumlah observasi ({n}) habis dibagi jarak penghilangan ({d_max}); Hair et al. "
            "menyarankan memilih jarak yang tidak membagi habis jumlah observasi."
        )
    rows = []
    for j in st.endogenous:
        items = list(np.nonzero(st.outer_mask[:, j])[0])
        m = len(items)
        pos = (np.arange(n)[:, None] + np.arange(m)[None, :] * n) % d_max  # n x m
        sse = sso = 0.0
        for d in range(d_max):
            omit = pos == d
            if not omit.any():
                continue
            mod = raw.copy()
            block = mod[:, items]
            for c in range(m):
                keep = ~omit[:, c]
                block[omit[:, c], c] = block[keep, c].mean()
            mod[:, items] = block
            core = estimate_core(mod, st, settings)
            yhat = core.scores @ core.paths[:, j]
            pred = yhat[:, None] * core.loadings[items, j][None, :]
            actual = xstd[:, items]
            sse += float(((actual - pred)[omit] ** 2).sum())
            sso += float((actual[omit] ** 2).sum())
        rows.append({"construct": st.constructs[j], "sso": sso, "sse": sse, "q2": 1 - sse / sso})
    frame = pd.DataFrame(rows).set_index("construct")
    return BlindfoldResult(d_max, frame, warnings)
