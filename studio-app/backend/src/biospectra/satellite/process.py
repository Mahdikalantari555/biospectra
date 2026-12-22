"""Mask-aware, bounded-memory tiled retrieval over georeferenced rasters.

Design guarantees:
* output grids reuse the source CRS/transform/size exactly;
* per-pixel seeds derive from ``(base_seed, row, col)`` so results are
  independent of tile size (tile equivalence);
* masked pixels are never inverted;
* a failing tile/pixel is recorded in the status layer instead of silently
  corrupting the run;
* cancellation is checked at tile boundaries and completed artifacts survive.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import JobCancelled, ValidationError
from biospectra.core.provenance import base_provenance, utc_now_iso
from biospectra.inversion.hybrid import invert
from biospectra.inversion.local import OptimizerConfig
from biospectra.inversion.observation import Observation
from biospectra.inversion.problem import RetrievalProblem
from biospectra.observation.srf import require_authoritative
from biospectra.parameters.registry import (
    REGISTRY,
    REGISTRY_VERSION,
    ParameterMode,
    ParameterSetting,
)
from biospectra.satellite.masks import MaskBuilder, MaskConfig
from biospectra.satellite.raster import inspect_raster, require_rasterio, validate_band_mapping
from biospectra.satellite.tiling import iter_windows, window_count

STATUS_NODATA = -1
STATUS_MASKED = 0
STATUS_OK = 1
STATUS_FAILED = 2
STATUS_SKIPPED = 3
OUTPUT_NODATA = -9999.0

STATUS_CODES = {
    STATUS_NODATA: "unset",
    STATUS_MASKED: "masked_or_not_processed",
    STATUS_OK: "retrieved",
    STATUS_FAILED: "pixel_failed",
    STATUS_SKIPPED: "skipped_by_preview_stride",
}

STATUS_LEGEND = [
    {"code": STATUS_NODATA, "key": "unset", "label": "پردازش‌نشده / بدون داده", "color": "#475569"},
    {"code": STATUS_MASKED, "key": "masked_or_not_processed", "label": "ماسک‌شده", "color": "#94a3b8"},
    {"code": STATUS_OK, "key": "retrieved", "label": "بازیابی موفق", "color": "#10b981"},
    {"code": STATUS_FAILED, "key": "pixel_failed", "label": "خطای پیکسل", "color": "#ef4444"},
    {"code": STATUS_SKIPPED, "key": "skipped_by_preview_stride", "label": "ردشده (گام پیش‌نمایش)", "color": "#f59e0b"},
]


def _settings_from_payload(payload: dict[str, Any]) -> dict[str, ParameterSetting]:
    raw = payload.get("settings") or {}
    settings: dict[str, ParameterSetting] = {}
    for definition in REGISTRY.list():
        item = raw.get(definition.id) or {}
        settings[definition.id] = ParameterSetting(
            value=float(item.get("value", definition.default)),
            mode=ParameterMode(item.get("mode", ParameterMode.FIXED)),
            lower=item.get("lower"),
            upper=item.get("upper"),
            prior_mean=item.get("prior_mean"),
            prior_std=item.get("prior_std"),
        )
    return REGISTRY.validate(settings)


def process_raster(
    payload: dict[str, Any],
    *,
    model: Any,
    srf_lookup: Any,
    run_id: str,
    ctx: Any = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    rasterio = require_rasterio()
    from rasterio.windows import Window

    started = time.perf_counter()
    raster_path = Path(payload["raster_path"])
    metadata = inspect_raster(raster_path)

    srf_id = str(payload.get("srf_id", ""))
    srf_set = srf_lookup(srf_id)
    allow_exploratory = bool(payload.get("allow_exploratory", False))
    warnings = list(require_authoritative(srf_set, allow_exploratory=allow_exploratory))

    band_mapping_raw = payload.get("bands")
    if not isinstance(band_mapping_raw, dict) or not band_mapping_raw:
        raise ValidationError("نگاشت باندهای رستر به SRF الزامی است")
    band_mapping: dict[str, int] = {}
    for key, value in band_mapping_raw.items():
        try:
            band_mapping[str(key)] = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"شماره باند نامعتبر برای '{key}'") from exc
    raster_band_indices = validate_band_mapping(
        band_mapping,
        available_bands=srf_set.bands,
        band_count=int(metadata["count"]),
    )
    srf_band_order = [band for band in srf_set.bands if band in band_mapping]

    settings = _settings_from_payload(payload)
    free_vector = REGISTRY.build_free_vector(settings)
    if free_vector.size == 0:
        raise ValidationError("پردازش رستر حداقل یک پارامتر آزاد نیاز دارد")
    if len(srf_band_order) < free_vector.size:
        warnings.append(
            f"تعداد باند مشاهده‌شده ({len(srf_band_order)}) کمتر از پارامتر آزاد "
            f"({free_vector.size}) است؛ شناسایی‌پذیری محدود خواهد بود."
        )

    optimizer_payload = dict(payload.get("optimizer") or {})
    base_optimizer = OptimizerConfig.from_mapping(
        {k: v for k, v in optimizer_payload.items() if k != "kind"}
    )
    tile_size = int(payload.get("tile_size", 256))
    if tile_size < 1:
        raise ValidationError("tile_size must be >= 1")
    preview = dict(payload.get("preview") or {})
    max_pixels = preview.get("max_pixels")
    stride = 1
    if max_pixels is not None:
        max_pixels = int(max_pixels)
        if max_pixels < 1:
            raise ValidationError("preview.max_pixels must be >= 1")
        total_valid_estimate = int(metadata["width"]) * int(metadata["height"])
        if total_valid_estimate > max_pixels:
            stride = int(np.ceil(np.sqrt(total_valid_estimate / max_pixels)))

    mask_payload = dict(payload.get("mask") or {})
    roi_bbox = payload.get("roi")
    if roi_bbox is not None:
        if isinstance(roi_bbox, dict):
            try:
                col_min = int(roi_bbox["col_min"])
                row_min = int(roi_bbox["row_min"])
                col_max = int(roi_bbox["col_max"])
                row_max = int(roi_bbox["row_max"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValidationError(
                    "roi باید شامل col_min, row_min, col_max, row_max باشد"
                ) from exc
        else:
            raise ValidationError("roi باید یک شیء bbox شامل col_min, row_min, col_max, row_max باشد")
        width = int(metadata["width"])
        height = int(metadata["height"])
        if not (0 <= col_min < col_max <= width and 0 <= row_min < row_max <= height):
            raise ValidationError(
                f"مختصات ROI خارج از ابعاد رستر ({width}×{height}) است"
            )
        mask_payload["roi"] = [col_min, row_min, col_max - col_min, row_max - row_min]

    mask_config = MaskConfig.from_mapping(mask_payload)
    output_params = list(payload.get("outputs") or free_vector.ids)
    if not output_params:
        output_params = list(free_vector.ids)
    for param_id in output_params:
        if param_id not in free_vector.ids and param_id not in free_vector.fixed:
            raise ValidationError(f"پارامتر خروجی ناشناخته: {param_id}")
    include_rmse = bool(payload.get("include_rmse", True))

    if ctx is not None:
        ctx.progress(0.0, "بازکردن رستر و آماده‌سازی خروجی‌ها")
        ctx.log("info", f"رستر {metadata['width']}×{metadata['height']} با {len(srf_band_order)} باند")

    out_root = Path(output_dir) if output_dir else None
    artifacts: list[str] = []

    with rasterio.open(raster_path) as source:
        profile = {
            "driver": "GTiff",
            "width": source.width,
            "height": source.height,
            "count": 1,
            "dtype": "float32",
            "crs": source.crs,
            "transform": source.transform,
            "nodata": OUTPUT_NODATA,
        }
        if out_root is None:
            raise ValidationError("output_dir is required")
        out_root.mkdir(parents=True, exist_ok=True)

        param_datasets: dict[str, Any] = {}
        rmse_dataset = None
        status_dataset = None
        try:
            for param_id in output_params:
                path = out_root / f"{param_id}.tif"
                dataset = rasterio.open(path, "w", **profile)
                dataset.write(np.full((source.height, source.width), OUTPUT_NODATA, "float32"), 1)
                dataset.set_band_description(1, param_id)
                param_datasets[param_id] = dataset
                artifacts.append(path.name)
            if include_rmse:
                rmse_path = out_root / "rmse.tif"
                rmse_dataset = rasterio.open(rmse_path, "w", **profile)
                rmse_dataset.write(
                    np.full((source.height, source.width), OUTPUT_NODATA, "float32"), 1
                )
                rmse_dataset.set_band_description(1, "rmse")
                artifacts.append(rmse_path.name)
            status_path = out_root / "status.tif"
            status_profile = {**profile, "dtype": "int16", "nodata": STATUS_NODATA}
            status_dataset = rasterio.open(status_path, "w", **status_profile)
            status_dataset.write(
                np.full((source.height, source.width), STATUS_NODATA, "int16"), 1
            )
            status_dataset.set_band_description(1, "status")
            artifacts.append(status_path.name)

            if ctx is not None:
                for name in artifacts:
                    ctx.add_artifact(name)

            scales = list(source.scales)
            offsets = list(source.offsets)
            total_tiles = window_count(source.width, source.height, tile_size)
            tile_index = 0
            counts = {"processed": 0, "masked": 0, "failed": 0, "skipped": 0}
            pixel_failures: list[str] = []
            logged_failures = 0

            with MaskBuilder(source, mask_config, srf_band_order=srf_band_order) as masks:
                for row_off, col_off, nrows, ncols in iter_windows(
                    source.width, source.height, tile_size
                ):
                    if ctx is not None:
                        ctx.check_cancelled()
                    window = (col_off, row_off, ncols, nrows)
                    raw_bands: list[NDArray[np.float64]] = []
                    scaled_bands: list[NDArray[np.float64]] = []
                    for band_index in raster_band_indices:
                        raw = source.read(band_index, window=Window(*window)).astype(np.float64)
                        scale = scales[band_index - 1] if band_index - 1 < len(scales) else 1.0
                        offset = offsets[band_index - 1] if band_index - 1 < len(offsets) else 0.0
                        raw_bands.append(raw)
                        scaled_bands.append(raw * scale + offset)

                    valid = masks.valid_mask(
                        (row_off, col_off, nrows, ncols), raw_bands, scaled_bands
                    )

                    status_block = np.full((nrows, ncols), STATUS_MASKED, dtype=np.int16)
                    param_blocks = {
                        param_id: np.full((nrows, ncols), OUTPUT_NODATA, dtype=np.float32)
                        for param_id in output_params
                    }
                    rmse_block = (
                        np.full((nrows, ncols), OUTPUT_NODATA, dtype=np.float32)
                        if include_rmse
                        else None
                    )

                    valid_positions = np.argwhere(valid)
                    counts["masked"] += int(valid.size - valid_positions.shape[0])
                    if stride > 1:
                        keep = (
                            (valid_positions[:, 0] + row_off) % stride == 0
                        ) & ((valid_positions[:, 1] + col_off) % stride == 0)
                        skipped = valid_positions[~keep]
                        status_block[skipped[:, 0], skipped[:, 1]] = STATUS_SKIPPED
                        counts["skipped"] += int(skipped.shape[0])
                        valid_positions = valid_positions[keep]

                    for local_row, local_col in valid_positions:
                        row = row_off + int(local_row)
                        col = col_off + int(local_col)
                        values = np.asarray(
                            [band[local_row, local_col] for band in scaled_bands],
                            dtype=np.float64,
                        )
                        pixel_seed = int(base_optimizer.seed) + row * source.width + col
                        try:
                            observation = Observation(
                                kind="bands",
                                values=values,
                                weights=np.ones_like(values),
                                bands=tuple(srf_band_order),
                                label=f"pixel:{row},{col}",
                                source={"row": row, "col": col, "synthetic": False},
                            )
                            problem = RetrievalProblem(
                                observation=observation,
                                settings=settings,
                                model=model,
                                srf_set=srf_set,
                                allow_exploratory_srf=True,
                            )
                            pixel_config = OptimizerConfig(
                                **{**base_optimizer.to_dict(), "seed": pixel_seed}
                            )
                            result = invert(
                                problem, pixel_config, compute_diagnostics=False
                            )
                            for param_id in output_params:
                                value = result.estimates.get(
                                    param_id, result.fixed.get(param_id)
                                )
                                if value is not None:
                                    param_blocks[param_id][local_row, local_col] = float(value)
                            if rmse_block is not None:
                                rmse_block[local_row, local_col] = float(result.metrics["rmse"])
                            status_block[local_row, local_col] = STATUS_OK
                            counts["processed"] += 1
                        except JobCancelled:
                            raise
                        except Exception as exc:  # noqa: BLE001 - per-pixel failure isolation
                            status_block[local_row, local_col] = STATUS_FAILED
                            counts["failed"] += 1
                            if len(pixel_failures) < 20:
                                pixel_failures.append(
                                    f"({row},{col}) {type(exc).__name__}: {exc}"
                                )

                    write_window = Window(col_off, row_off, ncols, nrows)
                    for param_id, dataset in param_datasets.items():
                        dataset.write(param_blocks[param_id], 1, window=write_window)
                    if rmse_dataset is not None and rmse_block is not None:
                        rmse_dataset.write(rmse_block, 1, window=write_window)
                    status_dataset.write(status_block, 1, window=write_window)

                    tile_index += 1
                    if ctx is not None:
                        ctx.progress(
                            tile_index / total_tiles,
                            f"کاشی {tile_index}/{total_tiles} — "
                            f"پردازش‌شده {counts['processed']}",
                        )
                        if len(pixel_failures) > logged_failures:
                            for message in pixel_failures[logged_failures:]:
                                ctx.log("warning", f"خطای پیکسل: {message}")
                            logged_failures = len(pixel_failures)

            if ctx is not None:
                ctx.log(
                    "info",
                    f"پایان پردازش: {counts['processed']} پیکسل، {counts['masked']} ماسک، "
                    f"{counts['failed']} خطا، {counts['skipped']} ردشده",
                )

            manifest = {
                **base_provenance(),
                "kind": "raster_processing",
                "run_id": run_id,
                "source": metadata,
                "srf": {"id": srf_id, **srf_set.to_dict()},
                "band_mapping": band_mapping,
                "settings": {
                    key: {
                        "value": setting.value,
                        "mode": setting.mode.value,
                        "unit": REGISTRY.get(key).unit,
                    }
                    for key, setting in settings.items()
                },
                "optimizer": base_optimizer.to_dict(),
                "mask": mask_config.to_dict(),
                "tiling": {"tile_size": tile_size, "n_tiles": total_tiles},
                "preview": {"stride": stride, "max_pixels": max_pixels},
                "outputs": {
                    "params": output_params,
                    "rmse": include_rmse,
                    "status_codes": STATUS_CODES,
                    "nodata": OUTPUT_NODATA,
                },
                "counts": counts,
                "pixel_failures": pixel_failures,
                "warnings": warnings,
                "registry_version": REGISTRY_VERSION,
                "finished_at": utc_now_iso(),
                "runtime_seconds": time.perf_counter() - started,
            }
            import json as _json

            (out_root / "raster_manifest.json").write_text(
                _json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
            artifacts.append("raster_manifest.json")
            if ctx is not None:
                ctx.add_artifact("raster_manifest.json")

            return {
                "run_id": run_id,
                "kind": "raster",
                "artifacts": artifacts,
                "counts": counts,
                "outputs": {
                    "params": {pid: f"{pid}.tif" for pid in output_params},
                    "rmse": "rmse.tif" if include_rmse else None,
                    "status": "status.tif",
                    "manifest": "raster_manifest.json",
                },
                "warnings": warnings,
                "manifest": manifest,
                "stride": stride,
            }
        finally:
            for dataset in param_datasets.values():
                dataset.close()
            if rmse_dataset is not None:
                rmse_dataset.close()
            if status_dataset is not None:
                status_dataset.close()
