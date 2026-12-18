"""Core endpoints: health, registry, forward simulation, SRF catalog, synthetic."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, File, UploadFile

from biospectra import __version__
from biospectra.api.deps import CATALOG, CONFIG, MODEL
from biospectra.api.schemas import ForwardRequest, SRFImportRequest, SyntheticRequest
from biospectra.api.service import build_settings
from biospectra.core.errors import SRFError, ValidationError
from biospectra.core.provenance import base_provenance, utc_now_iso
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.parameters.registry import REGISTRY

router = APIRouter(tags=["core"])

_SAFE_UPLOAD = re.compile(r"[^A-Za-z0-9._-]+")


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "application_version": __version__,
        "model_id": MODEL.model_id,
        "model_version": MODEL.model_version,
        "model_available": MODEL.is_available(),
        "registry_version": REGISTRY.to_dict()["registry_version"],
        "data_dir": str(CONFIG.data_dir),
        "dependencies": {
            "prosail": MODEL.installed_version(),
            "rasterio": _module_version("rasterio"),
            "scipy": _module_version("scipy"),
        },
        **base_provenance(),
    }


def _module_version(name: str) -> str | None:
    from importlib import import_module

    try:
        module = import_module(name)
    except ImportError:
        return None
    return str(getattr(module, "__version__", "unknown"))


@router.get("/parameters")
def parameters() -> dict:
    payload = REGISTRY.to_dict()
    payload["model_id"] = MODEL.model_id
    return payload


@router.post("/forward")
def forward(request: ForwardRequest) -> dict:
    from biospectra.core.errors import BioSpectraError, ModelUnavailableError

    if request.srf_id:
        raise ValidationError(
            "SRF فقط برای مشاهده‌های باندی است؛ برای باندسازی از synthetic با kind=bands استفاده کنید"
        )
    settings = build_settings(
        {key: item.model_dump() for key, item in request.settings.items()}
    )
    try:
        spectrum = MODEL.run(settings)
    except ModelUnavailableError as exc:
        raise
    except BioSpectraError as exc:
        raise
    return {
        "model_id": MODEL.model_id,
        "model_version": MODEL.model_version,
        "srf_id": request.srf_id,
        "wavelength_nm": spectrum.wavelength_nm.tolist(),
        "reflectance": spectrum.reflectance.tolist(),
    }


@router.get("/srf")
def srf_catalog() -> dict:
    return {"sets": CATALOG.list()}


@router.post("/srf/import")
def srf_import(request: SRFImportRequest) -> dict:
    """Import an SRF CSV from a sandbox-approved path and persist it."""
    source_path = CONFIG.check_read_path(request.path)
    srf_set = CATALOG.import_csv(
        request.srf_id,
        source_path,
        source=request.source,
        version=request.version,
        authority=request.authority,
    )
    _persist_srf(request.srf_id, source_path, request)
    return {"id": request.srf_id, "srf": srf_set.to_dict()}


@router.post("/srf/upload")
async def srf_upload(
    file: UploadFile = File(...),
    srf_id: str = "",
    source: str = "",
    version: str = "",
    authority: str = "authoritative",
) -> dict:
    """Upload an SRF CSV (multipart) into the data directory and register it."""
    if not srf_id or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", srf_id):
        raise ValidationError("شناسه SRF نامعتبر است")
    if authority not in ("authoritative", "exploratory"):
        raise ValidationError("authority باید authoritative یا exploratory باشد")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise ValidationError("فایل SRF بزرگ‌تر از حد مجاز است")
    CONFIG.ensure_directories()
    target = CONFIG.srf_dir / f"{srf_id}.csv"
    target.write_bytes(content)
    try:
        srf_set = CATALOG.import_csv(
            srf_id, target, source=source or "uploaded", version=version or "unversioned",
            authority=authority,  # type: ignore[arg-type]
        )
    except SRFError:
        target.unlink(missing_ok=True)
        raise
    request = SRFImportRequest(
        srf_id=srf_id, path=str(target), source=source or "uploaded",
        version=version or "unversioned",
        authority="authoritative" if authority == "authoritative" else "exploratory",  # type: ignore[arg-type]
    )
    _persist_srf(srf_id, target, request)
    return {"id": srf_id, "srf": srf_set.to_dict()}


def _persist_srf(srf_id: str, csv_path: Path, request: SRFImportRequest) -> None:
    import json

    # Keep a canonical copy inside the data directory so imports survive.
    canonical = CONFIG.srf_dir / f"{srf_id}.csv"
    if canonical.resolve() != csv_path.resolve():
        canonical.write_bytes(csv_path.read_bytes())
    sidecar = {
        "id": srf_id,
        "csv": canonical.name,
        "source": request.source,
        "version": request.version,
        "authority": request.authority,
        "imported_at": utc_now_iso(),
    }
    (CONFIG.srf_dir / f"{srf_id}.json").write_text(
        json.dumps(sidecar, ensure_ascii=False, indent=2), encoding="utf-8"
    )


@router.post("/synthetic")
def synthetic(request: SyntheticRequest) -> dict:
    settings = build_settings({key: item.model_dump() for key, item in request.settings.items()})
    srf_set = None
    if request.kind == "bands":
        if not request.srf_id:
            raise ValidationError("ساخت مشاهده باندی به srf_id نیاز دارد")
        from biospectra.api.deps import srf_lookup

        srf_set = srf_lookup(request.srf_id)
    observation, meta = synthetic_observation(
        settings,
        MODEL,
        kind=request.kind,
        srf_set=srf_set,
        noise_sigma=request.noise_sigma,
        seed=request.seed,
        label=request.label,
    )
    payload: dict = {
        "kind": observation.kind,
        "values": observation.values.tolist(),
        "weights": observation.weights.tolist(),
        "fingerprint": observation.fingerprint(),
        "meta": meta.to_dict(),
    }
    if observation.wavelengths_nm is not None:
        payload["wavelength_nm"] = observation.wavelengths_nm.tolist()
    if observation.bands:
        payload["bands"] = {
            band: float(value) for band, value in zip(observation.bands, observation.values)
        }
    return payload
