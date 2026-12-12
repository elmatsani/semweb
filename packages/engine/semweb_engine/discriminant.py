"""Validitas diskriminan: HTMT dan kriteria Fornell-Larcker."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from .estimate import PLSResult


def htmt(result: PLSResult) -> pd.DataFrame:
    """Heterotrait-monotrait ratio (Henseler, Ringle & Sarstedt, 2015).

    Memakai nilai absolut korelasi, sama dengan seminr. Matriks simetris dengan
    diagonal kosong (NaN). Konstruk satu indikator memakai rata-rata monotrait = 1.
    """
    x = result.core.x
    corr = np.abs(np.corrcoef(x, rowvar=False))
    names = result.constructs
    blocks = [[result.indicators.index(i) for i in c.indicators] for c in result.spec.constructs]

    mono = []
    for b in blocks:
        if len(b) < 2:
            mono.append(1.0)
            continue
        sub = corr[np.ix_(b, b)]
        iu = np.triu_indices(len(b), k=1)
        mono.append(float(sub[iu].mean()))

    k = len(names)
    formative = [c.mode == "formative" for c in result.spec.constructs]
    out = np.full((k, k), np.nan)
    for i in range(k):
        for j in range(i + 1, k):
            # HTMT mengasumsikan model reflektif; konstruk formatif dikosongkan.
            if formative[i] or formative[j]:
                continue
            hetero = float(corr[np.ix_(blocks[i], blocks[j])].mean())
            out[i, j] = out[j, i] = hetero / np.sqrt(mono[i] * mono[j])
    return pd.DataFrame(out, index=names, columns=names)


def fornell_larcker(result: PLSResult) -> pd.DataFrame:
    """Matriks Fornell-Larcker: akar AVE di diagonal, korelasi konstruk di segitiga bawah,
    segitiga atas kosong (NaN)."""
    cor = result.construct_correlations.to_numpy().copy()
    cor[np.triu_indices_from(cor, k=1)] = np.nan
    np.fill_diagonal(cor, np.sqrt(result.reliability["ave"].to_numpy()))
    return pd.DataFrame(cor, index=result.constructs, columns=result.constructs)
