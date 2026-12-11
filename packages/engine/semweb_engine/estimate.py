"""Algoritma PLS-SEM iteratif (Wold/Lohmöller) dan objek hasilnya.

Implementasi mengikuti langkah yang sama dengan ``seminr::simplePLS`` agar angka
bisa dibandingkan langsung dengan toleransi 1e-6:

1. Standardisasi indikator (mean 0, SD n-1 = 1); bobot luar awal = 1.
2. Outer approximation: skor = X·W, distandardisasi.
3. Inner approximation sesuai skema (path, factor, centroid), distandardisasi.
4. Update bobot luar Mode A (kovarians indikator dengan proksi dalam), lalu
   diskalakan agar skor konstruk ber-SD 1.
5. Ulangi sampai jumlah |perubahan bobot| < ``tol`` atau ``max_iter``.
6. Tahap akhir: loading, koefisien jalur (OLS), R².
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

import numpy as np
import pandas as pd

from .data import MissingMethod, PreparedData, prepare_data
from .errors import EstimationError
from .model import ModelSpec

Weighting = Literal["path", "factor", "centroid"]


@dataclass(frozen=True)
class PLSSettings:
    weighting: Weighting = "path"
    max_iter: int = 300
    tol: float = 1e-7
    missing: MissingMethod = "mean"
    missing_value: float | None = None


@dataclass
class _Structure:
    """Matriks struktur model yang dipakai berulang (juga di bootstrap)."""

    constructs: list[str]
    indicators: list[str]
    outer_mask: np.ndarray  # p x k, 1 bila indikator milik konstruk
    inner: np.ndarray  # k x k, inner[i, j] = 1 bila i -> j
    endogenous: list[int]
    antecedents: dict[int, list[int]]

    @classmethod
    def from_spec(cls, spec: ModelSpec) -> _Structure:
        constructs = spec.construct_names
        indicators = spec.indicators
        idx = {c: i for i, c in enumerate(constructs)}
        mask = np.zeros((len(indicators), len(constructs)))
        row = 0
        for j, c in enumerate(spec.constructs):
            for _ in c.indicators:
                mask[row, j] = 1.0
                row += 1
        inner = np.zeros((len(constructs), len(constructs)))
        for p in spec.paths:
            inner[idx[p.source], idx[p.target]] = 1.0
        endo = [idx[c] for c in spec.endogenous]
        ante = {j: [idx[a] for a in spec.antecedents(constructs[j])] for j in endo}
        return cls(constructs, indicators, mask, inner, endo, ante)


@dataclass
class CoreResult:
    """Hasil minimal satu estimasi; dipakai juga oleh bootstrap."""

    weights: np.ndarray  # p x k
    loadings: np.ndarray  # p x k (di luar blok = 0)
    paths: np.ndarray  # k x k
    r2: np.ndarray  # per konstruk endogen (urut _Structure.endogenous)
    scores: np.ndarray  # n x k
    x: np.ndarray  # n x p data terstandardisasi
    iterations: int
    converged: bool
    weight_diff: float


def _standardize(a: np.ndarray) -> np.ndarray:
    mean = a.mean(axis=0)
    sd = a.std(axis=0, ddof=1)
    if np.any(sd == 0) or not np.all(np.isfinite(sd)):
        raise EstimationError("Ada variabel tanpa variasi sehingga tidak bisa distandardisasi.")
    return (a - mean) / sd


def _solve(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    try:
        return np.linalg.solve(a, b)
    except np.linalg.LinAlgError as exc:
        raise EstimationError(
            "Matriks singular saat regresi antar konstruk; kemungkinan ada konstruk yang "
            "skornya identik atau berkorelasi sempurna."
        ) from exc


def _inner_weights(st: _Structure, scores: np.ndarray, scheme: Weighting) -> np.ndarray:
    k = len(st.constructs)
    cor = np.corrcoef(scores, rowvar=False).reshape(k, k)
    if scheme == "path":
        # successor -> korelasi; predecessor -> koefisien regresi berganda
        e = cor * st.inner.T
        for j in st.endogenous:
            a = st.antecedents[j]
            x = scores[:, a]
            e[a, j] = _solve(x.T @ x, x.T @ scores[:, j])
        return e
    adj = ((st.inner + st.inner.T) > 0).astype(float)
    if scheme == "factor":
        return cor * adj
    if scheme == "centroid":
        return np.sign(cor) * adj
    raise ValueError(f"Skema bobot dalam tidak dikenal: {scheme}")


def estimate_core(raw: np.ndarray, st: _Structure, settings: PLSSettings) -> CoreResult:
    """Estimasi PLS pada matriks data mentah ``raw`` (n x p, urutan kolom = st.indicators)."""
    n = raw.shape[0]
    x = _standardize(raw)
    w = st.outer_mask.copy()
    diff = np.inf
    converged = False
    it = 0
    for it in range(settings.max_iter + 1):  # noqa: B007 (dipakai setelah loop)
        y = _standardize(x @ w)
        e = _inner_weights(st, y, settings.weighting)
        z = _standardize(y @ e)
        last = w
        # Mode A: kovarians indikator (terstandardisasi) dengan proksi dalam
        w = (x.T @ (z - z.mean(axis=0)) / (n - 1)) * st.outer_mask
        # skalakan agar skor konstruk punya SD 1
        s = x @ w
        sd = np.sqrt((s * s).sum(axis=0) / max(1, n - 1))
        w = w / sd
        diff = float(np.abs(w - last).sum())
        if diff < settings.tol:
            converged = True
            break

    scores = x @ w
    sc = scores - scores.mean(axis=0)
    loadings = (x.T @ sc / (n - 1)) * st.outer_mask

    k = len(st.constructs)
    paths = np.zeros((k, k))
    r2 = np.zeros(len(st.endogenous))
    cor = np.corrcoef(scores, rowvar=False).reshape(k, k)
    for m, j in enumerate(st.endogenous):
        a = st.antecedents[j]
        xa = scores[:, a]
        beta = _solve(xa.T @ xa, xa.T @ scores[:, j])
        paths[a, j] = beta
        r2[m] = float(beta @ cor[a, j])

    return CoreResult(w, loadings, paths, r2, scores, x, it, converged, diff)


@dataclass
class PLSResult:
    """Hasil estimasi PLS-SEM lengkap dengan metrik evaluasi."""

    spec: ModelSpec
    settings: PLSSettings
    data: PreparedData
    core: CoreResult
    _st: _Structure = field(repr=False)

    # ------------------------------------------------------------ dasar
    @property
    def constructs(self) -> list[str]:
        return self._st.constructs

    @property
    def indicators(self) -> list[str]:
        return self._st.indicators

    @property
    def n(self) -> int:
        return self.data.n

    @property
    def iterations(self) -> int:
        """Indeks iterasi saat berhenti (konvensi sama dengan seminr)."""
        return self.core.iterations

    @property
    def converged(self) -> bool:
        return self.core.converged

    @property
    def warnings(self) -> list[str]:
        msgs = list(self.data.warnings)
        if not self.converged:
            msgs.append(
                f"Algoritma PLS belum konvergen setelah {self.settings.max_iter} iterasi; "
                "hasil perlu ditafsirkan dengan hati-hati."
            )
        return msgs

    def _frame(self, values: np.ndarray, rows: list[str], cols: list[str]) -> pd.DataFrame:
        return pd.DataFrame(values, index=rows, columns=cols)

    @cached_property
    def outer_weights(self) -> pd.DataFrame:
        return self._frame(self.core.weights, self.indicators, self.constructs)

    @cached_property
    def outer_loadings(self) -> pd.DataFrame:
        return self._frame(self.core.loadings, self.indicators, self.constructs)

    @cached_property
    def path_coefficients(self) -> pd.DataFrame:
        return self._frame(self.core.paths, self.constructs, self.constructs)

    @cached_property
    def scores(self) -> pd.DataFrame:
        return pd.DataFrame(self.core.scores, columns=self.constructs)

    @cached_property
    def construct_correlations(self) -> pd.DataFrame:
        return self.scores.corr()

    @cached_property
    def cross_loadings(self) -> pd.DataFrame:
        k = len(self.constructs)
        x = self.core.x
        p = x.shape[1]
        c = np.corrcoef(np.hstack([x, self.core.scores]), rowvar=False)[:p, p : p + k]
        return self._frame(c, self.indicators, self.constructs)

    @cached_property
    def r_squared(self) -> pd.DataFrame:
        """R² dan R² adjusted untuk tiap konstruk endogen."""
        names = [self.constructs[j] for j in self._st.endogenous]
        n = self.n
        adj = []
        for m, j in enumerate(self._st.endogenous):
            k = len(self._st.antecedents[j])
            adj.append(1 - (1 - self.core.r2[m]) * (n - 1) / (n - k - 1))
        return pd.DataFrame({"r2": self.core.r2, "r2_adj": adj}, index=names)

    def path_table(self) -> pd.DataFrame:
        """Tabel jalur panjang: from, to, koefisien."""
        rows = [
            {
                "from": p.source,
                "to": p.target,
                "coefficient": self.path_coefficients.loc[p.source, p.target],
            }
            for p in self.spec.paths
        ]
        return pd.DataFrame(rows)

    # --------------------------------------------------------- evaluasi
    @cached_property
    def reliability(self) -> pd.DataFrame:
        from .reliability import reliability_table

        return reliability_table(self)

    @cached_property
    def htmt(self) -> pd.DataFrame:
        from .discriminant import htmt

        return htmt(self)

    @cached_property
    def fornell_larcker(self) -> pd.DataFrame:
        from .discriminant import fornell_larcker

        return fornell_larcker(self)


def estimate(
    data: pd.DataFrame | PreparedData,
    spec: ModelSpec,
    settings: PLSSettings | None = None,
) -> PLSResult:
    """Estimasi model PLS-SEM.

    ``data`` boleh DataFrame mentah (akan disiapkan sesuai ``settings.missing``) atau
    :class:`PreparedData` hasil :func:`prepare_data`.
    """
    settings = settings or PLSSettings()
    spec.validate(None if isinstance(data, PreparedData) else data.columns)
    prepared = (
        data
        if isinstance(data, PreparedData)
        else prepare_data(data, spec, settings.missing, settings.missing_value)
    )
    st = _Structure.from_spec(spec)
    raw = prepared.frame[st.indicators].to_numpy(dtype=float)
    core = estimate_core(raw, st, settings)
    return PLSResult(spec, settings, prepared, core, st)
