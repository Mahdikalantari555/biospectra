"""Exploratory F5 plausibility check on 3 local Khuzestan S2B 39RTQ scenes & Farms_subset.geojson.

STRICTLY EXPLORATORY PLAUSIBILITY ONLY (no Khuzestan field truth; 3 scenes across 2 years
are insufficient for seasonal trajectories or H7 temporal acceptance).
Uses:
  - Per-scene PB >= 04.00 BOA_ADD_OFFSET = -1000.0 (only applied to 2021-12-26)
  - Official AWS Earth Search MTD_TL.xml viewing/solar geometry angles
  - Frozen S2B-matched F1 St-5 Weiss/SL2P ensemble (f1_st5_weiss_s2b_80460_20261222)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
sys.path.insert(0, str(ROOT / "experiments" / "15_khuzestan_deploy"))

from ablate_f1 import BANDS, extract_feature_set  # noqa: E402
from biospectra.satellite.sentinel2 import load_scene_series  # noqa: E402
from prepare_inputs import _reflectance_factor, _scene_processing_baseline  # noqa: E402


def _predict_med_sd(ests: list, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    preds = np.stack([np.asarray(e.predict(x), dtype=np.float64).ravel() for e in ests])
    return np.median(preds, axis=0), np.std(preds, axis=0, ddof=1)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _strip_z(x, y, z=None):
    return (x, y)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene-root", type=Path, default=Path("/home/mahdi/RS/Thesis/Data/s2_l2a"))
    ap.add_argument("--farms-geojson", type=Path, default=Path("/home/mahdi/RS/Thesis/Data/RoI/Farms_subset.geojson"))
    ap.add_argument("--xml-dir", type=Path, default=ROOT / "experiments/15_khuzestan_deploy/data/angle_xml_20261222")
    ap.add_argument("--model", type=Path, default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2b_80460_20261222/model.joblib")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    t0 = time.perf_counter()
    scene_dirs = sorted(p for p in args.scene_root.iterdir() if p.is_dir() and p.name.startswith("sentinel_"))
    factors = [_reflectance_factor(p) for p in scene_dirs]
    pbs = [_scene_processing_baseline(p) for p in scene_dirs]
    offsets = [-1000.0 if (pb is not None and pb >= 4.0) else None for pb in pbs]
    tl_paths = [args.xml_dir / f"{p.name}_MTD_TL.xml" for p in scene_dirs]
    for tp in tl_paths:
        if not tp.is_file():
            raise FileNotFoundError(f"Missing official MTD_TL.xml: {tp}")

    series = load_scene_series(
        scene_dirs,
        resolution_m=20.0,
        reflectance_scale=1e-4,
        reflectance_conversion_factor=factors,
        tl_xml_paths=tl_paths,
        boa_add_offsets=offsets,
    )
    grid = series["grid"]
    h, w = int(grid["shape"][0]), int(grid["shape"][1])
    aff = Affine(*grid["transform"])
    crs = str(grid["crs"])
    refl_all = series["reflectance"]  # (T, H, W, 10)
    qa_all = series["qa_valid"]       # (T, H, W)
    geom = series["geometry"]         # dict of (T, H, W)
    dates = [str(d) for d in series["dates"]]

    # Verify PB04 offset corrected reflectance range cleanly
    scene_qc = []
    for i, (sd, dt, pb, off) in enumerate(zip(scene_dirs, dates, pbs, offsets)):
        q = qa_all[i]
        r_b4 = refl_all[i, :, :, 2][q]
        r_b8a = refl_all[i, :, :, 7][q]
        r_b11 = refl_all[i, :, :, 8][q]
        scene_qc.append({
            "scene": sd.name,
            "date": dt,
            "pb": pb,
            "boa_add_offset_applied": off,
            "qa_valid_pixels": int(np.sum(q)),
            "geom_complete_pixels": int(np.sum(geom["valid"][i])),
            "sza_median_deg": float(np.nanmedian(geom["solar_zenith"][i])),
            "vza_median_deg": float(np.nanmedian(geom["view_zenith"][i])),
            "raa_median_deg": float(np.nanmedian(geom["relative_azimuth"][i])),
            "B4_median": float(np.nanmedian(r_b4)),
            "B4_p01_p99": [float(np.nanpercentile(r_b4, 1)), float(np.nanpercentile(r_b4, 99))],
            "B8A_median": float(np.nanmedian(r_b8a)),
            "B11_median": float(np.nanmedian(r_b11)),
        })

    # Load frozen S2B St-5 ensemble
    bundle = joblib.load(args.model)
    ests = bundle["estimators"]

    # Rasterize all 32 farms in Farms_subset.geojson (strip 3D Z from EPSG::4979 -> 2D EPSG:4326 -> tile CRS)
    fc = json.loads(args.farms_geojson.read_text(encoding="utf-8"))
    tf = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    rows = []
    for feat in fc["features"]:
        props = feat["properties"]
        farm_id = str(props.get("Farm"))
        status = str(props.get("status"))
        variete = props.get("variete")
        age = props.get("age")
        poly_wgs = shapely_transform(_strip_z, shape(feat["geometry"]))
        poly_utm = shapely_transform(tf.transform, poly_wgs)
        fmask = rasterize([(poly_utm, 1)], out_shape=(h, w), transform=aff, fill=0, all_touched=False, dtype=np.uint8).astype(bool)
        n_farm_px = int(np.sum(fmask))
        for i, dt in enumerate(dates):
            valid = fmask & qa_all[i] & geom["valid"][i] & np.all(np.isfinite(refl_all[i]), axis=-1)
            n_val = int(np.sum(valid))
            if n_val == 0:
                rows.append({"farm_id": farm_id, "status": status, "variete": variete, "age": age, "date": dt, "n_farm_px": n_farm_px, "n_valid_px": 0})
                continue
            r_px = refl_all[i][valid].astype(np.float64)
            g_px = np.column_stack([
                geom["solar_zenith"][i][valid],
                geom["view_zenith"][i][valid],
                geom["relative_azimuth"][i][valid],
            ]).astype(np.float64)
            x_px = extract_feature_set(r_px, g_px, "st5")
            cwc_g, cwc_sd = _predict_med_sd(ests["cwc_green_g_cm2"], x_px)
            lai, lai_sd = _predict_med_sd(ests["lai_m2_m2"], x_px)
            cw, cw_sd = _predict_med_sd(ests["cw_cm"], x_px)
            cwc_kg = cwc_g * 10.0
            ndii = (r_px[:, 7] - r_px[:, 8]) / np.maximum(r_px[:, 7] + r_px[:, 8], 1e-6)
            ndvi = (r_px[:, 6] - r_px[:, 2]) / np.maximum(r_px[:, 6] + r_px[:, 2], 1e-6)
            rows.append({
                "farm_id": farm_id,
                "status": status,
                "variete": variete,
                "age": age,
                "date": dt,
                "n_farm_px": n_farm_px,
                "n_valid_px": n_val,
                "cwc_kg_m2_median": float(np.median(cwc_kg)),
                "cwc_kg_m2_iqr": float(np.percentile(cwc_kg, 75) - np.percentile(cwc_kg, 25)),
                "cwc_sd_kg_m2_median": float(np.median(cwc_sd * 10.0)),
                "cwc_nonpos_frac": float(np.mean(cwc_kg <= 0.0)),
                "lai_median": float(np.median(lai)),
                "lai_sd_median": float(np.median(lai_sd)),
                "cw_cm_median": float(np.median(cw)),
                "ndii_median": float(np.median(ndii)),
                "ndvi_median": float(np.median(ndvi)),
            })

    df = pd.DataFrame(rows)
    df.to_csv(args.out_dir / "farms_subset_s2b_st5_exploratory.csv", index=False)

    # Summarize active ('داشت') vs fallow ('آیش') contrast per date
    contrast = {}
    for dt, sub in df.groupby("date"):
        by_status = {}
        for st, g in sub.groupby("status"):
            g_v = g.dropna(subset=["cwc_kg_m2_median"])
            by_status[st] = {
                "n_farms": int(len(g_v)),
                "cwc_kg_m2_median_of_farms": float(g_v["cwc_kg_m2_median"].median()),
                "cwc_kg_m2_iqr_of_farms": float(g_v["cwc_kg_m2_median"].quantile(0.75) - g_v["cwc_kg_m2_median"].quantile(0.25)),
                "lai_median_of_farms": float(g_v["lai_median"].median()),
                "cw_cm_median_of_farms": float(g_v["cw_cm_median"].median()),
                "ndvi_median_of_farms": float(g_v["ndvi_median"].median()),
                "ndii_median_of_farms": float(g_v["ndii_median"].median()),
                "cwc_nonpos_frac_mean": float(g_v["cwc_nonpos_frac"].mean()),
            }
        contrast[dt] = by_status

    summary = {
        "evidence_scope": "EXPLORATORY_PLAUSIBILITY_ONLY — zero Khuzestan ground truth; 3 S2B scenes across 2 years insufficient for seasonal/H7 acceptance",
        "model_path": str(args.model),
        "model_sha256": _sha256(args.model),
        "model_sensor": bundle.get("sensor"),
        "farms_geojson": str(args.farms_geojson),
        "n_farms": int(len(fc["features"])),
        "tile_crs": crs,
        "grid_shape": [h, w],
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "scene_qc": scene_qc,
        "active_vs_fallow_contrast": contrast,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
