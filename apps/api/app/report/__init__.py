"""Laporan hasil analisis (DOCX dan PDF) berbahasa Indonesia."""

from __future__ import annotations

from typing import Any

from .content import Report, build_report
from .diagram import render_diagram
from .docx_writer import write_docx
from .full_report import build_full_report
from .ipma_chart import render_ipma
from .pdf_writer import write_pdf
from .slopes import render_slope


def make_report(record: dict[str, Any], layout: dict[str, Any] | None = None) -> Report:
    """Susun laporan lengkap, termasuk diagram model dengan tata letak dari layar."""
    slopes = [render_slope(r) for r in record["result"].get("simple_slopes") or []]
    ip = record.get("ipma")
    return build_report(
        record,
        diagram_png=render_diagram(record, layout),
        slope_pngs=slopes,
        ipma_png=render_ipma(ip) if ip else None,
    )


def make_full_report(
    record: dict[str, Any], info: dict[str, Any], layout: dict[str, Any] | None = None
) -> Report:
    """Laporan Lengkap (analisis berbantuan AI) dengan diagram dan grafik laporan biasa."""
    slopes = [render_slope(r) for r in record["result"].get("simple_slopes") or []]
    ip = record.get("ipma")
    return build_full_report(
        record,
        info,
        diagram_png=render_diagram(record, layout),
        slope_pngs=slopes,
        ipma_png=render_ipma(ip) if ip else None,
    )


__all__ = [
    "build_full_report",
    "make_full_report",
    "build_report",
    "make_report",
    "render_diagram",
    "write_docx",
    "write_pdf",
]
