"""Satellite Laboratory: pixel-wise PROSAIL inversion of multiband GeoTIFF scenes.

Pipeline per scene
  1. Load Sentinel-2 style reflectance (10 bands B2..B12, standard order).
  2. Build masks: valid data, NDVI >= threshold (vegetation), visible brightness
     <= threshold (cloud/bright-soil screen), optional ROI crop.
  3. Build (or load from cache) a LUT for the scene viewing/illumination geometry.
  4. Invert valid pixels with k-NN (uncertainty ensemble) or the ridge emulator
     (point estimate), and record a LUT-fit RMSE per pixel.
  5. Write a georeferenced float32 result GeoTIFF with bands
       EWT, LAI, Cab, Cm, N, ALA, RMSE, UNC
     and return display-resolution maps plus statistics.
"""

from __future__ import annotations

import os
import time
import warnings

import numpy as np
import tifffile

import science as sc
import geo as gio

OUT_BANDS = ["EWT", "LAI", "Cab", "Cm", "N", "ALA", "RMSE", "UNC"]
OUT_UNITS = ["g cm-2", "m2 m-2", "ug cm-2", "g cm-2", "-", "deg", "refl", "norm"]
DISPLAY_MAX = 160


def _block_mean(a: np.ndarray, maxdim: int) -> np.ndarray:
    H, W = a.shape
    f = max(1, int(np.ceil(max(H, W) / maxdim)))
    ph, pw = (-H) % f, (-W) % f
    if ph or pw:
        a = np.pad(a, ((0, ph), (0, pw)), constant_values=np.nan)
    h2, w2 = a.shape[0] // f, a.shape[1] // f
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(a.reshape(h2, f, w2, f), axis=(1, 3))


def _maplist(a: np.ndarray) -> dict:
    d = _block_mean(a, DISPLAY_MAX)
    flat = [None if not np.isfinite(v) else float(f"{v:.5g}") for v in d.ravel()]
    return {"w": int(d.shape[1]), "h": int(d.shape[0]), "data": flat}


def _stats(v: np.ndarray) -> dict:
    if v.size == 0:
        return {"n": 0}
    return {
        "n": int(v.size), "mean": float(v.mean()), "std": float(v.std()),
        "p05": float(np.percentile(v, 5)), "p50": float(np.percentile(v, 50)),
        "p95": float(np.percentile(v, 95)), "min": float(v.min()), "max": float(v.max()),
    }


def _hist(v: np.ndarray, bins: int = 24) -> dict:
    if v.size == 0:
        return {"edges": [], "counts": []}
    lo, hi = np.percentile(v, 0.5), np.percentile(v, 99.5)
    if hi <= lo:
        hi = lo + 1e-6
    c, e = np.histogram(np.clip(v, lo, hi), bins=bins, range=(lo, hi))
    return {"edges": [float(x) for x in e], "counts": [int(x) for x in c]}


def run_scene_list(cfg: dict) -> dict:
    t_all = time.time()
    scenes = cfg["scenes"]
    roi = cfg.get("roi")
    ndvi_min = float(cfg.get("ndviMin", 0.25))
    cloud_max = float(cfg.get("cloudMax", 0.30))
    algo = cfg.get("algorithm", "knn")
    k = int(cfg.get("k", 5))
    n_lut = int(cfg.get("nLut", 3000))
    seed = int(cfg.get("seed", 11))
    snr_assumed = float(cfg.get("snr", 100.0))
    priors = cfg.get("priors")
    cache_dir = cfg.get("cacheDir")
    results_dir = cfg["resultsDir"]
    run_id = cfg.get("runId", "run")
    if not (200 <= n_lut <= 20000):
        raise ValueError("LUT size must be between 200 and 20000")
    if algo not in ("knn", "ridge"):
        raise ValueError("Algorithm must be 'knn' or 'ridge'")

    pri = sc.priors_array(priors)
    W, _, _ = sc.sensor_matrix("s2")
    soil = sc.soil_of(cfg.get("soil"))
    lut_cache = {}
    per_scene = []
    series = []

    for idx, sc_in in enumerate(scenes):
        t0 = time.time()
        refl, g = gio.load_reflectance(sc_in["file"])
        if refl.shape[2] < 10:
            raise ValueError(f"{sc_in.get('name')}: expected at least 10 bands (B2..B12), found {refl.shape[2]}")
        refl = refl[:, :, :10]
        H, Wd, _ = refl.shape

        r0, c0, rh, rw = 0, 0, H, Wd
        if roi:
            c0 = max(0, int(roi["x"])); r0 = max(0, int(roi["y"]))
            rw = min(Wd - c0, int(roi["w"])); rh = min(H - r0, int(roi["h"]))
            if rw < 2 or rh < 2:
                raise ValueError("ROI is too small")
        crop = refl[r0:r0 + rh, c0:c0 + rw]

        B2, B3, B4, B8 = crop[..., 0], crop[..., 1], crop[..., 2], crop[..., 6]
        with np.errstate(divide="ignore", invalid="ignore"):
            ndvi = (B8 - B4) / (B8 + B4)
        vis = (B2 + B3 + B4) / 3.0
        finite = np.all(np.isfinite(crop), axis=2)
        valid = finite & (B8 > 0) & (ndvi >= ndvi_min) & (vis <= cloud_max)
        n_total = rh * rw
        n_valid = int(valid.sum())

        geo = {"tts": float(sc_in.get("sza", 30.0)), "tto": float(sc_in.get("vza", 5.0)),
               "psi": float(sc_in.get("raa", 20.0))}
        gkey = (round(geo["tts"], 3), round(geo["tto"], 3), round(geo["psi"], 3))
        if gkey not in lut_cache:
            P_lut, X_lut, hit = sc.build_lut(n_lut, seed, pri, geo, soil, "s2", cache_dir)
            lut_cache[gkey] = (P_lut, X_lut, hit)
        P_lut, X_lut, hit = lut_cache[gkey]
        Pn_lut = sc.to_norm(P_lut, pri)

        maps = {name: np.full((rh, rw), np.nan) for name in OUT_BANDS}
        if n_valid > 0:
            obs = crop[valid]
            obs = np.clip(obs, 0.0, 1.0)
            kmean, kstd, krms = sc.knn_predict(X_lut, Pn_lut, obs, k)
            if algo == "ridge":
                emu = sc.PolyRidge().fit(X_lut, Pn_lut, snr=snr_assumed, seed=seed)
                pn = emu.predict(obs)
            else:
                pn = kmean
            P = sc.to_phys(pn, pri)
            P_k = sc.to_phys(kmean, pri)
            unc = kstd.mean(axis=1)
            # Map ordering: keys = n, cab, cw, cm, lai, ala
            maps["EWT"][valid] = P[:, 2]
            maps["LAI"][valid] = P[:, 4]
            maps["Cab"][valid] = P[:, 1]
            maps["Cm"][valid] = P[:, 3]
            maps["N"][valid] = P[:, 0]
            maps["ALA"][valid] = P[:, 5]
            maps["RMSE"][valid] = krms
            maps["UNC"][valid] = unc
        else:
            P_k = np.zeros((0, 6))
            krms = np.zeros(0)
            unc = np.zeros(0)
            P = np.zeros((0, 6))

        # Statistics per parameter over valid pixels
        stats = {}
        for name in OUT_BANDS:
            v = maps[name][np.isfinite(maps[name])]
            stats[name] = _stats(v)
        hists = {name: _hist(maps[name][np.isfinite(maps[name])]) for name in ("LAI", "Cab", "EWT", "UNC")}

        roi_mean_refl = [float(x) for x in crop[valid].mean(axis=0)] if n_valid else [0.0] * 10
        roi_mean_refl_std = [float(x) for x in crop[valid].std(axis=0)] if n_valid else [0.0] * 10

        # Georeferenced result GeoTIFF (ROI-aligned)
        x0 = g["x0"] + c0 * g["sx"]
        y0 = g["y0"] - r0 * g["sy"]
        stack = np.stack([maps[n] for n in OUT_BANDS], axis=2)
        stack = np.where(np.isfinite(stack), stack, gio.NODATA).astype(np.float32)
        rname = f"{run_id}_{idx}.tif"
        rpath = os.path.join(results_dir, rname)
        os.makedirs(results_dir, exist_ok=True)
        gio.write_geotiff(
            rpath, stack, x0, y0, g["sx"], g["sy"], g["epsg"] or 32631, OUT_BANDS,
            {"source": "PROSPECT Inversion Studio", "algorithm": algo, "ndviMin": ndvi_min,
             "cloudMax": cloud_max, "scene": sc_in.get("name"), "date": sc_in.get("date"),
             "units": dict(zip(OUT_BANDS, OUT_UNITS)), "nodata": gio.NODATA,
             "geometry": geo, "nodata_value": gio.NODATA},
        )

        ts = {"date": sc_in.get("date"), "name": sc_in.get("name")}
        for j, key in enumerate(["EWT", "LAI", "Cab", "Cm"]):
            vals = maps[key][np.isfinite(maps[key])]
            ts[key] = float(vals.mean()) if vals.size else None
            ts[key + "_std"] = float(vals.std()) if vals.size else None
        series.append(ts)

        per_scene.append({
            "index": idx,
            "name": sc_in.get("name"),
            "date": sc_in.get("date"),
            "sceneId": sc_in.get("id"),
            "width": int(rw), "height": int(rh),
            "validFraction": n_valid / max(n_total, 1),
            "validPixels": n_valid,
            "lutCacheHit": bool(hit),
            "geometry": geo,
            "epsg": g["epsg"],
            "origin": {"x0": x0, "y0": y0, "sx": g["sx"], "sy": g["sy"]},
            "maps": {n: _maplist(maps[n]) for n in OUT_BANDS},
            "ndvi": _maplist(np.where(valid, ndvi, np.nan)),
            "rgb": _rgb_preview(crop, valid),
            "stats": stats,
            "hist": hists,
            "roiMeanRefl": roi_mean_refl,
            "roiStdRefl": roi_mean_refl_std,
            "resultFile": rname,
            "time_s": time.time() - t0,
        })

    return {
        "algorithm": algo,
        "bands_out": OUT_BANDS,
        "units_out": OUT_UNITS,
        "s2_bands": [b for b, _, _ in sc.S2_BANDS],
        "scenes": per_scene,
        "series": sorted(series, key=lambda s: s["date"] or ""),
        "time_s": time.time() - t_all,
        "params": {"ndviMin": ndvi_min, "cloudMax": cloud_max, "k": k, "nLut": n_lut,
                   "seed": seed, "roi": roi},
    }


def _rgb_preview(crop: np.ndarray, valid: np.ndarray, maxdim: int = DISPLAY_MAX) -> dict:
    """True-colour (B4,B3,B2) preview stretched to 2-98 percentile, display resolution."""
    rgb = np.stack([crop[..., 2], crop[..., 1], crop[..., 0]], axis=2)
    lo = np.percentile(rgb, 2)
    hi = np.percentile(rgb, 98)
    rgb = np.clip((rgb - lo) / max(hi - lo, 1e-6), 0, 1)
    chans = [_block_mean(rgb[..., c], maxdim) for c in range(3)]
    h, w = chans[0].shape
    flat = np.stack(chans, axis=2)
    flat = np.nan_to_num(flat, nan=0.0)
    return {"w": int(w), "h": int(h), "data": [int(round(255 * v)) for v in flat.ravel()]}


def preview(cfg: dict) -> dict:
    """Full-scene true-colour preview used to draw regions of interest."""
    refl, g = gio.load_reflectance(cfg["file"])
    crop = refl[:, :, :10]
    rgbp = _rgb_preview(crop, np.ones(crop.shape[:2], dtype=bool), maxdim=360)
    return {
        "width": g["width"], "height": g["height"],
        "pixelScale": g["width"] / max(1, rgbp["w"]),
        "rgb": rgbp,
        "origin": {"x0": g["x0"], "y0": g["y0"], "sx": g["sx"], "sy": g["sy"]},
        "epsg": g["epsg"],
    }
