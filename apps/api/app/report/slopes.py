"""Grafik simple slope (PNG) untuk laporan: garis pengaruh X terhadap Y pada tiga
tingkat moderator (-1 SD, rata-rata, +1 SD), seperti ``seminr::slope_analysis``."""

from __future__ import annotations

import io
import os
from typing import Any

import reportlab
from PIL import Image, ImageDraw, ImageFont

from .content import num

S = 3
W, H = 500, 390
LEFT, RIGHT, TOP, BOTTOM = 64, 170, 30, 56
_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
LINES = [
    ("low", "-1 SD", (180, 35, 24), (6, 4)),
    ("mean", "rata-rata", (15, 94, 168), None),
    ("high", "+1 SD", (21, 128, 61), (2, 3)),
]


def _font(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(
        os.path.join(_FONT_DIR, "VeraBd.ttf" if bold else "Vera.ttf"), int(size * S)
    )


def _dashed(d: ImageDraw.ImageDraw, a, b, color, dash, width) -> None:
    if dash is None:
        d.line([a, b], fill=color, width=width)
        return
    (x0, y0), (x1, y1) = a, b
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    on, off = dash[0] * S * 2, dash[1] * S * 2
    t = 0.0
    while t < length:
        t1 = min(t + on, length)
        d.line(
            [
                (x0 + (x1 - x0) * t / length, y0 + (y1 - y0) * t / length),
                (x0 + (x1 - x0) * t1 / length, y0 + (y1 - y0) * t1 / length),
            ],
            fill=color,
            width=width,
        )
        t = t1 + off


def render_slope(row: dict[str, Any]) -> bytes:
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)
    ys = [row[f"intercept_{k}"] + row[f"slope_{k}"] * x for k, *_ in LINES for x in (-1, 1)]
    lo, hi = min(ys), max(ys)
    pad = max(0.05, (hi - lo) * 0.1)
    lo, hi = lo - pad, hi + pad
    pw, ph = W - LEFT - RIGHT, H - TOP - BOTTOM

    def px(x: float, y: float) -> tuple[float, float]:
        return ((LEFT + (x + 1) / 2 * pw) * S, (TOP + (hi - y) / (hi - lo) * ph) * S)

    axis = (100, 116, 139)
    small = _font(9)
    for gx in (-1, 0, 1):
        a, b = px(gx, lo), px(gx, hi)
        d.line([a, b], fill=(226, 232, 240), width=S)
        label = {-1: "-1 SD", 0: "0", 1: "+1 SD"}[gx]
        d.text((a[0], a[1] + 6 * S), label, fill=axis, font=small, anchor="ma")
    for k in range(5):
        gy = lo + (hi - lo) * k / 4
        a, b = px(-1, gy), px(1, gy)
        d.line([a, b], fill=(226, 232, 240), width=S)
        d.text((a[0] - 6 * S, a[1]), num(gy, 2), fill=axis, font=small, anchor="rm")
    d.rectangle([px(-1, hi), px(1, lo)], outline=axis, width=S)
    for key, _label, color, dash in LINES:
        _dashed(
            d,
            px(-1, row[f"intercept_{key}"] - row[f"slope_{key}"]),
            px(1, row[f"intercept_{key}"] + row[f"slope_{key}"]),
            color,
            dash,
            3 * S,
        )
    f = _font(10)
    d.text(
        ((LEFT + pw / 2) * S, (H - 18) * S),
        row["iv"],
        fill=(31, 41, 55),
        font=_font(10, True),
        anchor="mm",
    )
    d.text(
        (LEFT * S, (TOP - 10) * S),
        row["target"],
        fill=(31, 41, 55),
        font=_font(10, True),
        anchor="lb",
    )
    lx = (W - RIGHT + 18) * S
    d.text((lx, (TOP + 4) * S), f"{row['moderator']}:", fill=(31, 41, 55), font=_font(10, True))
    for i, (key, label, color, dash) in enumerate(LINES):
        y = (TOP + 30 + i * 22) * S
        _dashed(d, (lx, y + 6 * S), (lx + 28 * S, y + 6 * S), color, dash, 3 * S)
        d.text(
            (lx + 34 * S, y), f"{label} (b = {num(row[f'slope_{key}'])})", fill=(31, 41, 55), font=f
        )
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
