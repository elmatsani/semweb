from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from semweb_engine import ModelError

from ..schemas import ValidateRequest
from ..storage import datasets

router = APIRouter(prefix="/api/models", tags=["model"])


class SyntaxRequest(BaseModel):
    syntax: str


@router.post("/parse")
def parse_model(req: SyntaxRequest) -> dict[str, Any]:
    """Ubah sintaks teks menjadi model JSON (untuk menyinkronkan form dan sintaks)."""
    from semweb_engine import parse_syntax

    spec = parse_syntax(req.syntax)
    return {"spec": spec.to_dict(), "syntax": spec.to_syntax()}


@router.post("/validate")
def validate_model(req: ValidateRequest) -> dict[str, Any]:
    """Periksa model; bila ``dataset_id`` diisi, cek juga keberadaan kolom indikator."""
    try:
        spec = req.model.to_spec()
    except ModelError as exc:
        return {"valid": False, "problems": exc.messages, "spec": None}
    columns = datasets.meta(req.dataset_id).columns if req.dataset_id else None
    problems = spec.problems(columns)
    return {"valid": not problems, "problems": problems, "spec": spec.to_dict()}


@router.get("/report-template")
def report_template() -> dict[str, Any]:
    """Daftar bagian Laporan Lengkap beserta petunjuk isinya, dan status AI di server."""
    from .. import ai_draft
    from ..report.full_report import template

    return {**template(), "ai_enabled": ai_draft.enabled(), "ai_provider": ai_draft.provider()}
