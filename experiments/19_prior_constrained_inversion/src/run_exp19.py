#!/usr/bin/env python3
"""Experiment 19: prior-constrained PROSAIL inversion for sugarcane.

Arms (all LUT_top40, same estimator, only the training distribution differs):
  A_broad : Experiment 17/18 baseline, 14 params uniform over broad ranges
  B_prior : documented priors (priors.py); only Cw/Cab are the free targets,
            everything else is sampled from its prior distribution
Synthetic truth sets: prior-drawn, broad-drawn, prior-shifted (misspecified).
Real: farm-mean spectra for all 96 dates + pixel level on 3 key dates,
compared with the frozen broad LUT outputs and existing SL2P farm means.
No field accuracy is claimed anywhere; SL2P is a model, not ground truth.
"""
import json, os, sys, time, platform
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path.home() / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/19_prior_constrained_inversion"
sys.path.insert(0, str(EXP / "src"))
sys.path.insert(0, str(REPO / "experiments/17_target_feasibility_and_screening/src"))
from common import BROAD_14_RANGES, DEFAULT_SRF_DIR, WAVELENGTH_NM, ident  # noqa
from priors import sample_prior, prior_summary, PRIOR_SOURCES  # noqa

SEED, N_TRAIN, N_TEST, SIGMA, K = 20261226, 8000, 1500, 0.003, 40
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
OUT = EXP / "outputs"; OUT.mkdir(exist_ok=True)
S2 = Path.home() / "workspace/RS/Thesis/data/s2-data/s2_output"
PKG = Path.home() / "workspace/RS/Thesis/docs/advisor-package"

_SRF = None
def _init():
    global _SRF
    _SRF = ident.load_srf(DEFAULT_SRF_DIR / "srf_v5_s2a_msi.csv")

def _sim_chunk(records):
    specs = np.array([ident.run_prosail_d_spectrum(
        r, geometry={k: r[k] for k in ("tts", "tto", "psi")}) for r in records])
    return ident.convolve_spectra(WAVELENGTH_NM, specs, _SRF)

def simulate(df, pool):
    recs = df.to_dict("records")
    chunks = [recs[i:i + 250] for i in range(0, len(recs), 250)]
    return np.vstack(pool.map(_sim_chunk, chunks))

def targets(df):
    return pd.DataFrame({
        "Cw": df.Cw, "Cab": df.Cab, "LAI": df.LAI,
        "CWC_green": 10 * df.Cw * df.LAI, "CCC": 0.01 * df.Cab * df.LAI})

class LUT:
    def __init__(self, x, y):
        self.mu, self.sd = x.mean(0), x.std(0)
        self.xt = (x - self.mu) / self.sd
        self.xt2 = np.sum(self.xt ** 2, axis=1)[None, :]
        self.y, self.x_raw = y, x
    def predict(self, xq_raw, k=K):
        xq = (xq_raw - self.mu) / self.sd
        preds, sds, dists = [], [], []
        for s in range(0, len(xq), 512):
            qc = xq[s:s + 512]
            d2 = np.maximum(0, np.sum(qc ** 2, axis=1)[:, None] + self.xt2
                            - 2 * qc @ self.xt.T)
            idx = np.argpartition(d2, kth=k - 1, axis=1)[:, :k]
            d = np.sqrt(np.take_along_axis(d2, idx, axis=1))
            w = 1.0 / (d + 1e-6); w /= w.sum(axis=1, keepdims=True)
            yn = self.y[idx]
            pred = np.einsum("ij,ijk->ik", w, yn)
            var = np.einsum("ij,ijk->ik", w, (yn - pred[:, None, :]) ** 2)
            preds.append(pred); sds.append(np.sqrt(var)); dists.append(d[:, 0])
        return np.vstack(preds), np.vstack(sds), np.concatenate(dists)

def metrics(y_true, y_pred, cols):
    rows = []
    for j, t in enumerate(cols):
        yt, yp = y_true[:, j], y_pred[:, j]
        ss = 1 - np.sum((yt - yp) ** 2) / np.sum((yt - yt.mean()) ** 2)
        rows.append(dict(target=t, r2=float(ss),
                         rmse=float(np.sqrt(np.mean((yp - yt) ** 2))),
                         bias=float(np.mean(yp - yt)),
                         spearman=float(pd.Series(yt).corr(pd.Series(yp),
                                                           method="spearman"))))
    return rows

def indices(x):
    b = {name: x[:, i] for i, name in enumerate(BANDS)}
    return pd.DataFrame({
        "NDII": (b["B8A"] - b["B11"]) / (b["B8A"] + b["B11"]),
        "GVMI": ((b["B8A"] + 0.1) - (b["B11"] + 0.02)) /
                ((b["B8A"] + 0.1) + (b["B11"] + 0.02)),
        "CIrededge": b["B7"] / b["B5"] - 1.0,
        "NDVI": (b["B8"] - b["B4"]) / (b["B8"] + b["B4"])})

def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    meta = dict(seed=SEED, n_train=N_TRAIN, n_test=N_TEST, sigma=SIGMA, k=K,
                python=platform.python_version(),
                numpy=np.__version__, pandas=pd.__version__)
    with Pool(4, initializer=_init) as pool:
        # --- training sets
        df_broad = ident.sample_lhs(BROAD_14_RANGES, N_TRAIN, SEED + 1)
        df_prior = sample_prior(N_TRAIN, np.random.default_rng(SEED + 2))
        prior_summary(df_prior).to_csv(OUT / "prior_summary.csv", index=False)
        x_broad = simulate(df_broad, pool)
        x_prior = simulate(df_prior, pool)
        for x in (x_broad, x_prior):
            x += rng.normal(0, SIGMA, x.shape)
        cols = ["Cw", "Cab", "CWC_green", "CCC", "LAI"]
        lut_broad = LUT(x_broad, targets(df_broad)[cols].to_numpy(float))
        lut_prior = LUT(x_prior, targets(df_prior)[cols].to_numpy(float))
        np.savez_compressed(OUT / "lut_prior.npz", x=x_prior,
                            y=targets(df_prior)[cols].to_numpy(float),
                            cols=np.array(cols), bands=np.array(BANDS))
        np.savez_compressed(OUT / "lut_broad.npz", x=x_broad,
                            y=targets(df_broad)[cols].to_numpy(float),
                            cols=np.array(cols), bands=np.array(BANDS))
        # abstention thresholds from each LUT's own synthetic test (q90 SD, q99 dist)
        thr = {}
        # --- synthetic truth sets
        truths = {
            "truth_prior": sample_prior(N_TEST, np.random.default_rng(SEED + 3)),
            "truth_broad": ident.sample_lhs(BROAD_14_RANGES, N_TEST, SEED + 4),
            "truth_shifted": sample_prior(
                N_TEST, np.random.default_rng(SEED + 5),
                shift={"LAI": 1.30, "lidfa": -15.0, "rsoil": 1.30, "N": 1.15}),
        }
        rows = []
        for tname, df_te in truths.items():
            x_te = simulate(df_te, pool) + rng.normal(0, SIGMA, (N_TEST, 10))
            y_te = targets(df_te)[cols].to_numpy(float)
            for arm, lut in [("A_broad", lut_broad), ("B_prior", lut_prior)]:
                pred, sd, dist = lut.predict(x_te)
                for r in metrics(y_te, pred, cols):
                    rows.append(dict(truth=tname, arm=arm, method="LUT_top40", **r))
                if tname == "truth_prior":
                    thr[arm] = dict(sd_cwc_q90=float(np.quantile(sd[:, 2], 0.90)),
                                    dist_q99=float(np.quantile(dist, 0.99)))
                # abstention value: error kept vs removed (prior thresholds)
                keep = sd[:, 2] <= np.quantile(sd[:, 2], 0.90)
                rows.append(dict(truth=tname, arm=arm, method="abstain_q90",
                                 target="CWC_green",
                                 r2=np.nan,
                                 rmse=float(np.sqrt(np.mean(
                                     (pred[keep, 2] - y_te[keep, 2]) ** 2))),
                                 bias=float(np.mean(pred[keep, 2] - y_te[keep, 2])),
                                 spearman=float(keep.mean())))
            # index baselines fitted on prior training spectra
            idx_tr, idx_te = indices(x_prior), indices(x_te)
            for idx_name, tgt in [("NDII", "CWC_green"), ("GVMI", "CWC_green"),
                                  ("CIrededge", "CCC")]:
                j = cols.index(tgt)
                a, b0 = np.polyfit(idx_tr[idx_name], targets(df_prior)[tgt], 1)
                pred = a * idx_te[idx_name].to_numpy() + b0
                for r in metrics(y_te[:, [j]], pred[:, None], [tgt]):
                    rows.append(dict(truth=tname, arm="index",
                                     method=idx_name, **r))
            print(tname, "done", round(time.time() - t0, 1), "s", flush=True)
        pd.DataFrame(rows).to_csv(OUT / "synthetic_metrics.csv", index=False)
        meta["thresholds"] = thr
        # domain gap: mean synthetic spectrum per arm (for real comparison)
        meta["synth_mean_broad"] = x_broad.mean(0).tolist()
        meta["synth_mean_prior"] = x_prior.mean(0).tolist()
    meta["runtime_s"] = round(time.time() - t0, 1)
    json.dump(meta, open(OUT / "metadata.json", "w"), indent=1)
    print(json.dumps(meta, indent=1)[:800])
    print("synthetic done", meta["runtime_s"], "s")

if __name__ == "__main__":
    main()
