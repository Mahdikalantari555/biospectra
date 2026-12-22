"""Build the F5 Sentinel-2 + Open-Meteo input bundle from downloaded scenes.

This does not download imagery. Use thesis_implementation/scripts/
download_sentinel2_interactive.py first, then point --scene-root at its output.
Open-Meteo daily forcing is fetched for the supplied farm/ROI representative
coordinate. For multi-farm work, run once per farm centroid, not one region-wide
coordinate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

_EXPERIMENT_DIR = str(Path(__file__).resolve().parent)
if _EXPERIMENT_DIR not in sys.path:
    sys.path.insert(0, _EXPERIMENT_DIR)

from gis_outputs import apply_farm_boundary, load_farm_geometry, rasterize_farm_mask
from biospectra.satellite.sentinel2 import load_scene_series
from biospectra.temporal.meteorology import fetch_daily


def _reflectance_factor(scene_dir: Path) -> float | None:
    """Read the official S2 L2A reflectance conversion factor from MTL.json."""
    mtl_path = scene_dir / "MTL.json"
    if not mtl_path.is_file():
        return None
    try:
        mtl = json.loads(mtl_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    properties = mtl.get("properties", {})
    value = properties.get("s2:reflectance_conversion_factor") if isinstance(properties, dict) else None
    if value is None:
        return None
    try:
        factor = float(value)
    except (TypeError, ValueError):
        return None
    return factor if np.isfinite(factor) and factor > 0 else None


def _granule_metadata_paths(scene_dirs: list[Path], metadata_dir: Path | None) -> list[Path | None]:
    if metadata_dir is None:
        return [None] * len(scene_dirs)
    metadata_dir = Path(metadata_dir)
    paths: list[Path | None] = []
    for scene_dir in scene_dirs:
        mtl_path = scene_dir / "MTL.json"
        date = None
        if mtl_path.is_file():
            try:
                date = str(json.loads(mtl_path.read_text(encoding="utf-8")).get("datetime", ""))[:10]
            except (json.JSONDecodeError, OSError):
                date = None
        candidates = (
            (metadata_dir / f"{date.replace('-', '')}_MTD_TL.xml",
             metadata_dir / f"{date}_MTD_TL.xml")
            if date else ()
        )
        candidate = next((path for path in candidates if path.is_file()), None)
        paths.append(candidate)
    return paths


def _scene_processing_baseline(scene_dir: Path) -> float | None:
    mtl_path = scene_dir / "MTL.json"
    if not mtl_path.is_file():
        return None
    try:
        mtl = json.loads(mtl_path.read_text(encoding="utf-8"))
        raw = mtl.get("properties", {}).get("s2:processing_baseline")
        return float(raw) if raw is not None else None
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        return None


def build_bundle(scene_root: Path, output: Path, latitude: float, longitude: float,
                 start: date, end: date, gdd_base_c: float = 10.0,
                 reflectance_scale: float = 1e-4,
                 granule_metadata_dir: Path | None = None,
                 farm_geojson_path: Path | None = None, farm_id_field: str | None = None,
                 farm_id: str | None = None, farm_geojson_crs: str = "EPSG:4326",
                 boa_add_offset_pb04: float | None = None) -> dict:
    metadata_path = output.with_suffix(".metadata.json")
    if output.exists() or metadata_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output or metadata: {output}")
    if not np.isfinite(latitude) or not -90.0 <= latitude <= 90.0:
        raise ValueError("latitude must be finite and in [-90, 90]")
    if not np.isfinite(longitude) or not -180.0 <= longitude <= 180.0:
        raise ValueError("longitude must be finite and in [-180, 180]")
    if end < start:
        raise ValueError("end date must be on or after start date")
    if not np.isfinite(gdd_base_c):
        raise ValueError("gdd_base_c must be finite")
    if not np.isfinite(reflectance_scale) or reflectance_scale <= 0:
        raise ValueError("reflectance_scale must be finite and > 0")
    scene_dirs = sorted(p for p in scene_root.glob("sentinel_*") if p.is_dir())
    if not scene_dirs:
        raise FileNotFoundError(f"No sentinel_* scene directories found in {scene_root}")
    factors = [_reflectance_factor(path) for path in scene_dirs]
    tl_paths = _granule_metadata_paths(scene_dirs, granule_metadata_dir)
    offsets: list[float | None] | None = None
    if boa_add_offset_pb04 is not None:
        if not np.isfinite(boa_add_offset_pb04):
            raise ValueError("boa_add_offset_pb04 must be finite")
        offsets = [
            float(boa_add_offset_pb04) if (pb is not None and pb >= 4.0) else None
            for pb in (_scene_processing_baseline(path) for path in scene_dirs)
        ]
    missing_factors = [path.name for path, factor in zip(scene_dirs, factors) if factor is None]
    series = load_scene_series(
        scene_dirs, resolution_m=20.0, reflectance_scale=reflectance_scale,
        reflectance_conversion_factor=factors, tl_xml_paths=tl_paths,
        boa_add_offsets=offsets,
    )
    farm_mask = np.ones(tuple(series["grid"]["shape"]), dtype=bool)
    farm_metadata = {"applied": False, "farm_id": farm_id, "geometry_crs": None,
                     "pixel_semantics": "pixel-center; all_touched=false"}
    if farm_geojson_path is not None:
        farm_geometry, farm_properties = load_farm_geometry(
            farm_geojson_path, id_field=farm_id_field, farm_id=farm_id
        )
        farm_mask = rasterize_farm_mask(farm_geometry, farm_geojson_crs, series["grid"]["crs"],
                                         series["grid"]["transform"], series["grid"]["shape"])
        series = apply_farm_boundary(series, farm_mask)
        if farm_id is None and farm_id_field:
            farm_id = str(farm_properties.get(farm_id_field))
        farm_metadata = {"applied": True, "farm_id": farm_id, "source": str(farm_geojson_path),
                         "geometry_crs": farm_geojson_crs, "selected_properties": farm_properties,
                         "pixel_semantics": "pixel-center; all_touched=false",
                         "inside_pixel_count": int(farm_mask.sum())}
    weather = fetch_daily(latitude, longitude, start, end, gdd_base_c=gdd_base_c)
    output.parent.mkdir(parents=True, exist_ok=True)
    geometry = series["geometry"]
    geometry_degrees = np.stack([
        np.dstack([geometry["solar_zenith"][index],
                   geometry["view_zenith"][index],
                   geometry["relative_azimuth"][index]])
        for index in range(len(series["dates"]))
    ]).astype(np.float32)
    arrays = {
        "reflectance": series["reflectance"],
        "geometry_degrees": np.ascontiguousarray(geometry_degrees),
        "geometry_valid": np.ascontiguousarray(geometry["valid"]),
        "scl": series["scl"],
        "qa_valid": series["qa_valid"],
        "scene_dates": series["dates"],
        "band_names": series["band_names"],
        "grid_shape": np.asarray(series["grid"]["shape"], dtype=np.int32),
        "grid_transform": np.asarray(series["grid"]["transform"], dtype=np.float64),
        "grid_crs": np.asarray(series["grid"]["crs"]),
        "grid_resolution_m": np.asarray(series["grid"]["resolution_m"], dtype=np.float32),
        "farm_mask": np.ascontiguousarray(farm_mask),
        "weather_dates": weather["dates"],
        "gdd_c_day": weather["gdd_c_day"],
        "precipitation_mm_day": weather["precipitation_mm_day"],
        "et0_mm_day": weather["et0_mm_day"],
        "temperature_mean_c": weather["temperature_mean_c"],
        "temperature_min_c": weather["temperature_min_c"],
        "temperature_max_c": weather["temperature_max_c"],
        "shortwave_radiation_mj_m2_day": weather["shortwave_radiation_mj_m2_day"],
    }
    np.savez_compressed(output, **arrays)
    metadata = {
        "schema_version": "biospectra-f5-inputs-2",
        "satellite": {
            "scenes": series["metadata"],
            "grid": series["grid"],
            "bands": series["band_names"].tolist(),
            "valid_pixel_count_by_scene": series["qa_valid"].sum(axis=(1, 2)).astype(int).tolist(),
            "geometry_complete_by_scene": [
                bool(np.isfinite(series["geometry"]["view_zenith"][index]).all())
                for index in range(len(series["dates"]))
            ],
            "geometry_available_by_scene": [
                bool(np.isfinite(series["geometry"]["view_zenith"][index]).any())
                for index in range(len(series["dates"]))
            ],
            "geometry_pixel_count_by_scene": [
                int(np.isfinite(series["geometry"]["view_zenith"][index]).sum())
                for index in range(len(series["dates"]))
            ],
            "reflectance_conversion_factor_by_scene": factors,
            "reflectance_conversion_factor_missing_scenes": missing_factors,
            "reflectance_scale_applied": reflectance_scale,
            "geometry_note": (
                "Per-pixel solar/view zenith and relative azimuth come from the official "
                "MTD_TL.xml 5 km angle grids bilinearly interpolated to the 20 m union grid. "
                "Missing metadata stays NaN and is abstained on; no nominal angles are substituted."
            ),
        },
        "farm": farm_metadata,
        "meteorology": weather["metadata"],
        "roi_representative_coordinate": {"latitude": latitude, "longitude": longitude},
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "output": str(output),
        "reflectance_shape": list(series["reflectance"].shape),
        "geometry_shape": list(geometry_degrees.shape),
        "weather_days": int(len(weather["dates"])),
        "notes": [
            "Sentinel-2 observations are irregular acquisition dates; no daily reflectance interpolation is performed.",
            "Open-Meteo forcing is daily and is kept on its own date axis.",
            "SCL clear classes 4 and 5 are retained as valid; all other classes are masked.",
            "The 20 m common grid does not imply 20 m native resolution for every Sentinel-2 band.",
            "This bundle is an input artifact, not a validated CWC retrieval.",
        ],
    }
    metadata["output_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    metadata_path.write_text(
        json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--gdd-base-c", type=float, default=10.0)
    parser.add_argument("--reflectance-scale", type=float, default=1e-4)
    parser.add_argument("--granule-metadata-dir", type=Path,
                        help="Directory containing {YYYYMMDD}_MTD_TL.xml angle metadata")
    parser.add_argument("--farm-geojson", type=Path)
    parser.add_argument("--farm-id-field", help="GeoJSON feature property used to select one farm")
    parser.add_argument("--farm-id", help="Farm identifier value; required with --farm-id-field")
    parser.add_argument("--farm-geojson-crs", default="EPSG:4326")
    parser.add_argument("--boa-add-offset-pb04", type=float, default=None,
                        help="Explicit DN offset (e.g. -1000.0) applied only to scenes with s2:processing_baseline >= 04.00")
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    print(json.dumps(build_bundle(
        args.scene_root, args.out, args.latitude, args.longitude,
        args.start, args.end, args.gdd_base_c, args.reflectance_scale,
        args.granule_metadata_dir, args.farm_geojson, args.farm_id_field, args.farm_id,
        args.farm_geojson_crs, args.boa_add_offset_pb04,
    ), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
