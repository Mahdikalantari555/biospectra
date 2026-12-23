"""Acquire regional Sentinel-2 L2A windows for SMAPVEX16 (Experiment 16).

Sentinel-2 search, signing, ROI clipping and GeoTIFF download are delegated to
the local GeoDataEngine library (SentinelPlanetaryComputerFetcher).  The raw
per-tile downloads are then mosaicked, resampled onto a single common 20 m
grid (EPSG:32614, B11 grid) and written as compressed float32 stacks
(10 reflectance bands + SCL) with a detailed JSON manifest under
experiments/16_smapvex16_leaf_water_index/data/map_windows/.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Configure GDAL remote read robustness before rasterio / GeoDataEngine import.
for _k, _v in {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_TIMEOUT": "90",
    "GDAL_HTTP_CONNECTTIMEOUT": "20",
    "GDAL_HTTP_MAX_RETRY": "5",
    "GDAL_HTTP_RETRY_DELAY": "3",
    "CPL_VSIL_CURL_USE_HEAD": "NO",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
}.items():
    os.environ.setdefault(_k, _v)

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as warp_transform
from rasterio.warp import transform_bounds
from rasterio.windows import Window

# Bandwidth-saving wrapper around GeoDataEngine's Sentinel-2 download:
# 10 m bands (B02/B03/B04/B08) are read from the COG's native 20 m overview
# level so the whole acquisition sits directly on the common 20 m (B11) grid
# and transfers ~4x fewer bytes.  Search, signing, ROI clipping, compression
# and writing remain inside GeoDataEngine's SentinelPlanetaryComputerFetcher.
_R10M_TAGS = ("_B02_10m.tif", "_B03_10m.tif", "_B04_10m.tif", "_B08_10m.tif")
_riorig_open = rasterio.open


def _open_20m_for_10m_assets(path, *args, **kwargs):
    try:
        is10 = isinstance(path, (str, bytes)) and any(t in str(path) for t in _R10M_TAGS)
    except Exception:
        is10 = False
    if is10 and "OVERVIEW_LEVEL" not in kwargs:
        try:
            return _riorig_open(path, *args, OVERVIEW_LEVEL="0", **kwargs)
        except Exception:
            pass
    return _riorig_open(path, *args, **kwargs)


rasterio.open = _open_20m_for_10m_assets

GEODATAENGINE_SRC_DEFAULT = "/home/mahdi/RS/Projects/GeoDataEngine/src"
BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
INTERNAL_NAME = {
    "B2": "blue", "B3": "green", "B4": "red", "B5": "rededge05",
    "B6": "rededge06", "B7": "rededge07", "B8": "nir08", "B8A": "nir08a",
    "B11": "swir16", "B12": "swir22", "SCL": "scl",
}
INTERNAL_BAND_KEYS = ["blue", "green", "red", "rededge05", "rededge06",
                      "rededge07", "nir08", "nir08a", "swir16", "swir22", "scl"]
GRID_CRS = "EPSG:32614"
RES = 20.0
PAD_M = 2500.0
BAD_SITES = {"105r-4", "202r-3", "202r-4"}
TILES = ("14UNA", "14UNV")


def load_clean_samples(path: Path) -> tuple[pd.DataFrame, dict]:
    """Reproduce the Experiment 16 clean sample set (n=57 unique samples)."""
    raw = pd.read_csv(path)
    n_raw = len(raw)
    for col in ("latitude", "longitude", "PWC_AREA_kg_m2", "delta_days", "scl_class"):
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw["ground_date"] = pd.to_datetime(raw["ground_date"], errors="coerce").dt.date.astype("string")
    df = raw.copy()
    if "PLANT_TYPE" in df.columns:
        df = df[df["PLANT_TYPE"].astype(str).str.strip().str.lower().isin(["leaves", "leaf"])]
    df = df[~df["SITE_ID"].astype(str).str.strip().isin(BAD_SITES)]
    stage = pd.to_numeric(df["GROWTH_STAGE"], errors="coerce")
    canola = df["CROP"].astype(str).str.contains("canola", case=False, na=False)
    df = df[~(canola & stage.between(60, 69))]
    df = df[np.isfinite(df["PWC_AREA_kg_m2"]) & (df["PWC_AREA_kg_m2"] > 0)]
    df = df[pd.to_numeric(df["delta_days"], errors="coerce").abs().le(2)]
    df = df[pd.to_numeric(df["scl_class"], errors="coerce").isin([4, 5])]
    vals = df[list(BANDS)].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    ok = np.isfinite(vals).all(axis=1) & ((vals >= -0.05) & (vals <= 1.2)).all(axis=1)
    df = df[ok].copy()
    df = df.dropna(subset=["sample_id", "ground_date", "latitude", "longitude"])
    df = df.drop_duplicates(["sample_id", "ground_date"]).reset_index(drop=True)
    cols = [
        "sample_id", "SITE_ID", "CROP", "ground_date", "GROWTH_STAGE",
        "PWC_AREA_kg_m2", "latitude", "longitude", "pc_scene_id",
        "pc_processing_baseline", "delta_days", "scl_class",
    ]
    clean = df[cols].copy()
    audit = {
        "input_csv": str(path),
        "rows_raw": int(n_raw),
        "rows_clean_unique": int(len(clean)),
        "n_unique_sample_ids": int(clean["sample_id"].nunique()),
        "exclusions": [
            "drop SITE_ID in {105r-4, 202r-3, 202r-4}",
            "drop Canola with GROWTH_STAGE 60-69",
            "target PWC_AREA_kg_m2 > 0",
            "SCL class in {4,5}",
            "abs(delta_days) <= 2",
            "finite reflectance in [-0.05, 1.2] for all 10 bands",
            "deduplicate (sample_id, ground_date) keeping first row",
        ],
    }
    return clean, audit


def make_grid(clean: pd.DataFrame, pad_m: float = PAD_M) -> dict:
    xs, ys = warp_transform("EPSG:4326", GRID_CRS, clean["longitude"].tolist(), clean["latitude"].tolist())
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    xmin, xmax = xs.min() - pad_m, xs.max() + pad_m
    ymin, ymax = ys.min() - pad_m, ys.max() + pad_m
    left = math.floor(xmin / RES) * RES
    right = math.ceil(xmax / RES) * RES
    bottom = math.floor(ymin / RES) * RES
    top = math.ceil(ymax / RES) * RES
    width = int(round((right - left) / RES))
    height = int(round((top - bottom) / RES))
    transform = Affine(RES, 0.0, left, 0.0, -RES, top)
    bbox_ll = transform_bounds(GRID_CRS, "EPSG:4326", left, bottom, right, top)
    return {
        "crs": GRID_CRS, "resolution_m": RES,
        "transform": list(transform)[:6], "width": width, "height": height,
        "bbox_utm": [left, bottom, right, top],
        "bbox_lonlat": list(bbox_ll), "pad_m": pad_m,
        "sample_utm_bounds": [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())],
    }


def scene_date_token(scene_id: str) -> str:
    return str(scene_id).split("_")[2][:8]


def tile_from_scene_id(scene_id: str) -> str:
    m = re.search(r"_T(\d{2}[A-Z]{3})_", str(scene_id))
    return m.group(1) if m else ""


def scaling_for_baseline(pb_str: str) -> dict:
    """Sentinel-2 L2A BOA conversion rule; PC STAC raster:bands absent."""
    pb = float(str(pb_str))
    if pb >= 4.0:
        return {"scale": 1e-4, "offset": -0.1,
                "source": "baseline_rule_fallback_raster_bands_missing",
                "warning": "raster:bands absent; applied PB>=04.00 (DN/10000 - 0.1)"}
    return {"scale": 1e-4, "offset": 0.0,
            "source": "baseline_rule_fallback_raster_bands_missing",
            "warning": "raster:bands absent; applied DN/10000 rule (PB<04.00 no offset)"}


def import_geodataengine(src_path: str):
    if src_path not in sys.path:
        sys.path.insert(0, src_path)
    from data_engine.io.compression import CompressionSettings
    from data_engine.io.planetary_computer_fetcher import SentinelPlanetaryComputerFetcher
    return SentinelPlanetaryComputerFetcher, CompressionSettings


def shapely_utm_to_wgs84(geom, src_crs=GRID_CRS):
    from pyproj import Transformer
    from shapely.ops import transform as shp_transform
    tr = Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True)
    return shp_transform(lambda x, y, z=None: tr.transform(x, y), geom)


def resolve_scenes_and_rois(fetcher, clean: pd.DataFrame, grid: dict,
                            dates_filter: list[str] | None, tiles_filter: list[str] | None):
    """Select STAC items via GeoDataEngine search; build disjoint per-tile ROIs."""
    from shapely.geometry import box

    expected: dict[str, dict[str, set[str]]] = {}
    for _, r in clean.iterrows():
        d = scene_date_token(r["pc_scene_id"])
        t = tile_from_scene_id(r["pc_scene_id"])
        expected.setdefault(d, {}).setdefault(t, set()).add(str(r["pc_scene_id"]))
    all_dates = sorted(expected)
    if dates_filter:
        all_dates = [d for d in all_dates if d in dates_filter]
    full_roi_ll = box(*grid["bbox_lonlat"])
    resolved = []
    searches = []
    for ymd in all_dates:
        dt = datetime.strptime(ymd, "%Y%m%d")
        dt_str = dt.date().isoformat()
        # GeoDataEngine search
        found = fetcher.search_scenes(full_roi_ll, (dt_str, dt_str))
        # STAC items with full properties (processing baseline, proj bbox) from the same client
        stac_items = fetcher._search_scenes_by_bbox(
            list(full_roi_ll.bounds), dt, dt + timedelta(days=1) - timedelta(seconds=1), 0.0)
        item_by_id = {it.id: it for it in stac_items}
        cands = []
        for rec in found:
            it = item_by_id.get(rec["id"])
            if it is None:
                continue
            tile = it.properties.get("s2:mgrs_tile") or tile_from_scene_id(it.id)
            if tile not in TILES:
                continue
            if tiles_filter and tile not in tiles_filter:
                continue
            cands.append(it)
        chosen = []
        for tile in TILES:
            if tiles_filter and tile not in tiles_filter:
                continue
            pool = [it for it in cands if (it.properties.get("s2:mgrs_tile") or tile_from_scene_id(it.id)) == tile]
            desired = expected.get(ymd, {}).get(tile, set())
            pool.sort(key=lambda it: (
                0 if it.id in desired else 1,
                float(it.properties.get("eo:cloud_cover", 100.0)),
                str(it.datetime),
            ))
            if pool:
                it = pool[0]
                chosen.append({
                    "item": it, "tile": tile, "scene_id": it.id,
                    "datetime": it.datetime.isoformat() if it.datetime else None,
                    "cloud_cover": it.properties.get("eo:cloud_cover"),
                    "processing_baseline": str(it.properties.get("s2:processing_baseline")),
                    "platform": it.properties.get("platform"),
                    "matched_cached_scene_id": bool(it.id in desired),
                    "n_alternatives": max(0, len(pool) - 1),
                    "proj_bbox": (it.assets["B11"].extra_fields.get("proj:bbox")
                                  if "B11" in it.assets else None),
                    "asset_keys_present": sorted(it.assets.keys()),
                })
        chosen.sort(key=lambda c: (c["tile"] != "14UNA",))
        # Disjoint allocation of the tile overlap: south tile keeps up to its top,
        # north tile starts at the south tile's top edge.
        tile_boxes = {}
        for c in chosen:
            pb = c.get("proj_bbox")
            if not pb:
                continue
            x0, y0, x1, y1 = map(float, pb)
            tile_boxes[c["tile"]] = [max(x0, grid["bbox_utm"][0]), max(y0, grid["bbox_utm"][1]),
                                     min(x1, grid["bbox_utm"][2]), min(y1, grid["bbox_utm"][3])]
        boundary = None
        if len(tile_boxes) >= 2:
            # south tile = one with the lower top edge (in a north-up tile pair)
            south = min(tile_boxes, key=lambda t: tile_boxes[t][3])
            north = max(tile_boxes, key=lambda t: tile_boxes[t][3])
            boundary = tile_boxes[south][3]
        for c in chosen:
            tb = tile_boxes.get(c["tile"])
            if tb is None:
                tb = list(grid["bbox_utm"])
            bx = list(tb)
            if boundary is not None and len(tile_boxes) >= 2:
                south = min(tile_boxes, key=lambda t: tile_boxes[t][3])
                if c["tile"] == south:
                    bx[3] = min(bx[3], boundary)
                else:
                    bx[1] = max(bx[1], boundary)
            if bx[2] <= bx[0] or bx[3] <= bx[1]:
                continue
            roi_utm = box(*bx)
            roi_ll = shapely_utm_to_wgs84(roi_utm)
            c["roi_utm_bbox"] = bx
            c["roi_ll"] = roi_ll
            c["roi_bbox_ll"] = list(roi_ll.bounds)
        chosen = [c for c in chosen if "roi_ll" in c]
        if not chosen:
            resolved.append({"date": ymd, "status": "no_items", "items": [],
                             "available_ids": [r["id"] for r in found]})
        else:
            resolved.append({"date": ymd, "status": "resolved", "items": chosen})
        searches.append({
            "date": ymd, "n_items_found": len(found),
            "chosen": [c["scene_id"] for c in chosen],
            "all_found": [{"id": r["id"], "cloud_cover": r["cloud_cover"], "datetime": str(r["datetime"])} for r in found],
        })
    return resolved, searches


def download_tile(fetcher, CompressionSettings, item, tile_roi_ll, out_root: Path,
                  ymd: str, tile: str, workers: int) -> dict:
    """Download one tile/date with GeoDataEngine and verify band files.

    Existing complete band files in the target directory are reused, and only
    missing bands are retried via GeoDataEngine's download_and_clip_bands.
    """
    t0 = time.time()
    dt_str = datetime.strptime(ymd, "%Y%m%d").date().isoformat()
    base = out_root / ymd / tile
    base.mkdir(parents=True, exist_ok=True)
    scene_dir = base / f"sentinel_{ymd}"
    info = {
        "date_token": ymd, "tile": tile, "scene_id": item.id,
        "roi_bbox_ll": list(tile_roi_ll.bounds),
        "download_dir": str(scene_dir), "status": "unknown",
        "errors": [], "warnings": [], "download_runtime_s": None,
        "missing_bands": [], "files": {}, "retries": [],
    }

    def missing_names():
        return [nm for nm in INTERNAL_BAND_KEYS if not (scene_dir / f"{nm}.tif").is_file()]

    missing = missing_names()
    if missing == []:
        info["warnings"].append("all band files already present; reused existing GeoDataEngine download")
    elif len(missing) == len(INTERNAL_BAND_KEYS):
        # Fresh scene: use GeoDataEngine fetch_scenes for the full band set
        f = type(fetcher)(bands=INTERNAL_BAND_KEYS, max_cloud_cover=100.0, download_workers=workers)
        try:
            f.fetch_scenes(tile_roi_ll, (dt_str, dt_str), str(base),
                           resolution=20.0, min_coverage_ratio=0.0,
                           selected_ids=[item.id], output_format="geotiff",
                           compression_profile="default")
        except Exception as exc:
            info["errors"].append(f"fetch_scenes: {type(exc).__name__}: {exc}"[:500])
    else:
        info["warnings"].append(f"partial pre-existing directory; resuming missing bands: {missing}")

    # Retry missing bands (GeoDataEngine download_and_clip_bands), up to 2 rounds
    settings = CompressionSettings.from_options(output_format="geotiff", compression_profile="default")
    for rnd in range(1, 3):
        missing = missing_names()
        if not missing:
            break
        info["retries"].append({"round": rnd, "missing": missing})
        try:
            f2 = type(fetcher)(bands=missing, max_cloud_cover=100.0, download_workers=workers)
            res = f2.download_and_clip_bands(item, list(tile_roi_ll.bounds), scene_dir,
                                             resolution=20.0, min_coverage_ratio=0.0, settings=settings)
            info["retries"][-1]["returned_files"] = sorted(res.keys()) if isinstance(res, dict) else str(type(res))
        except Exception as exc:
            msg = f"retry_round{rnd}: {type(exc).__name__}: {exc}"[:500]
            info["errors"].append(msg)
            info["retries"][-1]["error"] = msg
    # Let GeoDataEngine write MTL metadata if absent
    mtl = scene_dir / "MTL.json"
    if not mtl.is_file():
        try:
            fetcher._create_mtl_metadata(item, scene_dir)
        except Exception as exc:
            info["warnings"].append(f"MTL creation failed: {type(exc).__name__}: {exc}"[:300])
    missing = missing_names()
    info["missing_bands"] = missing
    for nm in INTERNAL_BAND_KEYS:
        p = scene_dir / f"{nm}.tif"
        if p.is_file():
            info["files"][nm] = {"path": str(p), "bytes": p.stat().st_size}
    if mtl.is_file():
        try:
            m = json.loads(mtl.read_text())
            info["mtl_item_id"] = m.get("item_id")
            info["mtl_processing_baseline"] = (m.get("properties") or {}).get("s2:processing_baseline")
            info["mtl_file"] = str(mtl)
        except Exception as exc:
            info["warnings"].append(f"MTL unreadable: {exc}")
    else:
        info["warnings"].append("MTL.json absent (partial GeoDataEngine fetch)")
    info["status"] = "ok" if not missing else "partial"
    info["download_runtime_s"] = round(time.time() - t0, 2)
    return info

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[3]
    default_csv = root / "experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv"
    default_out = root / "experiments/16_smapvex16_leaf_water_index/data/map_windows"
    ap.add_argument("--input", type=Path, default=default_csv)
    ap.add_argument("--out", type=Path, default=default_out)
    ap.add_argument("--dates", nargs="*", default=None,
                    help="optional acquisition date tokens YYYYMMDD subset for testing")
    ap.add_argument("--tiles", nargs="*", default=None,
                    help="optional MGRS tile ids subset (e.g. 14UNA)")
    ap.add_argument("--workers", type=int, default=8,
                    help="GeoDataEngine concurrent band download workers")
    ap.add_argument("--pad-m", type=float, default=PAD_M)
    ap.add_argument("--geodataengine-src", default=GEODATAENGINE_SRC_DEFAULT)
    args = ap.parse_args()
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_root = out_dir / "raw_geodataengine"
    raw_root.mkdir(exist_ok=True)
    t0 = time.time()

    clean, audit = load_clean_samples(args.input)
    if len(clean) != 57:
        raise SystemExit(f"Expected 57 clean unique samples, got {len(clean)}")
    grid = make_grid(clean, args.pad_m)
    clean.to_csv(out_dir / "clean_samples.csv", index=False)
    print(f"clean samples: {len(clean)} unique, grid {grid['height']}x{grid['width']} "
          f"({grid['crs']}, 20 m), bbox_utm={grid['bbox_utm']}", flush=True)

    SentinelFetcher, CompressionSettings = import_geodataengine(args.geodataengine_src)
    fetcher = SentinelFetcher(bands=INTERNAL_BAND_KEYS, max_cloud_cover=100.0,
                              download_workers=args.workers)
    resolved, searches = resolve_scenes_and_rois(fetcher, clean, grid, args.dates, args.tiles)

    manifest = {
        "experiment": "16_smapvex16_leaf_water_index",
        "purpose": "regional Sentinel-2 L2A windows and maps around SMAPVEX16 sample footprint",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "s2_data_source": "GeoDataEngine SentinelPlanetaryComputerFetcher (Planetary Computer STAC)",
        "geodataengine_src": args.geodataengine_src,
        "collection": "sentinel-2-l2a",
        "input_csv": str(args.input),
        "clean_audit": audit,
        "grid": grid,
        "bands": list(BANDS),
        "scl_band": "SCL",
        "scaling_policy": (
            "GeoDataEngine writes clipped native GeoTIFFs with raw Sentinel-2 L2A DN "
            "(uint16; SCL uint8). raster:bands is absent in PC STAC for these products; "
            "applied documented baseline rule: PB<04.00 BOA=DN/10000, PB>=04.00 "
            "BOA=DN/10000-0.1 (BOA_ADD_OFFSET removed). SCL raw classes."
        ),
        "cloud_warning": ("Scene cloud cover is reported per item; 2016-06-30 is heavily "
                          "clouded (85%/58%) and 2016-07-20 partial (26%/63%). Maps mask SCL != 4/5 only."),
        "download_resolution_policy": (
            "GeoDataEngine fetcher downloads all bands clipped to ROI; 10 m bands "
            "(B02/B03/B04/B08) are opened at the COG's native 20 m overview "
            "(OVERVIEW_LEVEL=0) via a rasterio.open wrapper so all bands are "
            "natively 20 m aligned to the B11 grid before stack building."
        ),
        "raw_safe_products_downloaded": False,
        "stac_search": searches,
        "dates": [], "errors": [], "runtime_s": None,
    }

    any_failed = False
    for entry in resolved:
        ymd = entry["date"]
        date_label = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
        date_start = time.time()
        print(f"== date {ymd}: {entry['status']}", flush=True)
        date_meta = {
            "date": date_label, "date_token": ymd, "status": "unknown",
            "items": [], "downloads": [], "errors": [], "warnings": [],
            "grid": grid, "bands": list(BANDS) + ["SCL"],
        }
        H, W = grid["height"], grid["width"]
        nband = len(BANDS) + 1
        if entry["status"] != "resolved":
            date_meta.update({"status": "failed",
                              "errors": [f"no STAC items for date: {entry.get('available_ids', [])}"],
                              "runtime_s": round(time.time() - date_start, 2)})
            any_failed = True
            any_failed = True
            manifest["dates"].append(date_meta)
            (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
            continue
        # --- Download with GeoDataEngine per tile ---
        downloads = {}
        for c in entry["items"]:
            dl = download_tile(fetcher, CompressionSettings, c["item"], c["roi_ll"],
                               raw_root, ymd, c["tile"], args.workers)
            downloads[c["tile"]] = dl
            date_meta["downloads"].append({
                "tile": c["tile"], "scene_id": c["scene_id"], "status": dl["status"],
                "download_runtime_s": dl["download_runtime_s"],
                "missing_bands": dl["missing_bands"], "errors": dl["errors"],
                "warnings": dl["warnings"],
                "files": {k: v["bytes"] for k, v in dl["files"].items()},
            })
            date_meta["errors"].extend([{"stage": "download", "tile": c["tile"], "error": e} for e in dl["errors"]])
            date_meta["warnings"].extend(dl["warnings"])
            print(f"   download {c['tile']} {c['scene_id']}: {dl['status']} "
                  f"({dl['download_runtime_s']}s, missing={dl['missing_bands']})", flush=True)

        # --- Build common 20 m stack from local GeoDataEngine files ---
        stack = np.full((nband, H, W), np.nan, dtype=np.float32)
        filled = np.zeros((H, W), dtype=bool)
        tile_stats = []
        for c in entry["items"]:
            dl = downloads.get(c["tile"], {})
            scene_dir = Path(dl.get("download_dir", ""))
            pb = str(c.get("processing_baseline"))
            scaling = scaling_for_baseline(pb) if pb not in ("None", "") else None
            item_meta = {
                "scene_id": c["scene_id"], "tile": c["tile"], "datetime": c["datetime"],
                "cloud_cover": c["cloud_cover"], "processing_baseline": pb,
                "platform": c["platform"], "matched_cached_scene_id": c["matched_cached_scene_id"],
                "n_alternatives": c["n_alternatives"],
                "scaling_policy": scaling,
                "roi_utm_bbox": c.get("roi_utm_bbox"),
                "roi_bbox_lonlat": list(c["roi_bbox_ll"]),
                "download_dir": str(scene_dir),
                "mtl_processing_baseline": dl.get("mtl_processing_baseline"),
                "mtl_item_id": dl.get("mtl_item_id"),
            }
            date_meta["items"].append(item_meta)
            if scaling and scaling.get("warning"):
                date_meta["warnings"].append(f"{c['scene_id']}: {scaling['warning']}")
            missing_files = [INTERNAL_NAME[b] for b in list(BANDS) + ["SCL"]
                             if not (scene_dir / f"{INTERNAL_NAME[b]}.tif").is_file()]
            if missing_files:
                date_meta["errors"].append({"stage": "local_read", "tile": c["tile"],
                                            "scene_id": c["scene_id"],
                                            "error": f"missing band files: {missing_files}"})
                continue
            if scaling is None:
                date_meta["errors"].append({"stage": "scaling", "tile": c["tile"],
                                            "scene_id": c["scene_id"],
                                            "error": "missing processing baseline"})
                continue
            # warp each band to common grid
            t_tile = time.time()
            tile_stack = np.full((nband, H, W), np.nan, dtype=np.float32)
            band_errors = []
            for bi, b in enumerate(list(BANDS) + ["SCL"]):
                scl = (b == "SCL")
                path = scene_dir / f"{INTERNAL_NAME[b]}.tif"
                try:
                    with rasterio.open(path) as src:
                        src_nodata = float(src.nodata) if src.nodata is not None else (
                            0.0 if src.dtypes[0].startswith("uint") else None)
                        # destination window covering source bounds
                        bb = src.bounds
                        left, top = grid["bbox_utm"][0], grid["bbox_utm"][3]
                        dc0 = max(0, int(math.floor((bb[0] - left) / RES)) - 1)
                        dc1 = min(W, int(math.ceil((bb[2] - left) / RES)) + 1)
                        dr0 = max(0, int(math.floor((top - bb[3]) / RES)) - 1)
                        dr1 = min(H, int(math.ceil((top - bb[1]) / RES)) + 1)
                        if dc1 <= dc0 or dr1 <= dr0:
                            raise ValueError("source does not intersect common grid")
                        transform = Affine(*grid["transform"])
                        with WarpedVRT(
                            src, crs=grid["crs"], transform=transform,
                            width=W, height=H,
                            resampling=Resampling.nearest if scl else Resampling.average,
                            dtype="float32", src_nodata=src_nodata, dst_nodata=np.nan,
                        ) as vrt:
                            raw = vrt.read(1, window=Window(dc0, dr0, dc1 - dc0, dr1 - dr0))
                        arr = np.asarray(raw, dtype=np.float32)
                        if scl:
                            arr[arr == 0] = np.nan
                        else:
                            if np.issubdtype(np.dtype(src.dtypes[0]), np.integer):
                                bad = ~np.isfinite(arr) | (arr == (src_nodata if src_nodata is not None else 0.0))
                                arr = arr * np.float32(scaling["scale"]) + np.float32(scaling["offset"])
                                arr[bad | ~np.isfinite(arr)] = np.nan
                            else:
                                # floating GeoTIFF: assume already reflectance if values ~<=2, else DN
                                finite = arr[np.isfinite(arr)]
                                if finite.size and np.nanmax(np.abs(finite)) > 2.0:
                                    arr = arr * np.float32(scaling["scale"]) + np.float32(scaling["offset"])
                                arr[~np.isfinite(arr)] = np.nan
                        tile_stack[bi, dr0:dr1, dc0:dc1] = arr
                except Exception as exc:
                    band_errors.append(f"{b}: {type(exc).__name__}: {exc}"[:300])
            refl_ok = np.isfinite(tile_stack[:10]).all(axis=0)
            scl_ok = np.isfinite(tile_stack[10])
            tile_valid = refl_ok & scl_ok
            # If some bands failed but others valid, discard whole tile to avoid mixing
            if band_errors:
                date_meta["errors"].extend([{"stage": "local_read", "tile": c["tile"],
                                             "scene_id": c["scene_id"], "error": e} for e in band_errors])
                tile_stats.append({"tile": c["tile"], "scene_id": c["scene_id"],
                                   "status": "read_errors", "errors": band_errors})
                continue
            overlap_px = int((tile_valid & filled).sum())
            new_mask = tile_valid & ~filled
            for bi in range(nband):
                des = stack[bi]
                des[new_mask] = tile_stack[bi][new_mask]
            filled |= tile_valid
            tile_scl_clear = None
            if tile_valid.any():
                tile_scl_clear = float(np.isin(tile_stack[10][tile_valid], [4.0, 5.0]).mean())
            tile_stats.append({
                "tile": c["tile"], "scene_id": c["scene_id"], "status": "ok",
                "coverage_pixels": int(tile_valid.sum()),
                "coverage_fraction": float(tile_valid.mean()),
                "new_pixels": int(new_mask.sum()), "overlap_pixels": overlap_px,
                "scl_clear_fraction_covered": tile_scl_clear,
                "local_read_runtime_s": round(time.time() - t_tile, 2),
            })

        n_total = H * W
        covered = filled
        n_cov = int(covered.sum())
        valid_reflectance = covered & np.isfinite(stack[:10]).all(axis=0)
        clear = valid_reflectance & np.isin(stack[10], [4.0, 5.0])
        band_stats = {}
        for bi, b in enumerate(BANDS):
            arr = stack[bi][valid_reflectance]
            if arr.size:
                band_stats[b] = {
                    "min": float(np.nanmin(arr)), "max": float(np.nanmax(arr)),
                    "mean": float(np.nanmean(arr)),
                    "mean_clear": float(np.nanmean(stack[bi][clear])) if clear.any() else None,
                }
        scl_hist = {}
        if covered.any():
            vals, cnt = np.unique(stack[10][covered], return_counts=True)
            scl_hist = {str(int(v)): int(cnt_) for v, cnt_ in zip(vals, cnt)}
        date_meta.update({
            "status": "ok" if (n_cov > 0 and valid_reflectance.any()) else "failed",
            "shape": [H, W], "coverage_pixels": n_cov,
            "coverage_fraction": n_cov / n_total,
            "valid_reflectance_pixels": int(valid_reflectance.sum()),
            "valid_reflectance_fraction": int(valid_reflectance.sum()) / n_total,
            "scl_clear_pixels": int(clear.sum()),
            "scl_clear_fraction_of_scene": int(clear.sum()) / n_total,
            "scl_clear_fraction_of_covered": (int(clear.sum()) / n_cov) if n_cov else None,
            "scl_clear_fraction_of_valid_reflectance": (int(clear.sum()) / int(valid_reflectance.sum()))
            if valid_reflectance.any() else None,
            "scl_histogram_covered": scl_hist,
            "band_stats_over_covered": band_stats,
            "tile_stats": tile_stats,
        })
        if n_cov == 0 or not valid_reflectance.any():
            date_meta["status"] = "failed"
            date_meta["errors"].append("no valid pixels acquired")
            date_meta["runtime_s"] = round(time.time() - date_start, 2)
            any_failed = True
            any_failed = True
            manifest["dates"].append(date_meta)
            (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
            continue
        stack_path = out_dir / f"smapvex16_s2_stack_{ymd}.tif"
        out_arr = np.where(np.isfinite(stack), stack, -9999.0).astype(np.float32)
        profile = {
            "driver": "GTiff", "height": H, "width": W, "count": nband,
            "dtype": "float32", "crs": grid["crs"],
            "transform": Affine(*grid["transform"]),
            "nodata": -9999.0, "compress": "deflate", "predictor": 2,
            "tiled": True, "blockxsize": 256, "blockysize": 256, "BIGTIFF": "IF_SAFER",
        }
        with rasterio.open(stack_path, "w", **profile) as dst:
            dst.write(out_arr)
            for bi, b in enumerate(list(BANDS) + ["SCL"], 1):
                dst.set_band_description(bi, b)
            dst.update_tags(
                SMAPVEX16_MAP="1", acquisition_date=ymd,
                scenes=";".join(i["scene_id"] for i in date_meta["items"]),
                processing_baselines=";".join(sorted({i["processing_baseline"] for i in date_meta["items"]})),
                scaling_policy="Sentinel-2 L2A BOA reflectance; PB<04 DN*1e-4, PB>=04 DN*1e-4-0.1; SCL raw",
                nodata_value="-9999",
                source="GeoDataEngine SentinelPlanetaryComputerFetcher (Planetary Computer)",
                unvalidated="Regional map outside SMAPVEX16 sample points is exploratory extrapolation",
            )
        date_meta["stack_path"] = str(stack_path)
        date_meta["stack_size_bytes"] = stack_path.stat().st_size
        date_meta["band_order"] = list(BANDS) + ["SCL"]
        date_meta["runtime_s"] = round(time.time() - date_start, 2)
        date_meta["status"] = "ok"
        if any(d.get("status") != "ok" for d in date_meta["downloads"]) or any(
                t.get("status") != "ok" for t in date_meta["tile_stats"]):
            date_meta["warnings"].append("some tile downloads/reads were partial or failed")
            any_failed = True
        print(f"   ok shape={date_meta['shape']} coverage={date_meta['coverage_fraction']:.3f} "
              f"scl_clear_of_covered={date_meta['scl_clear_fraction_of_covered']:.3f} "
              f"stack={date_meta['stack_size_bytes']/1e6:.1f} MB", flush=True)
        manifest["dates"].append(date_meta)
        manifest["runtime_s"] = round(time.time() - t0, 2)
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))

    manifest["runtime_s"] = round(time.time() - t0, 2)
    manifest["n_dates_ok"] = sum(1 for d in manifest["dates"] if d["status"] == "ok")
    manifest["n_dates_failed"] = sum(1 for d in manifest["dates"] if d["status"] != "ok")
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(json.dumps({
        "n_dates": len(manifest["dates"]), "n_dates_ok": manifest["n_dates_ok"],
        "n_dates_failed": manifest["n_dates_failed"],
        "runtime_s": manifest["runtime_s"], "out_dir": str(out_dir),
    }, indent=2), flush=True)
    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
