"""Ubah hasil mesin menjadi JSON (NaN -> null)."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
from semweb_engine import BootstrapResult, PLSResult


def _num(v: Any) -> float | None:
    v = float(v)
    return None if math.isnan(v) or math.isinf(v) else v


def matrix(df: pd.DataFrame) -> dict[str, Any]:
    return {
        "rows": [str(i) for i in df.index],
        "cols": [str(c) for c in df.columns],
        "values": [[_num(v) for v in row] for row in df.to_numpy()],
    }


def pls_result(r: PLSResult) -> dict[str, Any]:
    outer = []
    for c in r.spec.constructs:
        for ind in c.indicators:
            outer.append(
                {
                    "construct": c.name,
                    "indicator": ind,
                    "mode": c.mode,
                    "loading": _num(r.outer_loadings.loc[ind, c.name]),
                    "weight": _num(r.outer_weights.loc[ind, c.name]),
                    "vif": _num(r.outer_vif[ind]),
                }
            )
    rel = [
        {"construct": name, **{k: _num(v) for k, v in row.items()}}
        for name, row in r.reliability.iterrows()
    ]
    r2 = [
        {"construct": name, "r2": _num(row["r2"]), "r2_adj": _num(row["r2_adj"])}
        for name, row in r.r_squared.iterrows()
    ]
    paths = [
        {
            "from": p.source,
            "to": p.target,
            "coefficient": _num(r.path_coefficients.loc[p.source, p.target]),
        }
        for p in r.spec.paths
    ]
    return {
        "n": r.n,
        "n_original": r.data.n_original,
        "missing_counts": r.data.missing_counts,
        "iterations": r.iterations,
        "converged": r.converged,
        "warnings": r.warnings,
        "model": r.spec.to_dict(),
        "settings": {
            "weighting": r.settings.weighting,
            "max_iter": r.settings.max_iter,
            "tol": r.settings.tol,
            "missing": r.settings.missing,
            "missing_value": r.settings.missing_value,
        },
        "constructs": r.constructs,
        "outer": outer,
        "reliability": rel,
        "htmt": matrix(r.htmt),
        "fornell_larcker": matrix(r.fornell_larcker),
        "cross_loadings": matrix(r.cross_loadings),
        "construct_correlations": matrix(r.construct_correlations),
        "paths": paths,
        "r_squared": r2,
        "formative": r.formative,
        "f_squared": [
            {"from": row["from"], "to": row["to"], "f2": _num(row["f2"])}
            for _, row in r.f_squared.iterrows()
        ],
        "inner_vif": [
            {"from": row["from"], "to": row["to"], "vif": _num(row["vif"])}
            for _, row in r.inner_vif.iterrows()
        ],
    }


def _rows(df: pd.DataFrame, split: str, keys: tuple[str, str]) -> list[dict[str, Any]]:
    out = []
    for label, row in df.iterrows():
        a, b = str(label).split(split, 1)
        out.append({keys[0]: a, keys[1]: b, **{k: _num(v) for k, v in row.items()}})
    return out


def bootstrap_result(b: BootstrapResult) -> dict[str, Any]:
    loadings = _rows(b.loadings, " <- ", ("indicator", "construct"))
    weights = _rows(b.weights, " <- ", ("indicator", "construct"))
    return {
        "n_requested": b.n_requested,
        "n_valid": b.n_valid,
        "seed": b.seed,
        "ci": b.ci,
        "warnings": b.warnings,
        "paths": _rows(b.paths, " -> ", ("from", "to")),
        "loadings": loadings,
        "weights": weights,
    }
