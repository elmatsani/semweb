"""Tulis :class:`Report` ke berkas Word (.docx) yang bisa disunting pengguna."""

from __future__ import annotations

import io

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .content import Bullets, Cover, Figure, Heading, Numbered, PageBreak, Para, Report, Table

RED = RGBColor(0xB4, 0x23, 0x18)
HEADER_FILL = "DCE6F1"


def _shade(cell, fill: str) -> None:
    props = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    props.append(shd)


def _cell_text(cell, text: str, *, bold=False, color=None, size=9, right=False) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    if right:
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color


def _is_number(text: str) -> bool:
    t = text.replace("< ", "").replace(",", "").replace(".", "").replace("-", "").replace("*", "")
    return t.isdigit()


def _table(doc, block: Table) -> None:
    if block.caption:
        cap = doc.add_paragraph()
        cap.paragraph_format.space_after = Pt(2)
        cap.paragraph_format.keep_with_next = True
        r = cap.add_run(block.caption)
        r.bold = True
        r.font.size = Pt(10)
    table = doc.add_table(rows=1, cols=len(block.headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(block.headers):
        cell = table.rows[0].cells[j]
        _cell_text(cell, h, bold=True)
        _shade(cell, HEADER_FILL)
    for i, row in enumerate(block.rows):
        cells = table.add_row().cells
        for j, value in enumerate(row):
            text = str(value)
            flagged = (i, j) in block.flagged
            if flagged:
                text += "*"
            _cell_text(
                cells[j],
                text,
                bold=i in block.bold_rows,
                color=RED if flagged else None,
                right=j > 0 and _is_number(text),
            )
    # Kolom pertama (nama konstruk/jalur) dibuat lebih lebar.
    n = len(block.headers)
    total = Cm(16)
    if block.col_weights and len(block.col_weights) == n:
        widths = [int(total * w / sum(block.col_weights)) for w in block.col_weights]
    else:
        first = int(min(total * 0.32, max(total / n, Cm(3.4))))
        rest = int((total - first) / max(n - 1, 1))
        widths = [first] + [rest] * (n - 1)
    table.autofit = False
    for row in table.rows:
        for j, cell in enumerate(row.cells):
            cell.width = widths[j]
    if block.note:
        note = doc.add_paragraph()
        r = note.add_run(block.note)
        r.italic = True
        r.font.size = Pt(8.5)
    else:
        doc.add_paragraph()


def _new_section(doc, landscape: bool) -> None:
    sec = doc.add_section(WD_SECTION.NEW_PAGE)
    w, h = sec.page_width, sec.page_height
    if landscape != (w > h):
        sec.page_width, sec.page_height = h, w
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT


def _figure(doc, block: Figure) -> None:
    # Diagram yang lebar diletakkan di halaman lanskap tersendiri agar angkanya terbaca.
    wide = block.width_px / block.height_px > 1.3
    if wide:
        _new_section(doc, landscape=True)
    max_w, max_h = (24.7, 15.0) if wide else (16.0, 20.0)
    if block.caption:
        cap = doc.add_paragraph()
        cap.paragraph_format.keep_with_next = True
        r = cap.add_run(block.caption)
        r.bold = True
        r.font.size = Pt(10)
    width = Cm(max_w)
    if block.height_px / block.width_px * max_w > max_h:
        width = Cm(max_h * block.width_px / block.height_px)
    doc.add_picture(io.BytesIO(block.png), width=width)
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if block.note:
        note = doc.add_paragraph()
        r = note.add_run(block.note)
        r.italic = True
        r.font.size = Pt(8.5)
    if wide:
        _new_section(doc, landscape=False)


_COVER_STYLE = {
    "label": (Pt(13), True, False),
    "title": (Pt(18), True, False),
    "normal": (Pt(12), False, False),
    "small": (Pt(11), False, True),
}


def _cover(doc, block: Cover) -> None:
    for _ in range(3):
        doc.add_paragraph()
    for text, style in block.lines:
        size, bold, italic = _COVER_STYLE.get(style, _COVER_STYLE["normal"])
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(14 if style in ("label", "title") else 6)
        r = p.add_run(text)
        r.font.size = size
        r.bold = bold
        r.italic = italic


def write_docx(report: Report) -> bytes:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.5)

    if not (report.blocks and isinstance(report.blocks[0], Cover)):
        doc.add_heading(report.title, level=0)
        sub = doc.add_paragraph()
        r = sub.add_run(report.subtitle)
        r.italic = True
        r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    for block in report.blocks:
        if isinstance(block, Heading):
            doc.add_heading(block.text, level=block.level)
        elif isinstance(block, Para):
            p = doc.add_paragraph()
            p.add_run(block.text).italic = block.italic
        elif isinstance(block, Bullets):
            for item in block.items:
                doc.add_paragraph(item, style="List Bullet")
        elif isinstance(block, Numbered):
            for k, item in enumerate(block.items, 1):
                p = doc.add_paragraph(style="List Paragraph")
                p.paragraph_format.left_indent = Cm(0.9)
                p.paragraph_format.first_line_indent = Cm(-0.6)
                p.add_run(f"{k}.\t{item}")
        elif isinstance(block, PageBreak):
            doc.add_page_break()
        elif isinstance(block, Cover):
            _cover(doc, block)
        elif isinstance(block, Table):
            _table(doc, block)
        elif isinstance(block, Figure):
            _figure(doc, block)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
