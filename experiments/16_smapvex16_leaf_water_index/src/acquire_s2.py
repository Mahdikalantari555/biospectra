"""Fetch Sentinel-2 L2A chips for SMAPVEX16 dates via GeoDataEngine (point or buffered window)."""
from __future__ import annotations
import argparse, json, math, re, threading, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd

BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
# GeoDataEngine internal band names -> Science band names (matches SENTINEL_BAND_MAPPING).
GDE_BAND_NAMES = {"B2": "blue", "B3": "green", "B4": "red", "B5": "rededge05",
                  "B6": "rededge06", "B7": "rededge07", "B8": "nir08",
                  "B8A": "nir08a", "B11": "swir16", "B12": "swir22"}
GDE_FETCH_BANDS = list(GDE_BAND_NAMES.values()) + ["scl"]
GEODATAENGINE_SRC = "/home/mahdi/RS/Projects/GeoDataEngine/src"
BAD_IDS = {"105r-4", "202r-3", "202r-4"}
REFL_MIN, REFL_MAX = -0.05, 1.2
NODATA = -9999.0
# Extra margin (in 20 m pixels) around buffered chips when defining a scene fetch ROI.
SCENE_ROI_MARGIN_PX = 40


def find_col(df, names):
    """Case-insensitive column lookup; returns None if not found."""
    lut = {str(c).strip().lower(): c for c in df.columns}
    for n in names:
        if n.lower() in lut:
            return lut[n.lower()]
    return None


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--date-col", required=True)
    p.add_argument("--id-col", required=True)
    p.add_argument("--lat-col", required=True)
    p.add_argument("--lon-col", required=True)
    p.add_argument("--target-col", default="PLANT_WATER_CONTENT_AREA")
    p.add_argument("--date-window", type=int, default=2)
    p.add_argument("--bbox-pad", type=float, default=.0004)
    p.add_argument("--buffer-px", type=int, default=0,
                   help="Window radius in native B11 20 m pixels; 0 = 1x1 point chip, r>0 = (2r+1)x(2r+1)")
    return p.parse_args(argv)


def prepare_samples(df, date_col, id_col, lat_col, lon_col, target_col):
    """Apply campaign exclusions and normalise the input table (no network)."""
    required = [date_col, id_col, lat_col, lon_col, target_col]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    n_raw = len(df)
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce", utc=True)
    df[lat_col] = pd.to_numeric(df[lat_col], errors="coerce")
    df[lon_col] = pd.to_numeric(df[lon_col], errors="coerce")
    df[target_col] = pd.to_numeric(df[target_col], errors="coerce")
    df = df.dropna(subset=required).copy()
    # Campaign-level exclusions (same as the analysis stage before querying STAC).
    plant_col = find_col(df, ("PLANT_TYPE", "plant_type", "plant_typ"))
    if plant_col:
        df = df[df[plant_col].astype(str).str.strip().str.lower().isin(["leaves", "leaf"])].copy()
    df = df[~df[id_col].astype(str).str.strip().isin(BAD_IDS)].copy()
    crop_col = find_col(df, ("CROP", "crop", "crop_type", "species"))
    bbch_col = find_col(df, ("BBCH", "bbch", "growth_stage", "growthstage"))
    if crop_col and bbch_col:
        crop_mask = df[crop_col].astype(str).str.contains("canola", case=False, na=False)
        bbch = pd.to_numeric(df[bbch_col], errors="coerce")
        df = df[~(crop_mask & bbch.between(60, 69))].copy()
    # Deduplicate same sample/date rows (e.g. overlapping UTM tiles), matching run_experiment.
    before = len(df)
    df = df.drop_duplicates([id_col, date_col]).copy()
    return df, {"n_input_rows_raw": n_raw, "n_deduplicated_rows": before - len(df),
                "crop_col": crop_col, "bbch_col": bbch_col, "plant_col": plant_col}


def clip_window(row, col, buffer_px, height, width):
    """Return a rasterio Window of size (2r+1)x(2r+1) centred on (row,col), clipped to bounds."""
    from rasterio.windows import Window
    r = int(buffer_px)
    if r < 0:
        raise ValueError("buffer_px must be >= 0")
    # Intersect the centred [row-r, row+r] x [col-r, col+r] window with raster bounds.
    row0 = max(0, int(row) - r)
    row1 = min(int(height) - 1, int(row) + r)
    col0 = max(0, int(col) - r)
    col1 = min(int(width) - 1, int(col) + r)
    row_off, col_off = row0, col0
    win_h = row1 - row0 + 1
    win_w = col1 - col0 + 1
    return Window(col_off, row_off, win_w, win_h)


def resolve_scale_offset(raster_meta, src, raw):
    """Apply asset raster:bands scale/offset with the legacy 1e-4 fallback when unscaled."""
    meta = raster_meta or {}
    src_scales = getattr(src, "scales", None) or ()
    src_offsets = getattr(src, "offsets", None) or ()
    scale = float(meta.get("scale", src_scales[0] if src_scales else 1.0))
    offset = float(meta.get("offset", src_offsets[0] if src_offsets else 0.0))
    if scale == 1.0 and np.isfinite(raw).any() and np.nanmax(raw) > 2:
        scale = 0.0001
    return scale, offset


def scaling_for_baseline(processing_baseline):
    """Sentinel-2 L2A DN -> reflectance scaling.

    GeoDataEngine writes raw DN. Baseline < 04.00 has no BOA offset
    (reflectance = DN / 10000); baseline >= 04.00 uses BOA_ADD_OFFSET = -1000
    (reflectance = DN / 10000 - 0.1, equivalently the STAC raster:bands offset -0.1).
    """
    try:
        pb = float(str(processing_baseline).strip())
    except (TypeError, ValueError):
        pb = 0.0
    offset = -0.1 if pb >= 4.0 else 0.0
    return 0.0001, offset


def read_patch(source_href, ref, win, raster_meta, resampling=None):
    """Read a scaled reflectance patch on the reference grid using WarpedVRT."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    resampling = Resampling.average if resampling is None else resampling
    with rasterio.open(source_href) as src:
        nodata = src.nodata
        with WarpedVRT(src, crs=ref.crs, transform=ref.transform,
                       width=ref.width, height=ref.height,
                       resampling=resampling) as vrt:
            raw = vrt.read(1, window=win).astype("float64")
        scale, offset = resolve_scale_offset(raster_meta, src, raw)
    arr = raw * scale + offset
    if nodata is not None:
        arr = np.where(raw == nodata, np.nan, arr)
    arr[~np.isfinite(arr) | (arr < REFL_MIN) | (arr > REFL_MAX)] = np.nan
    return arr.astype("float64"), {"scale": scale, "offset": offset}


def summarize_patch(arr):
    """Return (median, population sd, n_valid) over finite pixels of a 2-D patch."""
    valid = np.asarray(arr, dtype="float64")
    valid = valid[np.isfinite(valid)]
    n = int(valid.size)
    if n == 0:
        return float("nan"), float("nan"), 0
    return float(np.median(valid)), float(np.std(valid)), n


def chip_profile(ref, win, count=len(BANDS)):
    """Minimal GeoTIFF profile for a chip window on the reference grid."""
    from rasterio.windows import transform as window_transform
    return {"driver": "GTiff", "height": int(win.height), "width": int(win.width),
            "count": int(count), "dtype": "float32", "crs": ref.crs,
            "transform": window_transform(win, ref.transform),
            "compress": "deflate", "nodata": NODATA}


def write_chip(path, arrays, profile, bands=BANDS):
    """Write a (nbands, h, w) float32 chip with band descriptions."""
    import rasterio
    arr = np.asarray(arrays, dtype="float32")
    arr = np.where(np.isfinite(arr), arr, NODATA)
    profile = dict(profile)
    profile.update(driver="GTiff", height=int(arr.shape[1]), width=int(arr.shape[2]),
                   count=int(arr.shape[0]), dtype="float32",
                   compress=profile.get("compress", "deflate"), nodata=NODATA)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr)
        for bi, b in enumerate(bands, 1):
            dst.set_band_description(bi, b)


def slice_chip_local(band_files, scl_file, lat, lon, buffer_px, scale, offset, out_path):
    """Read a buffered chip from locally clipped GeoDataEngine band GeoTIFFs.

    ``band_files`` maps B2..B12 to raw-DN local GeoTIFFs; B11 (20 m) defines the
    reference chip grid. Returns a dict with ok/reason and chip metadata.
    """
    import rasterio
    from rasterio.warp import transform as transform_xy
    from rasterio.windows import Window
    with rasterio.open(band_files["B11"]) as ref:
        xs, ys = transform_xy("EPSG:4326", ref.crs, [lon], [lat])
        row, col = ref.index(xs[0], ys[0])
        if not (0 <= row < ref.height and 0 <= col < ref.width):
            return {"ok": False, "reason": "outside_raster"}
        with rasterio.open(scl_file) as ss:
            sx, sy = transform_xy("EPSG:4326", ss.crs, [lon], [lat])
            sr, sc = ss.index(sx[0], sy[0])
            if not (0 <= sr < ss.height and 0 <= sc < ss.width):
                return {"ok": False, "reason": "scl_outside_raster"}
            scl = int(ss.read(1, window=Window(sc, sr, 1, 1))[0, 0])
        if scl not in (4, 5):
            return {"ok": False, "reason": f"scl_{scl}"}
        win = clip_window(row, col, buffer_px, ref.height, ref.width)
        center_in_chip_row = int(row) - int(win.row_off)
        center_in_chip_col = int(col) - int(win.col_off)
        patches, scaling = [], {}
        for band in BANDS:
            arr, info = read_patch(str(band_files[band]), ref, win,
                                   {"scale": scale, "offset": offset})
            patches.append(arr)
            scaling[band] = info
        stack = np.stack(patches, axis=0)
        center = stack[:, center_in_chip_row, center_in_chip_col]
        if not np.isfinite(center).all() or not all(REFL_MIN <= v <= REFL_MAX for v in center):
            return {"ok": False, "reason": "invalid_center_reflectance"}
        profile = chip_profile(ref, win)
        write_chip(out_path, stack, profile)
        stats = {}
        for bi, b in enumerate(BANDS):
            med, sd, n = summarize_patch(stack[bi])
            stats[b] = (med, sd, n)
        return {"ok": True, "reason": None, "scl_class": scl,
                "chip_width": int(win.width), "chip_height": int(win.height),
                "center_row": int(row), "center_col": int(col),
                "center_in_chip_row": center_in_chip_row,
                "center_in_chip_col": center_in_chip_col,
                "center": {b: float(v) for b, v in zip(BANDS, center)},
                "stats": stats, "band_scaling": scaling}


def snap_transform(transform):
    """Snap a clipped-window transform to the true native pixel grid.

    GeoDataEngine clips with fractional from_bounds windows but reads integer
    pixel windows, so the reported transform can be offset by <1 pixel. Sentinel-2
    UTM grids start on multiples of the pixel size; floor the x origin and ceil
    the y origin (north-up) to recover the actual first-pixel corner.
    """
    if transform.b != 0 or transform.d != 0:
        return transform
    from affine import Affine
    res = abs(float(transform.a))
    if res <= 0:
        return transform
    # Already aligned within numerical tolerance -> leave untouched.
    if abs(transform.c / res - round(transform.c / res)) < 1e-6 and \
       abs(transform.f / res - round(transform.f / res)) < 1e-6:
        return transform
    x = math.floor(transform.c / res + 1e-6) * res
    y = math.ceil(transform.f / res - 1e-6) * res
    return Affine(res, 0.0, x, 0.0, -res, y)


def _snap_local_transform(path):
    """Correct a local brief-window GeoTIFF transform in place if needed."""
    import rasterio
    with rasterio.open(path, "r+") as ds:
        fixed = snap_transform(ds.transform)
        if not np.allclose(tuple(fixed), tuple(ds.transform), rtol=0.0, atol=1e-6):
            ds.transform = fixed
            return True
    return False


def _chip_definition(buffer_px):
    if int(buffer_px) <= 0:
        return "1 x 1 pixel at native B11 20 m grid; 10 m bands averaged to 20 m with area resampling"
    r = int(buffer_px); size = 2 * r + 1
    return (f"{size} x {size} pixel window (radius {r} px, ~{size * 20} m x {size * 20} m) "
            f"centred on the sample pixel at native B11 20 m grid, clipped to scene bounds; "
            f"10 m bands averaged to 20 m with area resampling")


def _scene_roi_bbox(lats, lons, buffer_px):
    """WGS84 bbox enclosing all buffered sample chips plus a small margin."""
    margin_px = int(buffer_px) + SCENE_ROI_MARGIN_PX
    pad_lat = margin_px * 20.0 / 111320.0
    mean_lat = float(np.mean(lats))
    pad_lon = pad_lat / max(math.cos(math.radians(mean_lat)), 0.1)
    return [float(min(lons) - pad_lon), float(min(lats) - pad_lat),
            float(max(lons) + pad_lon), float(max(lats) + pad_lat)]


def main(argv=None):
    a = parse_args(argv)
    try:
        import rasterio
        from shapely.geometry import Point, box, shape
        import sys
        if GEODATAENGINE_SRC not in sys.path:
            sys.path.insert(0, GEODATAENGINE_SRC)
        from data_engine.io.planetary_computer_fetcher import SentinelPlanetaryComputerFetcher
    except ImportError as e:
        raise SystemExit("Install the raster extra and ensure GeoDataEngine is available") from e

    raw = pd.read_csv(a.input)
    df, prep = prepare_samples(raw, a.date_col, a.id_col, a.lat_col, a.lon_col, a.target_col)
    crop_col, bbch_col = prep["crop_col"], prep["bbch_col"]
    buffer_px = int(a.buffer_px)

    a.out.mkdir(parents=True, exist_ok=True)
    chips = a.out / "chips"
    chips.mkdir(exist_ok=True)
    scenes_root = a.out / "scenes"
    scenes_root.mkdir(exist_ok=True)

    import rasterio
    # Remote-COG friendly GDAL settings; timeouts prevent indefinite hangs on slow links.
    gdal_env = rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                            GDAL_HTTP_TIMEOUT="240", GDAL_HTTP_CONNECTTIMEOUT="20",
                            GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2",
                            CPL_VSIL_CURL_CACHE_SIZE="536870912",
                            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIFF")
    gdal_env.__enter__()
    fetcher_local = threading.local()

    def get_fetcher():
        """One GeoDataEngine fetcher per worker thread (separate STAC client)."""
        f = getattr(fetcher_local, "f", None)
        if f is None:
            f = SentinelPlanetaryComputerFetcher(
                bands=GDE_FETCH_BANDS, max_cloud_cover=100.0, download_workers=4)
            fetcher_local.f = f
        return f

    fetcher = get_fetcher()

    manifest = {"catalog": "Microsoft Planetary Computer STAC",
                "data_source": "GeoDataEngine SentinelPlanetaryComputerFetcher "
                               "(/home/mahdi/RS/Projects/GeoDataEngine)",
                "collection": "sentinel-2-l2a",
                "time_window_days": a.date_window, "buffer_px": buffer_px,
                "chip_size_px": 2 * buffer_px + 1, "chip_definition": _chip_definition(buffer_px),
                "scl_valid_classes": [4, 5], "raw_safe_products_downloaded": False,
                "input_rows_raw": prep["n_input_rows_raw"],
                "deduplicated_rows": prep["n_deduplicated_rows"],
                "bbch_column": bbch_col,
                "reflectance_scaling": {
                    "note": "GeoDataEngine writes raw Sentinel-2 L2A DN; scaling applied in this script",
                    "scale": 0.0001,
                    "offset_rule": "offset = -0.1 if processing_baseline >= 04.00 else 0.0",
                },
                "local_transform_alignment": "GeoDataEngine clipped-window transforms snapped to the "
                                             "native 10/20 m pixel grid when fractional (x floor, y ceil)",
                "scenes": [], "items": [], "scene_errors": [], "skip_counts": {},
                "band_scaling_observed": {}}

    def write_manifest():
        manifest["n_input_samples"] = len(df)
        manifest["n_valid_chips"] = len(manifest["items"])
        manifest["n_unmatched"] = len(df) - len(manifest["items"])
        manifest["scene_ids"] = sorted({sg["scene_id"] for sg in manifest["scenes"]})
        manifest["processing_baselines"] = sorted({str(sg["processing_baseline"]) for sg in manifest["scenes"]})
        (a.out / "acquisition_manifest.json").write_text(json.dumps(manifest, indent=2, default=str))

    def search_with_retry(geom, date_range):
        last = None
        for attempt in range(3):
            try:
                return get_fetcher().search_scenes(geom, date_range)
            except Exception as exc:
                last = exc
                if attempt < 2:
                    time.sleep(min(2 ** (attempt + 1), 8))
        raise last

    def fetch_scene_once(scene_info, idxs):
        scene_id = scene_info["id"]
        scene_date = scene_info["datetime"].date().isoformat()
        lats = [float(df.loc[i, a.lat_col]) for i in idxs]
        lons = [float(df.loc[i, a.lon_col]) for i in idxs]
        bbox = _scene_roi_bbox(lats, lons, buffer_px)
        roi = box(*bbox)
        safe_scene = re.sub(r"[^A-Za-z0-9_.-]+", "_", scene_id)
        scene_out = scenes_root / safe_scene
        scene_out.mkdir(parents=True, exist_ok=True)
        # Reuse a complete previously clipped scene (resume / rerun without re-download).
        existing_dirs = sorted(scene_out.glob("sentinel_*"))
        cached_dir = existing_dirs[-1] if existing_dirs else None
        cached_paths = {}
        if cached_dir is not None:
            cached_paths = {name: cached_dir / f"{name}.tif" for name in GDE_FETCH_BANDS}
        can_reuse = (cached_dir is not None and (cached_dir / "MTL.json").exists()
                     and all(p.exists() and p.stat().st_size > 0 for p in cached_paths.values())
                     and cached_dir / "MTL.json" and (cached_dir / "MTL.json").stat().st_size > 0)
        last = None
        for attempt in range(2):
            try:
                if can_reuse:
                    internal = {name: p for name, p in cached_paths.items()}
                    mtl_path = cached_dir / "MTL.json"
                else:
                    results = get_fetcher().fetch_scenes(roi, (scene_date, scene_date), str(scene_out),
                                                         resolution=20.0, min_coverage_ratio=0.0,
                                                         selected_ids=[scene_id])
                    entry = next((x for x in results if x["scene_id"] == scene_id), None)
                    if entry is None:
                        raise RuntimeError(f"scene {scene_id} not returned by fetch_scenes")
                    internal = entry["band_files"]
                    mtl_path = Path(entry["mtl_file"])
                missing = [b for b, k in GDE_BAND_NAMES.items() if k not in internal]
                if missing or "scl" not in internal:
                    raise RuntimeError(f"missing bands for {scene_id}: {missing}"
                                       f"{' scl' if 'scl' not in internal else ''}")
                # Correct fractional clipped-window transforms to the native pixel grid.
                snapped = []
                for p in list(internal.values()):
                    if _snap_local_transform(p):
                        snapped.append(Path(p).name)
                mtl = json.loads(mtl_path.read_text())
                props = mtl.get("properties", {})
                pb = props.get("s2:processing_baseline", mtl.get("processing_baseline"))
                scale, offset = scaling_for_baseline(pb)
                band_files = {b: Path(internal[k]) for b, k in GDE_BAND_NAMES.items()}
                scene_meta = {"scene_id": scene_id, "scene_date": scene_date,
                              "processing_baseline": pb, "platform": scene_info.get("platform"),
                              "cloud_cover": scene_info.get("cloud_cover"),
                              "roi_bbox": bbox, "scene_dir": str(scene_out),
                              "reused_cached_scene": bool(can_reuse),
                              "mtl_file": str(mtl_path),
                              "band_files": {b: str(p) for b, p in band_files.items()},
                              "scl_file": str(internal["scl"]),
                              "band_scaling": {"scale": scale, "offset": offset}}
                return {"ok": True, "scene": scene_meta, "band_files": band_files,
                        "scl_file": Path(internal["scl"]), "processing_baseline": pb,
                        "scale": scale, "offset": offset, "snapped_files": snapped}
            except Exception as exc:
                last = exc
                if attempt < 1:
                    time.sleep(3)
        return {"ok": False, "error": str(last)[:400]}

    # 1. Per-sample search and candidate ranking (same rules as the original script),
    #    run concurrently across samples (one STAC client per worker thread).
    candidates = {}
    results_by_ix = {}

    def search_one(item):
        ix, r = item
        dt = r[a.date_col].to_pydatetime()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        lat, lon = float(r[a.lat_col]), float(r[a.lon_col])
        sample_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(r[a.id_col]))
        pad = a.bbox_pad
        start = (dt - timedelta(days=a.date_window)).date().isoformat()
        end = (dt + timedelta(days=a.date_window)).date().isoformat()
        try:
            scenes = search_with_retry(box(lon - pad, lat - pad, lon + pad, lat + pad), (start, end))
        except Exception as exc:
            return ix, dt, sample_id, None, exc
        return ix, dt, sample_id, scenes, None

    search_results = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for out in pool.map(search_one, list(df.iterrows())):
            search_results.append(out)
    for ix, dt, sample_id, scenes, err in search_results:
        if err is not None:
            manifest["scene_errors"].append({"scene_id": None, "sample_id": sample_id,
                                             "error": f"search failed: {str(err)[:400]}"})
            results_by_ix[ix] = {"sample_id": sample_id, "sample_date": dt.date().isoformat(),
                                 "qa_valid": False, "reason": "stac_search_failed"}
            continue
        r = df.loc[ix]
        lat, lon = float(r[a.lat_col]), float(r[a.lon_col])
        point = Point(lon, lat)
        cands = [s for s in scenes if s.get("geometry") and shape(s["geometry"]).covers(point)]
        cands.sort(key=lambda s: (abs(s["datetime"].date() - dt.date()).days,
                                  float(s.get("cloud_cover", 100.0))))
        if cands:
            candidates[ix] = cands
        else:
            results_by_ix[ix] = {"sample_id": sample_id, "sample_date": dt.date().isoformat(),
                                 "qa_valid": False, "reason": "no_clear_valid_s2_match"}

    # 2. Fetch each selected scene ROI once (GeoDataEngine) and slice chips locally.
    pending = dict(candidates)
    fetched_scenes = {}
    last_reason = {}
    scene_records = set()
    n_done = len(results_by_ix)
    max_rounds = 10
    for _ in range(max_rounds):
        if not pending:
            break
        groups = defaultdict(list)
        for ix, cands in pending.items():
            groups[cands[0]["id"]].append(ix)
        # Fetch all not-yet-cached scene ROIs in this round concurrently.
        to_fetch = {}
        for scene_id, idxs in groups.items():
            if scene_id not in fetched_scenes:
                to_fetch[scene_id] = (pending[idxs[0]][0], idxs)
        if to_fetch:
            with ThreadPoolExecutor(max_workers=min(3, len(to_fetch))) as pool:
                futs = {sid: pool.submit(fetch_scene_once, sinfo, idxs)
                        for sid, (sinfo, idxs) in to_fetch.items()}
                for sid, fut in futs.items():
                    info = fut.result()
                    fetched_scenes[sid] = info
                    if info["ok"]:
                        manifest["scenes"].append(info["scene"])
                        scene_records.add(sid)
                        if info.get("snapped_files"):
                            manifest.setdefault("transform_snapping", []).append(
                                {"scene_id": sid, "files": info["snapped_files"]})
                        for b in BANDS:
                            manifest["band_scaling_observed"].setdefault(
                                b, info["scene"]["band_scaling"])
                    else:
                        manifest["scene_errors"].append({"scene_id": sid, "sample_id": None,
                                                         "error": f"fetch failed: {info['error']}"})
                        print(f"scene fetch failed {sid}: {info['error']}", flush=True)
        for scene_id, idxs in groups.items():
            info = fetched_scenes[scene_id]
            for ix in list(idxs):
                if ix not in pending:
                    continue
                r = df.loc[ix]
                dt = r[a.date_col].to_pydatetime()
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                sample_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(r[a.id_col]))
                lat, lon = float(r[a.lat_col]), float(r[a.lon_col])
                if not info["ok"]:
                    last_reason[ix] = "scene_fetch_failed"
                    pending[ix].pop(0)
                    if not pending[ix]:
                        results_by_ix[ix] = {"sample_id": sample_id,
                                             "sample_date": dt.date().isoformat(),
                                             "qa_valid": False,
                                             "reason": "no_clear_valid_s2_match"}
                        del pending[ix]
                        n_done += 1
                        print(f"[{n_done}/{len(df)}] {sample_id}: unmatched", flush=True)
                    continue
                chip = chips / f"{sample_id}_{scene_id.replace('/', '_')}.tif"
                try:
                    res = slice_chip_local(info["band_files"], info["scl_file"], lat, lon,
                                           buffer_px, info["scale"], info["offset"], chip)
                except Exception as exc:
                    res = {"ok": False, "reason": f"slice_error: {str(exc)[:200]}"}
                if res["ok"]:
                    scene_meta = info["scene"]
                    scene_date = scene_info_date = pending[ix][0]["datetime"].date()
                    result = {"sample_id": sample_id, "field_id": sample_id,
                              "crop": str(r[crop_col]) if crop_col else "unknown",
                              "plant_type": "Leaves",
                              "BBCH": r[bbch_col] if bbch_col else None,
                              "sample_date": dt.date().isoformat(),
                              "scene_id": scene_id, "scene_date": scene_date.isoformat(),
                              "delta_days": int((scene_date - dt.date()).days),
                              "platform": scene_meta.get("platform"),
                              "processing_baseline": info["processing_baseline"],
                              "cloud_cover": scene_meta.get("cloud_cover"),
                              "scl_class": res["scl_class"], "qa_valid": True,
                              "chip_path": str(chip),
                              "target_pwc_area_kg_m2": float(r[a.target_col]),
                              "latitude": lat, "longitude": lon,
                              "chip_width": res["chip_width"], "chip_height": res["chip_height"],
                              "center_row": res["center_row"], "center_col": res["center_col"],
                              "center_in_chip_row": res["center_in_chip_row"],
                              "center_in_chip_col": res["center_in_chip_col"],
                              **{f"R_{b}": res["center"][b] for b in BANDS}}
                    for b in BANDS:
                        med, sd, n = res["stats"][b]
                        result[f"R_{b}_median"] = med
                        result[f"R_{b}_sd"] = sd
                        result[f"R_{b}_n"] = n
                    manifest["items"].append({
                        "scene_id": scene_id, "sample_id": sample_id,
                        "processing_baseline": info["processing_baseline"],
                        "platform": scene_meta.get("platform"),
                        "cloud_cover": scene_meta.get("cloud_cover"),
                        "chip": str(chip), "chip_width": res["chip_width"],
                        "chip_height": res["chip_height"],
                        "band_scaling": res["band_scaling"]})
                    results_by_ix[ix] = result
                    del pending[ix]
                    n_done += 1
                    print(f"[{n_done}/{len(df)}] {sample_id}: ok "
                          f"({res['chip_width']}x{res['chip_height']})", flush=True)
                else:
                    reason = res["reason"]
                    last_reason[ix] = reason
                    key = reason.split(":")[0]
                    manifest["skip_counts"][key] = manifest["skip_counts"].get(key, 0) + 1
                    if reason.startswith("slice_error"):
                        manifest["scene_errors"].append({"scene_id": scene_id,
                                                         "sample_id": sample_id,
                                                         "error": reason[:400]})
                    pending[ix].pop(0)
                    if not pending[ix]:
                        results_by_ix[ix] = {"sample_id": sample_id,
                                             "sample_date": dt.date().isoformat(),
                                             "qa_valid": False,
                                             "reason": "no_clear_valid_s2_match"}
                        del pending[ix]
                        n_done += 1
                        print(f"[{n_done}/{len(df)}] {sample_id}: unmatched ({reason})", flush=True)
        write_manifest()

    # Any samples still pending after max rounds are unmatched.
    for ix, cands in list(pending.items()):
        r = df.loc[ix]; dt = r[a.date_col].to_pydatetime()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        sample_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(r[a.id_col]))
        results_by_ix[ix] = {"sample_id": sample_id, "sample_date": dt.date().isoformat(),
                             "qa_valid": False, "reason": "no_clear_valid_s2_match"}
        n_done += 1
        print(f"[{n_done}/{len(df)}] {sample_id}: unmatched", flush=True)

    rows = [results_by_ix[ix] for ix in df.index if ix in results_by_ix]
    out = pd.DataFrame(rows)
    out.to_csv(a.out / "spectra_matchups.csv", index=False)
    manifest["n_valid_chips"] = int(out.get("qa_valid", pd.Series(dtype=bool)).fillna(False).sum())
    write_manifest()
    gdal_env.__exit__(None, None, None)
    print(json.dumps({k: manifest[k] for k in ("n_input_samples", "n_valid_chips", "n_unmatched",
                                               "buffer_px", "raw_safe_products_downloaded",
                                               "scene_ids", "processing_baselines")}, indent=2))


if __name__ == "__main__":
    main()
