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


# ---------- Laporan Model (format OR TKPEKM) ----------

_TEXT = 60_000


class TeamMember(BaseModel):
    role: str = Field(default="", max_length=100)
    name: str = Field(default="", max_length=200)
    affiliation: str = Field(default="", max_length=300)


class ConstructInfo(BaseModel):
    code: str = Field(max_length=100)
    name: str = Field(default="", max_length=300)
    layer: str = Field(default="", max_length=200)


class HypothesisInfo(BaseModel):
    model_config = {"populate_by_name": True}

    label: str = Field(max_length=20)
    from_: str = Field(alias="from", max_length=100)
    to: str = Field(max_length=100)
    sign: Literal["positif", "negatif"] = "positif"


class ModelReportInfo(BaseModel):
    """Isian pengguna untuk Laporan Model: identitas, nama konstruk, hipotesis, dan narasi."""

    title: str = Field(default="", max_length=500)
    program: str = Field(default="", max_length=500)
    organization: str = Field(default="", max_length=500)
    institution: str = Field(default="", max_length=300)
    year: str = Field(default="", max_length=20)
    city: str = Field(default="", max_length=100)
    date: str = Field(default="", max_length=100)
    team: list[TeamMember] = Field(default_factory=list, max_length=30)
    constructs: list[ConstructInfo] = Field(default_factory=list, max_length=200)
    hypotheses: list[HypothesisInfo] = Field(default_factory=list, max_length=300)
    sections: dict[str, str] = Field(default_factory=dict)
    include_appendix: bool = True

    @model_validator(mode="after")
    def _check_sections(self) -> ModelReportInfo:
        from .report.model_report import SECTION_KEYS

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
