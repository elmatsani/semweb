"""Laporan hasil analisis (DOCX dan PDF) berbahasa Indonesia."""

from __future__ import annotations

from typing import Any

from .content import Report, build_report
from .diagram import render_diagram
from .docx_writer import write_docx
from .pdf_writer import write_pdf


def make_report(record: dict[str, Any], layout: dict[str, Any] | None = None) -> Report:
    """Susun laporan lengkap, termasuk diagram model dengan tata letak dari layar."""
    return build_report(record, diagram_png=render_diagram(record, layout))


__all__ = ["build_report", "make_report", "render_diagram", "write_docx", "write_pdf"]
