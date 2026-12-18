"""Raster metadata inspection and shared geospatial helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from biospectra.core.errors import DependencyUnavailableError, ValidationError


def require_rasterio() -> Any:
    try:
        import rasterio
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DependencyUnavailableError(
            "پکیج rasterio نصب نیست؛ پردازش رستر در دسترس نیست. "
            "با extra '[raster]' نصب کنید."
        ) from exc
    return rasterio


def inspect_raster(path: str | Path) -> dict[str, Any]:
    """Return spatial/spectral metadata without loading pixel data."""
    rasterio = require_rasterio()
    file_path = Path(path)
    if not file_path.is_file():
        raise ValidationError(f"Raster file not found: {file_path}")
    with rasterio.open(file_path) as dataset:
        transform = dataset.transform
        crs = dataset.crs
        return {
            "path": str(file_path),
            "driver": dataset.driver,
            "width": dataset.width,
            "height": dataset.height,
            "count": dataset.count,
            "dtypes": list(dataset.dtypes),
            "crs": crs.to_string() if crs else None,
            "transform": [
                transform.a,
                transform.b,
                transform.c,
                transform.d,
                transform.e,
                transform.f,
            ],
            "bounds": {
                "left": dataset.bounds.left,
                "bottom": dataset.bounds.bottom,
                "right": dataset.bounds.right,
                "top": dataset.bounds.top,
            },
            "nodata": dataset.nodata,
            "scales": list(dataset.scales),
            "offsets": list(dataset.offsets),
            "band_descriptions": list(dataset.descriptions),
            "band_tags": [dataset.tags(index) for index in range(1, dataset.count + 1)],
            "tags": dataset.tags(),
            "block_shapes": [list(shape) for shape in dataset.block_shapes],
            "warnings": ([] if crs else ["فایل CRS ندارد؛ مختصات خروجی ممکن است تعریف نشود."]),
        }


def validate_band_mapping(
    mapping: dict[str, int], *, available_bands: tuple[str, ...], band_count: int
) -> list[str]:
    """Validate SRF-band -> raster-band mapping; reject ambiguous mappings."""
    if not mapping:
        raise ValidationError("نگاشت باندها خالی است")
    used_raster_bands: dict[int, str] = {}
    for srf_band, raster_band in mapping.items():
        if srf_band not in available_bands:
            raise ValidationError(
                f"باند '{srf_band}' در SRF انتخاب‌شده وجود ندارد",
                details={"available": list(available_bands)},
            )
        if not isinstance(raster_band, int) or isinstance(raster_band, bool):
            raise ValidationError(f"شماره باند رستر برای '{srf_band}' باید عدد صحیح باشد")
        if not 1 <= raster_band <= band_count:
            raise ValidationError(
                f"باند رستر {raster_band} خارج از بازه [1, {band_count}] است"
            )
        if raster_band in used_raster_bands:
            other = used_raster_bands[raster_band]
            raise ValidationError(
                f"نگاشت مبهم: باند رستر {raster_band} هم به '{other}' و هم به '{srf_band}' نسبت داده شده است"
            )
        used_raster_bands[raster_band] = srf_band
    return [mapping[band] for band in sorted(mapping, key=lambda item: list(available_bands).index(item))]


def open_aligned(path: str | Path, *, reference: Any) -> Any:
    """Open a mask/auxiliary raster and require it to match the reference grid."""
    rasterio = require_rasterio()
    dataset = rasterio.open(path)
    if dataset.width != reference.width or dataset.height != reference.height:
        dataset.close()
        raise ValidationError(
            "شبکه ماسک/کمکی با رستر اصلی یکسان نیست (ابعاد باید منطبق باشند)"
        )
    if dataset.crs != reference.crs or dataset.transform != reference.transform:
        dataset.close()
        raise ValidationError("CRS/Transform ماسک با رستر اصلی یکسان نیست")
    return dataset
