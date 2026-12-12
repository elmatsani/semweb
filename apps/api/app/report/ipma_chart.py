"""Peta kepentingan-kinerja (IPMA) untuk laporan: sumbu x = kepentingan, sumbu y = performa."""

from __future__ import annotations

import io
import math
from typing import Any

from PIL import Image, ImageDraw

from .content import num
from .slopes import _dashed, _font

S = 3
W, H = 520, 380
LEFT, RIGHT, TOP, BOTTOM = 64, 30, 30, 56
POINT = (15, 94, 168)
TEXT = (31, 41, 55)
AXIS = (100, 116, 139)
GRID = (226, 232, 240)


def _nice_step(span: float, target: int = 5) -> float:
    raw = span / target
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _ticks(lo: float, hi: float) -> tuple[float, float, list[float]]:
    step = _nice_step(hi - lo)
    lo = math.floor(lo / step + 1e-9) * step
    hi = math.ceil(hi / step - 1e-9) * step
    n = round((hi - lo) / step)
    return lo, hi, [lo + step * k for k in range(n + 1)]


def render_ipma(ip: dict[str, Any]) -> bytes:
    pts = [(c["construct"], c["importance"], c["performance"]) for c in ip["constructs"]]
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)
    xs = [p[1] for p in pts] or [0.0]
    ys = [p[2] for p in pts] or [50.0]
    x_lo, x_hi, x_ticks = _ticks(min(0.0, min(xs)), max(xs) * 1.1 or 1.0)
    x_dec = 0 if x_ticks[1] - x_ticks[0] >= 1 else (1 if x_ticks[1] - x_ticks[0] >= 0.1 else 2)
    if any(round(t, x_dec) != round(t, 6) for t in x_ticks):
        x_dec += 1
    y_lo = max(0.0, (min(ys) // 10) * 10 - 10)
    y_hi = min(100.0, (max(ys) // 10) * 10 + 10)
    if y_hi <= y_lo:
        y_lo, y_hi = 0.0, 100.0
    y_lo, y_hi, y_ticks = _ticks(y_lo, y_hi)
    pw, ph = W - LEFT - RIGHT, H - TOP - BOTTOM

    def px(x: float, y: float) -> tuple[float, float]:
        return (
            (LEFT + (x - x_lo) / (x_hi - x_lo) * pw) * S,
            (TOP + (y_hi - y) / (y_hi - y_lo) * ph) * S,
        )

    small = _font(9)
    for gy in y_ticks:
        a, b = px(x_lo, gy), px(x_hi, gy)
        d.line([a, b], fill=GRID, width=S)
        d.text((a[0] - 6 * S, a[1]), num(gy, 0), fill=AXIS, font=small, anchor="rm")
    for gx in x_ticks:
        a = px(gx, y_lo)
        d.text((a[0], a[1] + 6 * S), num(gx, x_dec), fill=AXIS, font=small, anchor="ma")
    d.rectangle([px(x_lo, y_hi), px(x_hi, y_lo)], outline=AXIS, width=S)
    if pts:
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        _dashed(d, px(mx, y_lo), px(mx, y_hi), AXIS, (4, 3), S)
        _dashed(d, px(x_lo, my), px(x_hi, my), AXIS, (4, 3), S)
    f = _font(9)
    r = 5 * S
    for name, x, y in pts:
        cx, cy = px(x, y)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=POINT, outline="white", width=S)
        d.text((cx + r + 3 * S, cy), name, fill=TEXT, font=f, anchor="lm")
    d.text(
        ((LEFT + pw / 2) * S, (H - 18) * S),
        "Kepentingan (efek total tak terstandar)",
        fill=TEXT,
        font=_font(10, True),
        anchor="mm",
    )
    d.text(
        (LEFT * S, (TOP - 10) * S),
        f"Performa (0-100), sasaran: {ip['target']}",
        fill=TEXT,
        font=_font(10, True),
        anchor="lb",
    )
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
