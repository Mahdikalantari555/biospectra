"""Local FastAPI application for BioSpectra Studio."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from biospectra import __version__
from biospectra.core.errors import BioSpectraError, ModelUnavailableError, ValidationError
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import ParameterMode, ParameterSetting, REGISTRY

app = FastAPI(
    title="BioSpectra Studio API",
    version="1.0.0",
    description="Local scientific API for PROSPECT-D + 4SAIL workflows.",
)
_model = ProsailForwardModel()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class ParameterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float
    mode: Literal["free", "fixed", "bounded", "prior"] = "fixed"
    lower: float | None = None
    upper: float | None = None
    prior_mean: float | None = None
    prior_std: float | None = None


class ForwardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parameters: dict[str, ParameterInput] = Field(default_factory=dict)


@app.get("/api/v1/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "application_version": __version__,
        "model_id": _model.model_id,
        "model_version": _model.model_version,
        "model_available": _model.is_available(),
    }


@app.get("/api/v1/parameters")
def parameters() -> dict[str, object]:
    return {
        "model_id": _model.model_id,
        "parameters": [definition.to_dict() for definition in REGISTRY.list()],
    }


@app.post("/api/v1/forward")
def forward(request: ForwardRequest) -> dict[str, object]:
    settings = {
        parameter_id: ParameterSetting(
            value=item.value,
            mode=ParameterMode(item.mode),
            lower=item.lower,
            upper=item.upper,
            prior_mean=item.prior_mean,
            prior_std=item.prior_std,
        )
        for parameter_id, item in request.parameters.items()
    }
    try:
        REGISTRY.validate(settings)
        spectrum = _model.run(settings)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BioSpectraError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "model_id": _model.model_id,
        "wavelength_nm": spectrum.wavelength_nm.tolist(),
        "reflectance": spectrum.reflectance.tolist(),
    }
