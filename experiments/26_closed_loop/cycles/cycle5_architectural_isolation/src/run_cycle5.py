#!/usr/bin/env python3
"""Cycle 5 (2026-12-30 04:05): architectural isolation of reconstruction.

Cycle 4 verdict: low dose w=0.05 nearly free (recon 0.0080, targets slightly
better, Cab +0.21% only), but stop-gradient at the heads did NOT isolate
parameters (stop par+fr still Cab +1.02%, LAI +0.91%): leakage is through
the shared encoder trunk. Isolation must be architectural, not routing.

Same data/split/seeds/init/batch order/frozen pure surrogate as cycles 3-4
(48k/6k/6k, 50 ep, k=2, w_lat=0.05, 2 seeds/arm). Arms:
  constraint_only       w_recon=0 (anchor; its encoders are frozen below)
  w0.02_full            finer dose, full routing
  w0.15_full_ref        cycle-4 anchor replication
  w0.15_selective       w=0.15, recon grad only to N/Cw/Cm/LAI (+fractions
                        +latents); Cab/Car/Cbrown/lidfa/hspot/psoil/rsoil
                        blocked at head level (trunk still shared)
  frozen_latnet_spec    constraint encoder frozen; separate latent net
                        spectrum -> latents+shadow+haze, recon+prior only
                        (w=0.5); parameters exactly constraint-only
  frozen_latnet_cond    same, latent net also sees frozen par+fractions
Acceptance: recon < 0.01, paired-bootstrap 90% CI of CWC/CCC/Cab/LAI diff
vs constraint-only not strictly positive, stress-CWC gain retained where
claimed. Synthetic only; no field claim; Hajeb untouched; PGML stays main.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle5_architectural_isolation"
CYC3 = EXP / "cycles/cycle3_decomposed_closed_loop"
CYC2 = EXP / "cycles/cycle2_pure_surrogate_latent"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc3 = _load("run_cycle3", CYC3 / "src/run_cycle3.py")
rc2, cl, v31, v3, mh = rc3.rc2, rc3.cl, rc3.v31, rc3.v3, rc3.mh
from common20 import BANDS, load_real  # noqa: E402

SEED, K, W_LAT = 20261230, 2, 0.05
PARAMS, LO, HI = rc3.PARAMS, rc3.LO, rc3.HI
FULL = np.ones(11)
SELECTIVE = np.zeros(11); SELECTIVE[[0, 4, 5, 6]] = 1.0  # N, Cw, Cm, LAI
ARMS = [dict(arm="constraint_only", w_recon=0.0, par_mask=FULL, route_fr=1),
        dict(arm="w0.02_full", w_recon=0.02, par_mask=FULL, route_fr=1),
        dict(arm="w0.15_full_ref", w_recon=0.15, par_mask=FULL, route_fr=1),
        dict(arm="w0.15_selective", w_recon=0.15, par_mask=SELECTIVE,
             route_fr=1),
        dict(arm="frozen_latnet_spec", w_recon=0.5, par_mask=None,
             route_fr=0, frozen="spec"),
        dict(arm="frozen_latnet_cond", w_recon=0.5, par_mask=None,
             route_fr=0, frozen="cond")]


def raw_loss_grad(raw, xb, geom_plat, par_t, fr_t, y_t, k, ctx,
                  w_recon, w_lat, par_mask=None, route_fr=1):
    """Cycle-3/4 loss/gradient; par_mask (11,) gates recon grad per param.

    Returns graw, losses, rec, diag (RMS of recon vs supervised gradient
    contributions per raw section, before routing for recon).
    """
    n = len(xb)
    par, fr, ends, shadow, haze, lat = rc3.decode_raw(raw, k, ctx)
    losses = {}
    # supervised state + fractions + derived targets (as cycle 3)
    scale = (HI - LO) / 4
    dpar = (par - par_t) / scale
    gpar_sup = 2 * dpar / n / 11 / scale
    dfr = fr - fr_t
    gfr_sup = 2 * dfr / n / 4
    losses["sup"] = float((dpar ** 2).mean() + (dfr ** 2).mean())
    der = rc3.derived(par, fr); sc = np.array([.3, .6])
    dd = (der[:, :2] - y_t[:, :2]) / sc
    gder = 2 * dd / n / 2 / sc
    losses["der"] = float((dd ** 2).mean())
    gpar_sup[:, 4] += gder[:, 0] * 10 * par[:, 6] * fr[:, 0]
    gpar_sup[:, 1] += gder[:, 1] * .01 * par[:, 6] * fr[:, 0]
    gpar_sup[:, 6] += (gder[:, 0] * 10 * par[:, 4]
                       + gder[:, 1] * .01 * par[:, 1]) * fr[:, 0]
    gfr_sup[:, 0] += (gder[:, 0] * 10 * par[:, 4] * par[:, 6]
                      + gder[:, 1] * .01 * par[:, 1] * par[:, 6])
    # decoder: frozen pure surrogate + analytic mixing
    F = np.column_stack([par, geom_plat])
    Fs = (F - ctx["f_mu"]) / ctx["f_sd"]
    canopy = ctx["sur"].forward(Fs) * ctx["y_sd"] + ctx["y_mu"]
    mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
           + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
    rec = mix * shadow[:, None] + haze[:, None] * v3.HAZE_DECAY[None, :]
    gpar_rec = np.zeros_like(par); gfr_rec = np.zeros_like(fr)
    glat = np.zeros_like(lat); gshadow = np.zeros(n); ghaze = np.zeros(n)
    if w_recon > 0:
        drec0 = (rec - xb) / rc3.RECON_SCALE
        losses["recon"] = float((drec0 ** 2).mean())
        drec = w_recon * 2 * drec0 / n / 10 / rc3.RECON_SCALE
        gshadow += (drec * mix).sum(1)
        ghaze += (drec * v3.HAZE_DECAY[None, :]).sum(1)
        dmix = drec * shadow[:, None]
        gfr_rec[:, 0] += (dmix * canopy).sum(1)
        dcanopy = dmix * fr[:, [0]]
        for i, name in enumerate(rc3.ENDMEMBERS):
            gfr_rec[:, i + 1] += (dmix * ends[name]).sum(1)
            dend = dmix * fr[:, [i + 1]]
            mu, comps = ctx["bases"][name]
            glat[:, i * k:(i + 1) * k] += (dend @ comps[:k].T) \
                * ctx["lat_scale"][i * 2:i * 2 + k]
        d_in, _, _ = ctx["sur"].backward(dcanopy * ctx["y_sd"])
        gpar_rec += d_in[:, :11] / ctx["f_sd"][:11]
    gpar = gpar_sup + (FULL if par_mask is None else par_mask) * gpar_rec
    gfr = gfr_sup + route_fr * gfr_rec
    # latent prior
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
    # through bounds / softmax / bounded shadow,haze; diag in raw space
    s = rc3.sigmoid(raw[:, :11]); graw = np.zeros_like(raw)
    jac_par = (HI - LO) * s * (1 - s)
    graw[:, :11] = gpar * jac_par

    def fr_jac(g):
        return fr * (g - (g * fr).sum(1, keepdims=True))

    graw[:, 11:15] = fr_jac(gfr)
    graw[:, 15:15 + 3 * k] = glat
    ss = rc3.sigmoid(raw[:, 15 + 3 * k])
    graw[:, 15 + 3 * k] = gshadow * .25 * ss * (1 - ss)
    sh_ = rc3.sigmoid(raw[:, 16 + 3 * k])
    graw[:, 16 + 3 * k] = ghaze * .15 * sh_ * (1 - sh_)
    rms = lambda a: float(np.sqrt((a ** 2).mean()))  # noqa: E731
    diag = dict(
        grad_rms_par_sup=rms(gpar_sup * jac_par),
        grad_rms_par_rec=rms(gpar_rec * jac_par),
        grad_rms_fr_sup=rms(fr_jac(gfr_sup)),
        grad_rms_fr_rec=rms(fr_jac(gfr_rec)),
        grad_rms_lat_total=rms(glat),
        grad_rms_cab_rec=rms(gpar_rec[:, 1] * jac_par[:, 1]),
        grad_rms_cab_sup=rms(gpar_sup[:, 1] * jac_par[:, 1]),
        grad_rms_lai_rec=rms(gpar_rec[:, 6] * jac_par[:, 6]),
        grad_rms_lai_sup=rms(gpar_sup[:, 6] * jac_par[:, 6]),
        grad_rms_cw_rec=rms(gpar_rec[:, 4] * jac_par[:, 4]),
        grad_rms_cw_sup=rms(gpar_sup[:, 4] * jac_par[:, 4]))
    return graw, losses, rec, diag


def train_encoder(enc, data, cfg, ctx, seed, epochs=50, bs=1024):
    X, par, fr, geom_plat, Y, tr = data
    rng = np.random.default_rng(seed)
    for ep in range(epochs):
        lr = 3e-4 + 0.5 * (3e-3 - 3e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i + bs]
            raw = enc.forward(cl.enc_input(X[j]))
            graw, _, _, _ = raw_loss_grad(
                raw, X[j], geom_plat[j], par[j], fr[j], Y[j], K, ctx,
                cfg["w_recon"], W_LAT, cfg["par_mask"], cfg["route_fr"])
            _, gW, gb = enc.backward(graw)
            gn = np.sqrt(sum((g ** 2).sum() for g in gW + gb))
            if gn > 5.0:
                gW = [g * 5.0 / gn for g in gW]; gb = [g * 5.0 / gn for g in gb]
            enc.step(gW, gb, lr)
    return enc

def latnet_input(enc_frozen, X, cond, ctx):
    """Latent-net input; also returns frozen raw (par/fr part reused)."""
    raw_f = enc_frozen.forward(cl.enc_input(X))
    inp = cl.enc_input(X)
    if cond == "cond":
        par, fr, *_ = rc3.decode_raw(raw_f, K, ctx)
        inp = np.column_stack([inp, (par - LO) / (HI - LO), fr])
    return inp, raw_f


def train_latnet(latnet, enc_frozen, data, cond, ctx, seed,
                 epochs=50, bs=1024):
    """Train only the latent net (recon w=0.5 + prior); encoder frozen."""
    X, par, fr, geom_plat, Y, tr = data
    rng = np.random.default_rng(seed)
    for ep in range(epochs):
        lr = 3e-4 + 0.5 * (3e-3 - 3e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i + bs]
            inp, raw_f = latnet_input(enc_frozen, X[j], cond, ctx)
            lat_raw = latnet.forward(inp)
            raw = np.column_stack([raw_f[:, :15], lat_raw])
            graw, _, _, _ = raw_loss_grad(
                raw, X[j], geom_plat[j], par[j], fr[j], Y[j], K, ctx,
                0.5, W_LAT, np.zeros(11), 0)
            _, gW, gb = latnet.backward(graw[:, 15:])
            gn = np.sqrt(sum((g ** 2).sum() for g in gW + gb))
            if gn > 5.0:
                gW = [g * 5.0 / gn for g in gW]; gb = [g * 5.0 / gn for g in gb]
            latnet.step(gW, gb, lr)
    return latnet


def predict_frozen(enc_frozen, latnet, cond, X, geom_plat, ctx):
    raws, recs = [], []
    for i in range(0, len(X), 8192):
        xb, gb = X[i:i + 8192], geom_plat[i:i + 8192]
        inp, raw_f = latnet_input(enc_frozen, xb, cond, ctx)
        raw = np.column_stack([raw_f[:, :15], latnet.forward(inp)])
        par, fr, ends, shadow, haze, lat = rc3.decode_raw(raw, K, ctx)
        F = np.column_stack([par, gb])
        canopy = ctx["sur"].forward((F - ctx["f_mu"]) / ctx["f_sd"]) \
            * ctx["y_sd"] + ctx["y_mu"]
        mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
               + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
        recs.append(mix * shadow[:, None]
                    + haze[:, None] * v3.HAZE_DECAY[None, :])
        raws.append(raw)
    raw = np.vstack(raws); rec = np.vstack(recs)
    par, fr, ends, shadow, haze, lat = rc3.decode_raw(raw, K, ctx)
    return dict(raw=raw, par=par, fr=fr, shadow=shadow, haze=haze, lat=lat,
                rec=rec, der=rc3.derived(par, fr))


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
    lat_true = np.column_stack([np.hstack(coef_true) / lat_scale,
                                draws["shadow"], draws["haze_amp"]])
    par_t = p[[q[0] for q in PARAMS]].to_numpy(float)
    fr_t = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    geom_plat = np.column_stack([p[["tts", "tto", "psi"]].to_numpy(float),
                                 (p.platform == "Sentinel-2B").astype(float)])
    Y = rc3.derived(par_t, fr_t)
    F, _ = rc2.pure_features(p)
    zw = np.load(CYC3 / "outputs/pure_surrogate_weights.npz")
    sur = cl.MLP([15, 256, 256, 10], np.random.default_rng(0))
    sur.W = [zw[f"W{i}"] for i in range(3)]
    sur.b = [zw[f"b{i}"] for i in range(3)]
    pred_te = sur.forward((F[te] - F[tr].mean(0)) / (F[tr].std(0) + 1e-9)) \
        * x_pure[tr].std(0) + x_pure[tr].mean(0)
    sur_rmse = float(np.sqrt(((pred_te - x_pure[te]) ** 2).mean()))
    print(f"surrogate (cycle-3 cache) test {sur_rmse:.4f}", flush=True)
    ctx = dict(sur=sur, f_mu=F[tr].mean(0), f_sd=F[tr].std(0) + 1e-9,
               y_mu=x_pure[tr].mean(0), y_sd=x_pure[tr].std(0),
               bases=bases, lat_scale=lat_scale,
               shadow_stats=(float(draws["shadow"][tr].mean()),
                             float(draws["shadow"][tr].std())),
               haze_stats=(float(draws["haze_amp"][tr].mean()),
                           float(draws["haze_amp"][tr].std())))
    data = (x_obs, par_t, fr_t, geom_plat, Y, tr)
    # gradient-component diagnostic at init (seed-0 encoder, 4096 train rows)
    enc0 = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                  np.random.default_rng(SEED + 100))
    j0 = tr[:4096]
    raw0 = enc0.forward(cl.enc_input(x_obs[j0]))
    grad_diag = {}
    for w in (0.05, 0.15, 0.5):
        _, _, _, dg = raw_loss_grad(raw0, x_obs[j0], geom_plat[j0], par_t[j0],
                                    fr_t[j0], Y[j0], K, ctx, w, W_LAT)
        grad_diag[f"w{w}"] = dg
    print("grad diag init", json.dumps(grad_diag), flush=True)
    stress = mh.stress_spectra(x_obs[te], np.random.default_rng(SEED + 4))
    rows, test_preds, frozen_encs = [], {}, {}
    for cfg in ARMS:
        for s_idx in range(2):
            t0 = time.time()
            if cfg.get("frozen"):
                enc = frozen_encs[s_idx]
                din = 18 if cfg["frozen"] == "spec" else 33
                latnet = cl.MLP([din, 192, 128, 3 * K + 2],
                                np.random.default_rng(SEED + 300 + s_idx))
                train_latnet(latnet, enc, data, cfg["frozen"], ctx,
                             SEED + 200 + s_idx)
                predict = lambda Xq, gq: predict_frozen(  # noqa: E731
                    enc, latnet, cfg["frozen"], Xq, gq, ctx)
            else:
                enc = cl.MLP([18, 192, 128, rc3.out_dim(K)],
                             np.random.default_rng(SEED + 100 + s_idx))
                train_encoder(enc, data, cfg, ctx, SEED + 200 + s_idx)
                if cfg["arm"] == "constraint_only":
                    frozen_encs[s_idx] = enc
                predict = lambda Xq, gq: rc3.predict_all(  # noqa: E731
                    enc, Xq, gq, K, ctx)
            train_s = time.time() - t0
            pr = predict(x_obs[te], geom_plat[te])
            test_preds[(cfg["arm"], s_idx)] = pr
            row = dict(arm=cfg["arm"], seed=s_idx, w_recon=cfg["w_recon"],
                       route_fr=cfg["route_fr"],
                       train_s=train_s,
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
            lt = lat_true[te, :6]
            row["lat_std_rmse"] = float(np.sqrt(((pr["lat"] - lt) ** 2).mean()))
            s_cwc, s_ccc = [], []
            for qx in stress.values():
                q = predict(qx, geom_plat[te])
                s_cwc.append(np.sqrt(((q["der"][:, 0] - Y[te, 0]) ** 2).mean()))
                s_ccc.append(np.sqrt(((q["der"][:, 1] - Y[te, 1]) ** 2).mean()))
            row["stress_cwc_rmse"] = float(np.mean(s_cwc))
            row["stress_ccc_rmse"] = float(np.mean(s_ccc))
            if s_idx == 0:
                Xb = np.tile(x_obs[te][:10000], (10, 1))
                gb = np.tile(geom_plat[te][:10000], (10, 1))
                t0 = time.time(); predict(Xb, gb)
                row["infer_100k_s"] = time.time() - t0
            rows.append(row)
            print(cfg["arm"], s_idx,
                  {kk: round(vv, 4) for kk, vv in row.items()
                   if isinstance(vv, float)}, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(CYC / "outputs/arm_metrics.csv", index=False)
    boot = {}
    rng_b = np.random.default_rng(SEED + 7)
    getters = [("cwc", lambda pr: (pr["der"][:, 0] - Y[te, 0]) ** 2),
               ("ccc", lambda pr: (pr["der"][:, 1] - Y[te, 1]) ** 2),
               ("Cab", lambda pr: (pr["par"][:, 1] - par_t[te, 1]) ** 2),
               ("Cw", lambda pr: (pr["par"][:, 4] - par_t[te, 4]) ** 2),
               ("LAI", lambda pr: (pr["par"][:, 6] - par_t[te, 6]) ** 2),
               ("f_soil", lambda pr: (pr["fr"][:, 1] - fr_t[te, 1]) ** 2)]
    base_err = {mname: np.mean(
        [get(test_preds[("constraint_only", s)]) for s in range(2)], axis=0)
        for mname, get in getters}
    for cfg in ARMS[1:]:
        boot[cfg["arm"]] = {}
        for mname, get in getters:
            err = np.mean([get(test_preds[(cfg["arm"], s)])
                           for s in range(2)], axis=0)
            diffs = []
            for _ in range(1000):
                j = rng_b.integers(0, len(te), len(te))
                diffs.append(np.sqrt(err[j].mean())
                             - np.sqrt(base_err[mname][j].mean()))
            boot[cfg["arm"]][mname] = dict(
                rmse_diff=float(np.sqrt(err.mean())
                                - np.sqrt(base_err[mname].mean())),
                ci90=[float(np.percentile(diffs, 5)),
                      float(np.percentile(diffs, 95))])
    summary = dict(
        cycle=5, date="2026-12-30", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        split=dict(test=len(te), val=len(va), train=len(tr)),
        surrogate=dict(test_rmse=sur_rmse, source="cycle3 cache"),
        grad_diag_init=grad_diag, arms=rows,
        bootstrap_vs_constraint=boot,
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        total_s=time.time() - t_all,
        note="Cycle-2 redrawn observation; selective mask at head level, "
             "frozen arms reuse constraint encoders; synthetic only.")
    json.dump(summary, open(CYC / "outputs/summary.json", "w"), indent=1)
    print(df.groupby("arm")[["recon_rmse", "cwc_rmse", "ccc_rmse",
                             "par_Cab_rmse", "par_Cw_rmse", "par_LAI_rmse",
                             "f_soil_rmse", "lat_raw_rms", "lat_std_rmse",
                             "shadow_rmse", "haze_rmse", "stress_cwc_rmse",
                             "stress_ccc_rmse", "train_s"]].mean()
          .round(4).to_string())
    print(json.dumps(boot, indent=1))
    print("total", round(summary["total_s"], 1),
          "rss_mb", round(summary["peak_rss_mb"]))


if __name__ == "__main__":
    main()
