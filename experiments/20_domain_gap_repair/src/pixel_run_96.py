#!/usr/bin/env python3
"""Pixel-level run of the Exp20 final model on all 96 Sentinel-2 dates.

Final model: v2 flat-target prior + bare-soil spectral mixing (domain
randomization) + shape-distance LUT_top40 (lut_final_mix.npz), exactly as
validated at farm-mean level and in the 2026-12-27 morning pixel check on
6 key dates. Every valid (SCL vegetation/bare-soil) pixel inside the 490
farms gets CWC, CCC, LAI, neighbour spread (sd), spectral distance and an
abstention-v2 flag.

Abstention v2 thresholds are the farm-level operating point from
final_model.py: dist > q90 OR sd_cwc > q90 of final_farm_date.csv
(dist 0.11841, sd_cwc 0.18345), applied unchanged at pixel level.
B2 > 0.08 haze flag is stored as a diagnostic only (bright bare soil
triggers it), matching Exp20.

Outputs (outside Git): ~/workspace/RS/Thesis/data/pixel-run-96/
  pixels/<date>.npz   per-pixel arrays (float32): farm_id (1..490 index into
                      farm_names.json), row, col, cwc, ccc, lai, sd_cwc,
                      sd_ccc, dist, b2, abstain (bool), scl
  farm_date_pixel.csv farm x date aggregates (all-pixel and kept-pixel)
  run_log.json        per-date status, pixel counts, runtime, errors
Resume: dates with an existing npz are skipped unless --force.
No field accuracy claimed; SL2P is not ground truth.
"""
import json, sys, time, argparse
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, "/home/hatch/workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/src")
from common20 import EXP20, lut_predict
import importlib.util
spec = importlib.util.spec_from_file_location(
    "run_real", "/home/hatch/workspace/RS/Thesis/biospectra/experiments/19_prior_constrained_inversion/src/run_real.py")
rr = importlib.util.module_from_spec(spec); spec.loader.exec_module(rr)

OUT = Path.home() / "workspace/RS/Thesis/data/pixel-run-96"
DIST_THR, SD_THR = 0.118410, 0.183446  # farm-level q90/q90, final_farm_date.csv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    (OUT / "pixels").mkdir(parents=True, exist_ok=True)

    z = np.load(EXP20 / "outputs/lut_final_mix.npz")
    xtr, y = z["x"], z["y"]
    print("LUT", xtr.shape, y.shape, flush=True)

    scenes = {}
    for p in sorted(rr.S2.iterdir()):
        if p.name.startswith("sentinel_"):
            d = json.load(open(p / "MTL.json"))["datetime"][:10]
            scenes.setdefault(d, p)  # first scene wins, same as farm_spectra cache
    print("dates:", len(scenes), flush=True)

    log, farm_rows, names = [], [], None
    ids_cache = {}
    for date, scene in sorted(scenes.items()):
        npz_path = OUT / "pixels" / f"{date}.npz"
        t0 = time.time()
        try:
            cube, scl, transform, crs = rr.load_scene(scene)
            key = (cube.shape[:2], str(crs))
            if key not in ids_cache:
                ids_cache[key] = rr.farm_ids(cube.shape[:2], transform, crs)
            ids, names = ids_cache[key]
            valid = np.isin(scl, [4, 5]) & np.isfinite(cube).all(axis=-1) & (ids > 0)
            rows_i, cols_i = np.nonzero(valid)
            spec_px = cube[valid]
            fid = ids[valid]
            if npz_path.exists() and not args.force:
                d = np.load(npz_path)
                pred_cwc, pred_ccc, pred_lai = d["cwc"], d["ccc"], d["lai"]
                sd_cwc, dist, abstain = d["sd_cwc"], d["dist"], d["abstain"]
                status = "skipped_existing"
            else:
                pred, sd, dist, _, _ = lut_predict(xtr, y, spec_px, "shape")
                pred_cwc, pred_ccc, pred_lai = pred[:, 2], pred[:, 3], pred[:, 4]
                sd_cwc = sd[:, 2]
                abstain = (dist > DIST_THR) | (sd_cwc > SD_THR)
                np.savez_compressed(
                    npz_path,
                    farm_id=fid.astype(np.int32), row=rows_i.astype(np.int32),
                    col=cols_i.astype(np.int32),
                    cwc=pred_cwc.astype(np.float32), ccc=pred_ccc.astype(np.float32),
                    lai=pred_lai.astype(np.float32), sd_cwc=sd_cwc.astype(np.float32),
                    sd_ccc=sd[:, 3].astype(np.float32), dist=dist.astype(np.float32),
                    b2=spec_px[:, 0].astype(np.float32),
                    abstain=abstain, scl=scl[valid].astype(np.int16),
                    shape=np.array(cube.shape[:2]),
                    transform=np.array(transform)[:6], crs=np.array(str(crs)))
                status = "done"
            df = pd.DataFrame(dict(fid=fid, cwc=pred_cwc, ccc=pred_ccc, lai=pred_lai,
                                   sd_cwc=sd_cwc, dist=dist, abstain=abstain))
            for fid_i, g in df.groupby("fid"):
                kept = g[~g.abstain]
                farm_rows.append(dict(
                    date=date, farm=names[fid_i - 1], n_px=len(g),
                    abstain_frac=float(g.abstain.mean()),
                    cwc_mean=float(g.cwc.mean()), cwc_median=float(g.cwc.median()),
                    ccc_mean=float(g.ccc.mean()), ccc_median=float(g.ccc.median()),
                    lai_mean=float(g.lai.mean()),
                    sd_cwc_mean=float(g.sd_cwc.mean()), dist_median=float(g.dist.median()),
                    n_kept=len(kept),
                    cwc_kept=float(kept.cwc.mean()) if len(kept) else np.nan,
                    ccc_kept=float(kept.ccc.mean()) if len(kept) else np.nan))
            entry = dict(date=date, scene=scene.name, status=status,
                         n_px=int(len(df)), n_farm=int(df.fid.nunique()),
                         abstain_frac=float(df.abstain.mean()),
                         cwc_mean=float(df.cwc.mean()), ccc_mean=float(df.ccc.mean()),
                         dist_median=float(df.dist.median()),
                         runtime_s=round(time.time() - t0, 1))
        except Exception as e:  # keep going; record the failure
            entry = dict(date=date, scene=scene.name, status="failed",
                         error=f"{type(e).__name__}: {e}",
                         runtime_s=round(time.time() - t0, 1))
        log.append(entry)
        print(entry, flush=True)
        json.dump(log, open(OUT / "run_log.json", "w"), indent=1)
        if farm_rows:
            pd.DataFrame(farm_rows).to_csv(OUT / "farm_date_pixel.csv", index=False)

    if names:
        json.dump(names, open(OUT / "farm_names.json", "w"))
    done = sum(1 for e in log if e["status"] in ("done", "skipped_existing"))
    print(f"COMPLETE {done}/{len(log)} dates; failures:",
          [e["date"] for e in log if e["status"] == "failed"], flush=True)


if __name__ == "__main__":
    main()
