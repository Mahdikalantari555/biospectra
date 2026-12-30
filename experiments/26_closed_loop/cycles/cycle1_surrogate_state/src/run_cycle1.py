#!/usr/bin/env python3
"""Cycle 1 (2026-12-30 00:05): why is the Exp26 surrogate floor 0.0267?

Critique being tested: the Exp26 surrogate saw only 8 of 11 PROSAIL params,
merged trash+stem fractions, and none of Car/hspot/psoil/platform. But the
v3.1 observation model also draws soil/trash/stem ENDMEMBER spectra, a wet-soil
flag, shadow, haze amplitude and noise per sample, none of which are recorded
in lut_v31_parameters.csv. So there are two candidate floors:
  (a) missing recorded state  -> fixable by feeding the full recorded state;
  (b) unrecorded endmember/observation draws -> irreducible for any surrogate
      that maps recorded state -> observed mixed spectrum; the closed loop
      must instead predict pure canopy + analytic mixing with endmember
      latent variables the encoder can infer from the spectrum itself.
Arms (same split seed 20261230 as Exp26: 6k test / 6k val / 48k train):
  old13_128_35   replication of Exp26 surrogate inputs/architecture
  full_128_35    all recorded PROSAIL params + separate fractions + dust
  full_256_80    full state, bigger net, more epochs, cosine LR
  fullctx_256_80 full + month/stage context (proxy-leakage check only)
Plus an analytic endmember-variance floor estimate from the real soil/trash
pools used by synthetic_v31.observe31. Synthetic only; no field claim.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle1_surrogate_state"
spec = importlib.util.spec_from_file_location("cl", EXP / "src/closed_loop.py")
cl = importlib.util.module_from_spec(spec); spec.loader.exec_module(cl)
sys.path.insert(0, str(REPO / "experiments/20_domain_gap_repair/src"))
from common20 import BANDS, load_real

SEED = 20261230
STAGES = ["bare", "growth", "peak", "senescence", "harvest"]


def features(p, kind):
    """Feature matrix from lut_v31_parameters.csv rows. Returns (X, names)."""
    if kind == "old13":
        cols = ["Cw", "Cab", "LAI", "Cbrown", "Cm", "N", "lidfa", "rsoil"]
        X = np.column_stack([p[cols].to_numpy(float), p.f_soil,
                             p.f_trash + p.f_stem, p[["tts", "tto", "psi"]]])
        return X, cols + ["f_soil", "f_residue", "tts", "tto", "psi"]
    cols = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "LAI", "lidfa", "hspot",
            "psoil", "rsoil", "f_green", "f_soil", "f_trash", "f_stem"]
    X = np.column_stack([p[cols].to_numpy(float),
                         p.wet_soil.astype(float), p.dust.astype(float),
                         p[["tts", "tto", "psi"]].to_numpy(float),
                         (p.platform == "Sentinel-2B").astype(float)])
    names = cols + ["wet_soil_prosail", "dust", "tts", "tto", "psi", "platform_B"]
    if kind == "fullctx":
        mo = p.month.to_numpy(float)
        oh = np.zeros((len(p), len(STAGES)))
        for i, s in enumerate(STAGES):
            oh[p.stage.to_numpy() == s, i] = 1.0
        X = np.column_stack([X, np.sin(2 * np.pi * mo / 12),
                             np.cos(2 * np.pi * mo / 12), oh])
        names += ["month_sin", "month_cos"] + [f"stage_{s}" for s in STAGES]
    assert kind in ("full", "fullctx"), kind
    return X, names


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
    # inference timing on 100k tiled test rows
    Xb = np.tile(Xs[te][:10000], (10, 1))
    t0 = time.time()
    for i in range(0, len(Xb), 8192):
        net.forward(Xb[i:i + 8192])
    inf_s = time.time() - t0
    pred_te = net.forward(Xs[te]) * ysd + ymu
    return net, hist, train_s, inf_s, pred_te


def endmember_floor(p):
    """Approx irreducible RMSE from unrecorded endmember draws.

    observe31: x = f_green*canopy + f_soil*soil + f_trash*trash + f_stem*stem,
    soil/trash/stem drawn iid from real pools, identity not recorded.
    Var contribution per band ~= E[f^2]*Var(pool) (independent draws).
    Stem pool = trash pool x STEM_LIFT (clipped at 0.85, ignored here).
    Also wet-soil redraw (40%, unrecorded) and shadow/haze/noise add more,
    so this is a lower bound on the unrecorded-draw floor, not the total.
    """
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    nd = (Xr[:, 6] - Xr[:, 2]) / (Xr[:, 6] + Xr[:, 2])
    month = pd.to_datetime(m.date).dt.month.to_numpy()
    soil = Xr[nd < 0.12]
    trash = Xr[(nd > 0.12) & (nd < 0.38) & np.isin(month, [10, 11, 12, 1, 2, 3])]
    lift = np.array([1.05, 1.05, 1.10, 1.15, 1.25, 1.30, 1.35, 1.35, 1.25, 1.20])
    var = ((p.f_soil ** 2).mean() * soil.var(0)
           + (p.f_trash ** 2).mean() * trash.var(0)
           + (p.f_stem ** 2).mean() * trash.var(0) * lift ** 2)
    return dict(soil_pool_n=int(len(soil)), trash_pool_n=int(len(trash)),
                per_band_rmse=np.sqrt(var).round(4).tolist(),
                overall_rmse=float(np.sqrt(var.mean())),
                soil_only_rmse=float(np.sqrt(((p.f_soil ** 2).mean()
                                             * soil.var(0)).mean())),
                frac_mean={c: float(p[c].mean()) for c in
                           ["f_soil", "f_trash", "f_stem", "f_green"]})


def main():
    t_all = time.time()
    z = np.load(REPO / "experiments/25_pgml/outputs/lut_v31.npz")
    X, p = z["x"], pd.read_csv(
        REPO / "experiments/25_pgml/outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(X))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    assert len(tr) == 48000
    arms = [("old13_128_35", "old13", [128, 128], 35),
            ("full_128_35", "full", [128, 128], 35),
            ("full_256_80", "full", [256, 256], 80),
            ("fullctx_256_80", "fullctx", [256, 256], 80)]
    rows, preds = [], {}
    for k, (name, kind, hidden, epochs) in enumerate(arms):
        F, names = features(p, kind)
        net, hist, train_s, inf_s, pred = train_arm(
            F, X, tr, va, te, hidden, epochs, SEED + 10 + k)
        preds[name] = pred
        resid = pred - X[te]
        row = dict(arm=name, n_features=F.shape[1], hidden=str(hidden),
                   epochs=epochs, n_params=net.npar, train_s=train_s,
                   infer_100k_s=inf_s,
                   val_rmse_last=hist[-1]["val_rmse"],
                   test_rmse=float(np.sqrt((resid ** 2).mean())),
                   test_bias=float(resid.mean()))
        for b, v in zip(BANDS, np.sqrt((resid ** 2).mean(0))):
            row[f"rmse_{b}"] = float(v)
        rows.append(row)
        print(name, {kk: round(vv, 4) if isinstance(vv, float) else vv
                      for kk, vv in row.items() if kk != "hidden"}, flush=True)
        print("  hist", [(h["epoch"], round(h["val_rmse"], 4)) for h in hist],
              flush=True)
    tab = pd.DataFrame(rows)
    tab.to_csv(CYC / "outputs/surrogate_arms.csv", index=False)
    # residual diagnostics for the best full-state arm
    best = "full_256_80"; resid = preds[best] - X[te]
    pte = p.iloc[te]
    diag = {}
    for label, mask in [("dust", pte.dust.to_numpy(bool)),
                        ("no_dust", ~pte.dust.to_numpy(bool))]:
        diag[label] = dict(n=int(mask.sum()),
                           rmse=float(np.sqrt((resid[mask] ** 2).mean())))
    for lo, hi in [(0, .1), (.1, .3), (.3, .5), (.5, .81)]:
        mask = ((pte.f_soil >= lo) & (pte.f_soil < hi)).to_numpy()
        diag[f"f_soil_{lo}-{hi}"] = dict(
            n=int(mask.sum()), rmse=float(np.sqrt((resid[mask] ** 2).mean())))
    for lo, hi in [(.1, .3), (.3, .6), (.6, 1.01)]:
        mask = ((pte.f_green >= lo) & (pte.f_green < hi)).to_numpy()
        diag[f"f_green_{lo}-{hi}"] = dict(
            n=int(mask.sum()), rmse=float(np.sqrt((resid[mask] ** 2).mean())))
    floor = endmember_floor(p)
    summary = dict(
        cycle=1, date="2026-12-30", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        split=dict(test=len(te), val=len(va), train=len(tr)),
        arms=rows, diagnostics_full_256_80=diag, endmember_floor=floor,
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        total_s=time.time() - t_all,
        note="Synthetic v3.1 only. Floor = lower bound from unrecorded "
             "endmember draws; wet redraw/shadow/haze/noise add on top.")
    json.dump(summary, open(CYC / "outputs/summary.json", "w"), indent=1)
    np.savez_compressed(CYC / "outputs/test_predictions.npz",
                        y_true=X[te], **preds)
    print(tab[["arm", "test_rmse", "train_s", "infer_100k_s"]].round(4)
          .to_string(index=False))
    print("diag", json.dumps(diag, indent=1))
    print("floor", json.dumps(floor, indent=1))
    print("total", summary["total_s"], "rss_mb", summary["peak_rss_mb"])


if __name__ == "__main__":
    main()
