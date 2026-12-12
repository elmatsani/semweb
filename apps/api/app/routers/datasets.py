from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, UploadFile
from semweb_engine import describe

from ..config import settings
from ..errors import ApiError
from ..ingest import profile_columns, read_csv_bytes
from ..serialize import matrix
from ..storage import datasets, purge_expired

router = APIRouter(prefix="/api/datasets", tags=["data"])

PREVIEW_ROWS = 20


def _preview(frame) -> dict[str, Any]:
    head = frame.head(PREVIEW_ROWS).astype(object).where(frame.head(PREVIEW_ROWS).notna(), None)
    return {"columns": [str(c) for c in frame.columns], "rows": head.values.tolist()}


@router.post("", status_code=201)
async def upload_dataset(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    """Unggah file CSV. Balasan berisi pratinjau 20 baris dan profil kolom."""
    name = file.filename or "data.csv"
    if not name.lower().endswith((".csv", ".txt")):
        raise ApiError(415, "format_tidak_didukung", "Saat ini hanya file CSV yang didukung.")
    limit = settings.max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise ApiError(
            413, "file_terlalu_besar", f"Ukuran file melebihi {settings.max_upload_mb} MB."
        )
    frame = read_csv_bytes(raw, settings.max_rows, settings.max_columns)
    purge_expired()
    meta = datasets.save(frame, name)
    profile = profile_columns(frame)
    identity = [c["name"] for c in profile if c["possible_identity"]]
    warnings = []
    if identity:
        warnings.append(
            "Kolom berikut tampak berisi identitas responden: " + ", ".join(identity) + ". "
            "Mesin PLS hanya membutuhkan kolom indikator; sebaiknya hapus kolom identitas "
            "dari file sebelum diunggah (UU No. 27/2022 tentang Pelindungan Data Pribadi)."
        )
    return {**meta.to_dict(), "profile": profile, "preview": _preview(frame), "warnings": warnings}


@router.get("/{dataset_id}")
def get_dataset(dataset_id: str) -> dict[str, Any]:
    meta = datasets.meta(dataset_id)
    frame = datasets.load(dataset_id)
    return {**meta.to_dict(), "profile": profile_columns(frame), "preview": _preview(frame)}


@router.get("/{dataset_id}/describe")
def describe_dataset(dataset_id: str) -> dict[str, Any]:
    """Statistik deskriptif kolom numerik."""
    return matrix(describe(datasets.load(dataset_id)))


@router.get("/{dataset_id}/groups")
def group_columns(dataset_id: str) -> list[dict[str, Any]]:
    """Kolom yang bisa dipakai sebagai pengelompok MGA (2-20 nilai berbeda) beserta frekuensinya."""
    from semweb_engine.mga import group_labels

    frame = datasets.load(dataset_id)
    out = []
    for c in frame.columns:
        s = frame[c].dropna()
        if not 2 <= s.nunique() <= 20:
            continue
        counts = group_labels(s).value_counts().sort_index()
        out.append(
            {
                "column": str(c),
                "values": [{"value": str(v), "count": int(n)} for v, n in counts.items()],
            }
        )
    return out


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str) -> None:
    """Hapus dataset beserta filenya dari server."""
    datasets.delete(dataset_id)
