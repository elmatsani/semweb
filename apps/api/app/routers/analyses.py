from __future__ import annotations

import threading
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field
from semweb_engine import ModelSpec, blindfolding, bootstrap, estimate, predict_pls, prepare_data

from ..config import settings
from ..errors import ApiError
from ..exporters.xlsx import build_workbook
from ..report import make_report, write_docx, write_pdf
from ..schemas import BootstrapRequest, PLSRequest, SettingsInput
from ..serialize import bootstrap_result, pls_result, predict_result
from ..services import check_bootstrap_limits, prepare
from ..storage import analyses, datasets

router = APIRouter(prefix="/api/analyses", tags=["analisis"])

_boot_slots = threading.BoundedSemaphore(settings.max_concurrent_bootstraps)


def _public(analysis_id: str, record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": analysis_id,
        "type": record["type"],
        "dataset_id": record["dataset_id"],
        "result": record["result"],
        "bootstrap": record.get("bootstrap"),
        "predict": record.get("predict"),
    }


@router.post("/pls", status_code=201)
def run_pls(req: PLSRequest) -> dict[str, Any]:
    """Estimasi PLS-SEM (sinkron, biasanya < 1 detik)."""
    spec, meta, eng, prepared = prepare(req)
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
    """Bootstrapping langsung (menunggu sampai selesai). Tampilan memakai antrean /api/jobs."""
    spec, meta, eng, prepared = prepare(req)
    check_bootstrap_limits(req, prepared.n)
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


class PredictRequest(BaseModel):
    k: int = Field(default=10, ge=2, le=20, description="Jumlah lipatan (fold).")
    reps: int = Field(default=10, ge=1, le=20, description="Jumlah pengulangan.")
    technique: Literal["DA", "EA"] = "DA"
    seed: int = Field(default=1, ge=0)
    omission_distance: int = Field(default=7, ge=5, le=25)


@router.post("/{analysis_id}/predict")
def run_predict(analysis_id: str, req: PredictRequest) -> dict[str, Any]:
    """Q² blindfolding dan PLSpredict untuk hasil analisis yang sudah ada (disimpan bersamanya)."""
    record = analyses.get(analysis_id)
    res = record["result"]
    spec = ModelSpec.from_dict(res["model"])
    eng = SettingsInput(
        weighting=res["settings"]["weighting"],
        max_iter=res["settings"]["max_iter"],
        missing=res["settings"]["missing"],
        missing_value=res["settings"]["missing_value"],
    ).to_engine()
    frame = datasets.load(record["dataset_id"])
    prepared = prepare_data(frame, spec, eng.missing, eng.missing_value)
    if prepared.n < req.k * 2:
        raise ApiError(422, "data_terlalu_sedikit", f"Data terlalu sedikit untuk {req.k} lipatan.")
    pred = predict_pls(
        prepared, spec, eng, k=req.k, reps=req.reps, seed=req.seed, technique=req.technique
    )
    bf = blindfolding(prepared, spec, eng, omission_distance=req.omission_distance)
    record = {**record, "predict": predict_result(pred, bf)}
    analyses.update(analysis_id, record)
    return _public(analysis_id, record)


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
