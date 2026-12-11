"""Tulis :class:`Report` ke berkas Word (.docx) yang bisa disunting pengguna."""

from __future__ import annotations

import io

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .content import Bullets, Heading, Para, Report, Table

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
    first = int(min(total * 0.32, max(total / n, Cm(3.4))))
    rest = int((total - first) / max(n - 1, 1))
    table.autofit = False
    for row in table.rows:
        for j, cell in enumerate(row.cells):
            cell.width = first if j == 0 else rest
    if block.note:
        note = doc.add_paragraph()
        r = note.add_run(block.note)
        r.italic = True
        r.font.size = Pt(8.5)
    else:
        doc.add_paragraph()


def write_docx(report: Report) -> bytes:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.5)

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
        elif isinstance(block, Table):
            _table(doc, block)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
