"""Importance-Performance Map Analysis (IPMA).

Mengikuti Ringle & Sarstedt (2016) dan ``cSEM::doIPMA``:

1. Indikator diskalakan ulang ke 0-100: ``(x - min) / (max - min) * 100``. ``min``/``max``
   adalah rentang skala kuesioner (mis. 1 dan 5) bila diberikan, atau nilai terkecil/terbesar
   yang teramati di data.
2. Bobot luar tak terstandar = bobot baku / SD indikator (skala 0-100), lalu dinormalkan agar
   berjumlah 1 per konstruk. Skor konstruk 0-100 = indikator 0-100 · bobot ternormalisasi.
3. **Performa** = rata-rata skor 0-100 (konstruk) atau rata-rata indikator 0-100.
4. **Kepentingan** konstruk = efek total tak terstandar terhadap konstruk sasaran
   (efek total baku · SD skor sasaran / SD skor prediktor). Kepentingan indikator = bobot
   ternormalisasinya · kepentingan konstruknya.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .errors import ModelError
from .estimate import PLSResult


@dataclass
class IPMAResult:
    target: str
    scale_min: float | None
    scale_max: float | None
    target_performance: float
    # Indeks konstruk prediktor. Kolom: importance, performance, total_effect (baku).
    constructs: pd.DataFrame
    # Indeks indikator prediktor. Kolom: construct, importance, performance, weight
    # (bobot ternormalisasi).
    indicators: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


def ipma(
    result: PLSResult,
    target: str,
    scale_min: float | None = None,
    scale_max: float | None = None,
) -> IPMAResult:
    """IPMA untuk konstruk sasaran ``target`` (biasanya konstruk endogen utama)."""
    spec = result.spec
    if spec.interactions:
        raise ModelError("IPMA belum tersedia untuk model dengan efek moderasi.")
    if spec.higher_order:
        raise ModelError("IPMA belum tersedia untuk model dengan konstruk orde tinggi.")
    if target not in spec.endogenous:
        raise ModelError(f"Konstruk sasaran IPMA harus konstruk endogen; '{target}' bukan.")
    if (scale_min is None) != (scale_max is None):
        raise ValueError("Isi batas bawah dan batas atas skala sekaligus, atau kosongkan keduanya.")
    if scale_min is not None and scale_max is not None and not scale_max > scale_min:
        raise ValueError("Batas atas skala harus lebih besar dari batas bawah.")

    items = spec.indicators
    raw = result.data.frame[items].to_numpy(dtype=float)
    warnings: list[str] = []
    if scale_min is None:
        lo, hi = raw.min(axis=0), raw.max(axis=0)
    else:
        lo = np.full(raw.shape[1], float(scale_min))
        hi = np.full(raw.shape[1], float(scale_max))
        outside = [
            i for i in range(len(items)) if raw[:, i].min() < lo[i] or raw[:, i].max() > hi[i]
        ]
        if outside:
            warnings.append(
                "Ada nilai di luar rentang skala "
                f"{scale_min:g}-{scale_max:g} pada: " + ", ".join(items[i] for i in outside) + "."
            )
    x = (raw - lo) / (hi - lo) * 100

    constructs = result.constructs
    k = len(constructs)
    w_std = result.core.weights[: len(items)]  # baris = indikator data (urutan spec.indicators)
    w_un = w_std / x.std(axis=0, ddof=1)[:, None]
    sums = w_un.sum(axis=0)
    w_norm = np.divide(w_un, sums, out=np.zeros_like(w_un), where=sums != 0)
    scores = x @ w_norm
    if np.any(w_std[result._st.outer_mask[: len(items)].astype(bool)] < 0):
        neg = sorted(
            {
                f"{items[i]} ({constructs[j]})"
                for i, j in zip(*np.nonzero(result._st.outer_mask[: len(items)]), strict=True)
                if w_std[i, j] < 0
            }
        )
        warnings.append(
            "Bobot luar negatif pada "
            + ", ".join(neg)
            + "; hasil IPMA perlu ditafsirkan hati-hati "
            "(indikator sebaiknya searah)."
        )

    te = result.total_effects.to_numpy()
    sd = scores.std(axis=0, ddof=1)
    t = constructs.index(target)
    rows = {}
    for i in range(k):
        if i == t or te[i, t] == 0:
            continue
        rows[constructs[i]] = {
            "importance": float(te[i, t] * sd[t] / sd[i]),
            "performance": float(scores[:, i].mean()),
            "total_effect": float(te[i, t]),
        }
    cons = pd.DataFrame.from_dict(
        rows, orient="index", columns=["importance", "performance", "total_effect"]
    )
    ind_rows = {}
    for c in spec.constructs:
        if c.name not in rows:
            continue
        j = constructs.index(c.name)
        for ind in c.indicators:
            r = items.index(ind)
            ind_rows[ind] = {
                "construct": c.name,
                "importance": float(w_norm[r, j] * rows[c.name]["importance"]),
                "performance": float(x[:, r].mean()),
                "weight": float(w_norm[r, j]),
            }
    inds = pd.DataFrame.from_dict(
        ind_rows, orient="index", columns=["construct", "importance", "performance", "weight"]
    )
    return IPMAResult(
        target=target,
        scale_min=scale_min,
        scale_max=scale_max,
        target_performance=float(scores[:, t].mean()),
        constructs=cons,
        indicators=inds,
        warnings=warnings,
    )
