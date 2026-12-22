"""Satellite endpoints: raster inspection, upload and tiled processing."""

from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, UploadFile

from biospectra.api.deps import CONFIG, JOBS, MODEL, STORE, srf_lookup
from biospectra.api.schemas import (
    RasterInspectRequest,
    RasterPreviewRequest,
    RasterProcessRequest,
)
from biospectra.core.errors import BioSpectraError, ValidationError
from biospectra.satellite.process import STATUS_CODES, STATUS_LEGEND, process_raster
from biospectra.satellite.raster import inspect_raster, preview_raster

router = APIRouter(tags=["satellite"])

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


@router.post("/raster/inspect")
def raster_inspect(payload: RasterInspectRequest) -> dict:
    try:
        path = CONFIG.check_read_path(payload.path)
        return {"metadata": inspect_raster(path)}
    except BioSpectraError as exc:
        raise


@router.post("/raster/upload")
async def raster_upload(file: UploadFile = File(...)) -> dict:
    """Upload a raster (e.g. a Sentinel-2 extract) into the sandbox directory."""
    original = Path(file.filename or "raster.tif").name
    safe = _SAFE_NAME.sub("_", original) or "raster.tif"
    CONFIG.ensure_directories()
    target = CONFIG.uploads_dir / f"{uuid.uuid4().hex[:8]}-{safe}"
    content = await file.read()
    if not content:
        raise ValidationError("فایل خالی است")
    target.write_bytes(content)
    try:
        metadata = inspect_raster(target)
    except BioSpectraError as exc:
        target.unlink(missing_ok=True)
        raise
    return {"path": str(target), "metadata": metadata}


@router.get("/satellite/status-legend")
def status_legend() -> dict:
    return {
        "codes": STATUS_CODES,
        "legend": STATUS_LEGEND,
    }


@router.post("/raster/preview")
def raster_preview(payload: RasterPreviewRequest) -> dict:
    if payload.run_id and payload.export_name:
        path = STORE.artifact_path(payload.run_id, payload.export_name)
    elif payload.raster_id:
        candidate = Path(payload.raster_id)
        if not candidate.is_absolute():
            # Allow passing either bare filename in uploads_dir or relative sandbox path.
            upload_candidate = CONFIG.uploads_dir / candidate
            if upload_candidate.is_file():
                path = CONFIG.check_read_path(upload_candidate)
            else:
                path = CONFIG.check_read_path(candidate)
        else:
            path = CONFIG.check_read_path(candidate)
    else:
        raise ValidationError(
            "باید raster_id یا جفت run_id و export_name مشخص شود."
        )
    bbox = payload.bbox.model_dump() if hasattr(payload.bbox, "model_dump") else payload.bbox
    return preview_raster(
        path,
        band=payload.band,
        max_size=payload.max_size,
        bbox=bbox,
        status_legend=STATUS_LEGEND,
    )


def _process_body(payload: RasterProcessRequest) -> dict[str, Any]:
    return {
        "raster_path": payload.raster_path,
        "srf_id": payload.srf_id,
        "bands": payload.bands,
        "settings": {key: item.model_dump() for key, item in payload.settings.items()},
        "optimizer": payload.optimizer.to_config_dict() if payload.optimizer else {},
        "mask": payload.mask,
        "roi": payload.roi.model_dump() if payload.roi is not None else None,
        "tile_size": payload.tile_size,
        "preview": payload.preview,
        "outputs": payload.outputs,
        "include_rmse": payload.include_rmse,
        "allow_exploratory": payload.allow_exploratory,
    }


def _execute_raster(payload: RasterProcessRequest, run_id: str, ctx: Any = None) -> dict[str, Any]:
    path = CONFIG.check_read_path(payload.raster_path)
    mask = dict(payload.mask)
    if mask.get("qa_path"):
        mask["qa_path"] = str(CONFIG.check_read_path(mask["qa_path"]))
    body = _process_body(payload)
    body["raster_path"] = str(path)
    body["mask"] = mask
    outcome = process_raster(
        body,
        model=MODEL,
        srf_lookup=srf_lookup,
        run_id=run_id,
        ctx=ctx,
        output_dir=STORE.artifacts_dir(run_id),
    )
    artifacts = list(outcome.pop("artifacts", []))
    return {"result": outcome, "artifacts": artifacts}


@router.post("/raster/process")
def raster_process(payload: RasterProcessRequest) -> dict:
    from biospectra.api.routes_science import _sync_record

    run_id = f"rst-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    metadata = {"title": payload.title or "پردازش رستر"}
    exclusive_key = f"raster:{payload.raster_path}"
    if payload.wait:
        try:
            outcome = _execute_raster(payload, run_id)
        except BioSpectraError as exc:
            raise
        return _sync_record(
            run_id, "raster", outcome["result"], outcome["artifacts"], metadata
        )
    try:
        return JOBS.submit(
            "raster",
            lambda ctx: _execute_raster(payload, run_id, ctx),
            metadata=metadata,
            exclusive_key=exclusive_key,
            run_id=run_id,
        )
    except BioSpectraError as exc:
        raise
