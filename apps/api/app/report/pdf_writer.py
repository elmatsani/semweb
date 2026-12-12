"""Tulis :class:`Report` ke PDF (A4) memakai ReportLab, tanpa ketergantungan sistem."""

from __future__ import annotations

import io
import os
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    TableStyle,
)
from reportlab.platypus import Table as RLTable

from .content import Bullets, Cover, Figure, Heading, Numbered, Para, Report, Table
from .content import PageBreak as BreakBlock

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
        "cover_label": ParagraphStyle(
            "cover_label",
            parent=body,
            fontName="Vera-Bold",
            fontSize=13,
            leading=17,
            alignment=1,
            spaceAfter=14,
        ),
        "cover_title": ParagraphStyle(
            "cover_title",
            parent=body,
            fontName="Vera-Bold",
            fontSize=16,
            leading=21,
            alignment=1,
            spaceAfter=16,
        ),
        "cover_normal": ParagraphStyle(
            "cover_normal", parent=body, fontSize=11.5, leading=15, alignment=1, spaceAfter=6
        ),
        "cover_small": ParagraphStyle(
            "cover_small",
            parent=body,
            fontName="Vera-Italic",
            fontSize=10.5,
            leading=14,
            alignment=1,
            spaceAfter=6,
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
    if block.col_weights and len(block.col_weights) == n:
        widths = [width * w / sum(block.col_weights) for w in block.col_weights]
    else:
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


MARGIN = 2 * cm
LAND = landscape(A4)


def _figure(block: Figure, st, width: float, height: float):
    # Diagram yang lebar diletakkan di halaman lanskap tersendiri agar angkanya terbaca.
    wide = block.width_px / block.height_px > 1.3
    if wide:
        width, height = LAND[0] - 2 * MARGIN, LAND[1] - 2 * MARGIN
    w = width
    h = w * block.height_px / block.width_px
    limit = height * (0.85 if wide else 0.75)
    if h > limit:
        h = limit
        w = h * block.width_px / block.height_px
    parts = []
    if block.caption:
        parts.append(Paragraph(_txt(block.caption), st["caption"]))
    parts.append(Image(io.BytesIO(block.png), width=w, height=h))
    if block.note:
        parts.append(Spacer(1, 2))
        parts.append(Paragraph(_txt(block.note), st["note"]))
    parts.append(Spacer(1, 6))
    if wide:
        return [
            NextPageTemplate("lanskap"),
            PageBreak(),
            KeepTogether(parts),
            NextPageTemplate("potret"),
            PageBreak(),
        ]
    return [KeepTogether(parts)]


def _txt_plain(s: str) -> str:
    return str(s).replace("→", "->")[:110]


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Vera", 7.5)
    canvas.setFillColor(colors.HexColor("#6B7280"))
    canvas.drawString(2 * cm, 1.2 * cm, _txt_plain(getattr(doc, "footer_text", "")))
    canvas.drawRightString(canvas._pagesize[0] - 2 * cm, 1.2 * cm, f"Halaman {doc.page}")
    canvas.restoreState()


def write_pdf(report: Report) -> bytes:
    _fonts()
    st = _styles()
    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=report.title,
        author="SEMWEB",
    )
    doc.footer_text = f"SEMWEB – {report.title}"

    def frame(size) -> Frame:
        w, h = size
        return Frame(MARGIN, MARGIN, w - 2 * MARGIN, h - 2 * MARGIN, id="isi")

    doc.addPageTemplates(
        [
            PageTemplate("potret", frames=[frame(A4)], pagesize=A4, onPage=_footer),
            PageTemplate("lanskap", frames=[frame(LAND)], pagesize=LAND, onPage=_footer),
        ]
    )
    flow: list = []
    if not (report.blocks and isinstance(report.blocks[0], Cover)):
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
        if isinstance(block, BreakBlock):
            flow += pending
            pending = []
            flow.append(PageBreak())
            continue
        if isinstance(block, Cover):
            flow.append(Spacer(1, 4 * cm))
            for text, style in block.lines:
                flow.append(Paragraph(_txt(text), st.get(f"cover_{style}", st["cover_normal"])))
            continue
        if isinstance(block, Para):
            items = [Paragraph(_txt(block.text), st["italic" if block.italic else "body"])]
        elif isinstance(block, Numbered):
            items = [
                ListFlowable(
                    [ListItem(Paragraph(_txt(i), st["body"]), leftIndent=16) for i in block.items],
                    bulletType="1",
                    bulletFontName="Vera",
                    bulletFormat="%s.",
                    leftIndent=16,
                )
            ]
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
        elif isinstance(block, Figure):
            items = _figure(block, st, doc.width, doc.height)
        else:
            items = _table(block, st, doc.width)
        if pending:
            flow.append(KeepTogether([*pending, items[0]]))
            flow += items[1:]
            pending = []
        else:
            flow += items
    flow += pending
    doc.build(flow)
    return buf.getvalue()
