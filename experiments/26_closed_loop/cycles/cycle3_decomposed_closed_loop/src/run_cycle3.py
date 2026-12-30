#!/usr/bin/env python3
"""Cycle 3 (2026-12-30 02:05): full decomposed closed loop.

Cycle 2 verdict: pure-canopy surrogate 0.0021 and oracle decomposed
reconstruction 0.0090 (k=1/endmember) / 0.0048 (k=2), but oracle uses TRUE
latents. Unproved: an encoder can predict the latents well enough, and latent
freedom does not absorb canopy signal (Exp26 wrong-parameter failure moving
into the latents). Prior strength on latents is the control knob.

This cycle trains the full loop on the cycle-2 redrawn observation (recorded
draws, same split seed 20261230, 48k/6k/6k):
  encoder spectrum -> 11 bounded PROSAIL params + 4 fractions + latents
  (k PCA coefficients per endmember soil/trash/stem + shadow + haze);
  decoder = frozen pure-canopy surrogate (256x2, 80 ep, retrained as cycle 2)
  + analytic linear mixing. Latents are NOT supervised (learned from
  reconstruction + prior only), except one diagnostic arm with latent
  supervision as an encoder-capacity upper bound.
Arms (2 seeds each, same init/batch order per seed across arms):
  constraint_only        w_recon=0 (latent head untrained; recon not judged)
  k1_prior0.05           k=1, w_lat=0.05
  k2_prior0 / 0.05 / 0.5 k=2 latent-prior sweep
  k2_prior0.05_latsup    + latent supervision (diagnostic only)
w_recon=0.5 and recon scale 0.02 as Exp26. Judge jointly: parameter RMSE,
CWC/CCC, reconstruction RMSE, latent recovery, latent magnitude vs prior
(absorption check), spectral-stress mean. Acceptance (from cycle 2):
reconstruction < 0.01 without parameter error worse than constraint-only.
Synthetic only; no field claim; Hajeb untouched; PGML D+nob11 stays main.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle3_decomposed_closed_loop"
CYC2 = EXP / "cycles/cycle2_pure_surrogate_latent"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc2 = _load("run_cycle2", CYC2 / "src/run_cycle2.py")
cl, v31, v3, mh = rc2.cl, rc2.v31, rc2.v3, rc2.cl.mh
from common20 import BANDS, load_real  # noqa: E402  (path set by rc2/cl)

SEED = 20261230
# parameter order = cycle2 PURE_COLS so surrogate features are par+geom+plat
PARAMS = [("N", 1.4, 2.6), ("Cab", 10., 90.), ("Car", 1.25, 25.),
          ("Cbrown", 0., .65), ("Cw", .003, .040), ("Cm", .003, .020),
          ("LAI", .05, 6.5), ("lidfa", 36., 70.), ("hspot", .02, .40),
          ("psoil", .15, 1.0), ("rsoil", .30, 1.10)]
LO = np.array([p[1] for p in PARAMS]); HI = np.array([p[2] for p in PARAMS])
ENDMEMBERS = ("soil", "trash", "stem")
W_RECON, RECON_SCALE = 0.5, 0.02
ARMS = [dict(arm="constraint_only", k=2, w_lat=0.05, w_recon=0.0, lat_sup=0.0),
        dict(arm="k1_prior0.05", k=1, w_lat=0.05, w_recon=W_RECON, lat_sup=0.0),
        dict(arm="k2_prior0", k=2, w_lat=0.0, w_recon=W_RECON, lat_sup=0.0),
        dict(arm="k2_prior0.05", k=2, w_lat=0.05, w_recon=W_RECON, lat_sup=0.0),
        dict(arm="k2_prior0.5", k=2, w_lat=0.5, w_recon=W_RECON, lat_sup=0.0),
        dict(arm="k2_prior0.05_latsup", k=2, w_lat=0.05, w_recon=W_RECON,
             lat_sup=1.0)]


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def out_dim(k):
    return 11 + 4 + 3 * k + 2


def decode_raw(raw, k, ctx):
    """raw -> par, fr, endmember spectra dict, shadow, haze, latents raw."""
    par = LO + (HI - LO) * sigmoid(raw[:, :11])
    e = np.exp(raw[:, 11:15] - raw[:, 11:15].max(1, keepdims=True))
    fr = e / e.sum(1, keepdims=True)
    lat = raw[:, 15:15 + 3 * k]
    ends = {}
    for i, name in enumerate(ENDMEMBERS):
        mu, comps = ctx["bases"][name]
        coef = lat[:, i * k:(i + 1) * k] * ctx["lat_scale"][i * 2:i * 2 + k]
        ends[name] = mu + coef @ comps[:k]
    shadow = 0.75 + 0.25 * sigmoid(raw[:, 15 + 3 * k])
    haze = 0.15 * sigmoid(raw[:, 16 + 3 * k])
    return par, fr, ends, shadow, haze, lat


def derived(par, fr):
    return np.column_stack([10 * par[:, 4] * par[:, 6] * fr[:, 0],
                            0.01 * par[:, 1] * par[:, 6] * fr[:, 0],
                            par[:, 6] * fr[:, 0]])  # CWC, CCC, LAI_eff


def raw_loss_grad(raw, xb, geom_plat, par_t, fr_t, y_t, lat_t, k, ctx,
                  w_recon, w_lat, lat_sup):
    """Loss and d loss / d raw for one batch. ctx holds frozen surrogate,
    feature/output standardization, PCA bases, latent scales, shadow/haze
    prior stats. lat_t: true standardized latents + shadow + haze (n,3k+2).
    """
    n = len(xb)
    par, fr, ends, shadow, haze, lat = decode_raw(raw, k, ctx)
    gpar, gfr = np.zeros_like(par), np.zeros_like(fr)
    glat = np.zeros_like(lat)
    gshadow = np.zeros(n); ghaze = np.zeros(n)
    losses = {}
    # supervised state + fractions + derived targets (as Exp26)
    scale = (HI - LO) / 4
    dpar = (par - par_t) / scale; gpar += 2 * dpar / n / 11 / scale
    dfr = fr - fr_t; gfr += 2 * dfr / n / 4
    losses["sup"] = float((dpar ** 2).mean() + (dfr ** 2).mean())
    der = derived(par, fr); sc = np.array([.3, .6])
    dd = (der[:, :2] - y_t[:, :2]) / sc
    gder = 2 * dd / n / 2 / sc
    losses["der"] = float((dd ** 2).mean())
    gpar[:, 4] += gder[:, 0] * 10 * par[:, 6] * fr[:, 0]
    gpar[:, 1] += gder[:, 1] * .01 * par[:, 6] * fr[:, 0]
    gpar[:, 6] += (gder[:, 0] * 10 * par[:, 4]
                   + gder[:, 1] * .01 * par[:, 1]) * fr[:, 0]
    gfr[:, 0] += (gder[:, 0] * 10 * par[:, 4] * par[:, 6]
                  + gder[:, 1] * .01 * par[:, 1] * par[:, 6])
    # decoder: pure surrogate + analytic mixing
    F = np.column_stack([par, geom_plat])
    Fs = (F - ctx["f_mu"]) / ctx["f_sd"]
    canopy = ctx["sur"].forward(Fs) * ctx["y_sd"] + ctx["y_mu"]
    mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
           + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
    rec = mix * shadow[:, None] + haze[:, None] * v3.HAZE_DECAY[None, :]
    if w_recon > 0:
        drec0 = (rec - xb) / RECON_SCALE
        losses["recon"] = float((drec0 ** 2).mean())
        drec = w_recon * 2 * drec0 / n / 10 / RECON_SCALE
        gshadow += (drec * mix).sum(1)
        ghaze += (drec * v3.HAZE_DECAY[None, :]).sum(1)
        dmix = drec * shadow[:, None]
        gfr[:, 0] += (dmix * canopy).sum(1)
        dcanopy = dmix * fr[:, [0]]
        for i, name in enumerate(ENDMEMBERS):
            gfr[:, i + 1] += (dmix * ends[name]).sum(1)
            dend = dmix * fr[:, [i + 1]]
            mu, comps = ctx["bases"][name]
            glat[:, i * k:(i + 1) * k] += (dend @ comps[:k].T) \
                * ctx["lat_scale"][i * 2:i * 2 + k]
        d_in, _, _ = ctx["sur"].backward(dcanopy * ctx["y_sd"])
        gpar += d_in[:, :11] / ctx["f_sd"][:11]
    # latent prior: standardized latents, shadow/haze z-scores
    sh_mu, sh_sd = ctx["shadow_stats"]; hz_mu, hz_sd = ctx["haze_stats"]
    z_sh, z_hz = (shadow - sh_mu) / sh_sd, (haze - hz_mu) / hz_sd
    nlat = 3 * k + 2
    if w_lat > 0:
        losses["lat_prior"] = float(
            (lat ** 2).sum(1).mean() / nlat
            + (z_sh ** 2).mean() / nlat + (z_hz ** 2).mean() / nlat)
        glat += w_lat * 2 * lat / n / nlat
        gshadow += w_lat * 2 * z_sh / n / nlat / sh_sd
        ghaze += w_lat * 2 * z_hz / n / nlat / hz_sd
    if lat_sup > 0:
        dlat = lat - lat_t[:, :3 * k]
        dsh = (shadow - lat_t[:, 3 * k]) / sh_sd
        dhz = (haze - lat_t[:, 3 * k + 1]) / hz_sd
        losses["lat_sup"] = float((dlat ** 2).sum(1).mean() / nlat
                                  + (dsh ** 2).mean() / nlat
                                  + (dhz ** 2).mean() / nlat)
        glat += lat_sup * 2 * dlat / n / nlat
        gshadow += lat_sup * 2 * dsh / n / nlat / sh_sd
        ghaze += lat_sup * 2 * dhz / n / nlat / hz_sd
    # through bounds / softmax / bounded shadow,haze
    s = sigmoid(raw[:, :11]); graw = np.zeros_like(raw)
    graw[:, :11] = gpar * (HI - LO) * s * (1 - s)
    graw[:, 11:15] = fr * (gfr - (gfr * fr).sum(1, keepdims=True))
    graw[:, 15:15 + 3 * k] = glat
    ss = sigmoid(raw[:, 15 + 3 * k]); graw[:, 15 + 3 * k] = gshadow * .25 * ss * (1 - ss)
    sh_ = sigmoid(raw[:, 16 + 3 * k]); graw[:, 16 + 3 * k] = ghaze * .15 * sh_ * (1 - sh_)
    return graw, losses, rec


def train_encoder(enc, data, arm_cfg, ctx, seed, epochs=50, bs=1024):
    X, par, fr, geom_plat, Y, lat_true, tr = data
    k = arm_cfg["k"]
    cols = [i * 2 + j for i in range(3) for j in range(k)] + [6, 7]
    lat_t = lat_true[:, cols]
    rng = np.random.default_rng(seed)
    for ep in range(epochs):
        lr = 3e-4 + 0.5 * (3e-3 - 3e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i + bs]
            raw = enc.forward(cl.enc_input(X[j]))
            graw, _, _ = raw_loss_grad(
                raw, X[j], geom_plat[j], par[j], fr[j], Y[j], lat_t[j], k, ctx,
                arm_cfg["w_recon"], arm_cfg["w_lat"], arm_cfg["lat_sup"])
            _, gW, gb = enc.backward(graw)
            gn = np.sqrt(sum((g ** 2).sum() for g in gW + gb))
            if gn > 5.0:
                gW = [g * 5.0 / gn for g in gW]; gb = [g * 5.0 / gn for g in gb]
            enc.step(gW, gb, lr)
    return enc


def predict_all(enc, X, geom_plat, k, ctx):
    raws, recs = [], []
    for i in range(0, len(X), 8192):
        raw = enc.forward(cl.enc_input(X[i:i + 8192]))
        par, fr, ends, shadow, haze, lat = decode_raw(raw, k, ctx)
        F = np.column_stack([par, geom_plat[i:i + 8192]])
        canopy = ctx["sur"].forward((F - ctx["f_mu"]) / ctx["f_sd"]) \
            * ctx["y_sd"] + ctx["y_mu"]
        mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
               + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
        recs.append(mix * shadow[:, None]
                    + haze[:, None] * v3.HAZE_DECAY[None, :])
        raws.append(raw)
    raw = np.vstack(raws); rec = np.vstack(recs)
    par, fr, ends, shadow, haze, lat = decode_raw(raw, k, ctx)
    return dict(raw=raw, par=par, fr=fr, shadow=shadow, haze=haze, lat=lat,
                rec=rec, der=derived(par, fr))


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
    # true latents k=2 per endmember (standardized by train std of true coef)
    coef_true, lat_scale = [], []
    for name in ENDMEMBERS:
        mu, comps = bases[name]
        _, coef = rc2.project(draws[name].astype(float), mu, comps, 2)
        coef_true.append(coef)
        lat_scale.extend(coef[tr].std(0).tolist())
    lat_scale = np.array(lat_scale)
    coef_true = np.hstack(coef_true)                      # (n,6) raw coef
    lat_true = np.column_stack([coef_true / lat_scale,
                                draws["shadow"], draws["haze_amp"]])
    par_t = p[[q[0] for q in PARAMS]].to_numpy(float)
    fr_t = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    geom_plat = np.column_stack([p[["tts", "tto", "psi"]].to_numpy(float),
                                 (p.platform == "Sentinel-2B").astype(float)])
    Y = derived(par_t, fr_t)
    # frozen pure surrogate, exactly cycle-2 best arm recipe
    F, _ = rc2.pure_features(p)
    cache = CYC / "outputs/pure_surrogate_weights.npz"
    if cache.exists():
        zw = np.load(cache)
        sur = cl.MLP([15, 256, 256, 10], np.random.default_rng(0))
        sur.W = [zw[f"W{i}"] for i in range(3)]
        sur.b = [zw[f"b{i}"] for i in range(3)]
        hist, sur_train_s, sur_inf_s = [], float(zw["train_s"]), float(zw["infer_s"])
        mu_, sd_ = F[tr].mean(0), F[tr].std(0) + 1e-9
        pred_te = sur.forward((F[te] - mu_) / sd_) * x_pure[tr].std(0) \
            + x_pure[tr].mean(0)
        print("surrogate cache hit", flush=True)
    else:
        sur, hist, sur_train_s, sur_inf_s, pred_te, _ = rc2.train_arm(
            F, x_pure, tr, va, te, [256, 256], 80, SEED + 31)
        np.savez(cache, train_s=sur_train_s, infer_s=sur_inf_s,
                 **{f"W{i}": w for i, w in enumerate(sur.W)},
                 **{f"b{i}": b for i, b in enumerate(sur.b)})
    sur_rmse = float(np.sqrt(((pred_te - x_pure[te]) ** 2).mean()))
    print(f"surrogate test {sur_rmse:.4f} train {sur_train_s:.1f}s", flush=True)
    ctx = dict(sur=sur, f_mu=F[tr].mean(0), f_sd=F[tr].std(0) + 1e-9,
               y_mu=x_pure[tr].mean(0), y_sd=x_pure[tr].std(0),
               bases=bases, lat_scale=lat_scale,
               shadow_stats=(float(draws["shadow"][tr].mean()),
                             float(draws["shadow"][tr].std())),
               haze_stats=(float(draws["haze_amp"][tr].mean()),
                           float(draws["haze_amp"][tr].std())))
    data = (x_obs, par_t, fr_t, geom_plat, Y, lat_true, tr)
    stress = mh.stress_spectra(x_obs[te], np.random.default_rng(SEED + 4))
    rows, test_preds = [], {}
    for cfg in ARMS:
        for s_idx in range(2):
            enc = cl.MLP([18, 192, 128, out_dim(cfg["k"])],
                         np.random.default_rng(SEED + 100 + s_idx))
            t0 = time.time()
            train_encoder(enc, data, cfg, ctx, SEED + 200 + s_idx)
            train_s = time.time() - t0
            pr = predict_all(enc, x_obs[te], geom_plat[te], cfg["k"], ctx)
            test_preds[(cfg["arm"], s_idx)] = pr
            row = dict(arm=cfg["arm"], seed=s_idx, k=cfg["k"],
                       w_lat=cfg["w_lat"], w_recon=cfg["w_recon"],
                       lat_sup=cfg["lat_sup"], train_s=train_s,
                       recon_rmse=float(np.sqrt(
                           ((pr["rec"] - x_obs[te]) ** 2).mean())),
                       lat_raw_rms=float(np.sqrt((pr["lat"] ** 2).mean())),
                       shadow_rmse=float(np.sqrt(
                           ((pr["shadow"] - draws["shadow"][te]) ** 2).mean())),
                       haze_rmse=float(np.sqrt(
                           ((pr["haze"] - draws["haze_amp"][te]) ** 2).mean())))
            for j, tname in enumerate(["cwc", "ccc", "lai_eff"]):
                row[f"{tname}_rmse"] = float(np.sqrt(
                    ((pr["der"][:, j] - Y[te, j]) ** 2).mean()))
                row[f"{tname}_bias"] = float((pr["der"][:, j] - Y[te, j]).mean())
            for j, (nm, _, _) in enumerate(PARAMS):
                row[f"par_{nm}_rmse"] = float(np.sqrt(
                    ((pr["par"][:, j] - par_t[te, j]) ** 2).mean()))
            for j, nm in enumerate(["f_green", "f_soil", "f_trash", "f_stem"]):
                row[f"{nm}_rmse"] = float(np.sqrt(
                    ((pr["fr"][:, j] - fr_t[te, j]) ** 2).mean()))
            # latent recovery: standardized coef RMSE (1.0 = prior mean)
            lt = lat_true[te, :3 * cfg["k"]]
            # lat_true layout is 2/endmember; rebuild for k=1
            if cfg["k"] == 1:
                lt = lat_true[te][:, [0, 2, 4]]
            row["lat_std_rmse"] = float(np.sqrt(((pr["lat"] - lt) ** 2).mean()))
            for j, nm in enumerate(["soil_pc1", "soil_pc2"][:cfg["k"]]):
                row[f"lat_{nm}_std_rmse"] = float(np.sqrt(
                    ((pr["lat"][:, j] - lt[:, j]) ** 2).mean()))
            s_cwc, s_ccc = [], []
            for qx in stress.values():
                q = predict_all(enc, qx, geom_plat[te], cfg["k"], ctx)
                s_cwc.append(np.sqrt(((q["der"][:, 0] - Y[te, 0]) ** 2).mean()))
                s_ccc.append(np.sqrt(((q["der"][:, 1] - Y[te, 1]) ** 2).mean()))
            row["stress_cwc_rmse"] = float(np.mean(s_cwc))
            row["stress_ccc_rmse"] = float(np.mean(s_ccc))
            # inference timing 100k (encoder+decoder), first seed only
            if s_idx == 0:
                Xb = np.tile(x_obs[te][:10000], (10, 1))
                gb = np.tile(geom_plat[te][:10000], (10, 1))
                t0 = time.time(); predict_all(enc, Xb, gb, cfg["k"], ctx)
                row["infer_100k_s"] = time.time() - t0
            rows.append(row)
            print(cfg["arm"], s_idx,
                  {kk: round(vv, 4) for kk, vv in row.items()
                   if isinstance(vv, float)}, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(CYC / "outputs/arm_metrics.csv", index=False)
    # paired bootstrap (test rows, seeds pooled) vs constraint_only
    boot = {}
    rng_b = np.random.default_rng(SEED + 7)
    base_err = {}
    for metric, get in [("cwc", lambda pr: (pr["der"][:, 0] - Y[te, 0]) ** 2),
                        ("ccc", lambda pr: (pr["der"][:, 1] - Y[te, 1]) ** 2),
                        ("Cab", lambda pr: (pr["par"][:, 1] - par_t[te, 1]) ** 2),
                        ("Cw", lambda pr: (pr["par"][:, 4] - par_t[te, 4]) ** 2),
                        ("LAI", lambda pr: (pr["par"][:, 6] - par_t[te, 6]) ** 2)]:
        base_err[metric] = np.mean(
            [get(test_preds[("constraint_only", s)]) for s in range(2)], axis=0)
    for cfg in ARMS[1:]:
        boot[cfg["arm"]] = {}
        for metric, get in [("cwc", lambda pr: (pr["der"][:, 0] - Y[te, 0]) ** 2),
                            ("ccc", lambda pr: (pr["der"][:, 1] - Y[te, 1]) ** 2),
                            ("Cab", lambda pr: (pr["par"][:, 1] - par_t[te, 1]) ** 2),
                            ("Cw", lambda pr: (pr["par"][:, 4] - par_t[te, 4]) ** 2),
                            ("LAI", lambda pr: (pr["par"][:, 6] - par_t[te, 6]) ** 2)]:
            err = np.mean([get(test_preds[(cfg["arm"], s)])
                           for s in range(2)], axis=0)
            diffs = []
            for _ in range(1000):
                j = rng_b.integers(0, len(te), len(te))
                diffs.append(np.sqrt(err[j].mean())
                             - np.sqrt(base_err[metric][j].mean()))
            boot[cfg["arm"]][metric] = dict(
                rmse_diff=float(np.sqrt(err.mean())
                                - np.sqrt(base_err[metric].mean())),
                ci90=[float(np.percentile(diffs, 5)),
                      float(np.percentile(diffs, 95))])
    summary = dict(
        cycle=3, date="2026-12-30", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        split=dict(test=len(te), val=len(va), train=len(tr)),
        surrogate=dict(test_rmse=sur_rmse, train_s=sur_train_s,
                       infer_100k_s=sur_inf_s, hist=hist),
        arms=rows, bootstrap_vs_constraint=boot,
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        total_s=time.time() - t_all,
        note="Cycle-2 redrawn observation; latents unsupervised except "
             "diagnostic latsup arm; synthetic only.")
    json.dump(summary, open(CYC / "outputs/summary.json", "w"), indent=1)
    print(df.groupby("arm")[["recon_rmse", "cwc_rmse", "ccc_rmse",
                             "par_Cab_rmse", "par_Cw_rmse", "par_LAI_rmse",
                             "lat_raw_rms", "lat_std_rmse", "shadow_rmse",
                             "haze_rmse", "stress_cwc_rmse",
                             "stress_ccc_rmse", "train_s"]].mean()
          .round(4).to_string())
    print(json.dumps(boot, indent=1))
    print("total", round(summary["total_s"], 1),
          "rss_mb", round(summary["peak_rss_mb"]))


if __name__ == "__main__":
    main()
