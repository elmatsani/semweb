"""Efek total, efek tidak langsung, dan analisis mediasi.

Untuk model rekursif dengan matriks koefisien jalur ``B`` (``B[i, j]`` = jalur i -> j):

* efek total ``T = B + B² + B³ + ... = B (I - B)⁻¹`` (sama dengan ``seminr::total_effects``),
* efek tidak langsung total ``T - B``,
* efek tidak langsung spesifik = hasil kali koefisien di sepanjang satu rute
  X -> M1 -> ... -> Y (sama dengan ``seminr::specific_effect_significance``).

Klasifikasi mediasi mengikuti Zhao, Lynch & Chen (2010) seperti dipakai Hair et al. (2022):
signifikansi efek tidak langsung dan efek langsung ditentukan dari CI persentil bootstrap.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MAX_SPECIFIC = 500
"""Batas jumlah rute efek tidak langsung spesifik yang dihitung (model sangat besar)."""


@dataclass(frozen=True)
class IndirectRoute:
    """Satu rute efek tidak langsung, sebagai indeks konstruk dari awal sampai akhir."""

    nodes: tuple[int, ...]

    @property
    def source(self) -> int:
        return self.nodes[0]

    @property
    def target(self) -> int:
        return self.nodes[-1]

    @property
    def through(self) -> tuple[int, ...]:
        return self.nodes[1:-1]

    def label(self, names: Sequence[str]) -> str:
        return " -> ".join(names[i] for i in self.nodes)

    def effect(self, paths: np.ndarray) -> np.ndarray | float:
        """Hasil kali koefisien; ``paths`` boleh k x k atau (m, k, k) untuk banyak sampel."""
        out = 1.0
        for a, b in zip(self.nodes[:-1], self.nodes[1:], strict=True):
            out = out * paths[..., a, b]
        return out


def total_effects(paths: np.ndarray) -> np.ndarray:
    """Efek total; ``paths`` boleh k x k atau (m, k, k)."""
    k = paths.shape[-1]
    eye = np.eye(k)
    return paths @ np.linalg.inv(eye - paths)


def indirect_routes(inner: np.ndarray, limit: int = MAX_SPECIFIC) -> list[IndirectRoute]:
    """Semua rute berarah dengan minimal satu mediator, urut menurut asal, tujuan, panjang."""
    k = inner.shape[0]
    children = [list(np.nonzero(inner[i])[0]) for i in range(k)]
    routes: list[IndirectRoute] = []

    def walk(stack: list[int]) -> None:
        if len(routes) >= limit:
            return
        for nxt in children[stack[-1]]:
            route = [*stack, int(nxt)]
            if len(route) >= 3:
                routes.append(IndirectRoute(tuple(route)))
            walk(route)

    for i in range(k):
        walk([i])
    routes.sort(key=lambda r: (r.source, r.target, len(r.nodes), r.nodes))
    return routes[:limit]


MEDIATION_TYPES = {
    "complementary": "Mediasi parsial komplementer",
    "competitive": "Mediasi parsial kompetitif",
    "indirect_only": "Mediasi penuh (indirect-only)",
    "direct_only": "Tidak ada mediasi (direct-only)",
    "no_effect": "Tidak ada efek (no-effect)",
}


def mediation_type(
    indirect: float,
    indirect_sig: bool,
    direct: float | None,
    direct_sig: bool,
) -> str:
    """Kode jenis mediasi (kunci :data:`MEDIATION_TYPES`).

    ``direct`` = ``None`` bila model tidak punya jalur langsung X -> Y; efek langsung
    dianggap nol dan tidak signifikan.
    """
    if indirect_sig:
        if direct is None or not direct_sig:
            return "indirect_only"
        return "complementary" if indirect * direct > 0 else "competitive"
    return "direct_only" if direct is not None and direct_sig else "no_effect"
