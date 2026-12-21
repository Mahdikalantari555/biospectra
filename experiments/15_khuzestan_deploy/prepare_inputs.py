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
from datetime import date
from pathlib import Path

import numpy as np

from biospectra.satellite.sentinel2 import load_scene_series
from biospectra.temporal.meteorology import fetch_daily


def build_bundle(scene_root: Path, output: Path, latitude: float, longitude: float,
                 start: date, end: date, gdd_base_c: float = 10.0,
                 reflectance_scale: float = 1e-4) -> dict:
    metadata_path = output.with_suffix(".metadata.json")
    if output.exists() or metadata_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output or metadata: {output}")
    scene_dirs = sorted(p for p in scene_root.glob("sentinel_*") if p.is_dir())
    if not scene_dirs:
        raise FileNotFoundError(f"No sentinel_* scene directories found in {scene_root}")
    series = load_scene_series(scene_dirs, resolution_m=20.0,
                               reflectance_scale=reflectance_scale)
    weather = fetch_daily(latitude, longitude, start, end, gdd_base_c=gdd_base_c)
    output.parent.mkdir(parents=True, exist_ok=True)
    scene_geometry = np.asarray([
        [scene["sun_zenith_deg"],
         scene["view_zenith_deg"] if scene["view_zenith_deg"] is not None else np.nan,
         scene["relative_azimuth_deg"] if scene["relative_azimuth_deg"] is not None else np.nan]
        for scene in series["metadata"]
    ], dtype=np.float32)
    arrays = {
        "reflectance": series["reflectance"],
        "geometry_degrees": scene_geometry,
        "scl": series["scl"],
        "qa_valid": series["qa_valid"],
        "scene_dates": series["dates"],
        "band_names": series["band_names"],
        "grid_shape": np.asarray(series["grid"]["shape"], dtype=np.int32),
        "grid_transform": np.asarray(series["grid"]["transform"], dtype=np.float64),
        "grid_crs": np.asarray(series["grid"]["crs"]),
        "grid_resolution_m": np.asarray(series["grid"]["resolution_m"], dtype=np.float32),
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
        "schema_version": "biospectra-f5-inputs-1",
        "satellite": {
            "scenes": series["metadata"],
            "grid": series["grid"],
            "bands": series["band_names"].tolist(),
            "valid_pixel_count_by_scene": series["qa_valid"].sum(axis=(1, 2)).astype(int).tolist(),
            "geometry_complete_by_scene": [bool(s["geometry_complete"]) for s in series["metadata"]],
            "geometry_note": "Columns are solar zenith, view zenith, relative azimuth. Missing view metadata remains NaN; do not impute nominal angles for physical retrieval.",
        },
        "meteorology": weather["metadata"],
        "roi_representative_coordinate": {"latitude": latitude, "longitude": longitude},
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "output": str(output),
        "reflectance_shape": list(series["reflectance"].shape),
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
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    print(json.dumps(build_bundle(
        args.scene_root, args.out, args.latitude, args.longitude,
        args.start, args.end, args.gdd_base_c, args.reflectance_scale,
    ), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
