"""Core endpoints: health, registry, forward simulation, SRF catalog, synthetic."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, File, Request, UploadFile

from biospectra import __version__
from biospectra.api.deps import CATALOG, CONFIG, MODEL, srf_lookup
from biospectra.api.schemas import (
    ForwardRequest,
    SRFImportRequest,
    SpectralIndicesRequest,
    SyntheticRequest,
)
from biospectra.api.service import build_settings
from biospectra.core.errors import SRFError, ValidationError
from biospectra.core.provenance import base_provenance, utc_now_iso
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.base import Spectrum
from biospectra.observation.indices import (
    compute_spectral_indices,
    parse_observed_spectrum_csv,
    sample_bands_from_spectrum,
)
from biospectra.parameters.registry import REGISTRY

router = APIRouter(tags=["core"])

_SAFE_UPLOAD = re.compile(r"[^A-Za-z0-9._-]+")


@router.get("/health")
def health() -> dict:
    srf_sets = CATALOG.list()
    authoritative_count = sum(1 for item in srf_sets if item.get("authority") == "authoritative")
    return {
        "status": "ok",
        "application_version": __version__,
        "model_id": MODEL.model_id,
        "model_version": MODEL.model_version,
        "model_available": MODEL.is_available(),
        "registry_version": REGISTRY.to_dict()["registry_version"],
        "data_dir": str(CONFIG.data_dir),
        "srf_count": len(srf_sets),
        "srf_authoritative_count": authoritative_count,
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

    srf_set = srf_lookup(request.srf_id) if request.srf_id else None
    settings = build_settings(
        {key: item.model_dump() for key, item in request.settings.items()}
    )
    try:
        spectrum = MODEL.run(settings)
    except ModelUnavailableError as exc:
        raise
    except BioSpectraError as exc:
        raise
    payload: dict = {
        "model_id": MODEL.model_id,
        "model_version": MODEL.model_version,
        "srf_id": request.srf_id,
        "wavelength_nm": spectrum.wavelength_nm.tolist(),
        "reflectance": spectrum.reflectance.tolist(),
    }
    if srf_set is not None:
        convolved = srf_set.convolve(spectrum)
        warnings: list[str] = []
        if not srf_set.is_authoritative:
            warnings.append(
                f"SRF '{srf_set.version}' اکتشافی (تقریبی) است و نتایج برای استفاده علمی معتبر نیستند."
            )
        payload["bands"] = {item.band: float(item.reflectance) for item in convolved}
        payload["srf_authority"] = srf_set.authority
        payload["warnings"] = warnings
    return payload


@router.get("/srf")
def srf_catalog() -> dict:
    return {"sets": CATALOG.list()}


@router.get("/srf/{srf_id}")
def srf_detail(srf_id: str) -> dict:
    srf_set = srf_lookup(srf_id)
    prov = dict(srf_set.provenance or {})
    sensor = prov.get("sensor") or (
        "Sentinel-2" if "sentinel2" in srf_id.lower() else "custom"
    )
    bands_payload = []
    for curve in srf_set.curves:
        st = curve.stats()
        bands_payload.append(
            {
                "name": curve.band,
                "wavelength_nm": curve.wavelength_nm.tolist(),
                "response": curve.response.tolist(),
                "centroid_nm": st["centroid_nm"],
                "peak_nm": st["peak_nm"],
                "fwhm_nm": st["fwhm_nm"],
            }
        )
    return {
        "id": srf_id,
        "name": srf_set.source,
        "sensor": sensor,
        "version": srf_set.version,
        "authority": srf_set.authority,
        "provenance": prov,
        "bands": bands_payload,
    }


@router.post("/spectra/indices")
def spectral_indices(request: SpectralIndicesRequest) -> dict:
    warnings: list[str] = []
    srf_id = request.srf_id
    srf_authority: str | None = None
    bands: dict[str, float]
    if request.bands:
        bands = {str(k): float(v) for k, v in request.bands.items()}
        if srf_id:
            srf_set = srf_lookup(srf_id)
            srf_authority = srf_set.authority
            if not srf_set.is_authoritative:
                warnings.append(
                    f"SRF '{srf_set.version}' اکتشافی (تقریبی) است؛ شاخص‌ها برای استفاده علمی معتبر نیستند."
                )
    elif request.wavelengths_nm is not None and request.reflectance is not None:
        import numpy as np

        wl = np.asarray(request.wavelengths_nm, dtype=np.float64)
        refl = np.asarray(request.reflectance, dtype=np.float64)
        if wl.ndim != 1 or refl.ndim != 1 or wl.size != refl.size or wl.size < 2:
            raise ValidationError("wavelengths_nm و reflectance باید آرایه‌های یک‌بعدی هم‌طول باشند")
        if srf_id:
            srf_set = srf_lookup(srf_id)
            srf_authority = srf_set.authority
            spectrum = Spectrum(wl, refl)
            convolved = srf_set.convolve(spectrum)
            bands = {item.band: float(item.reflectance) for item in convolved}
            if not srf_set.is_authoritative:
                warnings.append(
                    f"SRF '{srf_set.version}' اکتشافی (تقریبی) است؛ شاخص‌ها برای استفاده علمی معتبر نیستند."
                )
        else:
            bands, sample_warnings = sample_bands_from_spectrum(wl, refl)
            warnings.extend(sample_warnings)
    else:
        raise ValidationError(
            "باید bands یا جفت wavelengths_nm و reflectance ارسال شود."
        )
    indices, idx_warnings = compute_spectral_indices(bands)
    warnings.extend(idx_warnings)
    return {
        "indices": indices,
        "srf_id": srf_id,
        "srf_authority": srf_authority,
        "warnings": warnings,
    }


@router.post("/spectra/parse-csv")
async def parse_spectrum_csv(request: Request) -> dict:
    content_type = request.headers.get("content-type", "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise ValidationError("فایل CSV ارسال نشده است")
        raw_bytes = await upload.read()
        if not raw_bytes:
            raise ValidationError("فایل CSV خالی است")
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise ValidationError("فایل CSV بزرگ‌تر از حد مجاز (۱۰ مگابایت) است")
        try:
            csv_text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationError("فایل CSV باید با کدگذاری UTF-8 باشد") from exc
        label = str(form.get("label") or getattr(upload, "filename", "") or "uploaded-spectrum")
    else:
        try:
            body = await request.json()
        except Exception as exc:
            raise ValidationError("بدنه درخواست باید JSON معتبر شامل csv_text باشد") from exc
        if not isinstance(body, dict) or not isinstance(body.get("csv_text"), str):
            raise ValidationError("فیلد csv_text الزامی است")
        csv_text = body["csv_text"]
        label = str(body.get("label") or "uploaded-spectrum")
    observation, row_count, warnings = parse_observed_spectrum_csv(csv_text, label=label)
    return {"observation": observation, "row_count": row_count, "warnings": warnings}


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
