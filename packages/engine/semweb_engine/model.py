"""Spesifikasi model PLS-SEM: konstruk, indikator, dan jalur.

Model bisa dibuat dari tiga sumber yang setara:

* sintaks teks bergaya lavaan/seminr (:func:`parse_syntax`),
* dict/JSON dari frontend (:meth:`ModelSpec.from_dict`),
* langsung dari kode Python.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from .errors import ModelError, SyntaxModelError

Mode = Literal["reflective", "formative"]

SUPPORTED_MODES: tuple[str, ...] = ("reflective", "formative")
"""Mode yang didukung mesin: reflektif (Mode A) dan formatif (Mode B)."""

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")


@dataclass(frozen=True)
class Construct:
    name: str
    indicators: tuple[str, ...]
    mode: Mode = "reflective"

    def __post_init__(self) -> None:
        object.__setattr__(self, "indicators", tuple(self.indicators))


@dataclass(frozen=True)
class Path:
    source: str
    target: str

    def label(self) -> str:
        return f"{self.source} -> {self.target}"


@dataclass(frozen=True)
class ModelSpec:
    constructs: tuple[Construct, ...]
    paths: tuple[Path, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "constructs", tuple(self.constructs))
        object.__setattr__(self, "paths", tuple(self.paths))

    # ------------------------------------------------------------------ akses
    @property
    def construct_names(self) -> list[str]:
        return [c.name for c in self.constructs]

    @property
    def indicators(self) -> list[str]:
        """Semua indikator, urut per konstruk."""
        return [i for c in self.constructs for i in c.indicators]

    def construct(self, name: str) -> Construct:
        for c in self.constructs:
            if c.name == name:
                return c
        raise KeyError(name)

    def antecedents(self, name: str) -> list[str]:
        """Konstruk yang punya jalur menuju ``name``, urut sesuai daftar konstruk."""
        sources = {p.source for p in self.paths if p.target == name}
        return [c for c in self.construct_names if c in sources]

    @property
    def endogenous(self) -> list[str]:
        targets = {p.target for p in self.paths}
        return [c for c in self.construct_names if c in targets]

    @property
    def exogenous(self) -> list[str]:
        targets = {p.target for p in self.paths}
        return [c for c in self.construct_names if c not in targets]

    # ------------------------------------------------------------- validasi
    def problems(self, columns: Iterable[str] | None = None) -> list[str]:
        """Daftar masalah model (kosong berarti valid)."""
        msgs: list[str] = []
        names = self.construct_names

        if not self.constructs:
            msgs.append("Model belum punya konstruk.")
            return msgs

        seen: set[str] = set()
        for n in names:
            if n in seen:
                msgs.append(f"Nama konstruk '{n}' dipakai lebih dari sekali.")
            seen.add(n)

        owner: dict[str, str] = {}
        for c in self.constructs:
            if not c.name.strip():
                msgs.append("Ada konstruk tanpa nama.")
            if c.mode not in ("reflective", "formative"):
                msgs.append(f"Mode konstruk '{c.name}' tidak dikenal: {c.mode}.")
            elif c.mode not in SUPPORTED_MODES:
                msgs.append(
                    f"Konstruk '{c.name}' memakai mode formatif, yang belum didukung "
                    "pada versi ini. Gunakan mode reflektif."
                )
            if not c.indicators:
                msgs.append(f"Konstruk '{c.name}' belum punya indikator.")
            local: set[str] = set()
            for ind in c.indicators:
                if ind in local:
                    msgs.append(f"Indikator '{ind}' ditulis dua kali di konstruk '{c.name}'.")
                local.add(ind)
                if ind in owner and owner[ind] != c.name:
                    msgs.append(
                        f"Indikator '{ind}' dipakai oleh dua konstruk "
                        f"('{owner[ind]}' dan '{c.name}')."
                    )
                owner.setdefault(ind, c.name)
                if ind in seen:
                    msgs.append(f"'{ind}' dipakai sebagai nama konstruk sekaligus indikator.")

        if not self.paths:
            msgs.append("Model belum punya jalur (inner model).")

        known = set(names)
        pairs: set[tuple[str, str]] = set()
        for p in self.paths:
            for end in (p.source, p.target):
                if end not in known:
                    msgs.append(f"Jalur {p.label()} merujuk konstruk '{end}' yang tidak ada.")
            if p.source == p.target:
                msgs.append(f"Jalur dari '{p.source}' ke dirinya sendiri tidak diperbolehkan.")
            if (p.source, p.target) in pairs:
                msgs.append(f"Jalur {p.label()} ditulis lebih dari sekali.")
            pairs.add((p.source, p.target))

        if self.paths:
            connected = {p.source for p in self.paths} | {p.target for p in self.paths}
            for n in names:
                if n not in connected:
                    msgs.append(f"Konstruk '{n}' tidak terhubung ke jalur mana pun.")

        cycle = _find_cycle(
            names, [(p.source, p.target) for p in self.paths if p.source != p.target]
        )
        if cycle:
            msgs.append(
                "Model memuat siklus (" + " -> ".join(cycle) + "). PLS-SEM hanya mendukung "
                "model rekursif tanpa siklus."
            )

        if columns is not None:
            cols = set(columns)
            missing = [i for i in self.indicators if i not in cols]
            if missing:
                msgs.append("Indikator tidak ditemukan di data: " + ", ".join(missing) + ".")

        return msgs

    def validate(self, columns: Iterable[str] | None = None) -> ModelSpec:
        """Lempar :class:`ModelError` bila model tidak valid; kembalikan ``self`` bila valid."""
        msgs = self.problems(columns)
        if msgs:
            raise ModelError(msgs)
        return self

    # ------------------------------------------------------------ konversi
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelSpec:
        """Bangun dari skema JSON model SEMWEB.

        Konstruk boleh punya ``id``; jalur boleh merujuk ``id`` atau ``name``.
        """
        try:
            raw_constructs = data.get("constructs", [])
            id_to_name: dict[str, str] = {}
            constructs = []
            for rc in raw_constructs:
                name = str(rc["name"]).strip()
                if "id" in rc and rc["id"] is not None:
                    id_to_name[str(rc["id"])] = name
                constructs.append(
                    Construct(
                        name=name,
                        indicators=tuple(str(i) for i in rc.get("indicators", [])),
                        mode=rc.get("mode", "reflective"),
                    )
                )
            paths = []
            for rp in data.get("paths", []):
                src = str(rp["from"])
                dst = str(rp["to"])
                paths.append(Path(id_to_name.get(src, src), id_to_name.get(dst, dst)))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ModelError(f"Format model tidak dikenali: {exc}") from exc
        return cls(tuple(constructs), tuple(paths))

    def to_dict(self) -> dict[str, Any]:
        return {
            "constructs": [
                {"name": c.name, "mode": c.mode, "indicators": list(c.indicators)}
                for c in self.constructs
            ],
            "paths": [{"from": p.source, "to": p.target} for p in self.paths],
        }

    def to_syntax(self) -> str:
        lines = ["# outer model"]
        for c in self.constructs:
            op = "=~" if c.mode == "reflective" else "<~"
            lines.append(f"{c.name} {op} " + " + ".join(c.indicators))
        lines.append("# inner model")
        for target in self.endogenous:
            lines.append(f"{target} ~ " + " + ".join(self.antecedents(target)))
        return "\n".join(lines)


def _find_cycle(nodes: Sequence[str], edges: Sequence[tuple[str, str]]) -> list[str] | None:
    graph: dict[str, list[str]] = {n: [] for n in nodes}
    for a, b in edges:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, [])
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1
        stack.append(n)
        for m in graph[n]:
            if state.get(m) == 1:
                return stack[stack.index(m) :] + [m]
            if m not in state:
                found = visit(m)
                if found:
                    return found
        stack.pop()
        state[n] = 2
        return None

    for n in graph:
        if n not in state:
            found = visit(n)
            if found:
                return found
    return None


# ------------------------------------------------------------------ sintaks
def parse_syntax(text: str) -> ModelSpec:
    """Baca sintaks model bergaya lavaan/seminr.

    Contoh::

        # outer model (reflektif)
        Kepuasan  =~ KP1 + KP2 + KP3
        Loyalitas =~ LY1 + LY2 + LY3
        # inner model
        Loyalitas ~ Kepuasan

    Operator: ``=~`` reflektif, ``<~`` formatif (belum didukung estimasi),
    ``~`` jalur struktural (kiri = konstruk tujuan, kanan = prediktor).
    Baris boleh dipisah dengan baris baru atau titik koma; ``#`` memulai komentar.
    Konstruk yang muncul lebih dari sekali di sisi kiri ``=~`` digabung indikatornya.
    """
    errors: list[str] = []
    order: list[str] = []
    blocks: dict[str, list[str]] = {}
    modes: dict[str, Mode] = {}
    paths: list[Path] = []

    statements: list[tuple[int, str]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0]
        for part in line.split(";"):
            if part.strip():
                statements.append((lineno, part.strip()))

    for lineno, stmt in statements:
        if "=~" in stmt:
            op, mode = "=~", "reflective"
        elif "<~" in stmt:
            op, mode = "<~", "formative"
        elif "~" in stmt:
            op, mode = "~", None
        else:
            errors.append(
                f"Baris {lineno}: tidak ada operator (=~ untuk outer model, ~ untuk jalur): "
                f"'{stmt}'."
            )
            continue
        left, _, right = stmt.partition(op)
        left = left.strip()
        terms = [t.strip() for t in right.split("+")]
        bad = [t for t in [left, *terms] if not _NAME_RE.match(t)]
        if bad:
            shown = ", ".join(f"'{b}'" for b in bad)
            errors.append(
                f"Baris {lineno}: nama tidak valid {shown}. Nama harus diawali huruf/garis bawah "
                "dan hanya berisi huruf, angka, titik, atau garis bawah, tanpa spasi."
            )
            continue
        if mode is not None:
            if left not in blocks:
                order.append(left)
                blocks[left] = []
                modes[left] = mode  # type: ignore[assignment]
            elif modes[left] != mode:
                errors.append(f"Baris {lineno}: konstruk '{left}' memakai dua mode berbeda.")
            blocks[left].extend(terms)
        else:
            for t in terms:
                paths.append(Path(t, left))

    if errors:
        raise SyntaxModelError(errors)

    constructs = tuple(Construct(n, tuple(blocks[n]), modes[n]) for n in order)
    return ModelSpec(constructs, tuple(paths))
