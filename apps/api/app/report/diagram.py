"""Gambar diagram model hasil (PNG) untuk laporan, mirip diagram di layar.

Geometri sama dengan editor web (apps/web/src/features/model/diagram/layout.ts):
posisi konstruk diambil dari tata letak yang dikirim browser; bila tidak ada,
dipakai tata letak otomatis berlapis yang sama.
"""

from __future__ import annotations

import io
import math
import os
from typing import Any

import reportlab
from PIL import Image, ImageDraw, ImageFont

from .content import num, pval

CONSTRUCT_W, CONSTRUCT_H = 140, 68
INDICATOR_W, INDICATOR_H = 76, 30
IND_GAP, IND_OFFSET = 8, 64
COL_W, ROW_H = 340, 230
MARGIN = 30
SCALE = 3  # gambar dibuat 3x lebih besar agar tajam saat dicetak

BLUE = (15, 94, 168)
BLUE_FILL = (219, 234, 254)
YELLOW = (212, 177, 6)
YELLOW_FILL = (255, 251, 230)
RED = (180, 35, 24)
RED_FILL = (254, 228, 226)
LINE = (71, 85, 105)
TEXT = (31, 41, 55)

_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")

Layout = dict[str, dict[str, Any]]


def _font(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "VeraBd.ttf" if bold else "Vera.ttf"
    return ImageFont.truetype(os.path.join(_FONT_DIR, name), int(size * SCALE))


# ---------- tata letak (port dari layout.ts) ----------


def _depths(names: list[str], paths: list[tuple[str, str]]) -> dict[str, int]:
    depth = dict.fromkeys(names, 0)
    for _ in range(len(names)):
        changed = False
        for a, b in paths:
            d = depth.get(a, 0) + 1
            if b in depth and d > depth[b] and d < len(names):
                depth[b] = d
                changed = True
        if not changed:
            break
    return depth


def auto_layout(names: list[str], paths: list[tuple[str, str]]) -> Layout:
    depth = _depths(names, paths)
    columns: dict[int, list[str]] = {}
    for n in names:
        columns.setdefault(depth[n], []).append(n)
    tallest = max([1, *(len(v) for v in columns.values())])
    out: Layout = {}
    for d, col in columns.items():
        top = (tallest - len(col)) * ROW_H / 2
        for i, n in enumerate(col):
            out[n] = {"x": 200 + d * COL_W, "y": 60 + top + i * ROW_H}
    for a_name, b_name in paths:
        a, b = out.get(a_name), out.get(b_name)
        if not a or not b or abs(b["x"] - a["x"]) <= COL_W:
            continue
        for n in names:
            m = out[n]
            if n in (a_name, b_name):
                continue
            if m["x"] <= min(a["x"], b["x"]) or m["x"] >= max(a["x"], b["x"]):
                continue
            y_line = a["y"] + (m["x"] - a["x"]) / (b["x"] - a["x"]) * (b["y"] - a["y"])
            if abs(y_line - m["y"]) < CONSTRUCT_H:
                out[n] = {**m, "y": m["y"] + ROW_H * 0.75}
    return out


def _side(name: str, paths: list[tuple[str, str]], layout: Layout) -> str:
    has_in = any(b == name for _, b in paths)
    has_out = any(a == name for a, _ in paths)
    preferred = "left" if not has_in else "right" if not has_out else "top"
    me = layout.get(name)
    if me and me.get("side") in ("left", "right", "top", "bottom"):
        return me["side"]
    if not me:
        return preferred
    dirs = []
    for a, b in paths:
        other = b if a == name else a if b == name else None
        o = layout.get(other) if other else None
        if not o:
            continue
        dx, dy = o["x"] - me["x"], o["y"] - me["y"]
        length = math.hypot(dx, dy)
        if length > 0:
            dirs.append((dx / length, dy / length))
    vec = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}

    def score(s: str) -> float:
        return max([-1.0, *(d[0] * vec[s][0] + d[1] * vec[s][1] for d in dirs)])

    best = preferred
    for s in [preferred, *(s for s in vec if s != preferred)]:
        if score(s) < score(best) - 0.05:
            best = s
    return best


def _indicator_pos(c: dict[str, float], side: str, i: int, n: int) -> tuple[float, float]:
    cx, cy = c["x"] + CONSTRUCT_W / 2, c["y"] + CONSTRUCT_H / 2
    if side in ("left", "right"):
        total = n * INDICATOR_H + (n - 1) * IND_GAP
        y = cy - total / 2 + i * (INDICATOR_H + IND_GAP)
        x = (
            c["x"] - IND_OFFSET - INDICATOR_W
            if side == "left"
            else c["x"] + CONSTRUCT_W + IND_OFFSET
        )
        return x, y
    total = n * INDICATOR_W + (n - 1) * IND_GAP
    x = cx - total / 2 + i * (INDICATOR_W + IND_GAP)
    y = c["y"] - IND_OFFSET - INDICATOR_H if side == "top" else c["y"] + CONSTRUCT_H + IND_OFFSET
    return x, y


# ---------- gambar ----------


def _border(box: tuple[float, float, float, float], ellipse: bool, dx: float, dy: float):
    x, y, w, h = box
    cx, cy, a, b = x + w / 2, y + h / 2, w / 2, h / 2
    if dx == 0 and dy == 0:
        return cx, cy
    if ellipse:
        k = 1 / math.sqrt(dx * dx / (a * a) + dy * dy / (b * b))
    else:
        k = min(a / abs(dx) if dx else math.inf, b / abs(dy) if dy else math.inf)
    return cx + dx * k, cy + dy * k


def _wrap_name(draw: ImageDraw.ImageDraw, name: str, font, width: float) -> list[str]:
    if draw.textlength(name, font=font) <= width or "_" not in name:
        return [name]
    parts = name.split("_")
    lines, cur = [], ""
    for i, p in enumerate(parts):
        piece = p + ("_" if i < len(parts) - 1 else "")
        if cur and draw.textlength(cur + piece, font=font) > width:
            lines.append(cur)
            cur = piece
        else:
            cur += piece
    lines.append(cur)
    return lines[:2]


def render_diagram(record: dict[str, Any], layout: Layout | None = None) -> bytes:
    res = record["result"]
    boot = record.get("bootstrap")
    names: list[str] = list(res["constructs"])
    paths = [(p["from"], p["to"]) for p in res["paths"]]
    indicators: dict[str, list[str]] = {n: [] for n in names}
    loadings: dict[str, float | None] = {}
    weights: dict[str, float | None] = {}
    formative = set(res.get("formative") or [])
    for o in res["outer"]:
        indicators.setdefault(o["construct"], []).append(o["indicator"])
        loadings[o["indicator"]] = o["loading"]
        weights[o["indicator"]] = o.get("weight")
    r2 = {r["construct"]: r["r2"] for r in res["r_squared"]}
    coef = {(p["from"], p["to"]): p["coefficient"] for p in res["paths"]}
    pv = {(p["from"], p["to"]): p["p"] for p in boot["paths"]} if boot else {}

    hoc = {h["name"]: h["dimensions"] for h in res.get("higher_order") or []}
    # Hubungan dimensi -> konstruk orde tinggi ikut menentukan tata letak.
    layout_paths = paths + [(d, h) for h, dims in hoc.items() for d in dims]
    auto = auto_layout(names, layout_paths)
    lay: Layout = {}
    for n in names:
        given = (layout or {}).get(n)
        if (
            given
            and isinstance(given.get("x"), int | float)
            and isinstance(given.get("y"), int | float)
        ):
            lay[n] = given
        else:
            lay[n] = auto[n]

    # Kotak setiap elemen dalam koordinat diagram.
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for n in names:
        boxes["c:" + n] = (lay[n]["x"], lay[n]["y"], CONSTRUCT_W, CONSTRUCT_H)
        side = _side(n, layout_paths, lay)
        inds = [] if n in hoc else indicators.get(n, [])
        for i, ind in enumerate(inds):
            x, y = _indicator_pos(lay[n], side, i, len(inds))
            boxes["i:" + ind] = (x, y, INDICATOR_W, INDICATOR_H)
    if not boxes:
        boxes["empty"] = (0, 0, 10, 10)
    min_x = min(b[0] for b in boxes.values()) - MARGIN
    min_y = min(b[1] for b in boxes.values()) - MARGIN
    max_x = max(b[0] + b[2] for b in boxes.values()) + MARGIN
    max_y = max(b[1] + b[3] for b in boxes.values()) + MARGIN

    def px(x: float, y: float) -> tuple[float, float]:
        return (x - min_x) * SCALE, (y - min_y) * SCALE

    img = Image.new("RGB", (int((max_x - min_x) * SCALE), int((max_y - min_y) * SCALE)), "white")
    draw = ImageDraw.Draw(img)
    # Huruf lebih besar dari di layar: gambar diperkecil agar muat selebar halaman A4.
    f_small = _font(13)
    f_label = _font(14)
    f_label_b = _font(14, bold=True)
    f_name = _font(15, bold=True)
    f_sub = _font(13)

    labels: list[tuple[float, float, str, Any]] = []

    def arrow(src: str, dst: str, color, width: float, label: str | None, font) -> None:
        sb, db = boxes[src], boxes[dst]
        dx = (db[0] + db[2] / 2) - (sb[0] + sb[2] / 2)
        dy = (db[1] + db[3] / 2) - (sb[1] + sb[3] / 2)
        x1, y1 = _border(sb, src.startswith("c:"), dx, dy)
        x2, y2 = _border(db, dst.startswith("c:"), -dx, -dy)
        draw.line([px(x1, y1), px(x2, y2)], fill=color, width=int(width * SCALE))
        ang = math.atan2(y2 - y1, x2 - x1)
        size = 9 if width > 1.2 else 7
        tip = px(x2, y2)
        left = px(x2 - size * math.cos(ang - 0.4), y2 - size * math.sin(ang - 0.4))
        right = px(x2 - size * math.cos(ang + 0.4), y2 - size * math.sin(ang + 0.4))
        draw.polygon([tip, left, right], fill=color)
        if label:
            labels.append(((x1 + x2) / 2, (y1 + y2) / 2, label, font))

    for h, dims in hoc.items():
        for d in dims:
            val = weights.get(d) if h in formative else loadings.get(d)
            src, dst = ("c:" + d, "c:" + h) if h in formative else ("c:" + h, "c:" + d)
            arrow(src, dst, BLUE, 1.2, num(val) if val is not None else None, f_small)
    for n in names:
        if n in hoc:
            continue
        for ind in indicators.get(n, []):
            ld = loadings.get(ind)
            weak = ld is not None and ld < 0.708
            arrow(
                "c:" + n,
                "i:" + ind,
                RED if weak else LINE,
                0.9,
                num(ld) if ld is not None else None,
                f_small,
            )
    for a, b in paths:
        p = pv.get((a, b))
        label = num(coef[(a, b)]) + (f" (p {pval(p)})" if boot else "")
        strong = p is not None and p < 0.05
        arrow("c:" + a, "c:" + b, LINE, 1.6, label, f_label_b if strong else f_label)

    # Bentuk digambar di atas garis.
    for key, (x, y, w, h) in boxes.items():
        if key.startswith("c:"):
            n = key[2:]
            draw.ellipse(
                [px(x, y), px(x + w, y + h)],
                fill=BLUE_FILL,
                outline=BLUE,
                width=(4 if n in hoc else 2) * SCALE,
            )
            lines = _wrap_name(draw, n, f_name, (w - 16) * SCALE)
            sub = f"R² = {num(r2[n])}" if n in r2 and r2[n] is not None else None
            rows = [(t, f_name) for t in lines] + ([(sub, f_sub)] if sub else [])
            line_h = 17
            top = y + h / 2 - len(rows) * line_h / 2
            for i, (text, font) in enumerate(rows):
                cx, cy = px(x + w / 2, top + (i + 0.5) * line_h)
                draw.text((cx, cy), text, fill=TEXT, font=font, anchor="mm")
        elif key.startswith("i:"):
            ind = key[2:]
            ld = loadings.get(ind)
            weak = (
                ld is not None
                and ld < 0.708
                and not any(ind in indicators.get(c, []) for c in formative)
            )
            draw.rectangle(
                [px(x, y), px(x + w, y + h)],
                fill=RED_FILL if weak else YELLOW_FILL,
                outline=RED if weak else YELLOW,
                width=SCALE,
            )
            draw.text(px(x + w / 2, y + h / 2), ind, fill=TEXT, font=f_small, anchor="mm")

    for x, y, text, font in labels:
        cx, cy = px(x, y)
        x0, y0, x1, y1 = draw.textbbox((cx, cy), text, font=font, anchor="mm")
        pad = 2 * SCALE
        draw.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill="white")
        draw.text((cx, cy), text, fill=TEXT, font=font, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
