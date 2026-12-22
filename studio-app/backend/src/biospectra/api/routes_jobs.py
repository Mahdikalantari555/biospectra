"""Job lifecycle, run records and artifact export endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, StreamingResponse

from biospectra.api.deps import JOBS, STORE
from biospectra.api.schemas import RunCompareRequest, RunUpdateRequest
from biospectra.core.errors import BioSpectraError, ConflictError, NotFoundError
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
        for event_name, payload in JOBS.subscribe_events(job_id, heartbeat_seconds=15.0):
            if event_name == "keepalive":
                yield ": keepalive\n\n"
            else:
                yield f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"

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


@router.post("/runs/compare")
def compare_runs(payload: RunCompareRequest) -> dict:
    runs_out = []
    metric_keys_set: set[str] = set()
    param_keys_set: set[str] = set()
    for run_id in payload.run_ids:
        record = STORE.load(run_id)
        result = record.get("result") or {}
        metrics = result.get("metrics") if isinstance(result, dict) else {}
        if not isinstance(metrics, dict):
            metrics = {}
        estimates = result.get("estimates") if isinstance(result, dict) else {}
        if not isinstance(estimates, dict):
            estimates = {}
        obj_comp = result.get("objective_components") if isinstance(result, dict) else {}
        if not isinstance(obj_comp, dict):
            obj_comp = {}
        metric_keys_set.update(str(k) for k in metrics.keys())
        param_keys_set.update(str(k) for k in estimates.keys())
        meta = record.get("metadata") or {}
        runs_out.append(
            {
                "run_id": record.get("run_id", run_id),
                "kind": record.get("kind"),
                "state": record.get("state"),
                "title": meta.get("title", ""),
                "created_at": record.get("created_at"),
                "algorithm": result.get("algorithm") if isinstance(result, dict) else None,
                "seed": result.get("seed") if isinstance(result, dict) else None,
                "metrics": metrics,
                "estimates": estimates,
                "objective_components": obj_comp,
                "warnings": list(result.get("warnings") or []) if isinstance(result, dict) else [],
            }
        )
    return {
        "runs": runs_out,
        "metric_keys": sorted(metric_keys_set),
        "parameter_keys": sorted(param_keys_set),
    }


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    try:
        return STORE.load(run_id)
    except BioSpectraError as exc:
        raise


@router.patch("/runs/{run_id}")
def update_run(run_id: str, payload: RunUpdateRequest) -> dict:
    updated = STORE.update_metadata(
        run_id, title=payload.title, notes=payload.notes, tags=payload.tags
    )
    if STORE.exists(run_id):
        record = STORE.load(run_id)
        JOBS.sync_metadata(run_id, record.get("metadata") or {})
    return updated


@router.delete("/runs/{run_id}")
def delete_run(run_id: str) -> dict:
    validate_run_id(run_id)
    if JOBS.is_active(run_id):
        raise ConflictError(f"امکان حذف اجرای در حال انجام وجود ندارد: {run_id}")
    if not STORE.exists(run_id):
        raise NotFoundError(f"Run not found: {run_id}")
    JOBS.evict(run_id)
    STORE.delete(run_id)
    return {"deleted": True, "run_id": run_id}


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
        ".png": "image/png",
        ".svg": "image/svg+xml",
        ".npz": "application/octet-stream",
    }
    return FileResponse(
        path,
        media_type=media_types.get(path.suffix.lower(), "application/octet-stream"),
        filename=path.name if download else None,
    )
