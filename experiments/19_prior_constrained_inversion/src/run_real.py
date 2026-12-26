#!/usr/bin/env python3
"""Experiment 19 real run: both LUT arms on the 2020-2021 Sentinel-2 archive.

Farm-mean spectra (490 farms x 96 dates, SCL vegetation/bare-soil pixels)
inverted with A_broad and B_prior; compared with existing SL2P farm means.
Pixel level on 3 key dates for abstention rates. No field accuracy claimed.
"""
import json, sys, time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom

REPO = Path.home() / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/19_prior_constrained_inversion"
OUT = EXP / "outputs"
S2 = Path.home() / "workspace/RS/Thesis/data/s2-data/s2_output"
PKG = Path.home() / "workspace/RS/Thesis/docs/advisor-package"
BAND_FILES = {"B2": "blue", "B3": "green", "B4": "red", "B5": "rededge05",
              "B6": "rededge06", "B7": "rededge07", "B8": "nir08",
              "B8A": "nir08a", "B11": "swir16", "B12": "swir22"}
BANDS = list(BAND_FILES)
KEY_DATES = ["2020-03-01", "2020-08-28", "2020-09-02"]


class LUT:
    def __init__(self, npz):
        d = np.load(npz)
        self.x, self.y = d["x"], d["y"]
        self.cols = list(d["cols"])
        self.mu, self.sd = self.x.mean(0), self.x.std(0)
        self.xt = (self.x - self.mu) / self.sd
        self.xt2 = np.sum(self.xt ** 2, axis=1)[None, :]

    def predict(self, xq_raw, k=40):
        xq = (xq_raw - self.mu) / self.sd
        preds, sds, dists = [], [], []
        for s in range(0, len(xq), 1024):
            qc = xq[s:s + 1024]
            d2 = np.maximum(0, np.sum(qc ** 2, axis=1)[:, None] + self.xt2
                            - 2 * qc @ self.xt.T)
            idx = np.argpartition(d2, kth=k - 1, axis=1)[:, :k]
            d = np.sqrt(np.take_along_axis(d2, idx, axis=1))
            w = 1.0 / (d + 1e-6); w /= w.sum(axis=1, keepdims=True)
            yn = self.y[idx]
            pred = np.einsum("ij,ijk->ik", w, yn)
            var = np.einsum("ij,ijk->ik", w, (yn - pred[:, None, :]) ** 2)
            preds.append(pred); sds.append(np.sqrt(var))
            dists.append(np.sort(d, axis=1)[:, 0])
        return np.vstack(preds), np.vstack(sds), np.concatenate(dists)


def dn_to_refl(arr, shape20):
    if arr.shape == shape20:
        out = arr.astype(np.float64) / 10000.0
        out[arr == 0] = np.nan
        return out
    h, w = shape20
    crop = arr[:2 * h, :2 * w]
    invalid = crop == 0
    vals = np.where(invalid, 0.0, crop.astype(np.float64) / 10000.0)
    cnt = (~invalid).astype(np.float64).reshape(h, 2, w, 2).sum(axis=(1, 3))
    tot = vals.reshape(h, 2, w, 2).sum(axis=(1, 3))
    out = np.full(shape20, np.nan)
    ok = cnt > 0
    out[ok] = tot[ok] / cnt[ok]
    return out


def load_scene(scene_dir):
    with rasterio.open(scene_dir / "scl.tif") as ds:
        scl = ds.read(1); transform, crs, shape = ds.transform, ds.crs, scl.shape
    cube = np.stack([dn_to_refl(rasterio.open(
        scene_dir / f"{BAND_FILES[b]}.tif").read(1), shape) for b in BANDS],
        axis=-1)
    return cube, scl, transform, crs


def farm_ids(shape, transform, crs):
    gj = json.load(open(REPO / "data/Farms.geojson"))
    shapes, names = [], []
    for i, f in enumerate(gj["features"]):
        geom = transform_geom("EPSG:4326", crs, f["geometry"])
        shapes.append((geom, i + 1))
        names.append(f["properties"].get("Farm", str(i)))
    ids = rasterize(shapes, out_shape=shape, transform=transform, fill=0,
                    dtype="int32")
    return ids, names


def main():
    t0 = time.time()
    meta = json.load(open(OUT / "metadata.json"))
    thr = meta["thresholds"]
    luts = {"A_broad": LUT(OUT / "lut_broad.npz"),
            "B_prior": LUT(OUT / "lut_prior.npz")}
    scenes = sorted(p for p in S2.iterdir() if p.name.startswith("sentinel_"))
    rows, pixel_rows = [], []
    ids_cache = {}
    for scene in scenes:
        mtl = json.load(open(scene / "MTL.json"))
        date = mtl["datetime"][:10]
        cube, scl, transform, crs = load_scene(scene)
        key = (cube.shape[:2], str(crs))
        if key not in ids_cache:
            ids_cache[key] = farm_ids(cube.shape[:2], transform, crs)
        ids, names = ids_cache[key]
        valid = np.isin(scl, [4, 5]) & np.isfinite(cube).all(axis=-1)
        # farm-mean spectra
        flat_ids = ids.ravel(); flat_cube = cube.reshape(-1, 10)
        flat_valid = valid.ravel()
        farm_spec = np.full((len(names), 10), np.nan)
        sel = flat_valid & (flat_ids > 0)
        farm_n = np.bincount(flat_ids[sel], minlength=len(names) + 1)[1:]
        for b in range(10):
            sums = np.bincount(flat_ids[sel], weights=flat_cube[sel, b],
                               minlength=len(names) + 1)[1:]
            okb = farm_n >= 20
            farm_spec[okb, b] = sums[okb] / farm_n[okb]
        ok = np.isfinite(farm_spec).all(axis=1)
        res = {}
        for arm, lut in luts.items():
            pred, sd, dist = lut.predict(farm_spec[ok])
            res[arm] = (pred, sd, dist)
        idx_ok = np.where(ok)[0]
        for j, i in enumerate(idx_ok):
            row = dict(date=date, scene=scene.name, farm=names[i], ogc=i,
                       n_px=int(farm_n[i]))
            for arm in luts:
                pred, sd, dist = res[arm]
                row[f"cwc_{arm}"] = pred[j, 2]; row[f"ccc_{arm}"] = pred[j, 3]
                row[f"lai_{arm}"] = pred[j, 4]
                row[f"sd_cwc_{arm}"] = sd[j, 2]; row[f"dist_{arm}"] = dist[j]
            rows.append(row)
        if date in KEY_DATES:
            m = valid & (ids > 0)
            spec = cube[m]
            for arm, lut in luts.items():
                pred, sd, dist = lut.predict(spec)
                abstain = (sd[:, 2] > thr[arm]["sd_cwc_q90"]) | \
                          (dist > thr[arm]["dist_q99"])
                pixel_rows.append(dict(
                    date=date, arm=arm, n_px=int(m.sum()),
                    abstain_frac=float(abstain.mean()),
                    cwc_mean_all=float(pred[:, 2].mean()),
                    cwc_mean_kept=float(pred[~abstain, 2].mean()),
                    ccc_mean_kept=float(pred[~abstain, 3].mean()),
                    lai_mean_kept=float(pred[~abstain, 4].mean())))
            print("pixel", date, "done", round(time.time() - t0, 1), "s",
                  flush=True)
    farm = pd.DataFrame(rows)
    # duplicate date 2021-12-26: keep first scene per date+farm
    farm = farm.sort_values("scene").drop_duplicates(["date", "farm"])
    farm.to_csv(OUT / "real_farm_date.csv", index=False)
    pd.DataFrame(pixel_rows).to_csv(OUT / "real_pixel_key_dates.csv",
                                    index=False)
    # compare with SL2P farm means
    sl2p = pd.read_csv(PKG / "figures-sl2p/farm_date_ndvi_sl2p.csv")
    merged = farm.merge(sl2p[["date", "farm", "ndvi", "cwc_sl2p", "ccc_sl2p",
                              "lai_sl2p"]], on=["date", "farm"], how="inner")
    summary = {}
    for arm in ["A_broad", "B_prior"]:
        summary[arm] = dict(
            cwc_mean=float(merged[f"cwc_{arm}"].mean()),
            ccc_mean=float(merged[f"ccc_{arm}"].mean()),
            lai_mean=float(merged[f"lai_{arm}"].mean()),
            bias_cwc_vs_sl2p=float((merged.cwc_sl2p - merged[f"cwc_{arm}"]).mean()),
            bias_ccc_vs_sl2p=float((merged.ccc_sl2p - merged[f"ccc_{arm}"]).mean()),
            spearman_cwc_farm=float(merged.groupby("farm").apply(
                lambda g: g[f"cwc_{arm}"].mean()).corr(
                merged.groupby("farm").cwc_sl2p.mean(), method="spearman")),
            spearman_ccc_farm=float(merged.groupby("farm").apply(
                lambda g: g[f"ccc_{arm}"].mean()).corr(
                merged.groupby("farm").ccc_sl2p.mean(), method="spearman")),
            regional_pearson_cwc=float(merged.groupby("date").apply(
                lambda g: g[f"cwc_{arm}"].mean()).corr(
                merged.groupby("date").cwc_sl2p.mean())),
            abstain_farm_frac=float((
                (merged[f"sd_cwc_{arm}"] > thr[arm]["sd_cwc_q90"]) |
                (merged[f"dist_{arm}"] > thr[arm]["dist_q99"])).mean()))
    summary["sl2p"] = dict(cwc_mean=float(merged.cwc_sl2p.mean()),
                           ccc_mean=float(merged.ccc_sl2p.mean()),
                           lai_mean=float(merged.lai_sl2p.mean()))
    summary["n_farm_dates"] = int(len(merged))
    summary["n_dates"] = int(merged.date.nunique())
    # seasonal regional means per arm
    reg = merged.groupby("date").agg(
        cwc_A=("cwc_A_broad", "mean"), cwc_B=("cwc_B_prior", "mean"),
        ccc_A=("ccc_A_broad", "mean"), ccc_B=("ccc_B_prior", "mean"),
        lai_B=("lai_B_prior", "mean"), cwc_sl2p=("cwc_sl2p", "mean"),
        ccc_sl2p=("ccc_sl2p", "mean"), ndvi=("ndvi", "mean")).reset_index()
    reg.to_csv(OUT / "real_regional.csv", index=False)
    summary["runtime_s"] = round(time.time() - t0, 1)
    json.dump(summary, open(OUT / "real_summary.json", "w"), indent=1)
    print(json.dumps(summary, indent=1))

if __name__ == "__main__":
    main()
