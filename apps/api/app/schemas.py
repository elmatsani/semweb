"""Skema Pydantic permintaan API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from semweb_engine import ModelSpec, PLSSettings, parse_syntax


class ModelInput(BaseModel):
    """Model bisa dikirim sebagai sintaks teks atau sebagai JSON (skema SEMWEB)."""

    syntax: str | None = Field(default=None, description="Sintaks gaya lavaan/seminr.")
    spec: dict[str, Any] | None = Field(default=None, description="Model JSON SEMWEB.")

    @model_validator(mode="after")
    def _one_of(self) -> ModelInput:
        if (self.syntax is None) == (self.spec is None):
            raise ValueError("Isi tepat satu dari 'syntax' atau 'spec'.")
        return self

    def to_spec(self) -> ModelSpec:
        if self.syntax is not None:
            return parse_syntax(self.syntax)
        return ModelSpec.from_dict(self.spec or {})


class SettingsInput(BaseModel):
    weighting: Literal["path", "factor", "centroid"] = "path"
    max_iter: int = Field(default=300, ge=1, le=10_000)
    missing: Literal["mean", "casewise"] = "mean"
    missing_value: float | None = Field(
        default=None, description="Kode angka untuk nilai hilang, mis. -99."
    )
    consistent: bool = Field(default=False, description="Consistent PLS (PLSc).")
    center_by: str | None = Field(
        default=None,
        max_length=200,
        description="Kolom kelompok untuk memusatkan indikator per kelompok (analisis within).",
    )

    def to_engine(self) -> PLSSettings:
        return PLSSettings(
            weighting=self.weighting,
            max_iter=self.max_iter,
            missing=self.missing,
            missing_value=self.missing_value,
            consistent=self.consistent,
            center_by=self.center_by or None,
        )


class ValidateRequest(BaseModel):
    model: ModelInput
    dataset_id: str | None = None


class PLSRequest(BaseModel):
    dataset_id: str
    model: ModelInput
    settings: SettingsInput = SettingsInput()


class BootstrapRequest(PLSRequest):
    n_boot: int = Field(default=500, ge=10)
    seed: int = Field(default=1, ge=0)
    ci: float = Field(default=0.95, gt=0.5, lt=1)


class MGARequest(BaseModel):
    """Analisis multigrup atas hasil analisis yang sudah ada."""

    analysis_id: str
    group_column: str = Field(description="Kolom data yang berisi kelompok, mis. jenis_kelamin.")
    groups: tuple[str, str] = Field(description="Dua label kelompok yang dibandingkan.")
    n_boot: int = Field(default=500, ge=10, description="Resampel bootstrap per kelompok.")
    n_perm: int = Field(default=500, ge=10, description="Jumlah permutasi.")
    seed: int = Field(default=1, ge=0)


# ---------- Laporan Lengkap (analisis berbantuan AI) ----------

_TEXT = 60_000
_INFO = 20_000


class ConstructInfo(BaseModel):
    code: str = Field(max_length=100)
    name: str = Field(default="", max_length=300)
    definition: str = Field(default="", max_length=2000)


class HypothesisInfo(BaseModel):
    model_config = {"populate_by_name": True}

    label: str = Field(max_length=20)
    from_: str = Field(alias="from", max_length=100)
    to: str = Field(max_length=100)
    sign: Literal["positif", "negatif"] = "positif"


class ReportInfo(BaseModel):
    """Informasi penelitian (diisi saat unggah data) dan teks bagian Laporan Lengkap."""

    title: str = Field(default="", max_length=500)
    authors: str = Field(default="", max_length=1000)
    institution: str = Field(default="", max_length=500)
    year: str = Field(default="", max_length=20)
    background: str = Field(default="", max_length=_INFO)
    objectives: str = Field(default="", max_length=_INFO)
    data_description: str = Field(default="", max_length=_INFO)
    indicator_labels: str = Field(default="", max_length=_INFO)
    ai_notes: str = Field(default="", max_length=5000)
    references: str = Field(default="", max_length=_INFO)
    constructs: list[ConstructInfo] = Field(default_factory=list, max_length=200)
    hypotheses: list[HypothesisInfo] = Field(default_factory=list, max_length=300)
    sections: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_sections(self) -> ReportInfo:
        from .report.full_report import SECTION_KEYS

        unknown = sorted(set(self.sections) - SECTION_KEYS)
        if unknown:
            raise ValueError("Bagian laporan tidak dikenal: " + ", ".join(unknown))
        if any(len(v) > _TEXT for v in self.sections.values()):
            raise ValueError(f"Teks satu bagian maksimal {_TEXT:,} karakter.")
        return self

    def to_dict(self) -> dict[str, Any]:
        data = self.model_dump()
        data["hypotheses"] = [h.model_dump(by_alias=True) for h in self.hypotheses]
        return data
