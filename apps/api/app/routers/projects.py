"""Proyek: menyimpan dataset, model, tata letak diagram, pengaturan, dan hasil terakhir."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import db
from ..context import can_access, owner_id
from ..errors import ApiError, not_found
from ..storage import _ID_RE, analyses, datasets

router = APIRouter(prefix="/api/projects", tags=["proyek"])

MAX_STATE_BYTES = 2 * 1024 * 1024


class ProjectState(BaseModel):
    """Isi proyek dari frontend. Kolom selain ``dataset_id``/``analysis_id`` disimpan apa adanya."""

    model_config = {"extra": "allow"}

    dataset_id: str | None = None
    analysis_id: str | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    state: ProjectState = ProjectState()


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    state: ProjectState | None = None


def _clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ApiError(422, "nama_kosong", "Nama proyek tidak boleh kosong.")
    return name


def _check_state(state: ProjectState) -> dict[str, Any]:
    if state.dataset_id is not None:
        datasets.meta(state.dataset_id)  # 404 bila dataset tidak ada
    if state.analysis_id is not None:
        analyses.get(state.analysis_id)
    data = state.model_dump()
    if len(json.dumps(data)) > MAX_STATE_BYTES:
        raise ApiError(413, "proyek_terlalu_besar", "Isi proyek terlalu besar untuk disimpan.")
    return data


def _row(project_id: str):
    if not _ID_RE.match(project_id):
        raise not_found("Proyek")
    with db.engine.connect() as conn:
        row = conn.execute(select(db.projects).where(db.projects.c.id == project_id)).first()
    if row is None or not can_access(row.owner_id):
        raise not_found("Proyek")
    return row


def _dataset_info(dataset_id: str | None) -> dict[str, Any] | None:
    if not dataset_id:
        return None
    try:
        meta = datasets.meta(dataset_id)
    except ApiError:
        return None  # dataset sudah dihapus
    return {"id": meta.id, "filename": meta.filename, "n_rows": meta.n_rows}


def _public(row, with_state: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row.id,
        "name": row.name,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "dataset": _dataset_info(row.dataset_id),
    }
    if with_state:
        state = dict(row.state or {})
        # Hasil yang sudah terhapus tidak dikembalikan agar frontend tidak memintanya.
        if state.get("analysis_id"):
            try:
                analyses.get(state["analysis_id"])
            except ApiError:
                state["analysis_id"] = None
        if state.get("dataset_id") and out["dataset"] is None:
            state["dataset_id"] = None
        out["state"] = state
    return out


@router.get("")
def list_projects() -> list[dict[str, Any]]:
    """Daftar proyek milik pengguna, yang terakhir diubah lebih dulu."""
    query = select(db.projects).order_by(db.projects.c.updated_at.desc())
    me = owner_id()
    if me is not None:
        query = query.where(db.projects.c.owner_id == me)
    with db.engine.connect() as conn:
        rows = conn.execute(query).all()
    return [_public(r, with_state=False) for r in rows]


@router.post("", status_code=201)
def create_project(req: ProjectCreate) -> dict[str, Any]:
    state = _check_state(req.state)
    project_id = uuid.uuid4().hex
    with db.engine.begin() as conn:
        conn.execute(
            db.projects.insert().values(
                id=project_id,
                owner_id=owner_id(),
                name=_clean_name(req.name),
                dataset_id=state["dataset_id"],
                analysis_id=state["analysis_id"],
                state=state,
            )
        )
    return _public(_row(project_id))


@router.get("/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    return _public(_row(project_id))


@router.put("/{project_id}")
def update_project(project_id: str, req: ProjectUpdate) -> dict[str, Any]:
    _row(project_id)
    values: dict[str, Any] = {"updated_at": db.now()}
    if req.name is not None:
        values["name"] = _clean_name(req.name)
    if req.state is not None:
        state = _check_state(req.state)
        values |= {
            "state": state,
            "dataset_id": state["dataset_id"],
            "analysis_id": state["analysis_id"],
        }
    with db.engine.begin() as conn:
        conn.execute(db.projects.update().where(db.projects.c.id == project_id).values(**values))
    return _public(_row(project_id))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str) -> None:
    """Hapus proyek. Datasetnya ikut dihapus bila tidak dipakai proyek lain."""
    row = _row(project_id)
    with db.engine.begin() as conn:
        conn.execute(db.projects.delete().where(db.projects.c.id == project_id))
        others = 0
        if row.dataset_id:
            others = conn.execute(
                select(func.count())
                .select_from(db.projects)
                .where(db.projects.c.dataset_id == row.dataset_id)
            ).scalar_one()
            if not others:
                conn.execute(db.analyses.delete().where(db.analyses.c.dataset_id == row.dataset_id))
    if row.dataset_id and not others:
        try:
            datasets.delete(row.dataset_id)
        except ApiError:
            pass
