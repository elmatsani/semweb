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

    def to_engine(self) -> PLSSettings:
        return PLSSettings(
            weighting=self.weighting,
            max_iter=self.max_iter,
            missing=self.missing,
            missing_value=self.missing_value,
            consistent=self.consistent,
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
