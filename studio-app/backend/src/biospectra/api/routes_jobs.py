"""Job lifecycle, run records and artifact export endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, StreamingResponse

from biospectra.api.deps import JOBS, STORE
from biospectra.core.errors import BioSpectraError, NotFoundError
from biospectra.storage.runs import validate_run_id

router = APIRouter(tags=["jobs"])


@router.get("/jobs")
def list_jobs(
    kind: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return {"jobs": [job for job in JOBS.list(kind=kind, limit=limit)]}


@router.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    try:
        return JOBS.get(job_id)
    except BioSpectraError as exc:
        raise


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str) -> StreamingResponse:
    """Server-sent events stream of job records until a terminal state."""
    try:
        JOBS.get(job_id)  # 404 for unknown jobs before streaming
    except BioSpectraError as exc:
        raise

    def generator():
        for record in JOBS.subscribe(job_id):
            yield f"data: {json.dumps(record, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict:
    try:
        return JOBS.cancel(job_id)
    except BioSpectraError as exc:
        raise


@router.get("/runs")
def list_runs() -> dict:
    return {"runs": STORE.list()}


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    try:
        return STORE.load(run_id)
    except BioSpectraError as exc:
        raise


@router.get("/runs/{run_id}/exports")
def list_exports(run_id: str) -> dict:
    try:
        validate_run_id(run_id)
        if not STORE.exists(run_id):
            raise NotFoundError(f"Run not found: {run_id}")
        return {"run_id": run_id, "artifacts": STORE.list_artifacts(run_id)}
    except BioSpectraError as exc:
        raise


@router.get("/runs/{run_id}/exports/{name:path}")
def download_export(
    run_id: str,
    name: str,
    download: bool = Query(default=False),
) -> FileResponse:
    try:
        path = STORE.artifact_path(run_id, name)
    except BioSpectraError as exc:
        raise
    media_types = {
        ".csv": "text/csv; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
    }
    return FileResponse(
        path,
        media_type=media_types.get(path.suffix.lower(), "application/octet-stream"),
        filename=path.name if download else None,
    )
