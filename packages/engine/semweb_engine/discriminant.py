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
    blocks, formative = htmt_layout(result)
    out = htmt_values(result.core.x, blocks, formative)
    names = result.constructs
    return pd.DataFrame(out, index=names, columns=names)


def htmt_layout(result: PLSResult) -> tuple[list[list[int]], list[bool]]:
    """Kolom ``core.x`` tiap blok dan penanda blok formatif, untuk :func:`htmt_values`."""
    blocks = [[result.indicators.index(i) for i in c.indicators] for c in result.blocks]
    return blocks, [c.mode == "formative" for c in result.blocks]


def htmt_values(x: np.ndarray, blocks: list[list[int]], formative: list[bool]) -> np.ndarray:
    """Matriks HTMT dari data terstandardisasi ``x`` (dipakai juga per resampel bootstrap)."""
    corr = np.abs(np.corrcoef(x, rowvar=False))
    mono = []
    for b in blocks:
        if len(b) < 2:
            mono.append(1.0)
            continue
        sub = corr[np.ix_(b, b)]
        iu = np.triu_indices(len(b), k=1)
        mono.append(float(sub[iu].mean()))

    k = len(blocks)
    out = np.full((k, k), np.nan)
    for i in range(k):
        for j in range(i + 1, k):
            # HTMT mengasumsikan model reflektif; konstruk formatif dikosongkan.
            if formative[i] or formative[j]:
                continue
            hetero = float(corr[np.ix_(blocks[i], blocks[j])].mean())
            out[i, j] = out[j, i] = hetero / np.sqrt(mono[i] * mono[j])
    return out


def fornell_larcker(result: PLSResult) -> pd.DataFrame:
    """Matriks Fornell-Larcker: akar AVE di diagonal, korelasi konstruk di segitiga bawah,
    segitiga atas kosong (NaN)."""
    cor = result.construct_correlations.to_numpy().copy()
    cor[np.triu_indices_from(cor, k=1)] = np.nan
    np.fill_diagonal(cor, np.sqrt(result.reliability["ave"].to_numpy()))
    return pd.DataFrame(cor, index=result.constructs, columns=result.constructs)
