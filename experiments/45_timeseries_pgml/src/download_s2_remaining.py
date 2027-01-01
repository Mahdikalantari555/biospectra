#!/usr/bin/env python3
"""Download remaining Sentinel-2 L2A scenes for the farm ROI (Exp45).

Same protocol as the existing 2020-2021 archive: tile 39RTQ, relative
orbit 49, SCL cloud classes {3,8,9,10,11} < 10% inside the farm ROI,
same crop window and band set, no cloud mask applied to bands.
Ranges outside the existing archive: 2015-01-01..2019-12-31 and
2022-01-01..2027-01-01. Resumable: complete scene dirs are skipped.
ROI geometry is read from the private Farms.geojson and the reference
scene crop; no coordinates are written to the manifest or logs.
Output: ~/workspace/RS/Thesis/data/s2-data/s2_output_extra/
"""
import json, os, shutil, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
os.environ.setdefault("GDAL_HTTP_UNSAFESSL", "YES")  # sandbox proxy CA
os.environ.setdefault("GDAL_HTTP_TIMEOUT", "90")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "2")
import numpy as np, pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_bounds, transform_geom
from rasterio.windows import from_bounds

HOME = Path.home()
REF = HOME / "workspace/RS/Thesis/data/s2-data/s2_output/sentinel_20200106_39RTQ_2T234503"
OUT = HOME / "workspace/RS/Thesis/data/s2-data/s2_output_extra"
FARMS = HOME / "workspace/RS/Thesis/biospectra/data/Farms.geojson"
BANDS = {"blue": "B02", "green": "B03", "red": "B04", "rededge05": "B05",
         "rededge06": "B06", "rededge07": "B07", "nir08": "B08",
         "nir08a": "B8A", "swir16": "B11", "swir22": "B12", "scl": "SCL"}
CLOUD = [3, 8, 9, 10, 11]
RANGES = ["2015-01-01/2019-12-31", "2022-01-01/2027-01-01"]

with rasterio.open(REF / "scl.tif") as ds:
    SCL_BOUNDS, CRS = ds.bounds, ds.crs
    SCL_SHAPE, SCL_TRANSFORM = (ds.height, ds.width), ds.transform
BBOX = list(transform_bounds(CRS, "EPSG:4326", *SCL_BOUNDS))

def roi_mask():
    gj = json.load(open(FARMS))
    geoms = []
    for feat in gj["features"]:
        g = transform_geom("EPSG:4326", CRS, feat["geometry"])
        geoms.append(g)
    return ~geometry_mask(geoms, out_shape=SCL_SHAPE, transform=SCL_TRANSFORM)

ROI = roi_mask()
print(f"ROI pixels at 20m: {ROI.sum()}", flush=True)

_token_cache = {}
def sign(href):
    u = urllib.parse.urlparse(href)
    account = u.netloc.split(".")[0]
    container = u.path.strip("/").split("/")[0]
    key = (account, container)
    if key not in _token_cache or _token_cache[key][1] < time.time() + 300:
        url = f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{account}/{container}"
        d = json.load(urllib.request.urlopen(url, timeout=60))
        from datetime import datetime
        exp = datetime.fromisoformat(d["msft:expiry"].replace("Z", "+00:00")).timestamp()
        _token_cache[key] = (d["token"], exp)
    return href + "?" + _token_cache[key][0]

def stac_search(rng):
    feats, url = [], "https://planetarycomputer.microsoft.com/api/stac/v1/search"
    body = {"collections": ["sentinel-2-l2a"], "bbox": BBOX, "datetime": rng,
            "limit": 1000, "query": {"s2:mgrs_tile": {"eq": "39RTQ"},
                                     "sat:relative_orbit": {"eq": 49}}}
    while url:
        if body is not None:
            req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        else:
            req = urllib.request.Request(url)
        d = json.load(urllib.request.urlopen(req, timeout=120))
        feats += d.get("features", [])
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        if nxt:
            url = nxt[0]["href"]; body = nxt[0].get("body")
        else:
            url = None
    return feats

def read_window(href, bounds):
    for attempt in range(4):
        try:
            with rasterio.open(sign(href)) as ds:
                w = from_bounds(*bounds, ds.transform)
                w = w.round_offsets().round_lengths()
                return ds.read(1, window=w), ds.profile, ds.window_transform(w)
        except Exception:
            if attempt == 3: raise
            time.sleep(5 * (attempt + 1))

def screen(feat):
    try:
        a, _, _ = read_window(feat["assets"]["SCL"]["href"], SCL_BOUNDS)
        if a.shape != SCL_SHAPE:
            a = a[:SCL_SHAPE[0], :SCL_SHAPE[1]]
        roi = ROI[:a.shape[0], :a.shape[1]]
        cloud = float(np.isin(a[roi], CLOUD).mean())
        nodata = float((a[roi] == 0).mean())
        return dict(item_id=feat["id"], date=feat["properties"]["datetime"][:10],
                    cloud_fraction=cloud, nodata_fraction=nodata,
                    qualifies=bool(cloud < 0.10 and nodata < 0.05),
                    stac_cloud_cover=feat["properties"].get("eo:cloud_cover"),
                    status="ok")
    except Exception as e:
        return dict(item_id=feat["id"], date=feat["properties"]["datetime"][:10],
                    cloud_fraction=None, nodata_fraction=None, qualifies=False,
                    stac_cloud_cover=feat["properties"].get("eo:cloud_cover"),
                    status=f"error:{type(e).__name__}")

def download(feat):
    date = feat["properties"]["datetime"][:10].replace("-", "")
    suffix = feat["id"].split("_")[-1][8:]  # processing time tail, like existing dirs
    d = OUT / f"sentinel_{date}_39RTQ_{suffix}"
    if d.exists() and all((d / f"{b}.tif").exists() for b in BANDS) and (d / "MTL.json").exists():
        return feat["id"], "skipped_existing"
    tmp = OUT / (d.name + ".partial")
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        for name, asset in BANDS.items():
            ref = REF / f"{name}.tif"
            with rasterio.open(ref) as rds:
                bounds, profile = rds.bounds, rds.profile.copy()
            a, _, transform = read_window(feat["assets"][asset]["href"], bounds)
            profile.update(height=a.shape[0], width=a.shape[1],
                           transform=transform, compress="deflate")
            with rasterio.open(tmp / f"{name}.tif", "w", **profile) as dst:
                dst.write(a, 1)
        props = {k: v for k, v in feat["properties"].items()
                 if k in ("datetime", "platform", "eo:cloud_cover",
                          "view:sun_elevation", "view:sun_azimuth",
                          "s2:mgrs_tile", "sat:relative_orbit")}
        json.dump({"item_id": feat["id"], **props}, open(tmp / "MTL.json", "w"), indent=1)
        if d.exists(): shutil.rmtree(d)
        tmp.rename(d)
        return feat["id"], "downloaded"
    except Exception as e:
        return feat["id"], f"error:{type(e).__name__}:{e}"

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    feats = []
    for rng in RANGES:
        f = stac_search(rng); print(rng, "candidates", len(f), flush=True)
        feats += f
    # dedupe by date+platform (keep first)
    seen, uniq = set(), []
    for f in sorted(feats, key=lambda x: x["properties"]["datetime"]):
        k = (f["properties"]["datetime"][:10], f["properties"].get("platform"))
        if k not in seen:
            seen.add(k); uniq.append(f)
    print("unique candidates", len(uniq), flush=True)
    cache = OUT / "screening_report.csv"
    if cache.exists():
        scr = pd.read_csv(cache)
        if len(scr) == len(uniq):
            print("screening cache reused", len(scr), flush=True)
            rows = None
        else:
            rows = []
    else:
        rows = []
    with ThreadPoolExecutor(8) as ex:
        for r in (ex.map(screen, uniq) if rows is not None else []):
            rows.append(r)
            if len(rows) % 100 == 0: print("screened", len(rows), flush=True)
    if rows is not None:
        scr = pd.DataFrame(rows).sort_values("date")
    scr.to_csv(OUT / "screening_report.csv", index=False)
    qual = scr[scr.qualifies]
    est_gb = len(qual) * 17 / 1024
    free_gb = shutil.disk_usage(HOME).free / 1e9
    print(f"qualifying {len(qual)} est {est_gb:.1f} GB free {free_gb:.0f} GB", flush=True)
    assert est_gb < free_gb - 10, "insufficient disk"
    by_id = {f["id"]: f for f in uniq}
    results = {}
    with ThreadPoolExecutor(20) as ex:
        futs = {ex.submit(download, by_id[i]): i for i in qual.item_id}
        for n, fut in enumerate(as_completed(futs), 1):
            iid, st = fut.result(); results[iid] = st
            if n % 25 == 0: print("downloaded", n, "/", len(qual), flush=True)
    man = qual.copy(); man["status"] = man.item_id.map(results)
    man.to_csv(OUT / "download_manifest.csv", index=False)
    total = sum(p.stat().st_size for p in OUT.rglob("*.tif"))
    summary = dict(candidates=len(uniq), screened=int((scr.status == "ok").sum()),
                   qualifying=int(len(qual)),
                   downloaded=int((man.status == "downloaded").sum()),
                   skipped_existing=int((man.status == "skipped_existing").sum()),
                   errors=int(man.status.str.startswith("error").sum()),
                   dates=[str(qual.date.min()), str(qual.date.max())],
                   unique_dates=int(qual.date.nunique()),
                   bytes_tif=int(total))
    json.dump(summary, open(OUT / "run_summary.json", "w"), indent=1)
    print(json.dumps(summary, indent=1), flush=True)

if __name__ == "__main__":
    main()
