#!/usr/bin/env python3
"""Cycle 2 (2026-12-30 01:05): decomposed decoder feasibility.

Cycle 1 verdict: recorded-state -> mixed-spectrum surrogate cannot go below
~0.021 because endmember identity/shadow/haze draws are unrecorded. Proposed
fix: pure-canopy PROSAIL surrogate (deterministic in full state) + analytic
linear mixing with endmember latent variables (PCA coefficients of soil /
trash / stem spectra, shadow, haze) that the encoder predicts from the
observed spectrum, where they are observable, under a prior.

This cycle tests the two prerequisites, nothing more:
  (1) pure-canopy surrogate spectral RMSE < 0.01 on held-out rows;
  (2) oracle reconstruction: with TRUE fractions, TRUE shadow/haze and TRUE
      endmember spectra projected onto mean + k PCA components, how large
      must k be for reconstruction RMSE < 0.01? Also with surrogate canopy,
      and with shadow/haze replaced by train means (encoder burden preview).
  (3) latent observability preview: ridge spectrum -> latent coefficient R2
      on held-out rows (can the encoder see these latents at all?).

Method: pure canopy spectra simulated for the existing 60k v3.1 parameter
rows (same rows/split seed 20261230 as Exp26/cycle 1). The observation step
is REDRAWN with recorded fractions/dust flag from lut_v31_parameters.csv but
fresh endmember/shadow/haze/noise draws, all recorded here, because the
original draws were not saved. Same observation distribution as
synthetic_v31.observe31; the redrawn spectra therefore differ from
lut_v31.npz x. Synthetic only; no field claim; Hajeb untouched.
"""
import importlib.util, json, resource, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle2_pure_surrogate_latent"
spec = importlib.util.spec_from_file_location("cl", EXP / "src/closed_loop.py")
cl = importlib.util.module_from_spec(spec); spec.loader.exec_module(cl)
spec31 = importlib.util.spec_from_file_location(
    "synthetic_v31", REPO / "experiments/25_pgml/src/synthetic_v31.py")
v31 = importlib.util.module_from_spec(spec31)
sys.modules["synthetic_v31"] = v31; spec31.loader.exec_module(v31)
v3 = v31.v3
sys.path.insert(0, str(REPO / "experiments/20_domain_gap_repair/src"))
from common20 import BANDS, load_real

SEED = 20261230
PURE_COLS = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "LAI", "lidfa",
             "hspot", "psoil", "rsoil"]


def pure_features(p):
    X = np.column_stack([p[PURE_COLS].to_numpy(float),
                         p[["tts", "tto", "psi"]].to_numpy(float),
                         (p.platform == "Sentinel-2B").astype(float)])
    return X, PURE_COLS + ["tts", "tto", "psi", "platform_B"]


def observe_recorded(x_pure, p, rng, soil_pool, trash_pool):
    """observe31 distribution, recorded fractions/dust, all draws recorded."""
    n = len(x_pure)
    soil_idx = rng.integers(0, len(soil_pool), n)
    trash_idx = rng.integers(0, len(trash_pool), n)
    stem_idx = rng.integers(0, len(trash_pool), n)
    soil = soil_pool[soil_idx].copy()
    wet = rng.random(n) < 0.40
    soil[wet] *= v3.WET_FACTOR
    trash = trash_pool[trash_idx]
    stem = np.clip(trash_pool[stem_idx] * v31.STEM_LIFT, None, 0.85)
    fr = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    x = (fr[:, [0]] * x_pure + fr[:, [1]] * soil
         + fr[:, [2]] * trash + fr[:, [3]] * stem)
    lai = p.LAI.to_numpy(float)
    shadow = 1 - rng.uniform(0, 0.22, n) \
        * np.clip((p.tts.to_numpy(float) - 25) / 35, 0, 1) \
        * np.clip(lai / 4, 0.2, 1)
    x = x * shadow[:, None]
    amp = rng.uniform(0, 0.015, n)
    dust = p.dust.to_numpy(bool)
    amp[dust] = rng.uniform(0.04, 0.13, dust.sum())
    x = x + amp[:, None] * v3.HAZE_DECAY[None, :]
    x_clean = x.copy()
    x = x * np.exp(rng.normal(0, 0.01, x.shape)) \
        + rng.normal(0, v3.SIGMA, x.shape)
    draws = dict(soil=soil, trash=trash, stem=stem, wet_redraw=wet,
                 shadow=shadow, haze_amp=amp, soil_idx=soil_idx,
                 trash_idx=trash_idx, stem_idx=stem_idx)
    return np.clip(x, 0.001, None), x_clean, draws


def pca_basis(pool):
    mu = pool.mean(0)
    cov = np.cov((pool - mu).T)
    ev, vec = np.linalg.eigh(cov)
    order = np.argsort(ev)[::-1]
    return mu, vec[:, order].T, ev[order]  # components rows


def project(spectra, mu, comps, k):
    if k == 0:
        return np.tile(mu, (len(spectra), 1)), np.zeros((len(spectra), 0))
    coef = (spectra - mu) @ comps[:k].T
    return mu + coef @ comps[:k], coef


def train_arm(X, Y, tr, va, te, hidden, epochs, seed):
    rng = np.random.default_rng(seed)
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    ymu, ysd = Y[tr].mean(0), Y[tr].std(0)
    Xs, Ys = (X - mu) / sd, (Y - ymu) / ysd
    net = cl.MLP([X.shape[1]] + hidden + [10], rng)
    hist, t0 = [], time.time()
    for ep in range(epochs):
        lr = 3e-4 + 0.5 * (3e-3 - 3e-4) * (1 + np.cos(np.pi * ep / epochs))
        idx = rng.permutation(tr)
        for i in range(0, len(idx), 1024):
            j = idx[i:i + 1024]
            pred = net.forward(Xs[j])
            _, gW, gb = net.backward(2 * (pred - Ys[j]) / len(j) / 10)
            net.step(gW, gb, lr)
        if ep % 10 == 9 or ep == epochs - 1:
            pv = net.forward(Xs[va]) * ysd + ymu
            hist.append(dict(epoch=ep + 1,
                             val_rmse=float(np.sqrt(((pv - Y[va]) ** 2).mean()))))
    train_s = time.time() - t0
    Xb = np.tile(Xs[te][:10000], (10, 1)); t0 = time.time()
    for i in range(0, len(Xb), 8192):
        net.forward(Xb[i:i + 8192])
    inf_s = time.time() - t0
    pred_te = net.forward(Xs[te]) * ysd + ymu
    pred_all = np.vstack([net.forward(Xs[i:i + 8192]) * ysd + ymu
                          for i in range(0, len(Xs), 8192)])
    return net, hist, train_s, inf_s, pred_te, pred_all


def ridge_r2(Xtr, ytr, Xte, yte, lam=1.0):
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    A = np.column_stack([(Xtr - mu) / sd, np.ones(len(Xtr))])
    B = np.column_stack([(Xte - mu) / sd, np.ones(len(Xte))])
    w = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ ytr)
    pred = B @ w
    ss = 1 - ((yte - pred) ** 2).sum() / ((yte - yte.mean()) ** 2).sum()
    return float(ss), float(np.sqrt(((yte - pred) ** 2).mean()))


def main():
    t_all = time.time()
    p = pd.read_csv(REPO / "experiments/25_pgml/outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(p))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    cache = CYC / "outputs/pure_and_recorded_obs.npz"
    if cache.exists():
        z = np.load(cache)
        x_pure, x_obs, x_clean = z["x_pure"], z["x_obs"], z["x_clean"]
        draws = {k: z[k] for k in ("soil", "trash", "stem", "wet_redraw",
                                   "shadow", "haze_amp")}
        sim_s = float(z["sim_s"])
        print("cache hit", cache, flush=True)
    else:
        t0 = time.time()
        with Pool(4, initializer=v3._init) as pool:
            x_pure = v3.simulate(p.copy(), pool)
        sim_s = time.time() - t0
        m = load_real(); Xr = m[BANDS].to_numpy(float)
        soil_pool, trash_pool = v31.pools(Xr, m)
        x_obs, x_clean, draws = observe_recorded(
            x_pure, p, np.random.default_rng(SEED + 21), soil_pool, trash_pool)
        np.savez_compressed(
            cache, x_pure=x_pure.astype(np.float32),
            x_obs=x_obs.astype(np.float32), x_clean=x_clean.astype(np.float32),
            sim_s=sim_s, **{k: draws[k] for k in
                            ("soil", "trash", "stem", "wet_redraw",
                             "shadow", "haze_amp")})
        print(f"simulated pure {x_pure.shape} in {sim_s:.1f}s", flush=True)
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = v31.pools(Xr, m)
    stem_pool = np.clip(trash_pool * v31.STEM_LIFT, None, 0.85)
    bases = {name: pca_basis(pool) for name, pool in
             [("soil", soil_pool), ("trash", trash_pool), ("stem", stem_pool)]}
    pool_info = {name: dict(n=len(pool),
                            var_frac=(bases[name][2] / bases[name][2].sum()
                                      ).round(4).tolist())
                 for name, pool in [("soil", soil_pool),
                                    ("trash", trash_pool),
                                    ("stem", stem_pool)]}

    # (1) pure-canopy surrogate arms
    F, names = pure_features(p)
    arms, preds_all = [], {}
    for k, (name, hidden, epochs) in enumerate(
            [("pure_128_35", [128, 128], 35), ("pure_256_80", [256, 256], 80)]):
        net, hist, train_s, inf_s, pred_te, pred_all = train_arm(
            F, x_pure, tr, va, te, hidden, epochs, SEED + 30 + k)
        preds_all[name] = pred_all
        resid = pred_te - x_pure[te]
        row = dict(arm=name, n_features=F.shape[1], hidden=str(hidden),
                   epochs=epochs, n_params=net.npar, train_s=train_s,
                   infer_100k_s=inf_s, val_rmse_last=hist[-1]["val_rmse"],
                   test_rmse=float(np.sqrt((resid ** 2).mean())),
                   test_bias=float(resid.mean()),
                   test_rmse_p95_row=float(np.percentile(
                       np.sqrt((resid ** 2).mean(1)), 95)))
        for b, v in zip(BANDS, np.sqrt((resid ** 2).mean(0))):
            row[f"rmse_{b}"] = float(v)
        arms.append(row)
        print(name, {kk: round(vv, 4) if isinstance(vv, float) else vv
                      for kk, vv in row.items() if kk != "hidden"}, flush=True)
        print("  hist", [(h["epoch"], round(h["val_rmse"], 4)) for h in hist],
              flush=True)
    pd.DataFrame(arms).to_csv(CYC / "outputs/pure_surrogate_arms.csv",
                              index=False)
    best = min(arms, key=lambda r: r["test_rmse"])["arm"]

    # (2) oracle reconstruction vs latent dimension k (per endmember)
    fr = p[["f_green", "f_soil", "f_trash", "f_stem"]].to_numpy(float)
    shadow_mu, haze_mu = draws["shadow"][tr].mean(), draws["haze_amp"][tr].mean()
    oracle_rows = []
    for k in range(0, 6):
        proj = {}
        for name in ("soil", "trash", "stem"):
            mu, comps, _ = bases[name]
            proj[name], _ = project(draws[name][te], mu, comps, k)
        for canopy_name, canopy in [("true_canopy", x_pure[te]),
                                    ("surrogate_canopy", preds_all[best][te])]:
            for sh_name, shadow, amp in [
                    ("true_shadow_haze", draws["shadow"][te],
                     draws["haze_amp"][te]),
                    ("mean_shadow_haze", np.full(len(te), shadow_mu),
                     np.full(len(te), haze_mu))]:
                rec = (fr[te][:, [0]] * canopy + fr[te][:, [1]] * proj["soil"]
                       + fr[te][:, [2]] * proj["trash"]
                       + fr[te][:, [3]] * proj["stem"]) * shadow[:, None] \
                    + amp[:, None] * v3.HAZE_DECAY[None, :]
                oracle_rows.append(dict(
                    k_per_endmember=k, latent_dim=3 * k + 2,
                    canopy=canopy_name, shadow_haze=sh_name,
                    rmse_vs_obs=float(np.sqrt(((rec - x_obs[te]) ** 2).mean())),
                    rmse_vs_clean=float(np.sqrt(
                        ((rec - x_clean[te]) ** 2).mean()))))
    oracle = pd.DataFrame(oracle_rows)
    oracle.to_csv(CYC / "outputs/oracle_recon.csv", index=False)
    print(oracle.round(4).to_string(index=False), flush=True)
    noise_floor = float(np.sqrt(((x_obs[te] - x_clean[te]) ** 2).mean()))

    # (3) latent observability preview: ridge observed spectrum -> latent
    lat = {}
    for name in ("soil", "trash", "stem"):
        mu, comps, ev = bases[name]
        _, coef = project(draws[name], mu, comps, 3)
        for j in range(3):
            lat[f"{name}_pc{j+1}"] = coef[:, j]
    lat["shadow"] = draws["shadow"]; lat["haze_amp"] = draws["haze_amp"]
    obs_rows = []
    for name, y in lat.items():
        r2, rmse = ridge_r2(x_obs[tr], y[tr], x_obs[te], y[te])
        obs_rows.append(dict(latent=name, prior_std=float(y[tr].std()),
                             ridge_r2=r2, ridge_rmse=rmse,
                             rmse_over_prior=rmse / float(y[tr].std())))
    obs = pd.DataFrame(obs_rows)
    obs.to_csv(CYC / "outputs/latent_observability.csv", index=False)
    print(obs.round(3).to_string(index=False), flush=True)

    summary = dict(
        cycle=2, date="2026-12-30", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        split=dict(test=len(te), val=len(va), train=len(tr)),
        sim_pure_s=sim_s, pools=pool_info, arms=arms, best_arm=best,
        oracle=oracle_rows, noise_floor_rmse=noise_floor,
        shadow_mean=float(shadow_mu), haze_mean=float(haze_mu),
        latent_observability=obs_rows,
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        total_s=time.time() - t_all,
        note="Pure canopy simulated for v3.1 parameter rows; observation "
             "redrawn with recorded fractions/dust and recorded draws "
             "(original draws unrecorded). Synthetic only.")
    json.dump(summary, open(CYC / "outputs/summary.json", "w"), indent=1)
    print("noise floor", round(noise_floor, 4), "best", best,
          "total", round(summary["total_s"], 1),
          "rss_mb", round(summary["peak_rss_mb"]))


if __name__ == "__main__":
    main()
