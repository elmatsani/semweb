from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel
from semweb_engine import bootstrap, estimate, prepare_data

from ..config import settings
from ..errors import ApiError
from ..exporters.xlsx import build_workbook
from ..report import make_report, write_docx, write_pdf
from ..schemas import BootstrapRequest, PLSRequest
from ..serialize import bootstrap_result, pls_result
from ..storage import analyses, datasets

router = APIRouter(prefix="/api/analyses", tags=["analisis"])

_boot_slots = threading.BoundedSemaphore(settings.max_concurrent_bootstraps)


def _prepare(req: PLSRequest):
    spec = req.model.to_spec()
    meta = datasets.meta(req.dataset_id)
    spec.validate(meta.columns)
    frame = datasets.load(req.dataset_id)
    eng = req.settings.to_engine()
    prepared = prepare_data(frame, spec, eng.missing, eng.missing_value)
    return spec, meta, eng, prepared


def _public(analysis_id: str, record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": analysis_id,
        "type": record["type"],
        "dataset_id": record["dataset_id"],
        "result": record["result"],
        "bootstrap": record.get("bootstrap"),
    }


@router.post("/pls", status_code=201)
def run_pls(req: PLSRequest) -> dict[str, Any]:
    """Estimasi PLS-SEM (sinkron, biasanya < 1 detik)."""
    spec, meta, eng, prepared = _prepare(req)
    result = estimate(prepared, spec, eng)
    record = {
        "type": "pls",
        "dataset_id": meta.id,
        "dataset_filename": meta.filename,
        "result": pls_result(result),
    }
    return _public(analyses.put(record), record)


@router.post("/bootstrap", status_code=201)
def run_bootstrap(req: BootstrapRequest) -> dict[str, Any]:
    """Estimasi PLS + bootstrapping sederhana (Fase 1: tanpa antrean, dengan batas)."""
    if req.n_boot > settings.max_bootstrap:
        raise ApiError(
            422,
            "melebihi_batas",
            f"Jumlah resampel maksimal {settings.max_bootstrap} pada versi ini.",
        )
    spec, meta, eng, prepared = _prepare(req)
    if prepared.n > settings.max_bootstrap_rows:
        raise ApiError(
            422,
            "melebihi_batas",
            f"Bootstrapping dibatasi untuk data maksimal {settings.max_bootstrap_rows} baris "
            f"(data ini {prepared.n} baris).",
        )
    if not _boot_slots.acquire(blocking=False):
        raise ApiError(
            429,
            "server_sibuk",
            "Server sedang menjalankan bootstrapping lain. Coba lagi sebentar lagi.",
        )
    try:
        boot = bootstrap(
            prepared,
            spec,
            eng,
            n=req.n_boot,
            seed=req.seed,
            ci=req.ci,
            n_workers=settings.bootstrap_workers,
        )
    finally:
        _boot_slots.release()
    record = {
        "type": "bootstrap",
        "dataset_id": meta.id,
        "dataset_filename": meta.filename,
        "result": pls_result(boot.original),
        "bootstrap": bootstrap_result(boot),
    }
    return _public(analyses.put(record), record)


@router.get("/{analysis_id}")
def get_analysis(analysis_id: str) -> dict[str, Any]:
    return _public(analysis_id, analyses.get(analysis_id))


@router.get("/{analysis_id}/export.xlsx")
def export_xlsx(analysis_id: str) -> Response:
    """Unduh semua tabel hasil sebagai XLSX."""
    content = build_workbook(analyses.get(analysis_id))
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="semweb-{analysis_id[:8]}.xlsx"'},
    )


class ReportRequest(BaseModel):
    """Tata letak diagram dari layar: nama konstruk -> {x, y, side?}."""

    layout: dict[str, dict[str, Any]] | None = None


def _report_response(analysis_id: str, fmt: str, layout: dict[str, Any] | None) -> Response:
    report = make_report(analyses.get(analysis_id), layout)
    if fmt == "docx":
        content = write_docx(report)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        content = write_pdf(report)
        media = "application/pdf"
    return Response(
        content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="laporan-semweb-{analysis_id[:8]}.{fmt}"'
        },
    )


@router.get("/{analysis_id}/report.docx")
def export_docx(analysis_id: str) -> Response:
    """Unduh laporan Word berbahasa Indonesia (diagram dengan tata letak otomatis)."""
    return _report_response(analysis_id, "docx", None)


@router.get("/{analysis_id}/report.pdf")
def export_pdf(analysis_id: str) -> Response:
    """Unduh laporan PDF berbahasa Indonesia (diagram dengan tata letak otomatis)."""
    return _report_response(analysis_id, "pdf", None)


@router.post("/{analysis_id}/report.docx")
def export_docx_layout(analysis_id: str, req: ReportRequest) -> Response:
    """Laporan Word dengan diagram memakai tata letak dari editor."""
    return _report_response(analysis_id, "docx", req.layout)


@router.post("/{analysis_id}/report.pdf")
def export_pdf_layout(analysis_id: str, req: ReportRequest) -> Response:
    """Laporan PDF dengan diagram memakai tata letak dari editor."""
    return _report_response(analysis_id, "pdf", req.layout)
