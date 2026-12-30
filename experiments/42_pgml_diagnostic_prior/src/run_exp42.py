#!/usr/bin/env python3
"""Exp42 (2026-12-30): diagnostic layer inside PGML + prior-vs-spectrum.

User direction: put the closed-loop diagnostic value into PGML and work
the new idea "where does the model read the spectrum, where does it
guess from the prior?" (nuisance-marginalised identifiability angle;
plain identifiability budget is already published: Arp 2026,
Zurita-Milla 2015, de Sa 2021, Verhoef 2007/Laurent 2011, Combal
2000/2002 -- not claimed here).

Part A -- diagnostic layer beside frozen PGML D+nob11:
  The cycle-5 architecturally-isolated decomposed decoder (frozen
  diagnostic encoder + separate latent net, retrained identically,
  2 seeds) sits NEXT TO the frozen bundle. Frozen CWC/CCC/flag are
  computed by the bundle alone; attaching the diagnostic must change
  them by exactly 0 (verified on real spectra). Diagnostic outputs
  (haze / shadow / latent RMS / recon residual) are reported beside
  the three-level flag, never masking any row. Added value vs the
  current flag is measured as discrimination (AUC) on: real dust date
  vs other dates, synthetic wet vs dry soil, rice-like candidate
  blocks vs farm blocks (Aug), winter-cereal candidate vs farm
  (Apr), bare candidate vs farm. Candidates are phenology candidates
  only (Exp28 clusters), not crop labels.

Part B -- spectrum or prior?
  Fresh v3.1 synthetic (12k, same sampler/levers/observation model).
  Arms permute parameter columns independently BEFORE simulation:
  marginals preserved exactly, joint prior correlations broken
  (stage/month/geometry kept; cover fractions resampled by the same
  observation model, so LAI-cover coupling is part of what breaks).
  Arms: baseline, permute-all [N,Cab,Car,Cbrown,Cw,Cm,LAI,lidfa],
  and single-column permutes for LAI/Cab/Cw/Cm/N/lidfa.
  Frozen PGML judged on CWC/CCC and member state LAI/Cw/Cab;
  diagnostic encoder judged on Cw/Cab/LAI/Cm/N/lidfa. Prior-only
  baseline = predicting the baseline-arm mean (RMSE = target SD).
  Retrain check: sklearn MLP on 30k baseline vs 30k permute-all
  synthetic, both judged on permute-all test -- if retraining
  recovers accuracy, the spectrum carries the information and the
  frozen model was leaning on prior correlation; if not, the
  information is not in the 10 bands at this noise/nuisance level.
  Linked to cycle-8 nuisance-absorption / posterior-SD budget.

No ground-accuracy claim; SL2P comparison only; Hajeb untouched;
no masking; Landsat CCC not used. Local commit only, no push.
"""
import importlib.util, json, resource, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/42_pgml_diagnostic_prior"
CYC7 = REPO / "experiments/26_closed_loop/cycles/cycle7_real_domain_shift"
SEED, K = 20261230, 2
DUST = "2020-09-02"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc7 = _load("run_cycle7", CYC7 / "src/run_cycle7.py")
rc5, rc3, rc2, cl, v31, v3 = rc7.rc5, rc7.rc3, rc7.rc2, rc7.cl, rc7.v31, rc7.v3
from common20 import BANDS, load_real  # noqa: E402
inf = _load("frozen_inference", REPO / "experiments/robustness"
            "/35_frozen_bundle_d_nob11/src/inference.py")


def auc(pos, neg):
    """Rank AUC P(pos > neg), ties 0.5."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    allv = np.concatenate([pos, neg])
    ranks = pd.Series(allv).rank().to_numpy()
    r = ranks[:len(pos)].sum()
    return float((r - len(pos) * (len(pos) + 1) / 2)
                 / (len(pos) * len(neg)))


def rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def build_ctx(p, m, Xr):
    z = np.load(rc7.rc6.CYC2 / "outputs/pure_and_recorded_obs.npz")
    x_pure, x_obs = z["x_pure"].astype(float), z["x_obs"].astype(float)
    draws = {k_: z[k_] for k_ in ("soil", "trash", "stem", "shadow",
                                  "haze_amp")}
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(p))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    soil_pool, trash_pool = v31.pools(Xr, m)
    stem_pool = np.clip(trash_pool * v31.STEM_LIFT, None, 0.85)
    bases = {}
    for name, pool in [("soil", soil_pool), ("trash", trash_pool),
                       ("stem", stem_pool)]:
        mu, comps, _ = rc2.pca_basis(pool)
        bases[name] = (mu, comps)
    lat_scale = []
    for name in rc3.ENDMEMBERS:
        mu, comps = bases[name]
        _, coef = rc2.project(draws[name].astype(float), mu, comps, 2)
        lat_scale.extend(coef[tr].std(0).tolist())
    par_t = p[[q[0] for q in rc3.PARAMS]].to_numpy(float)
    fr_t = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    geom_plat = np.column_stack(
        [p[["tts", "tto", "psi"]].to_numpy(float),
         (p.platform == "Sentinel-2B").astype(float)])
    Y = rc3.derived(par_t, fr_t)
    F, _ = rc2.pure_features(p)
    zw = np.load(rc7.rc6.CYC3 / "outputs/pure_surrogate_weights.npz")
    sur = cl.MLP([15, 256, 256, 10], np.random.default_rng(0))
    sur.W = [zw[f"W{i}"] for i in range(3)]
    sur.b = [zw[f"b{i}"] for i in range(3)]
    ctx = dict(sur=sur, f_mu=F[tr].mean(0), f_sd=F[tr].std(0) + 1e-9,
               y_mu=x_pure[tr].mean(0), y_sd=x_pure[tr].std(0),
               bases=bases, lat_scale=np.array(lat_scale),
               shadow_stats=(float(draws["shadow"][tr].mean()),
                             float(draws["shadow"][tr].std())),
               haze_stats=(float(draws["haze_amp"][tr].mean()),
                           float(draws["haze_amp"][tr].std())))
    return ctx, (x_obs, par_t, fr_t, geom_plat, Y, tr), te, soil_pool, trash_pool


def candidate_spectra():
    """Exp28 block spectra for candidate clusters, two dates."""
    import rasterio
    from rasterio.enums import Resampling
    z = np.load(REPO / "experiments/robustness/28_crop_generalization"
                "/outputs/cluster_map.npz")
    labels, farmb = z["labels"].ravel(), z["farm"].ravel()
    scenes = HOME / "workspace/RS/Thesis/data/s2-data/s2_output"
    band_files = ["blue", "green", "red", "rededge05", "rededge06",
                  "rededge07", "nir08", "nir08a", "swir16", "swir22"]
    out = {}
    for date in ("20200405", "20200828"):
        dirs = [d for d in scenes.glob(f"sentinel_{date}_*")]
        if not dirs:
            continue
        p = dirs[0]
        with rasterio.open(p / "nir08a.tif") as s:
            shape = s.shape
        x = np.empty(shape + (10,), dtype=np.float32)
        for i, b in enumerate(band_files):
            with rasterio.open(p / f"{b}.tif") as s:
                x[:, :, i] = s.read(1, out_shape=shape,
                                    resampling=Resampling.average) / 10000.0
        bh, bw = shape[0] // 5, shape[1] // 5
        xb = x[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10)
        out[date] = (np.nan_to_num(xbm), labels, farmb)
    return out


def main():
    t_all = time.time()
    (EXP / "outputs").mkdir(parents=True, exist_ok=True)
    p = pd.read_csv(REPO / "experiments/25_pgml/outputs"
                    "/lut_v31_parameters.csv")
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    ctx, data, te, soil_pool, trash_pool = build_ctx(p, m, Xr)
    x_obs, par_t, fr_t, geom_plat, Y, tr = data
    frozen = inf.load_bundle(REPO / "experiments/robustness"
                             "/35_frozen_bundle_d_nob11/outputs/bundle")
    geom_r = np.column_stack([
        m.sun_zenith.fillna(35.).to_numpy(float), np.full(len(m), 4.),
        150 - np.abs(m.sun_azimuth.fillna(150.).to_numpy(float) - 150),
        (m.platform == "Sentinel-2B").astype(float).to_numpy()])

    # ---- train diagnostic layer (2 seeds, cycle-5 identical) ----
    diags = []
    for s_idx in range(2):
        t0 = time.time()
        enc = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                     np.random.default_rng(SEED + 100 + s_idx))
        rc5.train_encoder(enc, data, dict(w_recon=0.0,
                                          par_mask=np.ones(11),
                                          route_fr=1), ctx,
                          SEED + 200 + s_idx)
        latnet = cl.MLP([33, 192, 128, 3 * K + 2],
                        np.random.default_rng(SEED + 300 + s_idx))
        rc5.train_latnet(latnet, enc, data, "cond", ctx,
                         SEED + 200 + s_idx)
        diags.append((enc, latnet))
        print(f"diag seed {s_idx} trained {time.time()-t0:.0f}s",
              flush=True)

    def diagnose(X, geom):
        """Seed-averaged diagnostic outputs beside frozen PGML."""
        hs, ss, ls, rs, pars = [], [], [], [], []
        for enc, latnet in diags:
            pr = rc5.predict_frozen(enc, latnet, "cond", X, geom, ctx)
            hs.append(pr["haze"]); ss.append(pr["shadow"])
            ls.append(np.sqrt((pr["lat"] ** 2).mean(1)))
            rs.append(np.sqrt(((pr["rec"] - X) ** 2).mean(1)))
            pars.append(pr["par"])
        return dict(haze=np.mean(hs, 0), shadow=np.mean(ss, 0),
                    lat_rms=np.mean(ls, 0), recon=np.mean(rs, 0),
                    par=np.mean(pars, 0))

    # ---- Part A ----
    print("Part A: diagnostic beside frozen PGML", flush=True)
    before = frozen.predict(Xr)
    dg_real = diagnose(Xr, geom_r)
    after = frozen.predict(Xr)
    zero_diff = max(float(np.abs(before[k] - after[k]).max())
                    for k in ("cwc", "ccc", "rhat_cwc", "flag"))
    print("frozen zero-diff with diagnostic attached:", zero_diff,
          flush=True)
    is_dust = (m.date == DUST).to_numpy()
    ndvi = m.ndvi.to_numpy(float)
    wet = p.wet_soil.to_numpy(bool)[te]
    dg_te = diagnose(x_obs[te], geom_plat[te])
    fr_te = frozen.predict(x_obs[te])
    cand = candidate_spectra()
    cond = {}

    def add_cond(name, X, geom, mask=None):
        dg = diagnose(X, geom)
        fr = frozen.predict(X)
        if mask is not None:
            dg = {k: v[mask] for k, v in dg.items() if k != "par"}
            fr = {k: v[mask] for k, v in fr.items()}
        cond[name] = dict(dg=dg, fr=fr)
        return cond[name]

    g_approx = lambda n: np.column_stack(
        [np.full(n, 35.), np.full(n, 4.), np.zeros(n), np.zeros(n)])
    add_cond("real_dust", Xr, geom_r, is_dust)
    add_cond("real_nondust", Xr, geom_r, ~is_dust)
    add_cond("real_bare", Xr, geom_r, ndvi < 0.15)
    add_cond("real_dense", Xr, geom_r, ndvi > 0.7)
    cond["synth_wet"] = dict(
        dg={k: v[wet] for k, v in dg_te.items() if k != "par"},
        fr={k: v[wet] for k, v in fr_te.items()})
    cond["synth_dry"] = dict(
        dg={k: v[~wet] for k, v in dg_te.items() if k != "par"},
        fr={k: v[~wet] for k, v in fr_te.items()})
    # candidate clusters: 5 winter cereal, 4 rice-like, 0 bare
    for date, lab, nm in [("20200405", 5, "cand_winter_cereal_apr"),
                          ("20200828", 4, "cand_rice_like_aug"),
                          ("20200828", 0, "cand_bare_aug")]:
        if date in cand:
            Xb, labels, farmb = cand[date]
            add_cond(nm, Xb, g_approx(len(Xb)), labels == lab)
            add_cond(f"farm_blocks_{date}", Xb, g_approx(len(Xb)), farmb)

    rows = []
    for name, c in cond.items():
        rows.append(dict(
            condition=name, n=int(len(c["fr"]["cwc"])),
            cwc_median=float(np.median(c["fr"]["cwc"])),
            rhat_median=float(np.median(c["fr"]["rhat_cwc"])),
            flag_uncertain=float((c["fr"]["flag"] == 2).mean()),
            flag_good=float((c["fr"]["flag"] == 0).mean()),
            haze_median=float(np.median(c["dg"]["haze"])),
            shadow_median=float(np.median(c["dg"]["shadow"])),
            lat_rms_median=float(np.median(c["dg"]["lat_rms"])),
            recon_median=float(np.median(c["dg"]["recon"]))))
    df_cond = pd.DataFrame(rows)
    df_cond.to_csv(EXP / "outputs/diagnostic_conditions.csv", index=False)
    print(df_cond.round(4).to_string(index=False), flush=True)

    pairs = [("real_dust", "real_nondust"),
             ("synth_wet", "synth_dry"),
             ("cand_rice_like_aug", "farm_blocks_20200828"),
             ("cand_winter_cereal_apr", "farm_blocks_20200405"),
             ("cand_bare_aug", "farm_blocks_20200828"),
             ("real_bare", "real_dense")]
    auc_rows = []
    for a, b in pairs:
        if a not in cond or b not in cond:
            continue
        r = dict(pair=f"{a} vs {b}")
        for sig, src in [("haze", "dg"), ("shadow", "dg"),
                         ("lat_rms", "dg"), ("recon", "dg")]:
            r[f"auc_{sig}"] = auc(cond[a][src][sig], cond[b][src][sig])
        r["auc_rhat"] = auc(cond[a]["fr"]["rhat_cwc"],
                            cond[b]["fr"]["rhat_cwc"])
        r["auc_flag"] = auc(cond[a]["fr"]["flag"], cond[b]["fr"]["flag"])
        auc_rows.append(r)
    df_auc = pd.DataFrame(auc_rows)
    df_auc.to_csv(EXP / "outputs/diagnostic_auc.csv", index=False)
    print(df_auc.round(3).to_string(index=False), flush=True)

    # ---- Part B ----
    print("Part B: spectrum or prior?", flush=True)
    scenes = v3.load_scenes()
    PAR = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "LAI", "lidfa"]
    n_te, n_tr = 12000, 30000
    df_te0 = v31.apply_levers(
        v3.sample_v3(n_te, np.random.default_rng(SEED + 700), scenes),
        v31.CHOSEN)
    df_tr0 = v31.apply_levers(
        v3.sample_v3(n_tr, np.random.default_rng(SEED + 800), scenes),
        v31.CHOSEN)

    def permute(df, cols, seed):
        df = df.copy(); rng = np.random.default_rng(seed)
        for c in cols:
            df[c] = df[c].to_numpy()[rng.permutation(len(df))]
        return df

    def simulate_observe(df, seed):
        with Pool(4, initializer=v3._init) as pool:
            x_pure = v3.simulate(df, pool)
        x, y, frac = v31.observe31(x_pure, df,
                                   np.random.default_rng(seed),
                                   soil_pool, trash_pool, v31.CHOSEN)
        return x, y, frac

    arms = {"baseline": [], "permute_all": PAR}
    for c in ["LAI", "Cab", "Cw", "Cm", "N", "lidfa"]:
        arms[f"permute_{c}"] = [c]
    par_names = [q[0] for q in rc3.PARAMS]
    print("encoder par order:", par_names, flush=True)
    results_b, base_means = {}, None
    test_cache = {}
    for arm, cols in arms.items():
        df = permute(df_te0, cols, SEED + 900) if cols else df_te0
        x, y, frac = simulate_observe(df, SEED + 1000)
        test_cache[arm] = (x, y, df)
        fr = frozen.predict(x)
        # member state outputs (internal chain, same as predict)
        xg = frozen._guard(x)
        P = np.mean([frozen._member_predict(i, xg)
                     for i in range(frozen.n_members)], 0)
        geom = np.column_stack([df[["tts", "tto", "psi"]].to_numpy(float),
                                (df.platform == "Sentinel-2B")
                                .astype(float)])
        dg = diagnose(x, geom)
        truth = dict(CWC=y[:, 2], CCC=y[:, 3], LAI=y[:, 4],  # LAI_eff
                     LAI_raw=df.LAI.to_numpy(),
                     Cw=df.Cw.to_numpy(), Cab=df.Cab.to_numpy(),
                     Cm=df.Cm.to_numpy(), N=df.N.to_numpy(),
                     lidfa=df.lidfa.to_numpy())
        pred = dict(CWC=fr["cwc"], CCC=fr["ccc"], LAI=P[:, 2],
                    Cw=P[:, 3], Cab=P[:, 4])
        enc_pred = {nm: dg["par"][:, par_names.index(nm)]
                    for nm in ["Cw", "Cab", "Cm", "N", "lidfa"]}
        enc_pred["LAI_raw"] = dg["par"][:, par_names.index("LAI")]
        if base_means is None:
            base_means = {k: float(v.mean()) for k, v in truth.items()}
        row = {}
        for k in truth:
            row[f"{k}_sd"] = float(truth[k].std())
            row[f"{k}_prior_only_rmse"] = rmse(
                np.full(len(x), base_means[k]), truth[k])
            if k in pred:
                row[f"{k}_pgml_rmse"] = rmse(pred[k], truth[k])
            if k in enc_pred:
                row[f"{k}_enc_rmse"] = rmse(enc_pred[k], truth[k])
        row["flag_uncertain"] = float((fr["flag"] == 2).mean())
        row["rhat_median"] = float(np.median(fr["rhat_cwc"]))
        row["haze_median"] = float(np.median(dg["haze"]))
        row["recon_median"] = float(np.median(dg["recon"]))
        results_b[arm] = row
        print(arm, {k: round(v, 4) for k, v in row.items()
                    if k.endswith("_rmse") or k in
                    ("flag_uncertain", "rhat_median")}, flush=True)
    df_b = pd.DataFrame(results_b).T
    df_b.to_csv(EXP / "outputs/prior_breaking.csv")

    # retrain check on permute-all
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    print("retrain check", flush=True)
    x_tr_base, y_tr_base, _ = simulate_observe(df_tr0, SEED + 1100)
    df_tr_perm = permute(df_tr0, PAR, SEED + 1200)
    x_tr_perm, y_tr_perm, _ = simulate_observe(df_tr_perm, SEED + 1100)
    x_te_perm, y_te_perm, _ = test_cache["permute_all"]
    x_te_base, y_te_base, _ = test_cache["baseline"]
    retrain = {}
    for name, (xtr, ytr) in [("train_baseline", (x_tr_base, y_tr_base)),
                             ("train_permute_all",
                              (x_tr_perm, y_tr_perm))]:
        sc = StandardScaler().fit(xtr)
        mlp = MLPRegressor(hidden_layer_sizes=(192, 96), max_iter=80,
                           early_stopping=True, random_state=SEED)
        mlp.fit(sc.transform(xtr), ytr[:, 2:4])
        for tname, (xte, yte) in [("test_baseline",
                                   (x_te_base, y_te_base)),
                                  ("test_permute_all",
                                   (x_te_perm, y_te_perm))]:
            pr = mlp.predict(sc.transform(xte))
            retrain[f"{name}|{tname}"] = dict(
                CWC_rmse=rmse(pr[:, 0], yte[:, 2]),
                CCC_rmse=rmse(pr[:, 1], yte[:, 3]))
        print(name, retrain, flush=True)

    # cycle-8 link
    c8 = json.load(open(REPO / "experiments/26_closed_loop/cycles"
                        "/cycle8_identifiability/outputs/summary.json"))
    c8_vars = {v["variable"]: v for v in c8["variables"]}

    summary = dict(
        experiment=42, date="2026-12-30", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        part_a=dict(zero_diff_frozen=zero_diff,
                    conditions=rows, auc=auc_rows),
        part_b=dict(arms=results_b, retrain=retrain,
                    cycle8={k: dict(
                        post_sd=c8_vars[k]["post_sd_recon_median"],
                        absorb_resid=c8_vars[k]["absorb_resid_median"],
                        signal=c8_vars[k]["signal_per_sd_median"])
                        for k in ["Cw", "Cab", "LAI", "Cm", "N", "lidfa"]
                        if k in c8_vars}),
        total_s=time.time() - t_all,
        peak_rss_mb=resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss / 1024,
        note=("Diagnostic beside frozen bundle, zero-diff verified; "
              "candidates are phenology candidates only; prior "
              "permutation preserves marginals, breaks joint "
              "correlations; no ground claim, no masking."))
    json.dump(summary, open(EXP / "outputs/summary.json", "w"),
              indent=1, default=float)
    print("total", round(summary["total_s"], 1), "s rss_mb",
          round(summary["peak_rss_mb"]), flush=True)


if __name__ == "__main__":
    main()
