"""Local FastAPI application for BioSpectra Studio.

Binds to loopback by default. The frontend is the only intended client; file
paths are validated against configured sandbox roots.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError

from biospectra import __version__
from biospectra.api.routes_core import router as core_router
from biospectra.api.routes_jobs import router as jobs_router
from biospectra.api.routes_satellite import router as satellite_router
from biospectra.api.routes_science import router as science_router
from biospectra.core.errors import BioSpectraError

app = FastAPI(
    title="BioSpectra Studio API",
    version=__version__,
    description="Local scientific API for PROSPECT-D + 4SAIL workflows.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(BioSpectraError)
async def biospectra_error_handler(_request: Request, exc: BioSpectraError) -> JSONResponse:
    content = exc.to_dict()
    content["detail"] = str(exc)  # backward-compatible alias
    return JSONResponse(status_code=exc.http_status, content=content)


@app.exception_handler(PydanticValidationError)
async def pydantic_error_handler(_request: Request, exc: PydanticValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": "request_error",
            "message": "درخواست با قرارداد API مطابقت ندارد",
            "details": {"issues": exc.errors()},
        },
    )


@app.get("/")
def root() -> dict:
    return {
        "application": "biospectra-studio",
        "version": __version__,
        "docs": "/docs",
        "api": "/api/v1",
    }


API_PREFIX = "/api/v1"
app.include_router(core_router, prefix=API_PREFIX)
app.include_router(jobs_router, prefix=API_PREFIX)
app.include_router(science_router, prefix=API_PREFIX)
app.include_router(satellite_router, prefix=API_PREFIX)
