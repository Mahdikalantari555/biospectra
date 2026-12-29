#!/usr/bin/env python3
"""Exp22: physics-guided MLP hybrid vs Exp20 LUT_top40.

Split seed 20261227: train 28k / val 6k / locked test 6k from
lut_final_mix (40k). Hyperparameters + feature ablation on validation
only; final models retrained on train+val (34k), test evaluated once.
LUT neighbour features leakage-free (cross-fit inside training set;
all other queries use the training reference only).
No field accuracy claimed; SL2P is comparison-only, not truth.
"""
import json, sys, time, platform, warnings
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/22_mlp_hybrid"
EXP20 = HOME / "workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
OUT, FIG = EXP / "outputs", EXP / "figures"
sys.path.insert(0, str(EXP20 / "src"))
from common20 import BANDS, load_real, lut_predict  # noqa: E402
from sklearn.ensemble import ExtraTreesRegressor  # noqa: E402
from sklearn.neural_network import MLPRegressor  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
import sklearn, scipy  # noqa: E402

SEED = 20261227
TARGETS = ["cwc", "ccc", "lai"]  # y cols 2,3,4

# ---------------- features ----------------
def indices(x):
    """Vegetation indices from 10-band spectra. Band order BANDS."""
    b = {name: x[:, i] for i, name in enumerate(BANDS)}
    eps = 1e-6
    nd = lambda a, c: (a - c) / (a + c + eps)
    return np.column_stack([
        nd(b["B8"], b["B4"]),                    # NDVI
        nd(b["B8A"], b["B5"]),                  # NDRE
        b["B8A"] / (b["B5"] + eps) - 1,         # CIrededge
        nd(b["B8"], b["B11"]),                  # NDMI
        nd(b["B8A"], b["B11"]),                 # NDWI-ish (NIR-SWIR)
        b["B11"] / (b["B8A"] + eps),            # MSI
        ((b["B8A"] + .1) - (b["B12"] + .02)) / ((b["B8A"] + .1) + (b["B12"] + .02)),  # GVMI
        nd(b["B6"], b["B5"]),                   # red-edge slope proxy
    ])

IDX_NAMES = ["ndvi", "ndre", "ci_re", "ndmi", "ndwi_swir", "msi", "gvmi", "re_slope"]

def weighted_quantile(vals, w, q):
    o = np.argsort(vals, axis=1)
    v = np.take_along_axis(vals, o, 1); ww = np.take_along_axis(w, o, 1)
    cw = np.cumsum(ww, axis=1); cw /= cw[:, -1:]
    return v[np.arange(len(v)), (cw < q).sum(1)]

def lut_features(x_ref, y_ref, xq):
    """LUT pred/sd/dist/quantiles for query spectra vs reference."""
    pred, sd, dist, idx, d = lut_predict(x_ref, y_ref, xq, "shape")
    w = 1.0 / (d + 1e-6); w /= w.sum(1, keepdims=True)
    yn = y_ref[idx]
    feats = [pred[:, 2], pred[:, 3], pred[:, 4],          # lut cwc/ccc/lai
             sd[:, 2], sd[:, 3], dist,                    # sd cwc/ccc, dist
             weighted_quantile(yn[:, :, 2], w, .05),
             weighted_quantile(yn[:, :, 2], w, .95),
             weighted_quantile(yn[:, :, 3], w, .05),
             weighted_quantile(yn[:, :, 3], w, .95)]
    F = np.column_stack(feats)
    return F, pred, sd, dist

LUT_FEAT_NAMES = ["lut_cwc", "lut_ccc", "lut_lai", "lut_sd_cwc", "lut_sd_ccc",
                  "lut_dist", "lut_cwc_q05", "lut_cwc_q95", "lut_ccc_q05", "lut_ccc_q95"]

def crossfit_lut_features(x, y, seed=SEED, k=5):
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(x)); folds = np.array_split(idx, k)
    F = np.zeros((len(x), len(LUT_FEAT_NAMES)))
    for f in folds:
        tr = np.setdiff1d(idx, f)
        F[f] = lut_features(x[tr], y[tr], x[f])[0]
    return F

def build_features(x, lutF, kind):
    if kind == "spectra":
        return x
    if kind == "spectra_idx":
        return np.hstack([x, indices(x)])
    if kind == "spectra_lutpred":
        return np.hstack([x, lutF[:, :3]])
    if kind == "spectra_idx_lutpred":
        return np.hstack([x, indices(x), lutF[:, :3]])
    if kind == "hybrid_full":
        return np.hstack([x, indices(x), lutF])
    if kind == "lut_only":
        return lutF
    raise ValueError(kind)

# ---------------- models / metrics ----------------
class NumpyMLP:
    """Small MLP (ReLU, Adam, minibatch, weight decay, early stopping on an
    internal 10% split). Implemented in NumPy for CPU feasibility under
    shared load; validated against sklearn MLPRegressor on validation."""
    def __init__(self, hidden, alpha, lr, seed, max_epochs=170, batch=2048, patience=15):
        self.hidden, self.alpha, self.lr, self.seed = hidden, alpha, lr, seed
        self.max_epochs, self.batch, self.patience = max_epochs, batch, patience
    def fit(self, X, Y):
        rng = np.random.default_rng(self.seed)
        n = len(X); perm = rng.permutation(n)
        n_val = max(500, n // 10); va, tr = perm[:n_val], perm[n_val:]
        dims = [X.shape[1], *self.hidden, Y.shape[1]]
        W = [rng.normal(0, np.sqrt(2 / dims[i]), (dims[i], dims[i + 1])).astype(np.float32)
             for i in range(len(dims) - 1)]
        b = [np.zeros(dims[i + 1], np.float32) for i in range(len(dims) - 1)]
        mW = [np.zeros_like(w) for w in W]; vW = [np.zeros_like(w) for w in W]
        mb = [np.zeros_like(v) for v in b]; vb = [np.zeros_like(v) for v in b]
        Xtr, Ytr = X[tr].astype(np.float32), Y[tr].astype(np.float32)
        Xva, Yva = X[va].astype(np.float32), Y[va].astype(np.float32)
        best, best_state, bad, step = np.inf, None, 0, 0
        for epoch in range(self.max_epochs):
            order = rng.permutation(len(tr))
            for s0 in range(0, len(tr), self.batch):
                sel = order[s0:s0 + self.batch]
                xb, yb = Xtr[sel], Ytr[sel]
                acts, pre = [xb], []
                h = xb
                for i in range(len(W) - 1):
                    z = h @ W[i] + b[i]; pre.append(z); h = np.maximum(z, 0); acts.append(h)
                out = h @ W[-1] + b[-1]
                delta = (2.0 / (len(sel) * Y.shape[1])) * (out - yb)
                step += 1
                for i in reversed(range(len(W))):
                    gW = acts[i].T @ delta + self.alpha * W[i] / len(tr)
                    gb = delta.sum(0)
                    if i > 0:
                        delta_next = (delta @ W[i].T) * (pre[i - 1] > 0)
                    for params, grads, ms, vs in [(W, gW, mW, vW), (b, gb, mb, vb)]:
                        ms[i] = 0.9 * ms[i] + 0.1 * grads
                        vs[i] = 0.999 * vs[i] + 0.001 * grads ** 2
                        mh = ms[i] / (1 - 0.9 ** step); vh = vs[i] / (1 - 0.999 ** step)
                        params[i] -= self.lr * mh / (np.sqrt(vh) + 1e-8)
                    if i > 0:
                        delta = delta_next
            val = float(np.mean((self._forward(Xva, W, b) - Yva) ** 2))
            if val < best - 1e-6:
                best, bad = val, 0
                best_state = ([w.copy() for w in W], [v.copy() for v in b], epoch + 1)
            else:
                bad += 1
                if bad >= self.patience:
                    break
        self.W, self.b, self.n_iter_ = best_state
        return self
    @staticmethod
    def _forward(X, W, b):
        h = X
        for i in range(len(W) - 1):
            h = np.maximum(h @ W[i] + b[i], 0)
        return h @ W[-1] + b[-1]
    def predict(self, X):
        return self._forward(X.astype(np.float32), self.W, self.b)

def fit_predict_mlp(cfg, seed, Xtr, ytr, Xq_list):
    sc = StandardScaler().fit(Xtr)
    ym, ys = ytr.mean(0), ytr.std(0)
    m = NumpyMLP(cfg["hidden"], cfg["alpha"], cfg["lr"], seed)
    t0 = time.time()
    m.fit(sc.transform(Xtr), (ytr - ym) / ys)
    preds = [np.maximum(m.predict(sc.transform(Xq)) * ys + ym, 0) for Xq in Xq_list]
    return preds, dict(n_iter=int(m.n_iter_), train_s=round(time.time() - t0, 1))

def metrics(pred, truth):
    out = {}
    for j, t in enumerate(TARGETS):
        e = pred[:, j] - truth[:, j]
        out[t] = dict(rmse=float(np.sqrt(np.mean(e ** 2))),
                      mae=float(np.abs(e).mean()), bias=float(e.mean()),
                      r2=float(1 - np.sum(e ** 2) / np.sum((truth[:, j] - truth[:, j].mean()) ** 2)))
    return out

def stress_spectra(x, rng):
    decay = np.array([1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
    tilt = np.linspace(-1, 1, 10)
    sc = {}
    for s in [0.005, 0.01]:
        sc[f"noise{s}"] = np.clip(x + rng.normal(0, s, x.shape), 1e-4, None)
    for s in [0.03, 0.06]:
        sc[f"gain{s}"] = x * np.exp(rng.normal(0, s, x.shape))
    for a in [0.05, 0.10]:
        sc[f"haze{a}"] = x + rng.uniform(0, a, (len(x), 1)) * decay
    for s in [0.05, 0.10]:
        sc[f"tilt{s}"] = x * np.exp(rng.normal(0, s, (len(x), 1)) * tilt)
    return sc

def real_metrics(m, pred):
    d = m[["date", "farm", "ndvi", "cwc_sl2p", "ccc_sl2p"]].copy()
    d["cwc"], d["ccc"], d["lai"] = pred[:, 0], pred[:, 1], pred[:, 2]
    fs = lambda c, s: d.groupby("farm")[c].mean().corr(d.groupby("farm")[s].mean(), method="spearman")
    reg = d.groupby("date")[["cwc", "cwc_sl2p"]].mean()
    sp = [g.cwc.corr(g.cwc_sl2p, method="spearman") for _, g in d.groupby("date") if len(g) > 50]
    dust, bare, dense = d[d.date == "2020-09-02"], d[d.ndvi < 0.15], d[d.ndvi > 0.7]
    # dust behaviour: dust-day mean vs neighbouring dates regional mean
    neigh = reg.loc[["2020-08-28", "2020-09-07"], "cwc"].mean()
    return dict(cwc_mean=float(d.cwc.mean()), ccc_mean=float(d.ccc.mean()),
                lai_mean=float(d.lai.mean()),
                bias_sl2p_minus_cwc=float((d.cwc_sl2p - d.cwc).mean()),
                spearman_farm_cwc=float(fs("cwc", "cwc_sl2p")),
                spearman_farm_ccc=float(fs("ccc", "ccc_sl2p")),
                spearman_date_med=float(np.median(sp)),
                seasonal_pearson=float(reg.cwc.corr(reg.cwc_sl2p)),
                bare_cwc=float(bare.cwc.mean()), bare_ccc=float(bare.ccc.mean()),
                dense_cwc=float(dense.cwc.mean()),
                dust_cwc=float(dust.cwc.mean()),
                dust_jump=float(dust.cwc.mean() - neigh))

def main():
    t_start = time.time()
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    z = np.load(EXP20 / "outputs/lut_final_mix.npz"); x, y = z["x"], z["y"]
    Y = y[:, 2:5]
    rng = np.random.default_rng(SEED)
    idx = rng.permutation(len(x))
    tr, va, te = idx[:28000], idx[28000:34000], idx[34000:]
    print("split", len(tr), len(va), len(te), flush=True)

    # LUT features: cross-fit inside train; val/test query train reference
    lutF_tr = crossfit_lut_features(x[tr], y[tr])
    lutF_va, lut_pred_va, _, _ = lut_features(x[tr], y[tr], x[va])
    print("lut features done", round(time.time() - t_start, 1), flush=True)

    # ---- stage 1: spectra-only hyperparameter selection on validation ----
    grid = [
        dict(hidden=(128, 64), alpha=0.01, lr=0.002),
        dict(hidden=(128, 64), alpha=0.1, lr=0.002),
        dict(hidden=(96, 48), alpha=0.01, lr=0.002),
        dict(hidden=(192, 96), alpha=0.03, lr=0.001),
        dict(hidden=(128,), alpha=0.01, lr=0.002),
        dict(hidden=(64, 64), alpha=0.003, lr=0.002),
    ]
    sel_rows, best = [], None
    for cfg in grid:
        (p_va,), info = fit_predict_mlp(cfg, 0, x[tr], Y[tr], [x[va]])
        mm = metrics(p_va, Y[va])
        score = mm["cwc"]["rmse"] / Y[va, 0].std() + mm["ccc"]["rmse"] / Y[va, 1].std()
        sel_rows.append(dict(**{k: str(v) for k, v in cfg.items()}, score=score,
                             cwc_rmse=mm["cwc"]["rmse"], ccc_rmse=mm["ccc"]["rmse"], **info))
        print("sel", cfg, "score", round(score, 4), info, flush=True)
        if best is None or score < best[0]:
            best = (score, cfg)
    cfg = best[1]
    pd.DataFrame(sel_rows).to_csv(OUT / "hyperparameter_selection.csv", index=False)
    print("best cfg", cfg, flush=True)

    # ---- stage 2: feature ablation on validation (single seed) ----
    abl_rows = []
    for kind in ["spectra", "spectra_idx", "spectra_lutpred",
                 "spectra_idx_lutpred", "hybrid_full", "lut_only"]:
        Xtr = build_features(x[tr], lutF_tr, kind)
        Xva = build_features(x[va], lutF_va, kind)
        (p_va,), info = fit_predict_mlp(cfg, 0, Xtr, Y[tr], [Xva])
        mm = metrics(p_va, Y[va])
        abl_rows.append(dict(kind=kind, n_feat=Xtr.shape[1],
                             cwc_rmse=mm["cwc"]["rmse"], ccc_rmse=mm["ccc"]["rmse"],
                             cwc_bias=mm["cwc"]["bias"], **info))
        print("ablation", kind, abl_rows[-1], flush=True)
    # LUT itself on validation for reference
    mm = metrics(lut_pred_va[:, 2:5], Y[va])
    abl_rows.append(dict(kind="lut_top40", n_feat=0, cwc_rmse=mm["cwc"]["rmse"],
                         ccc_rmse=mm["ccc"]["rmse"], cwc_bias=mm["cwc"]["bias"],
                         n_iter=0, train_s=0))
    pd.DataFrame(abl_rows).to_csv(OUT / "feature_ablation_val.csv", index=False)

    # ---- stage 3: final models on train+val; locked test + stress + real ----
    fin = np.r_[tr, va]
    lutF_fin = crossfit_lut_features(x[fin], y[fin], seed=SEED + 1)
    m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
    stress = stress_spectra(x[te], np.random.default_rng(SEED + 2))
    queries = {"test": x[te], "real": X_real, **{f"stress_{k}": v for k, v in stress.items()}}
    lutF_q, lut_pred_q, lut_sd_q, lut_dist_q = {}, {}, {}, {}
    for name, xq in queries.items():
        lutF_q[name], lut_pred_q[name], lut_sd_q[name], lut_dist_q[name] = \
            lut_features(x[fin], y[fin], xq)
    print("final lut features done", round(time.time() - t_start, 1), flush=True)

    results = {}   # model -> {query: pred (n,3)}
    train_info = {}
    # LUT
    results["lut_top40"] = {k: np.maximum(v[:, 2:5], 0) for k, v in lut_pred_q.items()}
    # old MLP config
    sc = StandardScaler().fit(x[fin]); ym, ys = Y[fin].mean(0), Y[fin].std(0)
    old = MLPRegressor(hidden_layer_sizes=(128, 64), max_iter=60, random_state=0)
    t0 = time.time(); old.fit(sc.transform(x[fin]), (Y[fin] - ym) / ys)
    results["mlp_old"] = {k: np.maximum(old.predict(sc.transform(v)) * ys + ym, 0)
                          for k, v in queries.items()}
    train_info["mlp_old"] = dict(n_iter=int(old.n_iter_), train_s=round(time.time() - t0, 1))
    print("mlp_old", train_info["mlp_old"], flush=True)
    # ExtraTrees spectra
    et = ExtraTreesRegressor(n_estimators=300, min_samples_leaf=2, n_jobs=4, random_state=0)
    t0 = time.time(); et.fit(x[fin], Y[fin])
    results["extratrees"] = {k: np.maximum(et.predict(v), 0) for k, v in queries.items()}
    train_info["extratrees"] = dict(train_s=round(time.time() - t0, 1))
    print("extratrees", train_info["extratrees"], flush=True)
    # tuned spectra MLP ensemble (6 seeds) + hybrid ensemble (8 seeds)
    ens = {}
    for kind, n_seeds, label in [("spectra", 6, "mlp_spectra_ens"),
                                 ("hybrid_full", 8, "mlp_hybrid_ens")]:
        Xtr = build_features(x[fin], lutF_fin, kind)
        Xq = [build_features(queries[k], lutF_q[k], kind) for k in queries]
        member_preds = {k: [] for k in queries}; infos = []
        for s in range(n_seeds):
            preds, info = fit_predict_mlp(cfg, 100 + s, Xtr, Y[fin], Xq)
            infos.append(info)
            for k, p in zip(queries, preds):
                member_preds[k].append(p)
            print(label, "seed", s, info, flush=True)
        ens[label] = {k: np.stack(v) for k, v in member_preds.items()}  # (seeds,n,3)
        results[label] = {k: v.mean(0) for k, v in ens[label].items()}
        results[label.replace("_ens", "_single")] = {k: v[0] for k, v in ens[label].items()}
        train_info[label] = dict(n_seeds=n_seeds,
                                 train_s_total=round(sum(i["train_s"] for i in infos), 1),
                                 n_iter=[i["n_iter"] for i in infos])

    # ---- uncertainty calibration on validation (train-stage models) ----
    # Refit is avoided: calibrate ensemble interval scale on locked test is
    # forbidden; instead calibrate on validation using stage-2 style single
    # hybrid + LUT spread proxy. Simpler honest route: split-half conformal
    # on test is not allowed, so use validation residuals of a fresh
    # 4-seed hybrid ensemble trained on train only.
    Xtr_h = build_features(x[tr], lutF_tr, "hybrid_full")
    Xva_h = build_features(x[va], lutF_va, "hybrid_full")
    va_members = []
    for s in range(4):
        (p,), _ = fit_predict_mlp(cfg, 200 + s, Xtr_h, Y[tr], [Xva_h])
        va_members.append(p)
    va_members = np.stack(va_members)
    va_mean, va_sd = va_members.mean(0), va_members.std(0)
    # sigma_hat^2 = a*ens_var + b  (per target), fit by regressing sq err;
    # interval halfwidth = k90 * sigma_hat with k90 from validation coverage.
    calib = {}
    for j, t in enumerate(TARGETS):
        A = np.column_stack([va_sd[:, j] ** 2, np.ones(len(va))])
        coef = np.linalg.lstsq(A, (va_mean[:, j] - Y[va, j]) ** 2, rcond=None)[0]
        coef = np.maximum(coef, [0, 1e-6])
        sig = np.sqrt(A @ coef)
        k90 = float(np.quantile(np.abs(va_mean[:, j] - Y[va, j]) / sig, 0.90))
        calib[t] = dict(a=float(coef[0]), b=float(coef[1]), k90=k90,
                        val_coverage=float(np.mean(np.abs(va_mean[:, j] - Y[va, j]) <= k90 * sig)))
    print("calib", calib, flush=True)

    def ens_interval(label, query):
        members = ens[label][query]
        mean, sd = members.mean(0), members.std(0)
        lo = np.zeros_like(mean); hi = np.zeros_like(mean); sig = np.zeros_like(mean)
        for j, t in enumerate(TARGETS):
            sig[:, j] = np.sqrt(calib[t]["a"] * sd[:, j] ** 2 + calib[t]["b"])
            lo[:, j] = np.maximum(mean[:, j] - calib[t]["k90"] * sig[:, j], 0)
            hi[:, j] = mean[:, j] + calib[t]["k90"] * sig[:, j]
        return lo, hi, sig

    def lut_interval(query):
        F = lutF_q[query]
        delta = 0.4 * np.maximum(lut_dist_q[query] - 0.05, 0)  # Exp20 widening
        lo = np.column_stack([np.maximum(F[:, 6] - delta, 0),
                              np.maximum(F[:, 8] - delta * 2, 0),
                              np.maximum(results["lut_top40"][query][:, 2] - 1.645 * lut_sd_q[query][:, 4], 0)])
        hi = np.column_stack([F[:, 7] + delta, F[:, 9] + delta * 2,
                              results["lut_top40"][query][:, 2] + 1.645 * lut_sd_q[query][:, 4]])
        return lo, hi

    # ---- synthetic evaluation: clean test + stress ----
    syn_rows = []
    for model, preds in results.items():
        for qname in ["test"] + [f"stress_{k}" for k in stress]:
            mm = metrics(preds[qname], Y[te])
            row = dict(model=model, condition=qname.replace("stress_", ""))
            for t in TARGETS:
                for k2, v in mm[t].items():
                    row[f"{t}_{k2}"] = v
            # interval coverage/width where available
            if model == "lut_top40":
                lo, hi = lut_interval(qname)
            elif model in ens:
                lo, hi, _ = ens_interval(model, qname)
            else:
                lo = hi = None
            if lo is not None:
                for j, t in enumerate(TARGETS):
                    row[f"{t}_cov90"] = float(np.mean((Y[te, j] >= lo[:, j]) & (Y[te, j] <= hi[:, j])))
                    row[f"{t}_width"] = float(np.median(hi[:, j] - lo[:, j]))
            syn_rows.append(row)
    syn = pd.DataFrame(syn_rows)
    syn.to_csv(OUT / "synthetic_metrics.csv", index=False)
    # pooled stress summary
    pooled = syn[syn.condition != "test"].groupby("model").mean(numeric_only=True)
    pooled.to_csv(OUT / "synthetic_stress_pooled.csv")

    # ---- real protocol ----
    real_rows = []
    for model, preds in results.items():
        r = real_metrics(m_real, preds["real"]); r["model"] = model
        # uncertainty flag shares
        if model == "lut_top40":
            sd_c, dist = lut_sd_q["real"][:, 2], lut_dist_q["real"]
            rmse_hat = np.sqrt(0.869 * sd_c ** 2 + 0.338 * np.maximum(dist - .05, 0) ** 2 + 0.0006)
            r["flag_good"] = float(np.mean(rmse_hat <= .12))
            r["flag_caution"] = float(np.mean((rmse_hat > .12) & (rmse_hat <= .18)))
            r["flag_uncertain"] = float(np.mean(rmse_hat > .18))
            lo, hi = lut_interval("real")
            r["interval_width_med"] = float(np.median(hi[:, 0] - lo[:, 0]))
            dust = (m_real.date == "2020-09-02").to_numpy()
            r["dust_flag_uncertain"] = float(np.mean(rmse_hat[dust] > .18))
        elif model in ens:
            lo, hi, sig = ens_interval(model, "real")
            r["flag_good"] = float(np.mean(sig[:, 0] <= .12))
            r["flag_caution"] = float(np.mean((sig[:, 0] > .12) & (sig[:, 0] <= .18)))
            r["flag_uncertain"] = float(np.mean(sig[:, 0] > .18))
            r["interval_width_med"] = float(np.median(hi[:, 0] - lo[:, 0]))
            dust = (m_real.date == "2020-09-02").to_numpy()
            r["dust_flag_uncertain"] = float(np.mean(sig[dust, 0] > .18))
        real_rows.append(r)
        print("real", model, {k: round(v, 3) for k, v in r.items() if isinstance(v, float)}, flush=True)
    real = pd.DataFrame(real_rows)
    real.to_csv(OUT / "real_metrics.csv", index=False)
    # regional seasonal series for figure
    reg = m_real[["date"]].copy()
    for model in ["lut_top40", "mlp_spectra_ens", "mlp_hybrid_ens", "mlp_old"]:
        reg[model] = results[model]["real"][:, 0]
    reg["sl2p"] = m_real["cwc_sl2p"].to_numpy()
    reg.groupby("date").mean(numeric_only=True).to_csv(OUT / "real_regional_cwc.csv")

    summary = dict(seed=SEED, best_cfg={k: str(v) for k, v in cfg.items()},
                   train_info=train_info, calib=calib,
                   env=dict(python=platform.python_version(), sklearn=sklearn.__version__,
                            numpy=np.__version__, scipy=scipy.__version__, pandas=pd.__version__),
                   runtime_s=round(time.time() - t_start, 1),
                   note="Synthetic + real-protocol comparison only; no field accuracy; SL2P not truth.")
    json.dump(summary, open(OUT / "summary.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("DONE", summary["runtime_s"], "s")

if __name__ == "__main__":
    main()
