#!/usr/bin/env python3
"""Cycle 6 (2026-12-30 05:05): uncertainty layer on the frozen architecture.

Cycle 5 verdict: frozen constraint encoder + separate conditional latent net
reconstructs 0.0058 with parameters exactly unchanged; the loop became a
diagnostic layer. Its value depends on whether the per-pixel reconstruction
residual / latent state predicts retrieval error.

Question: do recon residual, latent magnitude and haze (dust) latent predict
CWC/CCC error on held-out synthetic clean + spectral-stress spectra, well
enough for a calibrated expected-RMSE and a 3-level flag (no masking)?
Baseline: error predictor from the spectrum only (no recon features).
Third arm: combined, to measure the incremental value of recon features.

Design (same data/split/seeds/init as cycles 3-5; frozen cond arm of cycle 5
retrained identically, 2 seeds): encoder+latent net train on 48k train split.
Error predictors (small MLP -> log err^2 for CWC/CCC) are fit ONLY on the
6k validation split, clean spectra, with 2-fold cross-fitting: cross-fitted
predictions calibrate the sigma scale and flag tertile thresholds; the two
fold models averaged predict the 6k test split, clean and under the same
8 spectral-stress corruptions as cycles 3-5 (mh.stress_spectra, seed+4).
Stress is therefore out-of-distribution for the error predictor by design.
Acceptance: Spearman(sigma, |err|), 90% interval coverage on test, and
actual RMSE separation across flag levels, especially under stress; recon
features must beat the spectrum-only baseline to claim added value.
Synthetic only; no field claim; Hajeb untouched; PGML D+nob11 stays main.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle6_uncertainty_layer"
CYC5 = EXP / "cycles/cycle5_architectural_isolation"
CYC3 = EXP / "cycles/cycle3_decomposed_closed_loop"
CYC2 = EXP / "cycles/cycle2_pure_surrogate_latent"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc5 = _load("run_cycle5", CYC5 / "src/run_cycle5.py")
rc3, rc2, cl, v31, v3, mh = rc5.rc3, rc5.rc2, rc5.cl, rc5.v31, rc5.v3, rc5.mh
from common20 import BANDS, load_real  # noqa: E402

SEED, K, W_LAT = 20261230, 2, 0.05
TARGETS = ["cwc", "ccc"]
# band groups in BANDS order B2 B3 B4 B5 B6 B7 B8 B8A B11 B12
GROUPS = dict(vis=[0, 1, 2], rededge=[3, 4, 5], nir=[6, 7], swir=[8, 9])
RECON_FEATS = (["log_recon_rmse", "log_max_resid"]
               + [f"log_resid_{g}" for g in GROUPS]
               + ["lat_rms", "lat_soil", "lat_trash", "lat_stem",
                  "shadow", "haze"])
SPEC_FEATS = [f"spec_{i}" for i in range(18)]  # enc_input: 10 bands + indices
FEATURE_SETS = dict(spectrum_only=SPEC_FEATS, recon_latent=RECON_FEATS,
                    combined=SPEC_FEATS + RECON_FEATS)


def pixel_features(pr, X):
    """Per-pixel diagnostic features from a frozen-architecture prediction."""
    resid = pr["rec"] - X
    eps = 1e-6
    feats = {
        "log_recon_rmse": np.log(np.sqrt((resid ** 2).mean(1)) + eps),
        "log_max_resid": np.log(np.abs(resid).max(1) + eps),
        "lat_rms": np.sqrt((pr["lat"] ** 2).mean(1)),
        "lat_soil": np.sqrt((pr["lat"][:, 0:2] ** 2).mean(1)),
        "lat_trash": np.sqrt((pr["lat"][:, 2:4] ** 2).mean(1)),
        "lat_stem": np.sqrt((pr["lat"][:, 4:6] ** 2).mean(1)),
        "shadow": pr["shadow"], "haze": pr["haze"],
        "recon_rmse": np.sqrt((resid ** 2).mean(1)),
    }
    for g, cols in GROUPS.items():
        feats[f"log_resid_{g}"] = np.log(
            np.sqrt((resid[:, cols] ** 2).mean(1)) + eps)
    spec = cl.enc_input(X)
    for i in range(18):
        feats[f"spec_{i}"] = spec[:, i]
    return feats


def rankdata(a):
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), float)
    ranks[order] = np.arange(len(a))
    return ranks


def spearman(a, b):
    ra, rb = rankdata(np.asarray(a, float)), rankdata(np.asarray(b, float))
    ra -= ra.mean(); rb -= rb.mean()
    return float((ra * rb).sum() / np.sqrt((ra ** 2).sum() * (rb ** 2).sum()))


def train_error_mlp(F, err, seed, epochs=80, bs=512):
    """MLP features -> log(err^2) for both targets; returns predict fn."""
    mu, sd = F.mean(0), F.std(0) + 1e-9
    T = np.log(err ** 2 + 1e-6)
    t_mu, t_sd = T.mean(0), T.std(0) + 1e-9
    Z, Tz = (F - mu) / sd, (T - t_mu) / t_sd
    net = cl.MLP([F.shape[1], 48, 48, 2], np.random.default_rng(seed))
    rng = np.random.default_rng(seed + 1)
    for ep in range(epochs):
        lr = 2e-4 + 0.5 * (2e-3 - 2e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(len(F))
        for i in range(0, len(idx), bs):
            j = idx[i:i + bs]
            pred = net.forward(Z[j])
            _, gW, gb = net.backward(2 * (pred - Tz[j]) / len(j) / 2)
            net.step(gW, gb, lr)

    def predict_sigma(Fq):
        log_err2 = net.forward((Fq - mu) / sd) * t_sd + t_mu
        return np.exp(0.5 * log_err2)
    return predict_sigma


def calibrate(sigma_cal, err_cal):
    """Scale so mean(err^2/sigma^2)=1 on calibration; tertile thresholds."""
    scale = np.sqrt((err_cal ** 2).mean(0) / (sigma_cal ** 2).mean(0))
    sig = sigma_cal * scale
    thr = np.quantile(sig, [1 / 3, 2 / 3], axis=0)  # (2, 2 targets)
    return scale, thr


def flag_levels(sigma, thr):
    """0 good / 1 caution / 2 uncertain per target; every pixel assigned."""
    return (sigma > thr[0]).astype(int) + (sigma > thr[1]).astype(int)


def eval_condition(sigma, err, thr):
    """sigma, err: (n,2) calibrated sigma and signed error."""
    out = {}
    flags = flag_levels(sigma, thr)
    for j, t in enumerate(TARGETS):
        levels = []
        for lv in range(3):
            m = flags[:, j] == lv
            levels.append(dict(share=float(m.mean()),
                               rmse=float(np.sqrt((err[m, j] ** 2).mean()))
                               if m.any() else None,
                               mean_sigma=float(sigma[m, j].mean())
                               if m.any() else None))
        out[t] = dict(
            rmse=float(np.sqrt((err[:, j] ** 2).mean())),
            spearman=spearman(sigma[:, j], np.abs(err[:, j])),
            coverage90=float((np.abs(err[:, j]) <= 1.645 * sigma[:, j]).mean()),
            mean_sigma=float(sigma[:, j].mean()),
            sigma_rmse_ratio=float(sigma[:, j].mean()
                                   / np.sqrt((err[:, j] ** 2).mean())),
            flag=levels,
            flag_ratio=float(levels[2]["rmse"] / levels[0]["rmse"]))
    return out


def main():
    t_all = time.time()
    p = pd.read_csv(REPO / "experiments/25_pgml/outputs/lut_v31_parameters.csv")
    z = np.load(CYC2 / "outputs/pure_and_recorded_obs.npz")
    x_pure, x_obs = z["x_pure"].astype(float), z["x_obs"].astype(float)
    draws = {k_: z[k_] for k_ in ("soil", "trash", "stem", "shadow", "haze_amp")}
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(p))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = v31.pools(Xr, m)
    stem_pool = np.clip(trash_pool * v31.STEM_LIFT, None, 0.85)
    bases = {}
    for name, pool in [("soil", soil_pool), ("trash", trash_pool),
                       ("stem", stem_pool)]:
        mu, comps, _ = rc2.pca_basis(pool)
        bases[name] = (mu, comps)
    coef_true, lat_scale = [], []
    for name in rc3.ENDMEMBERS:
        mu, comps = bases[name]
        _, coef = rc2.project(draws[name].astype(float), mu, comps, 2)
        coef_true.append(coef)
        lat_scale.extend(coef[tr].std(0).tolist())
    lat_scale = np.array(lat_scale)
    par_t = p[[q[0] for q in rc3.PARAMS]].to_numpy(float)
    fr_t = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    geom_plat = np.column_stack([p[["tts", "tto", "psi"]].to_numpy(float),
                                 (p.platform == "Sentinel-2B").astype(float)])
    Y = rc3.derived(par_t, fr_t)
    F, _ = rc2.pure_features(p)
    zw = np.load(CYC3 / "outputs/pure_surrogate_weights.npz")
    sur = cl.MLP([15, 256, 256, 10], np.random.default_rng(0))
    sur.W = [zw[f"W{i}"] for i in range(3)]
    sur.b = [zw[f"b{i}"] for i in range(3)]
    ctx = dict(sur=sur, f_mu=F[tr].mean(0), f_sd=F[tr].std(0) + 1e-9,
               y_mu=x_pure[tr].mean(0), y_sd=x_pure[tr].std(0),
               bases=bases, lat_scale=lat_scale,
               shadow_stats=(float(draws["shadow"][tr].mean()),
                             float(draws["shadow"][tr].std())),
               haze_stats=(float(draws["haze_amp"][tr].mean()),
                           float(draws["haze_amp"][tr].std())))
    data = (x_obs, par_t, fr_t, geom_plat, Y, tr)
    stress_te = mh.stress_spectra(x_obs[te], np.random.default_rng(SEED + 4))

    results = dict(cycle=6, date="2026-12-30", seed=SEED,
                   env=dict(python=sys.version.split()[0],
                            numpy=np.__version__, pandas=pd.__version__,
                            interpreter=sys.executable),
                   split=dict(test=len(te), val=len(va), train=len(tr)),
                   feature_sets={k: v for k, v in FEATURE_SETS.items()},
                   seeds={})
    rows = []
    for s_idx in range(2):
        t0 = time.time()
        enc = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                     np.random.default_rng(SEED + 100 + s_idx))
        rc5.train_encoder(enc, data, dict(w_recon=0.0, par_mask=np.ones(11),
                                          route_fr=1), ctx, SEED + 200 + s_idx)
        latnet = cl.MLP([33, 192, 128, 3 * K + 2],
                        np.random.default_rng(SEED + 300 + s_idx))
        rc5.train_latnet(latnet, enc, data, "cond", ctx, SEED + 200 + s_idx)
        train_s = time.time() - t0

        def predict(Xq, gq):
            return rc5.predict_frozen(enc, latnet, "cond", Xq, gq, ctx)

        pr_va = predict(x_obs[va], geom_plat[va])
        pr_te = predict(x_obs[te], geom_plat[te])
        err_va = pr_va["der"][:, :2] - Y[va, :2]
        err_te = pr_te["der"][:, :2] - Y[te, :2]
        feat_va = pixel_features(pr_va, x_obs[va])
        feat_te = pixel_features(pr_te, x_obs[te])
        # stress predictions pooled + per corruption
        stress_err, stress_feat, per_corr = [], [], {}
        for name, qx in stress_te.items():
            q = predict(qx, geom_plat[te])
            stress_err.append(q["der"][:, :2] - Y[te, :2])
            stress_feat.append(pixel_features(q, qx))
            per_corr[name] = dict(
                recon_rmse=float(np.sqrt(((q["rec"] - qx) ** 2).mean())),
                cwc_rmse=float(np.sqrt((stress_err[-1][:, 0] ** 2).mean())),
                ccc_rmse=float(np.sqrt((stress_err[-1][:, 1] ** 2).mean())))
        err_stress = np.vstack(stress_err)
        feat_stress = {k: np.concatenate([f[k] for f in stress_feat])
                       for k in feat_te}
        recon_te = float(np.sqrt(((pr_te["rec"] - x_obs[te]) ** 2).mean()))
        print(f"seed {s_idx} train {train_s:.0f}s recon_te {recon_te:.4f} "
              f"cwc {np.sqrt((err_te[:,0]**2).mean()):.4f} "
              f"ccc {np.sqrt((err_te[:,1]**2).mean()):.4f}", flush=True)

        # single-feature Spearman (raw diagnostic signals, no fitting)
        single = {}
        for fname in ["recon_rmse", "lat_rms", "haze", "shadow"]:
            single[fname] = {}
            for cond, feats, err in [("clean", feat_te, err_te),
                                     ("stress", feat_stress, err_stress)]:
                single[fname][cond] = {
                    t: spearman(feats[fname], np.abs(err[:, j]))
                    for j, t in enumerate(TARGETS)}

        seed_res = dict(train_s=train_s, recon_rmse_test=recon_te,
                        per_corruption=per_corr, single_feature=single,
                        arms={})
        rng_fold = np.random.default_rng(SEED + 50 + s_idx)
        fold_id = rng_fold.permutation(len(va)) % 2
        for arm, cols in FEATURE_SETS.items():
            Fva = np.column_stack([feat_va[c] for c in cols])
            Fte = np.column_stack([feat_te[c] for c in cols])
            Fst = np.column_stack([feat_stress[c] for c in cols])
            sigma_va = np.zeros((len(va), 2))
            sigma_te = np.zeros((len(te), 2))
            sigma_st = np.zeros((len(err_stress), 2))
            for fold in range(2):
                fit = fold_id == fold
                fn = train_error_mlp(Fva[fit], err_va[fit],
                                     SEED + 400 + 10 * s_idx + fold)
                sigma_va[~fit] = fn(Fva[~fit])          # cross-fitted
                sigma_te += fn(Fte) / 2                  # fold-averaged
                sigma_st += fn(Fst) / 2
            scale, thr = calibrate(sigma_va, err_va)
            arm_res = dict(
                scale=scale.tolist(), thresholds=thr.tolist(),
                val_crossfit=eval_condition(sigma_va * scale, err_va, thr),
                test_clean=eval_condition(sigma_te * scale, err_te, thr),
                test_stress=eval_condition(sigma_st * scale, err_stress, thr))
            # per-corruption Spearman/coverage (mean over 8, rows correlated)
            pc = {t: dict(spearman=[], coverage90=[]) for t in TARGETS}
            for ci in range(8):
                sl = slice(ci * len(te), (ci + 1) * len(te))
                ev = eval_condition(sigma_st[sl] * scale, err_stress[sl], thr)
                for t in TARGETS:
                    pc[t]["spearman"].append(ev[t]["spearman"])
                    pc[t]["coverage90"].append(ev[t]["coverage90"])
            arm_res["stress_per_corruption_mean"] = {
                t: {k: float(np.mean(v)) for k, v in pc[t].items()}
                for t in TARGETS}
            # fixed PGML-style CWC thresholds 0.12/0.18 as secondary view
            if arm == "recon_latent":
                fixed = {}
                for cond, sig, err in [("clean", sigma_te * scale, err_te),
                                       ("stress", sigma_st * scale, err_stress)]:
                    fl = (sig[:, 0] > 0.12).astype(int) + (sig[:, 0] > 0.18)
                    fixed[cond] = [dict(
                        share=float((fl == lv).mean()),
                        rmse=float(np.sqrt((err[fl == lv, 0] ** 2).mean()))
                        if (fl == lv).any() else None) for lv in range(3)]
                arm_res["cwc_fixed_thresholds_0.12_0.18"] = fixed
            seed_res["arms"][arm] = arm_res
            for cond in ["test_clean", "test_stress"]:
                for t in TARGETS:
                    e = arm_res[cond][t]
                    rows.append(dict(seed=s_idx, arm=arm, condition=cond,
                                     target=t, rmse=e["rmse"],
                                     spearman=e["spearman"],
                                     coverage90=e["coverage90"],
                                     mean_sigma=e["mean_sigma"],
                                     flag_ratio=e["flag_ratio"],
                                     flag_good_rmse=e["flag"][0]["rmse"],
                                     flag_caution_rmse=e["flag"][1]["rmse"],
                                     flag_uncertain_rmse=e["flag"][2]["rmse"],
                                     flag_good_share=e["flag"][0]["share"],
                                     flag_caution_share=e["flag"][1]["share"],
                                     flag_uncertain_share=e["flag"][2]["share"]))
            print(s_idx, arm,
                  "clean sp", [round(arm_res["test_clean"][t]["spearman"], 3)
                               for t in TARGETS],
                  "stress sp", [round(arm_res["test_stress"][t]["spearman"], 3)
                                for t in TARGETS],
                  "cov", [round(arm_res["test_clean"][t]["coverage90"], 3)
                          for t in TARGETS],
                  [round(arm_res["test_stress"][t]["coverage90"], 3)
                   for t in TARGETS], flush=True)
        results["seeds"][str(s_idx)] = seed_res

    # seed-mean headline table
    df = pd.DataFrame(rows)
    df.to_csv(CYC / "outputs/arm_metrics.csv", index=False)
    results["seed_mean"] = df.groupby(
        ["arm", "condition", "target"]).mean(numeric_only=True) \
        .round(4).reset_index().to_dict("records")
    results["peak_rss_mb"] = resource.getrusage(
        resource.RUSAGE_SELF).ru_maxrss / 1024
    results["total_s"] = time.time() - t_all
    results["note"] = ("Frozen cond architecture of cycle 5 retrained "
                       "identically; error predictors fit on clean val only "
                       "(2-fold cross-fit calibration); stress OOD for the "
                       "predictor; no masking; synthetic only.")
    json.dump(results, open(CYC / "outputs/summary.json", "w"), indent=1)
    print(df.groupby(["arm", "condition", "target"])[
        ["rmse", "spearman", "coverage90", "flag_ratio",
         "flag_good_rmse", "flag_caution_rmse", "flag_uncertain_rmse"]]
        .mean().round(4).to_string())
    print("total", round(results["total_s"], 1),
          "rss_mb", round(results["peak_rss_mb"]))


if __name__ == "__main__":
    main()
