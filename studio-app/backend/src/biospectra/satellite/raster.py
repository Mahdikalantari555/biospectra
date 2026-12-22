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


def preview_raster(
    path: str | Path,
    *,
    band: int = 1,
    max_size: int = 256,
    bbox: dict[str, int] | list[int] | None = None,
    status_legend: list[dict[str, Any]] | None = None,
    bins: int = 32,
) -> dict[str, Any]:
    """Return a bounded downsampled raster preview, summary stats and histogram."""
    import numpy as np

    rasterio = require_rasterio()
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    file_path = Path(path)
    if not file_path.is_file():
        raise ValidationError(f"Raster file not found: {file_path}")
    if max_size < 1 or max_size > 256:
        raise ValidationError("max_size must be between 1 and 256")

    with rasterio.open(file_path) as dataset:
        if not 1 <= band <= dataset.count:
            raise ValidationError(f"باند {band} خارج از بازه [1, {dataset.count}] است")
        full_width = int(dataset.width)
        full_height = int(dataset.height)

        col_min, row_min, col_max, row_max = 0, 0, full_width, full_height
        if bbox is not None:
            if isinstance(bbox, dict):
                try:
                    col_min = int(bbox["col_min"])
                    row_min = int(bbox["row_min"])
                    col_max = int(bbox["col_max"])
                    row_max = int(bbox["row_max"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValidationError("bbox must contain col_min, row_min, col_max, row_max") from exc
            elif isinstance(bbox, (list, tuple)) and len(bbox) == 4:
                col_min, row_min, col_max, row_max = (int(v) for v in bbox)
            else:
                raise ValidationError("bbox must be {col_min, row_min, col_max, row_max} or 4-element list")
            if not (0 <= col_min < col_max <= full_width and 0 <= row_min < row_max <= full_height):
                raise ValidationError(
                    f"bbox خارج از محدوده رستر ({full_width}×{full_height}) است"
                )

        win_w = col_max - col_min
        win_h = row_max - row_min
        scale = min(1.0, max_size / max(win_w, win_h))
        out_w = max(1, int(round(win_w * scale)))
        out_h = max(1, int(round(win_h * scale)))

        desc = dataset.descriptions[band - 1] if band - 1 < len(dataset.descriptions) else None
        band_label = str(desc or f"band_{band}")
        is_status = band_label.lower() == "status"

        window = Window(col_min, row_min, win_w, win_h)
        raw = dataset.read(
            band,
            window=window,
            out_shape=(out_h, out_w),
            resampling=Resampling.nearest if is_status else Resampling.average,
        ).astype(np.float64)

        nodata = dataset.nodata
        valid_mask = np.isfinite(raw)
        if nodata is not None:
            if np.isnan(nodata):
                valid_mask &= ~np.isnan(raw)
            else:
                valid_mask &= raw != float(nodata)

        valid_values = raw[valid_mask]
        if valid_values.size > 0:
            p2, p98 = (float(v) for v in np.percentile(valid_values, [2, 98]))
            v_min = float(np.min(valid_values))
            v_max = float(np.max(valid_values))
            v_mean = float(np.mean(valid_values))
            if v_min == v_max:
                counts = [int(valid_values.size)]
                edges = [v_min, v_max]
            else:
                hist_counts, hist_edges = np.histogram(valid_values, bins=bins)
                counts = [int(c) for c in hist_counts.tolist()]
                edges = [float(e) for e in hist_edges.tolist()]
        else:
            p2 = p98 = v_min = v_max = v_mean = None
            counts = []
            edges = []

        data_grid: list[list[float | None]] = []
        for row_idx in range(out_h):
            row_out: list[float | None] = []
            for col_idx in range(out_w):
                if valid_mask[row_idx, col_idx]:
                    row_out.append(float(raw[row_idx, col_idx]))
                else:
                    row_out.append(None)
            data_grid.append(row_out)

        payload: dict[str, Any] = {
            "width": out_w,
            "height": out_h,
            "full_width": full_width,
            "full_height": full_height,
            "band": int(band),
            "band_label": band_label,
            "nodata": None if nodata is None or (isinstance(nodata, float) and np.isnan(nodata)) else float(nodata),
            "p2": p2,
            "p98": p98,
            "min": v_min,
            "max": v_max,
            "mean": v_mean,
            "data": data_grid,
            "histogram": {"edges": edges, "counts": counts},
        }
        if is_status and status_legend is not None:
            payload["status_legend"] = status_legend
        return payload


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
