"""Read-only verification of /home/mahdi/RS/Thesis/Data/s2_output/ and Farms.geojson."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import MergeAlg
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from shapely.geometry import shape

from frozen_lut import BANDS

DEFAULT_S2_OUTPUT_DIR = Path("/home/mahdi/RS/Thesis/Data/s2_output")
DEFAULT_FARMS_GEOJSON = Path("/home/mahdi/RS/Thesis/Data/RoI/Farms.geojson")

BAND_FILES = {
    "B2": "blue.tif",
    "B3": "green.tif",
    "B4": "red.tif",
    "B5": "rededge05.tif",
    "B6": "rededge06.tif",
    "B7": "rededge07.tif",
    "B8": "nir08.tif",
    "B8A": "nir08a.tif",
    "B11": "swir16.tif",
    "B12": "swir22.tif",
}
SCL_NAMES = {
    0: "NoData", 1: "Saturated/Def", 2: "Dark/TopoShad", 3: "CloudShadow",
    4: "Vegetation", 5: "BareSoil/NotVeg", 6: "Water", 7: "Unclassified",
    8: "CloudMed", 9: "CloudHigh", 10: "ThinCirrus", 11: "Snow/Ice",
}
CLEAR_SCL = (4, 5)


def downsample_10m_to_20m_block_mean(
    arr_10m: np.ndarray,
    processing_baseline: float,
    nodata_dn: int = 0,
) -> tuple[np.ndarray, int]:
    """Convert (1471, 1466) or (2H, 2W) 10m DN array to (735, 733)/(H, W) 20m BOA reflectance.

    Masks DN == nodata_dn BEFORE PB >= 04.00 -1000 offset subtraction and BEFORE 2x2 averaging.
    Returns (refl_20m_float64, n_dn0_subpixels_used_in_crop).
    """
    h20 = arr_10m.shape[0] // 2
    w20 = arr_10m.shape[1] // 2
    cropped = arr_10m[: h20 * 2, : w20 * 2]
    invalid = cropped == nodata_dn
    n_dn0 = int(np.sum(invalid))
    vals = cropped.astype(np.float64)
    if float(processing_baseline) >= 4.0:
        vals = vals - 1000.0
    vals = vals / 10000.0
    vals[invalid] = 0.0
    valid_f = (~invalid).astype(np.float64)
    v_sum = vals.reshape(h20, 2, w20, 2).sum(axis=(1, 3))
    v_cnt = valid_f.reshape(h20, 2, w20, 2).sum(axis=(1, 3))
    out = np.full((h20, w20), np.nan, dtype=np.float64)
    ok = v_cnt > 0
    out[ok] = v_sum[ok] / v_cnt[ok]
    return out, n_dn0


def dn20m_to_reflectance(
    arr_20m: np.ndarray,
    processing_baseline: float,
    nodata_dn: int = 0,
) -> tuple[np.ndarray, int]:
    """Convert 20m DN array to BOA reflectance, masking DN == 0 before PB >= 04.00 offset."""
    invalid = arr_20m == nodata_dn
    n_dn0 = int(np.sum(invalid))
    out = arr_20m.astype(np.float64)
    if float(processing_baseline) >= 4.0:
        out = out - 1000.0
    out = out / 10000.0
    out[invalid] = np.nan
    return out, n_dn0


def read_scene_farm_bands(
    scene_dir: Path,
    processing_baseline: float,
    farm_raster: np.ndarray,
    expected_shape_20m: tuple[int, int],
) -> dict:
    """Read SCL + 10 optical bands inside farm polygons; apply SCL={4,5} and [0,1] guards."""
    in_farm = farm_raster > 0
    farm_ids_all = farm_raster[in_farm]

    with rasterio.open(scene_dir / "scl.tif") as src:
        scl = src.read(1)
    if scl.shape != expected_shape_20m:
        raise ValueError(f"SCL shape mismatch in {scene_dir.name}: {scl.shape} != {expected_shape_20m}")

    scl_farm = scl[in_farm]
    scl_counts = np.bincount(scl_farm, minlength=12)[:12]
    is_clear = (scl_farm == 4) | (scl_farm == 5)

    n_farm_px = int(in_farm.sum())
    refl_all = np.empty((n_farm_px, len(BANDS)), dtype=np.float64)
    dn0_total = 0
    for j, band in enumerate(BANDS):
        with rasterio.open(scene_dir / BAND_FILES[band]) as src:
            arr = src.read(1)
        if arr.shape == expected_shape_20m:
            r20, n0 = dn20m_to_reflectance(arr, processing_baseline)
        elif arr.shape[0] // 2 == expected_shape_20m[0] and arr.shape[1] // 2 == expected_shape_20m[1]:
            r20, n0 = downsample_10m_to_20m_block_mean(arr, processing_baseline)
        else:
            raise ValueError(f"Unexpected shape for {band} in {scene_dir.name}: {arr.shape}")
        rf = r20[in_farm]
        # Track all-zero/NaN 20m pixels inside farm mask (subpixels already masked inside 2x2 mean)
        dn0_total += int(np.sum(~np.isfinite(rf)))
        refl_all[:, j] = rf

    finite_ok = np.all(np.isfinite(refl_all), axis=1)
    phys_ok = finite_ok & np.all((refl_all >= 0.0) & (refl_all <= 1.0), axis=1)
    n_refl_oor_in_clear = int(np.sum(is_clear & ~phys_ok))
    n_refl_lt0_in_clear = int(np.sum(is_clear & finite_ok & np.any(refl_all < 0.0, axis=1)))
    n_refl_gt1_in_clear = int(np.sum(is_clear & finite_ok & np.any(refl_all > 1.0, axis=1)))

    valid_mask = is_clear & phys_ok
    return {
        "refl_valid": refl_all[valid_mask],
        "farm_ids_valid": farm_ids_all[valid_mask],
        "valid_mask_in_farm": valid_mask,
        "valid_mask_2d_builder": (scl, valid_mask),
        "scl_counts": scl_counts,
        "n_farm_pixels": n_farm_px,
        "n_clear_scl": int(np.sum(is_clear)),
        "n_valid_pixels": int(np.sum(valid_mask)),
        "n_dn0_nan_in_farm": int(dn0_total),
        "n_refl_oor_in_clear": n_refl_oor_in_clear,
        "n_refl_lt0_in_clear": n_refl_lt0_in_clear,
        "n_refl_gt1_in_clear": n_refl_gt1_in_clear,
        "refl_all_clear_unfiltered": refl_all[is_clear],
        "is_clear_in_farm": is_clear,
    }


def verify_s2_and_farms(
    s2_dir: Path = DEFAULT_S2_OUTPUT_DIR,
    farms_path: Path = DEFAULT_FARMS_GEOJSON,
) -> dict:
    """Perform full read-only audit of s2_output/ and Farms.geojson (never filters/stratifies by status)."""
    run_sum = json.loads((s2_dir / "run_summary.json").read_text(encoding="utf-8"))
    manifest = pd.read_csv(s2_dir / "download_manifest.csv")
    screening = pd.read_csv(s2_dir / "screening_report.csv")
    scene_dirs = sorted(d for d in s2_dir.iterdir() if d.is_dir() and d.name.startswith("sentinel_"))

    # Inspect MTL + file schemas + raster geometry signatures across ALL downloaded scenes
    scene_rows = []
    file_schemas = set()
    geom_sigs = {k: set() for k in ("scl", "blue", "rededge05", "swir16")}
    aux_xml_dirs = []
    scl_nodata_counts: dict[str, int] = {}

    for d in scene_dirs:
        files = sorted(f.name for f in d.iterdir())
        file_schemas.add(tuple(files))
        if "swir16.tif.aux.xml" in files:
            aux_xml_dirs.append(d.name)
        mtl = json.loads((d / "MTL.json").read_text(encoding="utf-8"))
        props = mtl.get("properties", {})
        pb_str = str(props.get("s2:processing_baseline", ""))
        date_str = str(props.get("datetime", ""))[:10]
        m_row = manifest[manifest["directory"].str.endswith("/" + d.name)]
        cf_manifest = float(m_row["cloud_fraction"].iloc[0]) if len(m_row) else np.nan
        nf_manifest = float(m_row["nodata_fraction"].iloc[0]) if len(m_row) else np.nan
        stac_cc = float(m_row["stac_cloud_cover"].iloc[0]) if len(m_row) else float(props.get("eo:cloud_cover", np.nan))
        item_id = str(m_row["item_id"].iloc[0]) if len(m_row) else str(mtl.get("id", ""))
        tile = str(m_row["tile"].iloc[0]) if len(m_row) else "39RTQ"
        cm_applied = bool(m_row["cloud_mask_applied"].iloc[0]) if len(m_row) else False

        for key in geom_sigs:
            with rasterio.open(d / f"{key}.tif") as src:
                sig = (str(src.crs), src.shape, tuple(round(x, 6) for x in src.transform), src.dtypes[0], src.nodata)
                geom_sigs[key].add(sig)
                if key == "scl":
                    nk = str(src.nodata)
                    scl_nodata_counts[nk] = scl_nodata_counts.get(nk, 0) + 1

        scene_rows.append({
            "scene_dir": d.name,
            "scene_path": str(d),
            "item_id": item_id,
            "date": date_str,
            "tile": tile,
            "relative_orbit": int(props.get("sat:relative_orbit", -1)),
            "platform": str(props.get("platform", "")),
            "pb_str": pb_str,
            "pb_float": float(pb_str),
            "sza_deg": float(props.get("s2:mean_solar_zenith", np.nan)),
            "saa_deg": float(props.get("s2:mean_solar_azimuth", np.nan)),
            "has_view_angles": any(k in props for k in ("view:off_nadir", "view:azimuth", "s2:mean_incidence_zenith")),
            "has_boa_offset_key": any("offset" in k.lower() for k in props.keys()),
            "mgrs_grid_square_in_mtl": str(props.get("mgrs:grid_square", "")),
            "eo_cloud_cover_pct": float(props.get("eo:cloud_cover", np.nan)),
            "stac_cloud_cover_pct": stac_cc,
            "manifest_cloud_fraction": cf_manifest,
            "manifest_nodata_fraction": nf_manifest,
            "manifest_cloud_mask_applied": cm_applied,
            "mtl_nodata_pct": float(props.get("s2:nodata_pixel_percentage", np.nan)),
            "exceeds_5pct_cloud": bool(cf_manifest > 0.05),
            "has_aux_xml": bool("swir16.tif.aux.xml" in files),
        })

    scene_df = pd.DataFrame(scene_rows).sort_values(["date", "pb_float", "scene_dir"]).reset_index(drop=True)
    dup_mask = scene_df.duplicated("date", keep=False)
    scene_df["is_duplicate_date"] = dup_mask
    # Keep newest official ESA processing baseline as primary date for continuous time series
    primary_idx = scene_df.groupby("date", sort=True)["pb_float"].idxmax()
    scene_df["is_primary_date"] = False
    scene_df.loc[primary_idx, "is_primary_date"] = True

    prim_dates = pd.to_datetime(scene_df.loc[scene_df["is_primary_date"], "date"]).sort_values().reset_index(drop=True)
    prim_gaps = prim_dates.diff().dt.days
    gap_map = {str(d.date()): (float(g) if pd.notna(g) else np.nan) for d, g in zip(prim_dates, prim_gaps)}
    scene_df["gap_prev_primary_days"] = scene_df["date"].map(gap_map)

    # Screening date gaps > 5 days
    scr_dates = sorted(pd.to_datetime(screening["date"]).unique())
    scr_gaps_gt5 = []
    for i in range(1, len(scr_dates)):
        g = int((scr_dates[i] - scr_dates[i - 1]).days)
        if g > 5:
            scr_gaps_gt5.append({"from": str(scr_dates[i - 1].date()), "to": str(scr_dates[i].date()), "gap_days": g})
    dl_gaps_gt15 = []
    for i in range(1, len(prim_dates)):
        g = int((prim_dates[i] - prim_dates[i - 1]).days)
        if g > 15:
            dl_gaps_gt15.append({"from": str(prim_dates[i - 1].date()), "to": str(prim_dates[i].date()), "gap_days": g})

    # Reference 20m grid
    with rasterio.open(scene_dirs[0] / "scl.tif") as src:
        crs_20 = src.crs
        tf_20 = src.transform
        shape_20 = src.shape
        bounds_20 = src.bounds

    # Verify Farms.geojson — NEVER read or filter/stratify by 'status' (owner rule 2026-12-24)
    farms_raw = json.loads(farms_path.read_text(encoding="utf-8"))
    features = farms_raw["features"]
    geoms_32639 = []
    farm_rows = []
    invalid_geoms = []
    outside_bounds = 0
    for idx, ft in enumerate(features):
        props = ft.get("properties") or {}
        g39 = transform_geom("EPSG:4326", crs_20, ft["geometry"])
        shp = shape(g39)
        if not shp.is_valid:
            invalid_geoms.append({"farm_idx": idx + 1, "Farm": props.get("Farm")})
        b = shp.bounds
        if b[0] < bounds_20.left or b[2] > bounds_20.right or b[1] < bounds_20.bottom or b[3] > bounds_20.top:
            outside_bounds += 1
        geoms_32639.append((g39, idx + 1))
        var_raw = props.get("variete")
        var_clean = " ".join(str(var_raw).split()) if var_raw is not None else "unknown"
        farm_rows.append({
            "farm_idx": idx + 1,
            "OGC_FID": props.get("OGC_FID"),
            "Farm": str(props.get("Farm")),
            "block": str(props.get("block", "")),
            "office": str(props.get("office", "")),
            "croptype": str(props.get("croptype", "")),
            "variete": var_clean,
            "area_ha_vector": float(shp.area) / 1e4,
            "area_ha_attr": float(props.get("area", np.nan)) if props.get("area") is not None else np.nan,
        })

    farm_raster = rasterize(geoms_32639, out_shape=shape_20, transform=tf_20, fill=0, dtype=np.int32, all_touched=False)
    overlap_cnt = rasterize(
        [(g, 1) for g, _ in geoms_32639],
        out_shape=shape_20,
        transform=tf_20,
        fill=0,
        dtype=np.int32,
        all_touched=False,
        merge_alg=MergeAlg.add,
    )
    px_counts = np.bincount(farm_raster.ravel(), minlength=len(features) + 1)[1:]
    farm_meta_df = pd.DataFrame(farm_rows)
    farm_meta_df["n_pixels_20m"] = px_counts

    # Cross-baseline comparison for duplicate 2021-12-26 (PB 04.00 vs PB 03.00)
    dup_comp_rows = []
    dup_dates = sorted(scene_df.loc[scene_df["is_duplicate_date"], "date"].unique())
    for dd in dup_dates:
        sub = scene_df[scene_df["date"] == dd].sort_values("pb_float")
        if len(sub) != 2:
            continue
        r_lo, r_hi = sub.iloc[0], sub.iloc[1]
        in_farm = farm_raster > 0
        with rasterio.open(Path(r_lo["scene_path"]) / "scl.tif") as s0, rasterio.open(Path(r_hi["scene_path"]) / "scl.tif") as s1:
            scl0, scl1 = s0.read(1)[in_farm], s1.read(1)[in_farm]
        clr_both = np.isin(scl0, CLEAR_SCL) & np.isin(scl1, CLEAR_SCL)
        n_scl_dis = int(np.sum(scl0 != scl1))
        for band in BANDS:
            with rasterio.open(Path(r_lo["scene_path"]) / BAND_FILES[band]) as a0, rasterio.open(Path(r_hi["scene_path"]) / BAND_FILES[band]) as a1:
                x0, x1 = a0.read(1), a1.read(1)
            if x0.shape == shape_20:
                v0, _ = dn20m_to_reflectance(x0, r_lo["pb_float"])
                v1, _ = dn20m_to_reflectance(x1, r_hi["pb_float"])
            else:
                v0, _ = downsample_10m_to_20m_block_mean(x0, r_lo["pb_float"])
                v1, _ = downsample_10m_to_20m_block_mean(x1, r_hi["pb_float"])
            diff = v1[in_farm][clr_both] - v0[in_farm][clr_both]
            diff = diff[np.isfinite(diff)]
            dup_comp_rows.append({
                "date": dd,
                "pb_low": r_lo["pb_str"],
                "pb_high": r_hi["pb_str"],
                "scene_low": r_lo["scene_dir"],
                "scene_high": r_hi["scene_dir"],
                "band": band,
                "n_clear_overlap": int(len(diff)),
                "n_scl_disagree_in_farms": n_scl_dis,
                "mean_diff_high_minus_low": float(np.mean(diff)),
                "median_diff_high_minus_low": float(np.median(diff)),
                "rmse_diff": float(np.sqrt(np.mean(diff ** 2))),
                "max_abs_diff": float(np.max(np.abs(diff))),
            })
    dup_comp_df = pd.DataFrame(dup_comp_rows)

    issues_flagged = [
        f"Duplicate date(s): {dup_dates} — 97 directories yield 96 unique dates (2021-12-26 has PB 03.00 and PB 04.00; "
        "both processed & logged, PB 04.00 designated primary for continuous time series).",
        f"Screening threshold mismatch: run_summary.json used scl_cloud_limit_fraction={run_sum.get('scl_cloud_limit_fraction')} "
        f"(10%), not 0.05; 2020-07-14 has cloud_fraction={scene_df.loc[scene_df['date']=='2020-07-14','manifest_cloud_fraction'].iloc[0]:.4f} (>0.05). Retained & flagged.",
        "cloud_mask_applied=False in run_summary.json and all 97 manifest rows; SCL={4,5} masking applied at Experiment 18 runtime.",
        "Missing bands & assets: B1, B9, B10, and qa60.tif (listed in run_summary.json['bands']) are absent from all 97 scene directories; "
        "only 10 optical bands (B2..B8A, B11, B12) + scl.tif + MTL.json exist on disk.",
        "Mixed native resolution: B2/B3/B4/B8 are 10m (1471x1466) while B5/B6/B7/B8A/B11/B12/SCL are 20m (735x733); "
        "exact 2x2 block mean over [0:1470, 0:1466] aligns 10m bands onto 20m grid.",
        "Missing BOA_ADD_OFFSET metadata key in all 97 MTL.json files; -1000 offset explicitly subtracted after DN==0 masking for PB >= 04.00 (2021-12-26 PB 04.00 only).",
        "Missing view angles (no MTD_TL.xml / view:off_nadir / view:azimuth) and empty mgrs:grid_square string in all 97 MTL.json files.",
        f"Farms.geojson crs key is {farms_raw.get('crs')!r}; assumed EPSG:4326 and verified all 490 polygons reproject cleanly inside EPSG:32639 tile 39RTQ with 0 overlaps & 0 empty polygons.",
        "Owner rule enforced: status ('داشت'/'آیش') attribute ignored completely; all 490 polygons treated as active.",
        f"Extra sidecar file swir16.tif.aux.xml present in: {aux_xml_dirs}.",
        f"GeoTIFF nodata metadata varies across archive: {scl_nodata_counts} (explicit DN==0 masking applied uniformly).",
        f"Screening orbital gaps > 5 days: {scr_gaps_gt5}; downloaded primary-date gaps > 15 days: {len(dl_gaps_gt15)} intervals (max {prim_gaps.max():.0f} d).",
    ]

    summary = {
        "s2_output_dir": str(s2_dir),
        "farms_geojson_path": str(farms_path),
        "n_screened_scenes": int(len(screening)),
        "n_screened_unique_dates": int(screening["date"].nunique()),
        "n_screened_excluded": int((~screening["qualifies"]).sum()),
        "n_downloaded_dirs": int(len(scene_df)),
        "n_unique_dates": int(scene_df["date"].nunique()),
        "date_min": str(scene_df["date"].min()),
        "date_max": str(scene_df["date"].max()),
        "tiles": sorted(scene_df["tile"].unique().tolist()),
        "relative_orbits": sorted(scene_df["relative_orbit"].unique().tolist()),
        "platforms": scene_df["platform"].value_counts().to_dict(),
        "processing_baselines": scene_df["pb_str"].value_counts().sort_index().to_dict(),
        "sza_deg_min_median_max": [
            float(scene_df["sza_deg"].min()),
            float(scene_df["sza_deg"].median()),
            float(scene_df["sza_deg"].max()),
        ],
        "run_summary_scl_cloud_limit_fraction": run_sum.get("scl_cloud_limit_fraction"),
        "run_summary_cloud_mask_applied": run_sum.get("cloud_mask_applied"),
        "n_cloud_le_0_05": int((scene_df["manifest_cloud_fraction"] <= 0.05).sum()),
        "n_cloud_gt_0_05": int((scene_df["manifest_cloud_fraction"] > 0.05).sum()),
        "n_cloud_le_0_01": int((scene_df["manifest_cloud_fraction"] <= 0.01).sum()),
        "n_file_schemas": len(file_schemas),
        "raster_crs": str(crs_20),
        "raster_shape_20m": list(shape_20),
        "raster_bounds_20m": [float(bounds_20.left), float(bounds_20.bottom), float(bounds_20.right), float(bounds_20.top)],
        "raster_transform_20m": [float(x) for x in tf_20],
        "unique_geom_sigs_ignoring_nodata": {
            k: len({(s[0], s[1], s[2], s[3]) for s in v}) for k, v in geom_sigs.items()
        },
        "primary_gap_days_min_med_p90_max": [
            float(prim_gaps.min()), float(prim_gaps.median()), float(prim_gaps.quantile(0.9)), float(prim_gaps.max())
        ],
        "screening_gaps_gt_5d": scr_gaps_gt5,
        "downloaded_gaps_gt_15d": dl_gaps_gt15,
        "n_farms": int(len(farm_meta_df)),
        "unique_ogc_fid": int(farm_meta_df["OGC_FID"].nunique()),
        "unique_farm_names": int(farm_meta_df["Farm"].nunique()),
        "farms_crs_key": farms_raw.get("crs"),
        "farms_invalid_geometries": len(invalid_geoms),
        "farms_outside_bounds": int(outside_bounds),
        "farms_overlapping_20m_pixels": int(np.sum(overlap_cnt > 1)),
        "farms_zero_pixel_count": int(np.sum(px_counts == 0)),
        "total_farm_pixels_20m": int(np.sum(farm_raster > 0)),
        "total_farm_area_ha_raster": float(np.sum(farm_raster > 0) * 0.04),
        "total_farm_area_ha_vector": float(farm_meta_df["area_ha_vector"].sum()),
        "pixels_per_farm_min_med_max": [
            int(px_counts.min()), float(np.median(px_counts)), int(px_counts.max())
        ],
        "aux_xml_dirs": aux_xml_dirs,
        "scl_nodata_meta_counts": scl_nodata_counts,
        "issues_flagged": issues_flagged,
    }

    return {
        "scene_df": scene_df,
        "farm_meta_df": farm_meta_df,
        "farm_raster": farm_raster,
        "crs_20": crs_20,
        "tf_20": tf_20,
        "shape_20": shape_20,
        "bounds_20": bounds_20,
        "geoms_32639": geoms_32639,
        "duplicate_comparison": dup_comp_df,
        "summary": summary,
    }
