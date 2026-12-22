"""Pydantic request contracts for the local API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParameterInput(StrictModel):
    value: float
    mode: Literal["free", "fixed", "bounded", "prior"] = "fixed"
    lower: float | None = None
    upper: float | None = None
    prior_mean: float | None = None
    prior_std: float | None = None


class ForwardRequest(StrictModel):
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    srf_id: str | None = None
    allow_exploratory: bool = False


class ObservationInput(StrictModel):
    kind: Literal["spectrum", "bands"] = "spectrum"
    wavelength_nm: list[float] | None = None
    reflectance: list[float] | None = None
    bands: dict[str, float] | None = None
    weights: dict[str, float] | list[float] | None = None
    label: str = ""
    source: dict[str, Any] = Field(default_factory=dict)


class OptimizerInput(StrictModel):
    algorithm: Literal["hybrid", "lut", "local", "de", "anneal"] | None = None
    seed: int | None = None
    lut_samples: int | None = None
    top_k: int | None = None
    max_nfev: int | None = None
    de_popsize: int | None = None
    de_maxiter: int | None = None
    anneal_maxiter: int | None = None
    tolerance: float | None = None

    def to_config_dict(self) -> dict[str, Any]:
        return {key: value for key, value in self.model_dump().items() if value is not None}


class InversionRequest(StrictModel):
    observation: ObservationInput
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    srf_id: str | None = None
    allow_exploratory: bool = False
    optimizer: OptimizerInput | None = None
    wait: bool = True
    compute_diagnostics: bool = True
    title: str = ""


class SyntheticRequest(StrictModel):
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    kind: Literal["spectrum", "bands"] = "spectrum"
    srf_id: str | None = None
    noise_sigma: float = 0.0
    seed: int = 0
    label: str = "synthetic"


class DiagnosticsRequest(StrictModel):
    observation: ObservationInput
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    srf_id: str | None = None
    allow_exploratory: bool = False
    estimates: dict[str, float] | None = None


class MultistartInput(StrictModel):
    n_starts: int = 20
    seed: int = 0


class ProfileInput(StrictModel):
    parameter_ids: list[str] = Field(default_factory=list)
    n_steps: int = 15
    threshold: float = 1.0
    seed: int = 0


class UncertaintyRequest(StrictModel):
    observation: ObservationInput
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    srf_id: str | None = None
    allow_exploratory: bool = False
    estimates: dict[str, float] | None = None
    analyses: list[Literal["multistart", "profile"]] = Field(
        default_factory=lambda: ["multistart", "profile"]
    )
    multistart: MultistartInput = Field(default_factory=MultistartInput)
    profile: ProfileInput = Field(default_factory=ProfileInput)
    optimizer: OptimizerInput | None = None
    wait: bool = True


class ExperimentRequest(StrictModel):
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    observation: ObservationInput = Field(default_factory=ObservationInput)
    srf_id: str | None = None
    allow_exploratory: bool = False
    design: dict[str, Any] = Field(default_factory=dict)
    optimizer: OptimizerInput | None = None
    wait: bool = False
    title: str = ""


class ReconstructRequest(StrictModel):
    manifest: dict[str, Any]


class RasterInspectRequest(StrictModel):
    path: str


class RoiBBox(StrictModel):
    col_min: int = Field(ge=0)
    row_min: int = Field(ge=0)
    col_max: int = Field(gt=0)
    row_max: int = Field(gt=0)


class RasterProcessRequest(StrictModel):
    raster_path: str
    srf_id: str
    bands: dict[str, int]
    settings: dict[str, ParameterInput] = Field(default_factory=dict)
    optimizer: OptimizerInput | None = None
    mask: dict[str, Any] = Field(default_factory=dict)
    roi: RoiBBox | None = None
    tile_size: int = 256
    preview: dict[str, Any] = Field(default_factory=dict)
    outputs: list[str] | None = None
    include_rmse: bool = True
    allow_exploratory: bool = False
    wait: bool = False
    title: str = ""


class RasterPreviewRequest(StrictModel):
    raster_id: str | None = None
    run_id: str | None = None
    export_name: str | None = None
    band: int = Field(default=1, ge=1)
    max_size: int = Field(default=256, ge=1, le=256)
    bbox: RoiBBox | list[int] | None = None


class RunUpdateRequest(StrictModel):
    title: str | None = None
    notes: str | None = None
    tags: list[str] | None = None


class RunCompareRequest(StrictModel):
    run_ids: list[str] = Field(min_length=2, max_length=4)


class SpectralIndicesRequest(StrictModel):
    wavelengths_nm: list[float] | None = None
    reflectance: list[float] | None = None
    bands: dict[str, float] | None = None
    srf_id: str | None = None


class TemporalDemoRequest(StrictModel):
    days: int = Field(default=90, ge=10, le=365)
    seed: int = Field(default=42, ge=0)
    obs_interval_days: int = Field(default=5, ge=1, le=30)
    noise_std: float = Field(default=0.04, ge=0.0, le=0.5)
    irrigation_day: int = Field(default=35, ge=1)
    irrigation_mm: float = Field(default=60.0, ge=0.0, le=300.0)


class SRFImportRequest(StrictModel):
    srf_id: str
    path: str
    source: str
    version: str
    authority: Literal["authoritative", "exploratory"] = "authoritative"
