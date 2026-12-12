"""Ubah hasil mesin menjadi JSON (NaN -> null)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from semweb_engine import (
    BlindfoldResult,
    BootstrapResult,
    IPMAResult,
    MGAResult,
    PLSResult,
    PredictResult,
    describe,
    model_fit,
)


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
    for c in r.spec.constructs:  # tanpa indikator buatan konstruk interaksi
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
            "consistent": r.settings.consistent,
            "center_by": r.settings.center_by,
        },
        "n_groups": None if r.data.groups is None else len(set(r.data.groups.tolist())),
        "constructs": r.constructs,
        "outer": outer,
        "reliability": rel,
        "htmt": matrix(r.htmt),
        "fornell_larcker": matrix(r.fornell_larcker),
        "cross_loadings": matrix(r.cross_loadings),
        "construct_correlations": matrix(r.construct_correlations),
        "descriptives": _descriptives(r),
        "scores": _scores(r),
        "model_fit": _model_fit(r),
        "paths": paths,
        "r_squared": r2,
        "formative": r.formative,
        "higher_order": [
            {
                "name": h,
                "dimensions": list(r.spec.construct(h).indicators),
                "mode": r.spec.construct(h).mode,
            }
            for h in r.spec.higher_order
        ],
        "interactions": [
            {"name": i.name, "iv": i.iv, "moderator": i.moderator, "method": i.method}
            for i in r.spec.interactions
        ],
        "simple_slopes": [
            {k: (_num(v) if isinstance(v, float) else v) for k, v in row.items()}
            for row in r.simple_slopes.to_dict("records")
        ],
        "f_squared": [
            {"from": row["from"], "to": row["to"], "f2": _num(row["f2"])}
            for _, row in r.f_squared.iterrows()
        ],
        "inner_vif": [
            {"from": row["from"], "to": row["to"], "vif": _num(row["vif"])}
            for _, row in r.inner_vif.iterrows()
        ],
        "total_effects": _effect_pairs(r.total_effects, r.path_coefficients),
        "indirect_effects": [
            {
                "route": label,
                "from": row["from"],
                "through": [m for m in row["through"].split(", ") if m],
                "to": row["to"],
                "effect": _num(row["effect"]),
            }
            for label, row in r.specific_indirect_effects.iterrows()
        ],
    }


def _descriptives(r: PLSResult) -> list[dict[str, Any]]:
    """Statistik deskriptif indikator model dari data asli (sebelum penanganan nilai hilang)."""
    raw = r.data.raw if r.data.raw is not None else r.data.frame
    cols = [c for c in dict.fromkeys(r.spec.indicators) if c in raw.columns]
    out = []
    for ind, row in describe(raw[cols]).iterrows():
        item: dict[str, Any] = {"indicator": str(ind)}
        for k, v in row.items():
            item[k] = int(v) if k in ("n", "missing") else _num(v)
        out.append(item)
    return out


def _model_fit(r: PLSResult) -> dict[str, Any] | None:
    """SRMR, d_ULS, d_G, Chi², NFI (model jenuh dan estimasi); None bila belum didukung."""
    try:
        f = model_fit(r)
    except (ValueError, np.linalg.LinAlgError):
        return None
    return {
        "measures": [
            {
                "measure": m,
                "saturated": _num(f.table.loc[m, "saturated"]),
                "estimated": _num(f.table.loc[m, "estimated"]),
            }
            for m in f.table.index
        ],
        "warnings": f.warnings,
    }


def _scores(r: PLSResult) -> dict[str, Any]:
    """Skor variabel laten (terstandardisasi), satu baris per observasi yang dianalisis."""
    s = r.scores
    return {
        "cols": [str(c) for c in s.columns],
        "values": [[_num(v) for v in row] for row in s.to_numpy()],
    }


def _effect_pairs(total: pd.DataFrame, direct: pd.DataFrame) -> list[dict[str, Any]]:
    """Efek langsung, tidak langsung total, dan total untuk tiap pasangan yang terhubung."""
    out = []
    for a in total.index:
        for b in total.columns:
            t = float(total.loc[a, b])
            if t == 0:
                continue
            d = float(direct.loc[a, b])
            out.append(
                {"from": a, "to": b, "direct": _num(d), "indirect": _num(t - d), "total": _num(t)}
            )
    return out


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
        "indirect": [
            {
                "route": str(label),
                "from": str(label).split(" -> ")[0],
                "through": str(label).split(" -> ")[1:-1],
                "to": str(label).split(" -> ")[-1],
                **{k: _num(v) for k, v in row.items()},
            }
            for label, row in b.indirect.iterrows()
        ],
        "r_squared": [
            {"construct": str(c), **{k: _num(v) for k, v in row.items()}}
            for c, row in b.r_squared.iterrows()
        ],
        "htmt": _rows(b.htmt, " <-> ", ("a", "b")),
        "total_indirect": _rows(b.total_indirect, " -> ", ("from", "to")),
        "total_effects": _rows(b.total_effects, " -> ", ("from", "to")),
        "mediation": [
            {
                "route": m["route"],
                "from": m["from"],
                "through": [x for x in m["through"].split(", ") if x],
                "to": m["to"],
                "indirect": _num(m["indirect"]),
                "indirect_significant": bool(m["indirect_significant"]),
                "direct": None if pd.isna(m["direct"]) else _num(m["direct"]),
                "direct_significant": None
                if pd.isna(m["direct"])
                else bool(m["direct_significant"]),
                "type": m["type"],
                "type_label": m["type_label"],
            }
            for m in b.mediation.to_dict("records")
        ],
    }


def predict_result(pred: PredictResult, bf: BlindfoldResult) -> dict[str, Any]:
    return {
        "k": pred.k,
        "reps": pred.reps,
        "seed": pred.seed,
        "technique": pred.technique,
        "items": [
            {
                "indicator": str(ind),
                **{k: (v if k == "construct" else _num(v)) for k, v in row.items()},
            }
            for ind, row in pred.items.iterrows()
        ],
        "summary": pred.summary,
        "omission_distance": bf.omission_distance,
        "q2": [
            {"construct": str(c), "sso": _num(r["sso"]), "sse": _num(r["sse"]), "q2": _num(r["q2"])}
            for c, r in bf.constructs.iterrows()
        ],
        "warnings": bf.warnings,
    }


def _plain(v: Any) -> Any:
    if isinstance(v, bool | str) or v is None:
        return v
    if hasattr(v, "item"):  # skalar NumPy
        v = v.item()
        if isinstance(v, bool):
            return v
    return _num(v) if isinstance(v, int | float) else v


def mga_result(m: MGAResult) -> dict[str, Any]:
    return {
        "group_column": m.group_column,
        "groups": list(m.groups),
        "n": list(m.n),
        "n_boot": m.n_boot,
        "n_perm": m.n_perm,
        "seed": m.seed,
        "paths": [{k: _plain(v) for k, v in row.items()} for row in m.paths.to_dict("records")],
        "r_squared": [
            {"construct": str(c), "r2_a": _num(r["r2_a"]), "r2_b": _num(r["r2_b"])}
            for c, r in m.r_squared.iterrows()
        ],
        "outer": [
            {
                "indicator": str(label).split(" <- ")[0],
                "construct": str(label).split(" <- ")[1],
                **{k: _num(v) for k, v in r.items()},
            }
            for label, r in m.outer.iterrows()
        ],
        "micom": [
            {"construct": str(c), **{k: _plain(v) for k, v in r.items()}}
            for c, r in m.micom.iterrows()
        ],
        "warnings": m.warnings,
    }


def ipma_result(r: IPMAResult) -> dict[str, Any]:
    return {
        "target": r.target,
        "scale_min": r.scale_min,
        "scale_max": r.scale_max,
        "target_performance": _num(r.target_performance),
        "constructs": [
            {"construct": str(c), **{k: _num(v) for k, v in row.items()}}
            for c, row in r.constructs.iterrows()
        ],
        "indicators": [
            {
                "indicator": str(i),
                "construct": row["construct"],
                "importance": _num(row["importance"]),
                "performance": _num(row["performance"]),
                "weight": _num(row["weight"]),
            }
            for i, row in r.indicators.iterrows()
        ],
        "warnings": r.warnings,
    }
