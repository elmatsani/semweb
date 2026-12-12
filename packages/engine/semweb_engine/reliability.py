"""Reliabilitas dan validitas konvergen konstruk reflektif.

* Cronbach's alpha dari matriks korelasi indikator.
* Composite reliability rho_C (Dillon-Goldstein).
* rho_A (Dijkstra & Henseler, 2015).
* AVE (Fornell & Larcker, 1981).

Konstruk satu indikator diberi nilai 1 untuk semua ukuran (konvensi seminr/SmartPLS).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from .estimate import PLSResult


def cronbach_alpha(corr: np.ndarray) -> float:
    k = corr.shape[0]
    if k < 2:
        return 1.0
    return float(k / (k - 1) * (1 - np.trace(corr) / corr.sum()))


def rho_c(loadings: np.ndarray) -> float:
    if len(loadings) < 2:
        return 1.0
    s = loadings.sum() ** 2
    return float(s / (s + (1 - loadings**2).sum()))


def ave(loadings: np.ndarray) -> float:
    if len(loadings) < 2:
        return 1.0
    return float((loadings**2).mean())


def rho_a(weights: np.ndarray, corr: np.ndarray) -> float:
    if len(weights) < 2:
        return 1.0
    w = weights.ravel()
    s = corr.copy()
    np.fill_diagonal(s, 0)
    aa = np.outer(w, w)
    np.fill_diagonal(aa, 0)
    return float((w @ w) ** 2 * (w @ s @ w) / (w @ aa @ w))


def reliability_table(result: PLSResult) -> pd.DataFrame:
    """Tabel per konstruk: alpha, rho_c, rho_a, ave."""
    x = result.core.x
    rows = {}
    for j, c in enumerate(result.blocks):
        idx = [result.indicators.index(i) for i in c.indicators]
        corr = np.corrcoef(x[:, idx], rowvar=False).reshape(len(idx), len(idx))
        lam = result.core.loadings[idx, j]
        w = result.core.weights[idx, j]
        if c.mode == "formative" or c.name in result.interaction_constructs:
            # Ukuran reliabilitas/validitas konvergen tidak berlaku untuk konstruk formatif
            # maupun konstruk interaksi (moderasi).
            rows[c.name] = {"alpha": np.nan, "rho_c": np.nan, "rho_a": np.nan, "ave": np.nan}
            continue
        rows[c.name] = {
            "alpha": cronbach_alpha(corr),
            "rho_c": rho_c(lam),
            "rho_a": rho_a(w, corr),
            "ave": ave(lam),
        }
    return pd.DataFrame.from_dict(rows, orient="index")
