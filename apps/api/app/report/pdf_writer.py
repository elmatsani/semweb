"""Tulis :class:`Report` ke PDF (A4) memakai ReportLab, tanpa ketergantungan sistem."""

from __future__ import annotations

import io
import os
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)
from reportlab.platypus import Table as RLTable

from .content import Bullets, Heading, Para, Report, Table

# Font Vera ikut terpasang bersama ReportLab dan memuat huruf seperti ², ≥, dan –.
_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
_FONTS_READY = False


def _fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    for name, file in (
        ("Vera", "Vera.ttf"),
        ("Vera-Bold", "VeraBd.ttf"),
        ("Vera-Italic", "VeraIt.ttf"),
        ("Vera-BoldItalic", "VeraBI.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, os.path.join(_FONT_DIR, file)))
    pdfmetrics.registerFontFamily(
        "Vera", normal="Vera", bold="Vera-Bold", italic="Vera-Italic", boldItalic="Vera-BoldItalic"
    )
    _FONTS_READY = True


def _txt(s: str) -> str:
    # Vera tidak memuat tanda panah; pakai padanan ASCII.
    return escape(str(s).replace("→", "->"))


RED = colors.HexColor("#B42318")
HEADER = colors.HexColor("#DCE6F1")
GRID = colors.HexColor("#9CA3AF")


def _styles():
    base = getSampleStyleSheet()
    body = ParagraphStyle(
        "body",
        parent=base["Normal"],
        fontName="Vera",
        fontSize=9.5,
        leading=13.5,
        alignment=TA_LEFT,
        spaceAfter=6,
    )
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontName="Vera-Bold", fontSize=18, leading=22
        ),
        "subtitle": ParagraphStyle(
            "subtitle",
            parent=body,
            textColor=colors.HexColor("#6B7280"),
            alignment=1,
            fontName="Vera-Italic",
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading2"],
            fontName="Vera-Bold",
            fontSize=13,
            keepWithNext=1,
            leading=16,
            spaceBefore=12,
            textColor=colors.HexColor("#0F5EA8"),
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading3"],
            fontName="Vera-Bold",
            fontSize=11,
            keepWithNext=1,
            leading=14,
            spaceBefore=8,
        ),
        "body": body,
        "italic": ParagraphStyle("italic", parent=body, fontName="Vera-Italic"),
        "caption": ParagraphStyle(
            "caption", parent=body, fontName="Vera-Bold", fontSize=9, spaceAfter=3, alignment=0
        ),
        "note": ParagraphStyle(
            "note", parent=body, fontName="Vera-Italic", fontSize=7.5, leading=10, alignment=0
        ),
        "cell": ParagraphStyle(
            "cell", parent=body, fontSize=7.5, leading=9.5, alignment=0, spaceAfter=0
        ),
    }


def _fit(text: str, width: float, bold: bool = False) -> str:
    """Beri titik potong setelah garis bawah bila nama terlalu panjang untuk kolomnya."""
    font = "Vera-Bold" if bold else "Vera"
    if "_" in text and pdfmetrics.stringWidth(text, font, 7.5) > width - 8:
        return text.replace("_", "_ ")
    return text


def _table(block: Table, st, width: float):
    cell = st["cell"]
    n = len(block.headers)
    first = min(width * 0.32, max(width / n, 3.2 * cm))
    rest = (width - first) / max(n - 1, 1)
    widths = [first] + [rest] * (n - 1)
    data = [
        [
            Paragraph(f"<b>{_txt(_fit(h, widths[j], True))}</b>", cell)
            for j, h in enumerate(block.headers)
        ]
    ]
    for i, row in enumerate(block.rows):
        out = []
        for j, v in enumerate(row):
            text = _txt(_fit(str(v), widths[j], i in block.bold_rows))
            if (i, j) in block.flagged:
                text = f'<font color="#B42318">{text}*</font>'
            if i in block.bold_rows:
                text = f"<b>{text}</b>"
            out.append(Paragraph(text, cell))
        data.append(out)
    t = RLTable(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, GRID),
                ("BACKGROUND", (0, 0), (-1, 0), HEADER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    parts = []
    if block.caption:
        parts.append(Paragraph(_txt(block.caption), st["caption"]))
    parts.append(t)
    if block.note:
        parts.append(Spacer(1, 2))
        parts.append(Paragraph(_txt(block.note), st["note"]))
    parts.append(Spacer(1, 6))
    # Tabel pendek disatukan dengan judulnya; tabel panjang boleh terpotong halaman.
    return [KeepTogether(parts)] if len(block.rows) <= 25 else parts


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Vera", 7.5)
    canvas.setFillColor(colors.HexColor("#6B7280"))
    canvas.drawString(2 * cm, 1.2 * cm, "SEMWEB – Laporan Analisis PLS-SEM")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Halaman {doc.page}")
    canvas.restoreState()


def write_pdf(report: Report) -> bytes:
    _fonts()
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=report.title,
        author="SEMWEB",
    )
    flow = [
        Paragraph(_txt(report.title), st["title"]),
        Paragraph(_txt(report.subtitle), st["subtitle"]),
        Spacer(1, 8),
    ]
    pending: list = []  # judul yang harus satu halaman dengan blok berikutnya
    for block in report.blocks:
        if isinstance(block, Heading):
            pending.append(Paragraph(_txt(block.text), st["h1" if block.level == 1 else "h2"]))
            continue
        if isinstance(block, Para):
            items = [Paragraph(_txt(block.text), st["italic" if block.italic else "body"])]
        elif isinstance(block, Bullets):
            items = [
                ListFlowable(
                    [ListItem(Paragraph(_txt(i), st["body"]), leftIndent=12) for i in block.items],
                    bulletType="bullet",
                    bulletFontName="Vera",
                    start="\u2022",
                    leftIndent=12,
                )
            ]
        else:
            items = _table(block, st, doc.width)
        if pending:
            flow.append(KeepTogether([*pending, items[0]]))
            flow += items[1:]
            pending = []
        else:
            flow += items
    flow += pending
    doc.build(flow, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
