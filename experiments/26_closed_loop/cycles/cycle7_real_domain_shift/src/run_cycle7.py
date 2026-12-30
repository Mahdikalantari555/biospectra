#!/usr/bin/env python3
"""Cycle 7 (2026-12-30 06:05): real-spectra domain shift + flag-weighted
real adaptation.

Cycle 6 verdict: recon/latent features predict retrieval error worse than
the spectrum alone and add nothing incremental on synthetic data; the one
unique behaviour is aggregate reaction to corruption. Its remaining value
is domain-shift detection on real spectra. This cycle tests exactly that,
plus whether flag-weighted real adaptation changes any real outcome.

Part A (domain shift, frozen cond architecture of cycle 5/6, retrained
identically, 2 seeds): distribution of recon residual / latents / shadow /
haze / flag shares (recon-sigma and spectrum-sigma error predictors of
cycle 6, same protocol/seeds) on synthetic test clean, synthetic stress
pooled, and real farm-date spectra (load_real: farm-mean Sentinel-2 L2A
spectra merged with SL2P table; SL2P comparison-only, not truth), split by
dust date 2020-09-02 vs other dates and NDVI bare/dense. Per-date median
recon vs median B2 (dust proxy); per-farm dust-day CWC jump (dust date
minus mean of 2020-08-28 and 2020-09-07, same farm) vs recon residual /
sigmas / haze on the dust date.

Part B (flag-weighted adaptation): start from the joint w_recon=0.05
encoder (cycle 4 low-dose arm, same init/train seeds), then 15 epochs of
mixed batches: synthetic anchor (supervised + w_recon 0.05, batch 1024) +
real recon-only (w_recon 0.1 = Exp26 absolute real dose, batch 512,
latent prior 0.05) with per-sample real weights, all normalised to mean 1
so total dose is matched: uniform / heuristic (Exp26: dust date 0.1,
B2>0.12 0.3) / recon-flag (good 1, caution 0.3, uncertain 0.05 from the
cycle-6 recon sigma tertiles) / spectrum-flag (same weights from the
spectrum-only sigma). Flags are computed once, pre-adaptation, from the
frozen diagnostic layer. Judged on synthetic test clean/stress (must not
degrade), real mean CWC/CCC, bare anchor, dust jump, farm/date rank vs
SL2P (comparison only), real recon RMSE, and mean |delta CWC| vs the
no-adaptation arm. No field claim; Hajeb untouched; no masking (weights
downweight, never delete); PGML D+nob11 stays main.
"""
import copy, importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle7_real_domain_shift"
CYC6 = EXP / "cycles/cycle6_uncertainty_layer"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc6 = _load("run_cycle6", CYC6 / "src/run_cycle6.py")
rc5, rc3, rc2, cl, v31, v3, mh = (rc6.rc5, rc6.rc3, rc6.rc2, rc6.cl,
                                  rc6.v31, rc6.v3, rc6.mh)
from common20 import BANDS, load_real  # noqa: E402

SEED, K, W_LAT = 20261230, 2, 0.05
DUST = "2020-09-02"
FLAG_W = np.array([1.0, 0.3, 0.05])  # good / caution / uncertain


def decoder_rec(raw, geom_plat, ctx):
    par, fr, ends, shadow, haze, lat = rc3.decode_raw(raw, K, ctx)
    F = np.column_stack([par, geom_plat])
    canopy = ctx["sur"].forward((F - ctx["f_mu"]) / ctx["f_sd"]) \
        * ctx["y_sd"] + ctx["y_mu"]
    mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
           + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
    rec = mix * shadow[:, None] + haze[:, None] * v3.HAZE_DECAY[None, :]
    return rec, par, fr, shadow, haze, lat


def predict_joint(enc, X, geom_plat, ctx):
    raws = [enc.forward(cl.enc_input(X[i:i + 8192]))
            for i in range(0, len(X), 8192)]
    raw = np.vstack(raws)
    rec, par, fr, shadow, haze, lat = decoder_rec(raw, geom_plat, ctx)
    return dict(raw=raw, par=par, fr=fr, shadow=shadow, haze=haze, lat=lat,
                rec=rec, der=rc3.derived(par, fr))


def recon_prior_loss(raw, X, geom_plat, ctx, w_recon=0.1, w_lat=W_LAT):
    """Scalar real-adaptation loss (recon + latent prior), for FD tests."""
    rec, par, fr, shadow, haze, lat = decoder_rec(raw, geom_plat, ctx)
    nlat = 3 * K + 2
    sh_mu, sh_sd = ctx["shadow_stats"]; hz_mu, hz_sd = ctx["haze_stats"]
    prior = ((lat ** 2).sum(1).mean() / nlat
             + (((shadow - sh_mu) / sh_sd) ** 2).mean() / nlat
             + (((haze - hz_mu) / hz_sd) ** 2).mean() / nlat)
    return float(w_recon * (((rec - X) / rc3.RECON_SCALE) ** 2).mean()
                 + w_lat * prior)


def real_batch_grad(enc, Xb, geom_b, w_sample, ctx, w_recon=0.1):
    """Recon+prior gradient on unlabeled real spectra, per-sample weighted.

    Self-targets (par_t=par etc.) zero the supervised terms of
    rc5.raw_loss_grad exactly, leaving recon + latent prior.
    """
    raw = enc.forward(cl.enc_input(Xb))
    par, fr, *_ = rc3.decode_raw(raw, K, ctx)
    graw, losses, rec, _ = rc5.raw_loss_grad(
        raw, Xb, geom_b, par, fr, rc3.derived(par, fr), K, ctx,
        w_recon, W_LAT, np.ones(11), 1)
    graw = graw * w_sample[:, None]
    _, gW, gb = enc.backward(graw)
    return gW, gb, losses


def flag_weights(sigma_cwc, thr_cwc):
    """Tertile flag -> downweight (never delete), normalised to mean 1."""
    fl = (sigma_cwc > thr_cwc[0]).astype(int) + (sigma_cwc > thr_cwc[1])
    w = FLAG_W[fl]
    return w / w.mean(), fl


def adapt(enc0, data, Xreal, geom_r, w_real, ctx, seed,
          epochs=15, bs=1024, bs_real=512):
    enc = copy.deepcopy(enc0)
    X, par, fr, geom_plat, Y, tr = data
    rng = np.random.default_rng(seed)
    for ep in range(epochs):
        lr = 1e-4 + 0.5 * (8e-4 - 1e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i + bs]
            raw = enc.forward(cl.enc_input(X[j]))
            graw, _, _, _ = rc5.raw_loss_grad(
                raw, X[j], geom_plat[j], par[j], fr[j], Y[j], K, ctx,
                0.05, W_LAT, np.ones(11), 1)
            _, gW, gb = enc.backward(graw)
            jr = rng.integers(0, len(Xreal), bs_real)
            gWr, gbr, _ = real_batch_grad(enc, Xreal[jr], geom_r[jr],
                                          w_real[jr], ctx)
            gW = [a + b for a, b in zip(gW, gWr)]
            gb = [a + b for a, b in zip(gb, gbr)]
            gn = np.sqrt(sum((g ** 2).sum() for g in gW + gb))
            if gn > 5.0:
                gW = [g * 5.0 / gn for g in gW]; gb = [g * 5.0 / gn for g in gb]
            enc.step(gW, gb, lr)
    return enc


def dist_stats(pr, X, sig_recon, sig_spec, thr_recon, thr_spec):
    resid_rmse = np.sqrt(((pr["rec"] - X) ** 2).mean(1))
    fl_r = (sig_recon > thr_recon[0]).astype(int) + (sig_recon > thr_recon[1])
    fl_s = (sig_spec > thr_spec[0]).astype(int) + (sig_spec > thr_spec[1])
    return dict(
        n=int(len(X)),
        recon_rmse_mean=float(np.sqrt(((pr["rec"] - X) ** 2).mean())),
        recon_rmse_median=float(np.median(resid_rmse)),
        recon_rmse_p90=float(np.quantile(resid_rmse, 0.9)),
        lat_rms=float(np.sqrt((pr["lat"] ** 2).mean())),
        shadow_mean=float(pr["shadow"].mean()),
        haze_mean=float(pr["haze"].mean()),
        f_soil_mean=float(pr["fr"][:, 1].mean()),
        f_green_mean=float(pr["fr"][:, 0].mean()),
        cwc_mean=float(pr["der"][:, 0].mean()),
        ccc_mean=float(pr["der"][:, 1].mean()),
        sigma_recon_mean=float(sig_recon.mean()),
        sigma_spec_mean=float(sig_spec.mean()),
        flag_recon_uncertain_share=float((fl_r == 2).mean()),
        flag_spec_uncertain_share=float((fl_s == 2).mean()),
        flag_recon_good_share=float((fl_r == 0).mean()),
        flag_spec_good_share=float((fl_s == 0).mean()))


def main():
    t_all = time.time()
    p = pd.read_csv(REPO / "experiments/25_pgml/outputs/lut_v31_parameters.csv")
    z = np.load(rc6.CYC2 / "outputs/pure_and_recorded_obs.npz")
    x_pure, x_obs = z["x_pure"].astype(float), z["x_obs"].astype(float)
    draws = {k_: z[k_] for k_ in ("soil", "trash", "stem", "shadow", "haze_amp")}
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(p))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    geom_r = np.column_stack([
        m.sun_zenith.fillna(35.).to_numpy(float), np.full(len(m), 4.),
        150 - np.abs(m.sun_azimuth.fillna(150.).to_numpy(float) - 150),
        (m.platform == "Sentinel-2B").astype(float).to_numpy()])
    print(f"real {Xr.shape} dates {m.date.nunique()} farms {m.farm.nunique()} "
          f"dust rows {(m.date == DUST).sum()} geom_r means "
          f"{geom_r.mean(0).round(2)} synth geom means "
          f"{np.column_stack([p[['tts','tto','psi']].to_numpy(float), (p.platform=='Sentinel-2B').astype(float)]).mean(0).round(2)}",
          flush=True)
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
    lat_scale = np.array(lat_scale)
    par_t = p[[q[0] for q in rc3.PARAMS]].to_numpy(float)
    fr_t = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    geom_plat = np.column_stack([p[["tts", "tto", "psi"]].to_numpy(float),
                                 (p.platform == "Sentinel-2B").astype(float)])
    Y = rc3.derived(par_t, fr_t)
    F, _ = rc2.pure_features(p)
    zw = np.load(rc6.CYC3 / "outputs/pure_surrogate_weights.npz")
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
    is_dust = (m.date == DUST).to_numpy()
    ndvi = m.ndvi.to_numpy(float)

    results = dict(cycle=7, date="2026-12-30", seed=SEED,
                   env=dict(python=sys.version.split()[0],
                            numpy=np.__version__, pandas=pd.__version__,
                            interpreter=sys.executable),
                   real=dict(n=int(len(m)), dates=int(m.date.nunique()),
                             farms=int(m.farm.nunique()),
                             dust_rows=int(is_dust.sum())),
                   seeds={})
    dist_rows, adapt_rows, date_frames = [], [], []
    for s_idx in range(2):
        t0 = time.time()
        # frozen cond architecture (cycle 5/6 identical retrain)
        enc = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                     np.random.default_rng(SEED + 100 + s_idx))
        rc5.train_encoder(enc, data, dict(w_recon=0.0, par_mask=np.ones(11),
                                          route_fr=1), ctx, SEED + 200 + s_idx)
        latnet = cl.MLP([33, 192, 128, 3 * K + 2],
                        np.random.default_rng(SEED + 300 + s_idx))
        rc5.train_latnet(latnet, enc, data, "cond", ctx, SEED + 200 + s_idx)

        def predict(Xq, gq):
            return rc5.predict_frozen(enc, latnet, "cond", Xq, gq, ctx)

        pr_va, pr_te, pr_real = (predict(x_obs[va], geom_plat[va]),
                                 predict(x_obs[te], geom_plat[te]),
                                 predict(Xr, geom_r))
        err_va = pr_va["der"][:, :2] - Y[va, :2]
        feat_va = rc6.pixel_features(pr_va, x_obs[va])
        feat_te = rc6.pixel_features(pr_te, x_obs[te])
        feat_real = rc6.pixel_features(pr_real, Xr)
        # stress pooled features/predictions
        stress_pr, stress_feat = [], []
        for name, qx in stress_te.items():
            q = predict(qx, geom_plat[te])
            stress_pr.append(q); stress_feat.append(rc6.pixel_features(q, qx))
        pr_stress = {k: np.vstack([q[k] for q in stress_pr])
                     for k in ("rec", "par", "fr", "lat", "der")}
        pr_stress["shadow"] = np.concatenate([q["shadow"] for q in stress_pr])
        pr_stress["haze"] = np.concatenate([q["haze"] for q in stress_pr])
        x_stress = np.vstack(list(stress_te.values()))
        feat_stress = {k: np.concatenate([f[k] for f in stress_feat])
                       for k in feat_te}
        recon_te = float(np.sqrt(((pr_te["rec"] - x_obs[te]) ** 2).mean()))
        print(f"seed {s_idx} frozen train {time.time()-t0:.0f}s recon_te "
              f"{recon_te:.4f} recon_real "
              f"{np.sqrt(((pr_real['rec']-Xr)**2).mean()):.4f}", flush=True)

        # cycle-6 error predictors (spectrum_only + recon_latent), same seeds
        sigmas, thrs = {}, {}
        rng_fold = np.random.default_rng(SEED + 50 + s_idx)
        fold_id = rng_fold.permutation(len(va)) % 2
        for arm in ("spectrum_only", "recon_latent"):
            cols = rc6.FEATURE_SETS[arm]
            Fva = np.column_stack([feat_va[c] for c in cols])
            sigma_va = np.zeros((len(va), 2))
            preds = {k: np.zeros((len(f[cols[0]]), 2)) for k, f in
                     [("te", feat_te), ("stress", feat_stress),
                      ("real", feat_real)]}
            for fold in range(2):
                fit = fold_id == fold
                fn = rc6.train_error_mlp(Fva[fit], err_va[fit],
                                         SEED + 400 + 10 * s_idx + fold)
                sigma_va[~fit] = fn(Fva[~fit])
                for k, f in [("te", feat_te), ("stress", feat_stress),
                             ("real", feat_real)]:
                    preds[k] += fn(np.column_stack([f[c] for c in cols])) / 2
            scale, thr = rc6.calibrate(sigma_va, err_va)
            sigmas[arm] = {k: v * scale for k, v in preds.items()}
            thrs[arm] = thr  # (2, 2 targets); CWC column 0
        thr_r, thr_s = thrs["recon_latent"][:, 0], thrs["spectrum_only"][:, 0]

        # ---- Part A: domain-shift distributions
        conds = [("synth_clean", pr_te, x_obs[te], "te", None),
                 ("synth_stress", pr_stress, x_stress, "stress", None),
                 ("real_all", pr_real, Xr, "real", np.ones(len(m), bool)),
                 ("real_dust", pr_real, Xr, "real", is_dust),
                 ("real_nondust", pr_real, Xr, "real", ~is_dust),
                 ("real_bare", pr_real, Xr, "real", ndvi < 0.15),
                 ("real_dense", pr_real, Xr, "real", ndvi > 0.7)]
        seed_dist = {}
        for name, pr, Xq, key, mask in conds:
            if mask is None:
                sub = {k: pr[k] for k in pr}
                st = dist_stats(sub, Xq, sigmas["recon_latent"][key][:, 0],
                                sigmas["spectrum_only"][key][:, 0],
                                thr_r, thr_s)
            else:
                sub = {k: (v[mask] if isinstance(v, np.ndarray) else v)
                       for k, v in pr.items()}
                st = dist_stats(sub, Xq[mask],
                                sigmas["recon_latent"][key][mask, 0],
                                sigmas["spectrum_only"][key][mask, 0],
                                thr_r, thr_s)
            seed_dist[name] = st
            dist_rows.append(dict(seed=s_idx, condition=name, **st))
            print(s_idx, name, "recon", round(st["recon_rmse_mean"], 4),
                  "med", round(st["recon_rmse_median"], 4),
                  "unc_r", round(st["flag_recon_uncertain_share"], 3),
                  "unc_s", round(st["flag_spec_uncertain_share"], 3),
                  "haze", round(st["haze_mean"], 4), flush=True)

        # per-date medians + dust rank
        dfr = pd.DataFrame(dict(
            date=m.date.to_numpy(), b2=Xr[:, 0],
            recon=np.sqrt(((pr_real["rec"] - Xr) ** 2).mean(1)),
            sig_r=sigmas["recon_latent"]["real"][:, 0],
            sig_s=sigmas["spectrum_only"]["real"][:, 0],
            haze=pr_real["haze"], cwc=pr_real["der"][:, 0]))
        per_date = dfr.groupby("date").median(numeric_only=True)
        per_date["seed"] = s_idx
        date_frames.append(per_date.reset_index())
        dust_rank = int((per_date.recon > per_date.loc[DUST, "recon"]).sum() + 1)
        date_corr = dict(
            spearman_recon_b2=rc6.spearman(per_date.recon, per_date.b2),
            spearman_sigr_b2=rc6.spearman(per_date.sig_r, per_date.b2),
            spearman_sigs_b2=rc6.spearman(per_date.sig_s, per_date.b2),
            spearman_haze_b2=rc6.spearman(per_date.haze, per_date.b2),
            dust_recon_median=float(per_date.loc[DUST, "recon"]),
            dust_rank_of=int(dust_rank), n_dates=int(len(per_date)),
            nondust_recon_median=float(
                per_date.drop(index=DUST).recon.median()))
        # per-farm dust jump vs dust-date diagnostics
        piv = dfr.assign(farm=m.farm.to_numpy()).pivot_table(
            index="farm", columns="date", values="cwc")
        jump = piv[DUST] - piv[["2020-08-28", "2020-09-07"]].mean(1)
        dust_rows = dfr[is_dust].copy(); dust_rows["farm"] = m.farm[is_dust]
        dust_rows = dust_rows.set_index("farm").loc[jump.index]
        ok = jump.notna().to_numpy()
        farm_corr = dict(
            n_farms=int(ok.sum()),
            jump_mean=float(jump[ok].mean()),
            spearman_jump_recon=rc6.spearman(
                dust_rows.recon.to_numpy()[ok], jump.to_numpy()[ok]),
            spearman_jump_sigr=rc6.spearman(
                dust_rows.sig_r.to_numpy()[ok], jump.to_numpy()[ok]),
            spearman_jump_sigs=rc6.spearman(
                dust_rows.sig_s.to_numpy()[ok], jump.to_numpy()[ok]),
            spearman_jump_haze=rc6.spearman(
                dust_rows.haze.to_numpy()[ok], jump.to_numpy()[ok]),
            spearman_jump_absrecon=rc6.spearman(
                dust_rows.recon.to_numpy()[ok],
                np.abs(jump.to_numpy()[ok])))
        print(s_idx, "date", {k: round(v, 3) if isinstance(v, float) else v
                              for k, v in date_corr.items()},
              "farm", {k: round(v, 3) if isinstance(v, float) else v
                       for k, v in farm_corr.items()}, flush=True)

        # ---- Part B: flag-weighted adaptation from joint w0.05 encoder
        enc_joint = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                           np.random.default_rng(SEED + 100 + s_idx))
        rc5.train_encoder(enc_joint, data,
                          dict(w_recon=0.05, par_mask=np.ones(11),
                               route_fr=1), ctx, SEED + 200 + s_idx)
        w_recon_flag, fl_r = flag_weights(sigmas["recon_latent"]["real"][:, 0],
                                          thr_r)
        w_spec_flag, fl_s = flag_weights(sigmas["spectrum_only"]["real"][:, 0],
                                         thr_s)
        w_heur = np.where(is_dust, 0.1, np.where(Xr[:, 0] > 0.12, 0.3, 1.0))
        w_heur = w_heur / w_heur.mean()
        weight_arms = dict(adapt_uniform=np.ones(len(m)),
                           adapt_heuristic=w_heur,
                           adapt_recon_flag=w_recon_flag,
                           adapt_spec_flag=w_spec_flag)
        base_real = predict_joint(enc_joint, Xr, geom_r, ctx)
        seed_adapt = {}
        for arm in ["no_adapt"] + list(weight_arms):
            ta = time.time()
            enc_a = enc_joint if arm == "no_adapt" else adapt(
                enc_joint, data, Xr, geom_r, weight_arms[arm], ctx,
                SEED + 500 + s_idx)
            pr_a_te = predict_joint(enc_a, x_obs[te], geom_plat[te], ctx)
            err = pr_a_te["der"][:, :2] - Y[te, :2]
            cab_err = pr_a_te["par"][:, 1] - par_t[te, 1]
            lai_err = pr_a_te["par"][:, 6] - par_t[te, 6]
            stress_cwc = []
            for name, qx in stress_te.items():
                q = predict_joint(enc_a, qx, geom_plat[te], ctx)
                stress_cwc.append(np.sqrt(
                    ((q["der"][:, 0] - Y[te, 0]) ** 2).mean()))
            pr_a_real = predict_joint(enc_a, Xr, geom_r, ctx)
            rm = mh.real_metrics(m, pr_a_real["der"])
            rec_real = np.sqrt(((pr_a_real["rec"] - Xr) ** 2).mean(1))
            row = dict(
                seed=s_idx, arm=arm, adapt_s=time.time() - ta,
                synth_cwc=float(np.sqrt((err[:, 0] ** 2).mean())),
                synth_ccc=float(np.sqrt((err[:, 1] ** 2).mean())),
                synth_cab=float(np.sqrt((cab_err ** 2).mean())),
                synth_lai=float(np.sqrt((lai_err ** 2).mean())),
                synth_cwc_stress=float(np.mean(stress_cwc)),
                synth_recon=float(np.sqrt(
                    ((pr_a_te["rec"] - x_obs[te]) ** 2).mean())),
                real_recon=float(np.sqrt((rec_real ** 2).mean())),
                real_recon_dust=float(np.sqrt((rec_real[is_dust] ** 2).mean())),
                real_recon_nondust=float(np.sqrt(
                    (rec_real[~is_dust] ** 2).mean())),
                mean_abs_delta_cwc=float(np.abs(
                    pr_a_real["der"][:, 0] - base_real["der"][:, 0]).mean()),
                **{f"real_{k}": v for k, v in rm.items()})
            seed_adapt[arm] = row
            adapt_rows.append(row)
            print(s_idx, arm, "synth_cwc", round(row["synth_cwc"], 4),
                  "cab", round(row["synth_cab"], 3),
                  "real_cwc", round(row["real_cwc_mean"], 4),
                  "dust_jump", round(row["real_dust_jump"], 4),
                  "bare", round(row["real_bare_cwc"], 4),
                  "real_recon", round(row["real_recon"], 4),
                  "dCWC", round(row["mean_abs_delta_cwc"], 4), flush=True)

        results["seeds"][str(s_idx)] = dict(
            recon_rmse_test=recon_te, dist=seed_dist, date_corr=date_corr,
            farm_corr=farm_corr, adapt=seed_adapt,
            flag_shares_real=dict(
                recon=[float((fl_r == lv).mean()) for lv in range(3)],
                spec=[float((fl_s == lv).mean()) for lv in range(3)]),
            thresholds=dict(recon_cwc=thr_r.tolist(), spec_cwc=thr_s.tolist()))

    df_dist = pd.DataFrame(dist_rows)
    df_dist.to_csv(CYC / "outputs/domain_shift.csv", index=False)
    df_adapt = pd.DataFrame(adapt_rows)
    df_adapt.to_csv(CYC / "outputs/adaptation.csv", index=False)
    pd.concat(date_frames).groupby("date").mean(numeric_only=True) \
        .reset_index().to_csv(CYC / "outputs/per_date.csv", index=False)
    results["dist_seed_mean"] = df_dist.groupby("condition") \
        .mean(numeric_only=True).round(4).reset_index().to_dict("records")
    results["adapt_seed_mean"] = df_adapt.groupby("arm") \
        .mean(numeric_only=True).round(4).reset_index().to_dict("records")
    results["peak_rss_mb"] = resource.getrusage(
        resource.RUSAGE_SELF).ru_maxrss / 1024
    results["total_s"] = time.time() - t_all
    results["note"] = ("Frozen cond architecture + cycle-6 error predictors "
                       "retrained identically; real = farm-mean spectra, "
                       "SL2P comparison-only; adaptation weights mean-"
                       "normalised, downweight never delete; no field claim.")
    json.dump(results, open(CYC / "outputs/summary.json", "w"), indent=1)
    print(df_dist.groupby("condition")[
        ["recon_rmse_mean", "recon_rmse_median", "haze_mean", "shadow_mean",
         "flag_recon_uncertain_share", "flag_spec_uncertain_share",
         "sigma_recon_mean", "sigma_spec_mean"]].mean().round(4).to_string())
    print(df_adapt.groupby("arm")[
        ["synth_cwc", "synth_ccc", "synth_cab", "synth_cwc_stress",
         "real_cwc_mean", "real_dust_jump", "real_bare_cwc", "real_recon",
         "mean_abs_delta_cwc"]].mean().round(4).to_string())
    print("total", round(results["total_s"], 1),
          "rss_mb", round(results["peak_rss_mb"]))


if __name__ == "__main__":
    main()
