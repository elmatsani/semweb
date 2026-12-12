"""Algoritma PLS-SEM iteratif (Wold/Lohmöller) dan objek hasilnya.

Implementasi mengikuti langkah yang sama dengan ``seminr::simplePLS`` agar angka
bisa dibandingkan langsung dengan toleransi 1e-6:

1. Standardisasi indikator (mean 0, SD n-1 = 1); bobot luar awal = 1.
2. Outer approximation: skor = X·W, distandardisasi.
3. Inner approximation sesuai skema (path, factor, centroid), distandardisasi.
4. Update bobot luar: Mode A/reflektif (kovarians indikator dengan proksi dalam) atau
   Mode B/formatif (regresi berganda proksi dalam pada indikator, seperti
   ``seminr::mode_B``), lalu diskalakan agar skor konstruk ber-SD 1.
5. Ulangi sampai jumlah |perubahan bobot| < ``tol`` atau ``max_iter``.
6. Tahap akhir: loading, koefisien jalur (OLS), R².
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Literal

import numpy as np
import pandas as pd

from .data import MissingMethod, PreparedData, prepare_data
from .errors import EstimationError
from .model import ModelSpec, Path

Weighting = Literal["path", "factor", "centroid"]


@dataclass(frozen=True)
class PLSSettings:
    weighting: Weighting = "path"
    max_iter: int = 300
    tol: float = 1e-7
    missing: MissingMethod = "mean"
    missing_value: float | None = None
    # Consistent PLS (PLSc, Dijkstra & Henseler, 2015): konstruk reflektif diperlakukan sebagai
    # common factor; korelasi konstruk dikoreksi dengan rho_A.
    consistent: bool = False
    # Kolom kelompok untuk pemusatan indikator per kelompok (analisis "within"); bootstrap
    # lalu diambil terstratifikasi per kelompok.
    center_by: str | None = None


@dataclass
class _Structure:
    """Matriks struktur model yang dipakai berulang (juga di bootstrap)."""

    constructs: list[str]
    indicators: list[str]
    outer_mask: np.ndarray  # p x k, 1 bila indikator milik konstruk
    inner: np.ndarray  # k x k, inner[i, j] = 1 bila i -> j
    endogenous: list[int]
    antecedents: dict[int, list[int]]
    # Konstruk formatif (Mode B): indeks konstruk -> indeks indikatornya
    mode_b: dict[int, list[int]] = field(default_factory=dict)
    # Jumlah indikator data; sisanya indikator buatan konstruk interaksi.
    n_base: int = 0
    # Rencana kolom interaksi: (metode, indeks iv, indeks moderator, indeks indikator iv,
    # indeks indikator moderator) dengan indeks konstruk/indikator di struktur ini.
    plans: list[tuple[str, int, int, list[int], list[int]]] = field(default_factory=list)
    # Model tahap pertama (tanpa interaksi) untuk metode dua tahap.
    first_stage: _Structure | None = None
    # Rencana estimasi dua tahap konstruk orde tinggi.
    hoc: _HOCPlan | None = None
    # PLSc: konstruk reflektif (common factor) yang dikoreksi, dan HOC -> indeks dimensinya.
    factors: list[int] = field(default_factory=list)
    hoc_dims: dict[int, list[int]] = field(default_factory=dict)

    @classmethod
    def from_spec(cls, spec: ModelSpec) -> _Structure:
        if spec.higher_order:
            return cls._from_hoc_spec(spec)
        constructs = spec.construct_names
        blocks = spec.blocks
        indicators = [i for b in blocks for i in b.indicators]
        idx = {c: i for i, c in enumerate(constructs)}
        mask = np.zeros((len(indicators), len(constructs)))
        row = 0
        for b in blocks:
            for _ in b.indicators:
                mask[row, idx[b.name]] = 1.0
                row += 1
        inner = np.zeros((len(constructs), len(constructs)))
        for p in spec.paths:
            inner[idx[p.source], idx[p.target]] = 1.0
        endo = [idx[c] for c in spec.endogenous]
        ante = {j: [idx[a] for a in spec.antecedents(constructs[j])] for j in endo}
        mode_b = {
            j: [indicators.index(i) for i in c.indicators]
            for j, c in enumerate(spec.constructs)
            if c.mode == "formative"
        }
        plans = []
        first = None
        for it in spec.interactions:
            iv, mod = spec.construct(it.iv), spec.construct(it.moderator)
            plans.append(
                (
                    it.method,
                    idx[it.iv],
                    idx[it.moderator],
                    [indicators.index(i) for i in iv.indicators],
                    [indicators.index(i) for i in mod.indicators],
                )
            )
        if any(p[0] == "two_stage" for p in plans):
            names = {i.name for i in spec.interactions}
            base = ModelSpec(spec.constructs, [p for p in spec.paths if p.source not in names])
            first = cls.from_spec(base)
        return cls(
            constructs,
            indicators,
            mask,
            inner,
            endo,
            ante,
            mode_b,
            len(spec.indicators),
            plans,
            first,
            factors=_factor_idx(spec, constructs),
        )

    @classmethod
    def _from_hoc_spec(cls, spec: ModelSpec) -> _Structure:
        """Struktur lengkap model dengan konstruk orde tinggi (HOC), metode dua tahap.

        Baris indikator = indikator data (urutan ``spec.indicators``) lalu nama dimensi
        (skor tahap 1 sebagai indikator HOC). Kolom konstruk = semua konstruk ``spec``.
        """
        dims = spec.dimensions
        hocs = spec.higher_order
        constructs = spec.construct_names
        idx = {c: i for i, c in enumerate(constructs)}
        data_items = spec.indicators
        dim_names = [d for h in hocs for d in spec.construct(h).indicators]
        indicators = data_items + dim_names
        mask = np.zeros((len(indicators), len(constructs)))
        for c in spec.constructs:
            for i in c.indicators:
                mask[indicators.index(i), idx[c.name]] = 1.0
        inner = np.zeros((len(constructs), len(constructs)))
        for p in spec.paths:
            inner[idx[p.source], idx[p.target]] = 1.0
        endo = [idx[c] for c in spec.endogenous]
        ante = {j: [idx[a] for a in spec.antecedents(constructs[j])] for j in endo}
        mode_b = {
            j: [indicators.index(i) for i in c.indicators]
            for j, c in enumerate(spec.constructs)
            if c.mode == "formative"
        }

        # Tahap 1: HOC diganti dimensinya (anteseden HOC -> dimensi, dimensi -> hasil HOC).
        paths1: list[Path] = []
        for p in spec.paths:
            src = spec.construct(p.source).indicators if p.source in hocs else (p.source,)
            dst = spec.construct(p.target).indicators if p.target in hocs else (p.target,)
            for a in src:
                for b in dst:
                    if Path(a, b) not in paths1:
                        paths1.append(Path(a, b))
        first_spec = ModelSpec([c for c in spec.constructs if c.name not in hocs], paths1)
        # Tahap 2: dimensi diganti skornya; HOC diukur oleh skor dimensi.
        second_spec = ModelSpec([c for c in spec.constructs if c.name not in dims], spec.paths)
        first = cls.from_spec(first_spec)
        second = cls.from_spec(second_spec)
        aug = data_items + dim_names  # kolom matriks [data | skor dimensi]
        plan = _HOCPlan(
            first=first,
            second=second,
            first_cols=[aug.index(i) for i in first.base_indicators],
            second_cols=[aug.index(i) for i in second.base_indicators],
            dim_idx=[first.constructs.index(d) for d in dim_names],
            from_first=[(idx[c], first.constructs.index(c)) for c in constructs if c in dims],
            from_second=[(idx[c], second.constructs.index(c)) for c in second.constructs],
            rows_first=[
                (indicators.index(i), first.indicators.index(i))
                for i in data_items
                if i in first.indicators and spec_owner(spec, i) in dims
            ],
            rows_second=[
                (indicators.index(i), second.indicators.index(i)) for i in second.indicators
            ],
        )
        return cls(
            constructs,
            indicators,
            mask,
            inner,
            endo,
            ante,
            mode_b,
            len(data_items),
            hoc=plan,
            factors=_factor_idx(spec, constructs),
            hoc_dims={idx[h]: [idx[d] for d in spec.construct(h).indicators] for h in hocs},
        )

    @property
    def base_indicators(self) -> list[str]:
        return self.indicators[: self.n_base]

    def augment(self, raw: np.ndarray, settings: PLSSettings) -> np.ndarray:
        """Tambahkan kolom indikator interaksi ke data mentah (urutan = ``self.indicators``)."""
        if not self.plans:
            return raw
        extra = []
        first: CoreResult | None = None
        for method, iv, mod, iv_items, mod_items in self.plans:
            if method == "two_stage":
                if first is None:
                    assert self.first_stage is not None
                    first = estimate_core(raw, self.first_stage, settings)
                extra.append((first.scores[:, iv] * first.scores[:, mod])[:, None])
            else:
                z = _standardize(raw[:, iv_items + mod_items])
                a, b = z[:, : len(iv_items)], z[:, len(iv_items) :]
                extra.append((a[:, :, None] * b[:, None, :]).reshape(len(raw), -1))
        return np.hstack([raw, *extra])


def _factor_idx(spec: ModelSpec, constructs: list[str]) -> list[int]:
    """Indeks konstruk reflektif biasa (bukan formatif, interaksi, atau HOC)."""
    hocs = set(spec.higher_order)
    return [
        constructs.index(c.name)
        for c in spec.constructs
        if c.mode == "reflective" and c.name not in hocs
    ]


def _consistent(core: CoreResult, st: _Structure) -> CoreResult:
    """Koreksi PLSc (Dijkstra & Henseler, 2015), mengikuti ``seminr::PLSc``.

    rho_A konstruk reflektif dipakai untuk mendisatenuasi korelasi skor konstruk; konstruk
    formatif dan interaksi dianggap reliabel penuh (rho = 1). HOC diberi reliabilitas
    w'S*w / w'Sw dari skor dimensinya (van Riel et al., 2017). Jalur dan R² dihitung ulang dari
    korelasi terkoreksi; loading reflektif = w · sqrt(rho) / (w'w).
    """
    from .reliability import rho_a

    k = len(st.constructs)
    x = core.x
    n = x.shape[0]
    rho = np.ones(k)
    for j in st.factors:
        items = np.nonzero(st.outer_mask[:, j])[0]
        if len(items) < 2:
            continue
        corr = x[:, items].T @ x[:, items] / (n - 1)
        rho[j] = rho_a(core.weights[items, j], corr)
    for h, dims in st.hoc_dims.items():
        rows = np.nonzero(st.outer_mask[:, h])[0]
        w = core.weights[rows, h]
        s = np.corrcoef(core.scores[:, dims], rowvar=False)
        s_star = s.copy()
        np.fill_diagonal(s_star, rho[dims])
        rho[h] = float(w @ s_star @ w / (w @ s @ w))
    if not np.all(np.isfinite(rho)) or np.any(rho <= 0):
        bad = ", ".join(st.constructs[j] for j in range(k) if not rho[j] > 0)
        raise EstimationError(
            f"PLSc tidak bisa dihitung: rho_A tidak positif untuk {bad}. Periksa tanda dan "
            "korelasi indikatornya, atau nonaktifkan PLSc."
        )
    cor = np.corrcoef(core.scores, rowvar=False).reshape(k, k) / np.sqrt(np.outer(rho, rho))
    np.fill_diagonal(cor, 1.0)
    paths = np.zeros((k, k))
    r2 = np.zeros(len(st.endogenous))
    for m, j in enumerate(st.endogenous):
        a = st.antecedents[j]
        beta = _solve(cor[np.ix_(a, a)], cor[a, j])
        paths[a, j] = beta
        r2[m] = float(cor[a, j] @ beta)
    loadings = core.loadings.copy()
    for j in st.factors:
        items = np.nonzero(st.outer_mask[:, j])[0]
        w = core.weights[items, j]
        loadings[items, j] = w * np.sqrt(rho[j]) / (w @ w)
    return CoreResult(
        core.weights,
        loadings,
        paths,
        r2,
        core.scores,
        core.x,
        core.iterations,
        core.converged,
        core.weight_diff,
        rho,
    )


def spec_owner(spec: ModelSpec, indicator: str) -> str:
    return next(c.name for c in spec.constructs if indicator in c.indicators)


@dataclass
class _HOCPlan:
    """Pemetaan antara struktur lengkap dan struktur tahap 1/tahap 2 model HOC."""

    first: _Structure
    second: _Structure
    first_cols: list[int]  # kolom data mentah untuk tahap 1
    second_cols: list[int]  # kolom [data | skor dimensi] untuk tahap 2
    dim_idx: list[int]  # indeks dimensi di tahap 1, urut seperti indikator HOC
    from_first: list[tuple[int, int]]  # konstruk lengkap <- tahap 1 (dimensi)
    from_second: list[tuple[int, int]]  # konstruk lengkap <- tahap 2
    rows_first: list[tuple[int, int]]  # baris indikator lengkap <- tahap 1 (indikator dimensi)
    rows_second: list[tuple[int, int]]  # baris indikator lengkap <- tahap 2


def _estimate_hoc(raw: np.ndarray, st: _Structure, settings: PLSSettings) -> CoreResult:
    h = st.hoc
    assert h is not None
    plain = replace(settings, consistent=False)  # PLSc diterapkan sekali pada hasil gabungan
    c1 = estimate_core(raw[:, h.first_cols], h.first, plain)
    full = np.hstack([raw, c1.scores[:, h.dim_idx]])
    c2 = estimate_core(full[:, h.second_cols], h.second, plain)
    n, p, k = raw.shape[0], len(st.indicators), len(st.constructs)
    w, lo = np.zeros((p, k)), np.zeros((p, k))
    scores = np.zeros((n, k))
    for stage, cons, rows in ((c1, h.from_first, h.rows_first), (c2, h.from_second, h.rows_second)):
        for jf, js in cons:
            scores[:, jf] = stage.scores[:, js]
            for rf, rs in rows:
                w[rf, jf] = stage.weights[rs, js]
                lo[rf, jf] = stage.loadings[rs, js]
    paths = np.zeros((k, k))
    sec = dict(h.from_second)
    for jf in sec:
        for jf2 in sec:
            paths[jf, jf2] = c2.paths[sec[jf], sec[jf2]]
    r2 = np.array([c2.r2[h.second.endogenous.index(sec[j])] for j in st.endogenous])
    core = CoreResult(
        w * st.outer_mask,
        lo * st.outer_mask,
        paths,
        r2,
        scores,
        _standardize(full),
        c2.iterations,
        c1.converged and c2.converged,
        max(c1.weight_diff, c2.weight_diff),
    )
    return _consistent(core, st) if settings.consistent else core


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
    # Reliabilitas rho dipakai PLSc (None bila PLSc tidak aktif).
    rho: np.ndarray | None = None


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


def _solve_block(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    try:
        return np.linalg.solve(a, b)
    except np.linalg.LinAlgError as exc:
        raise EstimationError(
            "Indikator konstruk formatif berkorelasi sempurna (kolinear) sehingga bobotnya "
            "tidak bisa dihitung. Hapus salah satu indikator yang identik."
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
    """Estimasi PLS pada matriks data mentah ``raw`` (n x p, urutan kolom = st.base_indicators).

    Kolom indikator interaksi (moderasi) dibuat di sini, sehingga bootstrap juga menghitung
    ulang tahap pertama/hasil kali indikator pada setiap resampel.
    """
    if st.hoc is not None:
        return _estimate_hoc(raw, st, settings)
    raw = st.augment(raw, settings)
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
        # Mode B: w = R_xx^-1 · cor(x, z) untuk blok formatif
        for j, items in st.mode_b.items():
            xb = x[:, items]
            rxx = xb.T @ xb / (n - 1)
            w[items, j] = _solve_block(rxx, xb.T @ z[:, j] / (n - 1))
        # skalakan agar skor konstruk punya SD 1
        s = x @ w
        sd = np.sqrt((s * s).sum(axis=0) / max(1, n - 1))
        w = w / sd
        diff = float(np.abs(w - last).sum())
        if diff < settings.tol:
            converged = True
            break

    scores = x @ w
    if st.plans:
        # Penyesuaian SD skor konstruk interaksi (Henseler & Chin, 2010), seperti seminr:
        # skor dikalikan rata-rata SD indikator interaksi (mentah) berbobot |loading|.
        pre = np.abs((x.T @ (scores - scores.mean(axis=0)) / (n - 1)) * st.outer_mask)
        sd_raw = raw.std(axis=0, ddof=1)
        for j in range(len(st.constructs) - len(st.plans), len(st.constructs)):
            col = pre[:, j]
            scores[:, j] *= float(sd_raw @ col / col.sum())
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
        # R² dari matriks korelasi (tidak bergantung skala skor, mis. skor interaksi)
        r2[m] = float(cor[a, j] @ _solve(cor[np.ix_(a, a)], cor[a, j]))

    core = CoreResult(w, loadings, paths, r2, scores, x, it, converged, diff)
    return _consistent(core, st) if settings.consistent else core


def _vifs(x: np.ndarray) -> list[float]:
    """VIF tiap kolom = diagonal invers matriks korelasi."""
    k = x.shape[1]
    if k < 2:
        return [1.0] * k
    corr = np.corrcoef(x, rowvar=False)
    try:
        inv = np.linalg.inv(corr)
    except np.linalg.LinAlgError:
        return [float("inf")] * k
    return [float(v) for v in np.diag(inv)]


def _r2(x: np.ndarray, y: np.ndarray) -> float:
    xc = x - x.mean(axis=0)
    yc = y - y.mean()
    beta = np.linalg.lstsq(xc, yc, rcond=None)[0]
    resid = yc - xc @ beta
    return float(1 - (resid @ resid) / (yc @ yc))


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
        """Semua indikator, termasuk indikator buatan konstruk interaksi."""
        return self._st.indicators

    @property
    def blocks(self) -> list:
        """Blok pengukuran termasuk konstruk interaksi (lihat :attr:`ModelSpec.blocks`)."""
        return self.spec.blocks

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
        if self.settings.consistent:
            st = self._st
            over = [
                st.constructs[j]
                for j in st.factors
                if np.any(np.abs(self.core.loadings[:, j]) > 1 + 1e-9)
            ]
            bad_r2 = [
                st.constructs[j]
                for m, j in enumerate(st.endogenous)
                if not 0 <= self.core.r2[m] <= 1
            ]
            if over or bad_r2:
                parts = []
                if over:
                    parts.append("loading > 1 pada " + ", ".join(over))
                if bad_r2:
                    parts.append("R² di luar 0-1 pada " + ", ".join(bad_r2))
                msgs.append(
                    "Solusi PLSc tidak admissible (" + "; ".join(parts) + "). Hal ini sering "
                    "terjadi pada sampel kecil; hasil PLSc tidak bisa ditafsirkan."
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

    @cached_property
    def total_effects(self) -> pd.DataFrame:
        """Efek total antar konstruk (langsung + semua efek tidak langsung)."""
        from .effects import total_effects

        return self._frame(total_effects(self.core.paths), self.constructs, self.constructs)

    @cached_property
    def total_indirect_effects(self) -> pd.DataFrame:
        """Efek tidak langsung total = efek total - efek langsung."""
        return self.total_effects - self.path_coefficients

    @cached_property
    def specific_indirect_effects(self) -> pd.DataFrame:
        """Efek tidak langsung spesifik tiap rute X -> M ... -> Y.

        Kolom: ``from``, ``through`` (mediator dipisah koma), ``to``, ``effect``;
        indeks = label rute.
        """
        from .effects import indirect_routes

        names = self.constructs
        rows = [
            {
                "from": names[r.source],
                "through": ", ".join(names[i] for i in r.through),
                "to": names[r.target],
                "effect": float(r.effect(self.core.paths)),
            }
            for r in indirect_routes(self._st.inner)
        ]
        index = [r.label(names) for r in indirect_routes(self._st.inner)]
        return pd.DataFrame(rows, index=index, columns=["from", "through", "to", "effect"])

    # --------------------------------------------------------- evaluasi
    @property
    def formative(self) -> list[str]:
        return [c.name for c in self.spec.constructs if c.mode == "formative"]

    @property
    def interaction_constructs(self) -> list[str]:
        """Nama konstruk interaksi (moderasi); tidak dinilai reliabilitas/validitasnya."""
        return [i.name for i in self.spec.interactions]

    @cached_property
    def outer_vif(self) -> pd.Series:
        """VIF tiap indikator terhadap indikator lain dalam blok yang sama.

        Penting untuk konstruk formatif (kolinearitas indikator). Blok satu indikator = 1.
        """
        x = self.core.x
        out = {}
        for c in self.blocks:
            idx = [self.indicators.index(i) for i in c.indicators]
            out.update(zip(c.indicators, _vifs(x[:, idx]), strict=True))
        return pd.Series(out, name="vif")

    @cached_property
    def inner_vif(self) -> pd.DataFrame:
        """VIF antar prediktor setiap konstruk endogen (kolinearitas inner model).

        Konstruk dengan satu prediktor diberi VIF 1. Bentuk tabel panjang: from, to, vif.
        """
        rows = []
        for j in self._st.endogenous:
            ante = self._st.antecedents[j]
            vifs = _vifs(self.core.scores[:, ante])
            for a, v in zip(ante, vifs, strict=True):
                rows.append({"from": self.constructs[a], "to": self.constructs[j], "vif": v})
        return pd.DataFrame(rows, columns=["from", "to", "vif"])

    @cached_property
    def f_squared(self) -> pd.DataFrame:
        """Effect size f² tiap jalur: (R²_dengan - R²_tanpa) / (1 - R²_dengan).

        Seperti seminr, R²_tanpa diperoleh dengan mengestimasi ulang model tanpa jalur
        tersebut. Bila penghapusan jalur membuat konstruk terisolasi (model tidak bisa
        diestimasi), R²_tanpa dihitung dari skor konstruk model penuh.
        """
        r2 = dict(zip(self.r_squared.index, self.r_squared["r2"], strict=True))
        raw = self.data.frame[self._st.base_indicators].to_numpy(dtype=float)
        idx = {c: i for i, c in enumerate(self.constructs)}
        rows = []
        moderated = {
            (end, q.target)
            for it in self.spec.interactions
            for q in self.spec.paths
            if q.source == it.name
            for end in (it.iv, it.moderator)
        }
        for p in self.spec.paths:
            dv = p.target
            if (p.source, dv) in moderated:
                # Seperti seminr: f² efek utama dalam model moderasi tidak didefinisikan.
                rows.append({"from": p.source, "to": dv, "f2": float("nan")})
                continue
            with_r2 = r2[dv]
            others = [a for a in self.spec.antecedents(dv) if a != p.source]
            without_r2: float
            if not others:
                without_r2 = 0.0
            else:
                paths = [q for q in self.spec.paths if q != p]
                linked = {q.source for q in paths} | {q.target for q in paths}
                linked |= {d for d, h in self.spec.dimensions.items() if h in linked}
                # Seperti seminr: konstruk yang tidak lagi punya jalur ikut dikeluarkan.
                reduced = ModelSpec(
                    [c for c in self.spec.constructs if c.name in linked],
                    paths,
                    [i for i in self.spec.interactions if i.name in linked],
                )
                st = _Structure.from_spec(reduced)
                cols = [self._st.base_indicators.index(i) for i in st.base_indicators]
                try:
                    core = estimate_core(raw[:, cols], st, self.settings)
                    without_r2 = float(core.r2[st.endogenous.index(st.constructs.index(dv))])
                except EstimationError:
                    sc = self.core.scores
                    without_r2 = _r2(sc[:, [idx[a] for a in others]], sc[:, idx[dv]])
            f2 = (with_r2 - without_r2) / (1 - with_r2) if with_r2 < 1 else float("nan")
            rows.append({"from": p.source, "to": dv, "f2": f2})
        return pd.DataFrame(rows, columns=["from", "to", "f2"])

    @cached_property
    def simple_slopes(self) -> pd.DataFrame:
        """Analisis simple slope tiap efek moderasi (seperti ``seminr::slope_analysis``).

        Untuk moderator pada -1 SD, rata-rata, dan +1 SD (skor baku), garis prediksi
        Y = (b_iv + b_int·m)·X + b_mod·m. Kolom: interaction, iv, moderator, target,
        b_iv, b_mod, b_int, lalu slope_low/mean/high dan intercept_low/mean/high.
        """
        b = self.path_coefficients
        rows = []
        for it in self.spec.interactions:
            for p in self.spec.paths:
                if p.source != it.name:
                    continue
                y = p.target
                b_iv, b_mod, b_int = b.loc[it.iv, y], b.loc[it.moderator, y], b.loc[it.name, y]
                row = {
                    "interaction": it.name,
                    "iv": it.iv,
                    "moderator": it.moderator,
                    "target": y,
                    "method": it.method,
                    "b_iv": float(b_iv),
                    "b_mod": float(b_mod),
                    "b_int": float(b_int),
                }
                for label, m in (("low", -1.0), ("mean", 0.0), ("high", 1.0)):
                    row[f"slope_{label}"] = float(b_iv + b_int * m)
                    row[f"intercept_{label}"] = float(b_mod * m)
                rows.append(row)
        return pd.DataFrame(rows)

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
        else prepare_data(data, spec, settings.missing, settings.missing_value, settings.center_by)
    )
    st = _Structure.from_spec(spec)
    raw = prepared.frame[st.base_indicators].to_numpy(dtype=float)
    core = estimate_core(raw, st, settings)
    return PLSResult(spec, settings, prepared, core, st)
