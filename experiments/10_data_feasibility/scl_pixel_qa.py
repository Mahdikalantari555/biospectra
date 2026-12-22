"""Pixel-level Sentinel-2 SCL sampling for F0 matchups and F5 farm masks.

The SCL raster is categorical: continuous resampling is forbidden. Points are
reprojected from WGS84 to the scene CRS, sampled at the containing pixel, and
flagged invalid for classes outside the clear-vegetation/bare-soil set. This
module never interpolates SCL and never invents a class for a missing pixel.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np

CLEAR_SCL_CLASSES = (4, 5)
ALL_SCL_CLASSES = tuple(range(0, 12))


def _scene_dirs(scene_root: Path) -> list[Path]:
    return sorted(p for p in Path(scene_root).glob("sentinel_*") if p.is_dir())


def sample_scl_scene(scene_dir: Path, points: Iterable[dict[str, Any]],
                     *, resolution_m: float | None = None) -> list[dict[str, Any]]:
    """Sample one scene's SCL raster at WGS84 points.

    Each point must provide name/latitude/longitude. Output records include the
    scene id/date, pixel coordinates, SCL class, clear-class validity and reason
    codes. Missing geometry, out-of-scene points and nodata are explicit.
    """
    import rasterio
    from rasterio.warp import transform as transform_points

    scene_dir = Path(scene_dir)
    scl_path = scene_dir / "scl.tif"
    if not scl_path.is_file():
        raise FileNotFoundError(f"Missing SCL raster: {scl_path}")
    records: list[dict[str, Any]] = []
    with rasterio.open(scl_path) as src:
        scl = src.read(1)
        if resolution_m is not None and not (
            math.isclose(src.res[0], resolution_m, abs_tol=1e-6)
            and math.isclose(src.res[1], resolution_m, abs_tol=1e-6)
        ):
            raise ValueError(f"SCL resolution {src.res} does not match {resolution_m} m")
        points = list(points)
        xs = np.array([float(p["longitude"]) for p in points], dtype=float)
        ys = np.array([float(p["latitude"]) for p in points], dtype=float)
        if src.crs is None:
            raise ValueError(f"SCL raster has no CRS: {scl_path}")
        if src.crs.to_epsg() != 4326:
            xs, ys = transform_points("EPSG:4326", src.crs, xs.tolist(), ys.tolist())
            xs = np.asarray(xs, dtype=float)
            ys = np.asarray(ys, dtype=float)
        rows, cols = rasterio.transform.rowcol(src.transform, xs, ys, op=float)
        for index, point in enumerate(points):
            reasons: list[str] = []
            col, row = math.floor(cols[index]), math.floor(rows[index])
            if not (0 <= row < scl.shape[0] and 0 <= col < scl.shape[1]):
                records.append({**point, "scene_id": scene_dir.name,
                                "scene_date": _scene_date(scene_dir), "row": None,
                                "column": None, "scl_class": None, "qa_valid": False,
                                "reason_codes": "outside_scene"})
                continue
            value = int(scl[row, col])
            if value == 0:
                reasons.append("scl_nodata")
            elif value not in ALL_SCL_CLASSES:
                reasons.append("scl_out_of_range")
            elif value not in CLEAR_SCL_CLASSES:
                reasons.append("scl_not_clear")
            records.append({**point, "scene_id": scene_dir.name,
                            "scene_date": _scene_date(scene_dir), "row": row,
                            "column": col, "scl_class": value,
                            "qa_valid": not reasons,
                            "reason_codes": ";".join(reasons)})
    return records


def _scene_date(scene_dir: Path) -> str | None:
    import json

    mtl = scene_dir / "MTL.json"
    if not mtl.is_file():
        return None
    try:
        return str(json.loads(mtl.read_text(encoding="utf-8")).get("datetime", ""))[:10]
    except (json.JSONDecodeError, OSError):
        return None


def sample_points_from_scenes(scene_root: Path, points: Iterable[dict[str, Any]], *,
                             max_points: int = 50,
                             resolution_m: float | None = None) -> dict[str, Any]:
    """Sample SCL for points across all scenes under a scene root."""
    scenes = _scene_dirs(Path(scene_root))
    if not scenes:
        raise FileNotFoundError(f"No sentinel_* scene directories in {scene_root}")
    point_list = list(points)[:max(1, max_points)]
    records: list[dict[str, Any]] = []
    for scene in scenes:
        records.extend(sample_scl_scene(scene, point_list, resolution_m=resolution_m))
    reason_counts: dict[str, int] = {}
    for record in records:
        for reason in filter(None, str(record.get("reason_codes", "")).split(";")):
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    return {
        "status": "screened" if records else "not_run",
        "scene_root": str(Path(scene_root)),
        "scenes": [p.name for p in scenes],
        "points_requested": len(point_list),
        "rows": len(records),
        "qa_valid_rows": sum(1 for r in records if r.get("qa_valid")),
        "qa_failed_rows": sum(1 for r in records if not r.get("qa_valid")),
        "reason_counts": reason_counts,
        "scl_class_counts": {str(cls): sum(1 for r in records if r.get("scl_class") == cls)
                            for cls in ALL_SCL_CLASSES},
        "records": records,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, allow_nan=False, default=float) + "\n",
                    encoding="utf-8")