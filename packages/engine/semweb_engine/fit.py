"""Ukuran kecocokan model (model fit): SRMR, d_ULS, d_G, Chi² dan NFI.

Matriks korelasi indikator tersirat model (model-implied) disusun seperti ``cSEM::fit``
(Henseler et al., 2014; Dijkstra & Henseler, 2015):

* Konstruk reflektif dianggap common factor: korelasi tersirat = Λ' Φ Λ + Θ, dengan
  Θ = 1 - jumlah kuadrat loading.
* Indikator dalam satu blok konstruk formatif (komposit) memakai korelasi empirisnya.
* Model jenuh (*saturated*): Φ = korelasi antar konstruk hasil estimasi (terkoreksi bila PLSc).
* Model estimasi (*estimated*): Φ disusun dari koefisien jalur (model struktural rekursif).

d_G memakai logaritma natural sesuai Dijkstra & Henseler (2015) dan SmartPLS (``cSEM`` memakai
logaritma basis 10). Chi² = (N - 1) · F_ML; NFI = 1 - Chi²/Chi²_null dengan model nol
berupa matriks identitas.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .estimate import PLSResult

MEASURES = ["srmr", "d_uls", "d_g", "chi2", "nfi"]


@dataclass
class ModelFit:
    """Ukuran kecocokan model jenuh dan model estimasi."""

    # index: srmr, d_uls, d_g, chi2, nfi; kolom: saturated, estimated
    table: pd.DataFrame
    n: int
    n_indicators: int
    warnings: list[str] = field(default_factory=list)

    @property
    def srmr(self) -> float:
        return float(self.table.loc["srmr", "estimated"])


def _cov2cor(m: np.ndarray) -> np.ndarray:
    d = np.sqrt(np.diag(m))
    return m / np.outer(d, d)


def _construct_vcv(result: PLSResult) -> np.ndarray:
    core = result.core
    k = len(result.constructs)
    cor = np.corrcoef(core.scores, rowvar=False).reshape(k, k)
    if core.rho is not None:  # PLSc: korelasi terkoreksi atenuasi
        cor = cor / np.sqrt(np.outer(core.rho, core.rho))
        np.fill_diagonal(cor, 1.0)
    return cor


def _estimated_vcv(result: PLSResult, phi_all: np.ndarray) -> np.ndarray:
    st = result._st
    k = len(result.constructs)
    endo = list(st.endogenous)
    exo = [j for j in range(k) if j not in endo]
    paths = result.core.paths  # paths[i, j]: i -> j
    b = paths[np.ix_(endo, endo)].T
    gamma = paths[np.ix_(exo, endo)].T
    phi = phi_all[np.ix_(exo, exo)]
    eye = np.eye(len(endo))
    zeta = np.diag([1.0 - float(paths[:, j] @ phi_all[:, j]) for j in endo])
    inv = np.linalg.inv(eye - b)
    exo_endo = phi @ gamma.T @ inv.T
    endo_endo = inv @ (gamma @ phi @ gamma.T + zeta) @ inv.T
    np.fill_diagonal(endo_endo, 1.0)
    out = np.zeros((k, k))
    out[np.ix_(exo, exo)] = phi
    out[np.ix_(exo, endo)] = exo_endo
    out[np.ix_(endo, exo)] = exo_endo.T
    out[np.ix_(endo, endo)] = endo_endo
    # Simetris: pakai segitiga atas seperti cSEM.
    upper = np.triu(out)
    return upper + np.triu(out, 1).T


def _implied(result: PLSResult, s: np.ndarray, phi: np.ndarray) -> np.ndarray:
    st = result._st
    lam = (result.core.loadings * st.outer_mask).T  # k x p
    theta = np.diag(np.diag(s) - np.diag(lam.T @ lam))
    sigma = lam.T @ phi @ lam + theta
    sigma = np.triu(sigma) + np.triu(sigma, 1).T
    composite = [
        result.constructs.index(c.name) for c in result.spec.constructs if c.mode == "formative"
    ]
    if composite:
        m = st.outer_mask[:, composite]
        same = (m @ m.T) > 0
        sigma[same] = s[same]
    return sigma


def _measures(s: np.ndarray, sigma: np.ndarray, n: int, f_null: float) -> dict[str, float]:
    p = s.shape[0]
    diff = _cov2cor(s) - _cov2cor(sigma)
    tri = np.tril_indices(p)
    srmr = float(np.sqrt(np.mean(diff[tri] ** 2)))
    d_uls = float(0.5 * np.sum((s - sigma) ** 2))
    eig = np.linalg.eigvals(np.linalg.solve(s, sigma)).real
    d_g = float(0.5 * np.sum(np.log(eig) ** 2))
    prod = s @ np.linalg.inv(sigma)
    sign, logdet = np.linalg.slogdet(prod)
    f_ml = float(np.trace(prod) - logdet - p) if sign > 0 else float("nan")
    chi2 = (n - 1) * f_ml
    nfi = (f_null - f_ml) / f_null
    return {"srmr": srmr, "d_uls": d_uls, "d_g": d_g, "chi2": chi2, "nfi": nfi}


def model_fit(result: PLSResult) -> ModelFit:
    """Hitung SRMR, d_ULS, d_G, Chi² dan NFI untuk model jenuh dan model estimasi.

    Belum didukung untuk model dengan konstruk interaksi (moderasi) atau konstruk orde tinggi.
    """
    spec = result.spec
    if spec.interactions:
        raise ValueError("Model fit belum tersedia untuk model dengan moderasi.")
    if spec.higher_order:
        raise ValueError("Model fit belum tersedia untuk model dengan konstruk orde tinggi.")
    x = result.core.x
    n, p = x.shape
    s = np.corrcoef(x, rowvar=False)
    _, logdet_s = np.linalg.slogdet(s)
    f_null = float(-logdet_s)  # tr(S) - ln det S - p dengan Σ = I
    phi = _construct_vcv(result)
    sat = _measures(s, _implied(result, s, phi), n, f_null)
    if result.core.paths.any():
        est = _measures(s, _implied(result, s, _estimated_vcv(result, phi)), n, f_null)
    else:
        est = dict(sat)
    table = pd.DataFrame({"saturated": sat, "estimated": est}).loc[MEASURES]
    warnings = []
    if not np.isfinite(table.to_numpy()).all():
        warnings.append(
            "Sebagian ukuran model fit tidak bisa dihitung karena matriks korelasi tersirat "
            "tidak definit positif."
        )
    return ModelFit(table, n, p, warnings)
