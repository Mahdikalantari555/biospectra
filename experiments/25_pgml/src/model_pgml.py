#!/usr/bin/env python3
"""Exp25 stream 2: physics-guided machine learning (PGML) MLP.

Physics enters through, each ablated on validation:
  (i)   PROSAIL synthetic training distribution (primary dataset CLI arg,
        e.g. lut_v3.npz now, lut_v31.npz when stream 1 delivers it);
  (ii)  auxiliary physical targets Cw, Cab, LAI_eff (+ soil fraction when a
        parameters CSV is available);
  (iii) physics-consistency penalty  CWC = 10*Cw*LAI_eff,
        CCC = 0.01*Cab*LAI_eff  (exact identities in the synthetic labels,
        LAI_eff = LAI * green fraction) + physical-range penalties;
  (iv)  spectral indices / log-ratios as features;
  (v)   augmentation: noise, per-band gain, haze/dust (kept: vaccine),
        spectral tilt, brightness scale;
  (vi)  seed ensemble.
LUT features are NOT inputs (Exp22: they hurt); LUT stays the uncertainty
layer (stream 3). Locked test is the Exp22-v3 split (seed 20261227,
35k/7.5k/7.5k on 50k) evaluated once for final models. Tuning on
validation only. No field-accuracy claim; SL2P is comparison-only.

Usage:
  python model_pgml.py [--dataset PATH] [--params PATH]
      [--aux-dataset PATH] [--seeds N] [--quick] [--tag NAME]
Defaults: dataset=Exp21 lut_v3.npz, params=lut_v3_parameters.csv,
aux-dataset=Exp20 lut_final_mix.npz (v2, optional mixing arm).
"""
import argparse, json, os, sys, time, warnings
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[_v] = '1'
from dataclasses import dataclass, replace
from multiprocessing import Pool
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/25_pgml"
EXP20 = REPO / "experiments/20_domain_gap_repair"
EXP21 = REPO / "experiments/21_synthetic_v3"
OUT, FIG = EXP / "outputs", EXP / "figures"
sys.path.insert(0, str(EXP20 / "src"))
from common20 import BANDS, load_real, lut_predict  # noqa: E402

SEED = 20261227
# model outputs: main canopy targets + auxiliary physical state
OUT_NAMES = ["cwc", "ccc", "lai", "cw", "cab", "f_soil"]
RANGES = np.array([[0, 2.6], [0, 6.0], [0, 7.0],
                   [0.002, 0.045], [5, 100], [0, 1]], float)
LOG_EPS = np.array([0.01, 0.01, 0.01, 0.001, 1.0, 0.0])
HAZE_DECAY = np.array([1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
TILT = np.linspace(-1, 1, 10)


@dataclass
class Cfg:
    hidden: tuple = (192, 96)
    alpha: float = 0.03          # weight decay
    lr: float = 0.001
    features: str = "idx"        # spectra | idx | ext
    w_aux: float = 0.3           # Cw/Cab head weight (0 = no aux)
    w_cons: float = 0.1          # consistency penalty weight
    w_range: float = 0.1         # physical-range penalty weight
    aug: float = 1.0             # augmentation strength (0 = off)
    transform: str = "std"       # std | log
    w_auxdata: float = 0.0       # sample weight of aux (v2) dataset rows
    blend: float = 0.0           # structured-derive blend for CWC/CCC
    max_epochs: int = 220
    batch: int = 2048
    patience: int = 20

    def label(self):
        return (f"h{self.hidden} a{self.alpha} lr{self.lr} {self.features} "
                f"aux{self.w_aux} cons{self.w_cons} rng{self.w_range} "
                f"aug{self.aug} {self.transform} wv2={self.w_auxdata}")


# ---------------- features ----------------
def indices(x):
    b = {n: x[:, i] for i, n in enumerate(BANDS)}
    eps = 1e-6
    nd = lambda a, c: (a - c) / (a + c + eps)
    return np.column_stack([
        nd(b["B8"], b["B4"]), nd(b["B8A"], b["B5"]),
        b["B8A"] / (b["B5"] + eps) - 1, nd(b["B8"], b["B11"]),
        nd(b["B8A"], b["B11"]), b["B11"] / (b["B8A"] + eps),
        ((b["B8A"] + .1) - (b["B12"] + .02)) / ((b["B8A"] + .1) + (b["B12"] + .02)),
        nd(b["B6"], b["B5"])])


def build_features(x, kind):
    x = np.clip(x, 1e-4, None)
    if kind == "spectra":
        return x
    if kind == "idx":
        return np.hstack([x, indices(x)])
    if kind == "ext":
        b = {n: x[:, i] for i, n in enumerate(BANDS)}
        eps = 1e-6
        extra = np.column_stack([
            np.log(b["B8"] / (b["B4"] + eps)), np.log(b["B8A"] / (b["B5"] + eps)),
            np.log(b["B11"] / (b["B8"] + eps)), np.log(b["B12"] / (b["B11"] + eps)),
            np.log(b["B6"] / (b["B5"] + eps)), np.log(b["B7"] / (b["B6"] + eps)),
            np.log(b["B2"] / (b["B4"] + eps)), x.mean(1),
            (b["B8"] - b["B8A"]) / (b["B8"] + b["B8A"] + eps),
            (b["B3"] - b["B4"]) / (b["B3"] + b["B4"] + eps)])
        return np.hstack([x, indices(x), extra])
    raise ValueError(kind)


def augment(x, rng, strength):
    """Physics-motivated observation augmentation; targets unchanged."""
    if strength <= 0:
        return x
    s = strength
    xa = x * np.exp(rng.normal(0, 0.02 * s, (len(x), 1)))            # brightness
    xa = xa * np.exp(rng.normal(0, 0.025 * s, xa.shape))             # band gain
    xa = xa * np.exp(rng.normal(0, 0.03 * s, (len(x), 1)) * TILT)    # tilt
    xa = xa + rng.uniform(0, 0.03 * s, (len(x), 1)) * HAZE_DECAY     # haze/dust
    xa = xa + rng.normal(0, 0.003 * s, xa.shape)                     # noise
    return np.clip(xa, 1e-4, None)


def stress_spectra(x, rng):
    sc = {}
    for s in [0.005, 0.01]:
        sc[f"noise{s}"] = np.clip(x + rng.normal(0, s, x.shape), 1e-4, None)
    for s in [0.03, 0.06]:
        sc[f"gain{s}"] = x * np.exp(rng.normal(0, s, x.shape))
    for a in [0.05, 0.10]:
        sc[f"haze{a}"] = x + rng.uniform(0, a, (len(x), 1)) * HAZE_DECAY
    for s in [0.05, 0.10]:
        sc[f"tilt{s}"] = x * np.exp(rng.normal(0, s, (len(x), 1)) * TILT)
    return sc


# ---------------- PGML network ----------------
class PGML:
    """MLP with auxiliary physical heads + consistency/range penalties."""

    def __init__(self, cfg: Cfg, seed: int):
        self.cfg, self.seed = cfg, seed

    # target transform helpers
    def _t_fwd(self, Y):
        if self.cfg.transform == "log":
            Z = Y.copy(); Z[:, :5] = np.log(Y[:, :5] + LOG_EPS[:5])
            return Z
        return Y.copy()

    def _t_inv(self, Z):
        if self.cfg.transform == "log":
            Y = Z.copy(); Y[:, :5] = np.exp(Z[:, :5]) - LOG_EPS[:5]
            return Y
        return Z

    def _loss_grad(self, out, Yb, wb):
        """out: standardized outputs; Yb: physical targets (nan = missing).
        Returns mean loss and d loss / d out."""
        cfg = self.cfg
        P = self._t_inv(out * self.ys + self.ym)          # physical preds
        # chain factor dP/dout
        if cfg.transform == "log":
            dP = (P + LOG_EPS) * self.ys
            dP[:, 5] = self.ys[5]
        else:
            dP = np.broadcast_to(self.ys, P.shape).copy()
        w_out = np.array([1.0, 1.0, 0.3, cfg.w_aux, cfg.w_aux,
                          0.5 * cfg.w_aux])
        mask = np.isfinite(Yb)
        resid = np.where(mask, (P - np.nan_to_num(Yb)) / self.ys_phys, 0.0)
        wsum = wb.sum()
        loss = float(np.sum(wb[:, None] * w_out * resid ** 2) / wsum)
        dP_loss = (2.0 * wb[:, None] * w_out * resid / self.ys_phys) / wsum
        # consistency: CWC=10*Cw*LAI, CCC=0.01*Cab*LAI (normalized resid)
        if cfg.w_cons > 0:
            rc = (P[:, 0] - 10 * P[:, 3] * P[:, 2]) / self.ys_phys[0]
            rk = (P[:, 1] - 0.01 * P[:, 4] * P[:, 2]) / self.ys_phys[1]
            loss += cfg.w_cons * float(np.sum(wb * (rc ** 2 + rk ** 2)) / wsum)
            gc = 2 * cfg.w_cons * wb * rc / wsum
            gk = 2 * cfg.w_cons * wb * rk / wsum
            dP_loss[:, 0] += gc / self.ys_phys[0]
            dP_loss[:, 3] += gc * (-10 * P[:, 2]) / self.ys_phys[0]
            dP_loss[:, 2] += gc * (-10 * P[:, 3]) / self.ys_phys[0]
            dP_loss[:, 1] += gk / self.ys_phys[1]
            dP_loss[:, 4] += gk * (-0.01 * P[:, 2]) / self.ys_phys[1]
            dP_loss[:, 2] += gk * (-0.01 * P[:, 4]) / self.ys_phys[1]
        # physical range penalty
        if cfg.w_range > 0:
            lo, hi = RANGES[:, 0], RANGES[:, 1]
            viol = np.maximum(lo - P, 0) + np.maximum(P - hi, 0)
            loss += cfg.w_range * float(
                np.sum(wb[:, None] * (viol / self.ys_phys) ** 2) / wsum)
            dP_loss += (2 * cfg.w_range * wb[:, None] * viol
                        * np.sign(P - np.clip(P, lo, hi))
                        / self.ys_phys ** 2) / wsum
        return loss, (dP_loss * dP).astype(np.float32)

    def fit(self, x_raw, Y, sample_w=None):
        cfg = self.cfg
        rng = np.random.default_rng(self.seed)
        n = len(x_raw)
        if sample_w is None:
            sample_w = np.ones(n)
        F = build_features(x_raw, cfg.features)
        self.fmu, self.fsd = F.mean(0), F.std(0) + 1e-9
        F_std = ((F - self.fmu) / self.fsd).astype(np.float32)
        Z = self._t_fwd(Y)
        self.ym = np.nan_to_num(np.nanmean(Z, 0))
        self.ys = np.nan_to_num(np.nanstd(Z, 0), nan=1.0) + 1e-9
        self.ys_phys = np.nan_to_num(np.nanstd(Y, 0), nan=1.0) + 1e-9
        perm = rng.permutation(n)
        n_val = max(500, n // 10)
        va, tr = perm[:n_val], perm[n_val:]
        dims = [F.shape[1], *cfg.hidden, len(OUT_NAMES)]
        W = [rng.normal(0, np.sqrt(2 / dims[i]), (dims[i], dims[i + 1]))
             .astype(np.float32) for i in range(len(dims) - 1)]
        b = [np.zeros(dims[i + 1], np.float32) for i in range(len(dims) - 1)]
        mW = [np.zeros_like(w) for w in W]; vW = [np.zeros_like(w) for w in W]
        mb = [np.zeros_like(v) for v in b]; vb = [np.zeros_like(v) for v in b]
        best, best_state, bad, step = np.inf, None, 0, 0
        for epoch in range(cfg.max_epochs):
            order = rng.permutation(tr)
            for s0 in range(0, len(tr), cfg.batch):
                sel = order[s0:s0 + cfg.batch]
                if cfg.aug > 0:
                    xb = ((build_features(augment(x_raw[sel], rng, cfg.aug),
                                          cfg.features) - self.fmu)
                          / self.fsd).astype(np.float32)
                else:
                    xb = F_std[sel]
                acts, pre = [xb], []
                h = xb
                for i in range(len(W) - 1):
                    z = h @ W[i] + b[i]; pre.append(z)
                    h = np.maximum(z, 0); acts.append(h)
                out = h @ W[-1] + b[-1]
                _, delta = self._loss_grad(out.astype(float), Y[sel],
                                           sample_w[sel])
                step += 1
                for i in reversed(range(len(W))):
                    gW = acts[i].T @ delta + cfg.alpha * W[i] / len(tr)
                    gb = delta.sum(0)
                    dnext = (delta @ W[i].T) * (pre[i - 1] > 0) if i > 0 else None
                    for params, grads, ms, vs in [(W, gW, mW, vW), (b, gb, mb, vb)]:
                        ms[i] = 0.9 * ms[i] + 0.1 * grads
                        vs[i] = 0.999 * vs[i] + 0.001 * grads ** 2
                        mh = ms[i] / (1 - 0.9 ** step)
                        vh = vs[i] / (1 - 0.999 ** step)
                        params[i] -= cfg.lr * mh / (np.sqrt(vh) + 1e-8)
                    if i > 0:
                        delta = dnext
            # early stopping on clean internal val, main targets only
            pv = self._predict_with(x_raw[va], W, b)
            val = float(np.mean(((pv[:, :2] - Y[va][:, :2])
                                 / self.ys_phys[:2]) ** 2))
            if val < best - 1e-6:
                best, bad = val, 0
                best_state = ([w.copy() for w in W], [v.copy() for v in b],
                              epoch + 1)
            else:
                bad += 1
                if bad >= cfg.patience:
                    break
        self.W, self.b, self.n_iter_ = best_state
        return self

    def _predict_with(self, x_raw, W, b):
        F = build_features(x_raw, self.cfg.features)
        h = ((F - self.fmu) / self.fsd).astype(np.float32)
        for i in range(len(W) - 1):
            h = np.maximum(h @ W[i] + b[i], 0)
        out = h @ W[-1] + b[-1]
        P = self._t_inv(out.astype(float) * self.ys + self.ym)
        return np.maximum(P, 0)

    def predict(self, x_raw):
        """Returns (n,6) physical preds with optional structured blend."""
        P = self._predict_with(x_raw, self.W, self.b)
        if self.cfg.blend > 0:
            derived = P.copy()
            derived[:, 0] = 10 * P[:, 3] * P[:, 2]
            derived[:, 1] = 0.01 * P[:, 4] * P[:, 2]
            P[:, :2] = (1 - self.cfg.blend) * P[:, :2] \
                + self.cfg.blend * derived[:, :2]
        return P


def structured(P):
    """CWC/CCC derived analytically from aux heads."""
    Q = P.copy()
    Q[:, 0] = 10 * P[:, 3] * P[:, 2]
    Q[:, 1] = 0.01 * P[:, 4] * P[:, 2]
    return Q


# ---------------- data / metrics ----------------
def load_dataset(path, params_path=None):
    z = np.load(path)
    x, y = z["x"].astype(float), z["y"].astype(float)
    # y cols: Cw, Cab, CWC, CCC, LAI_eff
    Y = np.column_stack([y[:, 2], y[:, 3], y[:, 4], y[:, 0], y[:, 1],
                         np.full(len(x), np.nan)])
    if params_path and Path(params_path).exists():
        par = pd.read_csv(params_path)
        if len(par) == len(x) and "f_soil" in par:
            Y[:, 5] = par["f_soil"].to_numpy(float)
    return x, Y, y


def metrics(pred, truth):
    out = {}
    for j, t in enumerate(["cwc", "ccc", "lai"]):
        e = pred[:, j] - truth[:, j]
        out[t] = dict(rmse=float(np.sqrt(np.mean(e ** 2))),
                      mae=float(np.abs(e).mean()), bias=float(e.mean()),
                      r2=float(1 - np.sum(e ** 2)
                               / np.sum((truth[:, j] - truth[:, j].mean()) ** 2)))
    return out


def score_from_metrics(clean, stress_mean):
    """Validation selection score (lower better): clean+stress, CWC+CCC."""
    def s(m):
        return m["cwc"]["rmse"] / 0.15 + m["ccc"]["rmse"] / 0.30
    return 0.5 * s(clean) + 0.5 * s(stress_mean)


def real_metrics(m, pred):
    d = m[["date", "farm", "ndvi", "cwc_sl2p", "ccc_sl2p"]].copy()
    d["cwc"], d["ccc"], d["lai"] = pred[:, 0], pred[:, 1], pred[:, 2]
    fs = lambda c, s: d.groupby("farm")[c].mean().corr(
        d.groupby("farm")[s].mean(), method="spearman")
    reg = d.groupby("date")[["cwc", "cwc_sl2p"]].mean()
    sp = [g.cwc.corr(g.cwc_sl2p, method="spearman")
          for _, g in d.groupby("date") if len(g) > 50]
    dust, bare, dense = d[d.date == "2020-09-02"], d[d.ndvi < 0.15], \
        d[d.ndvi > 0.7]
    neigh = reg.loc[["2020-08-28", "2020-09-07"], "cwc"].mean()
    return dict(cwc_mean=float(d.cwc.mean()), ccc_mean=float(d.ccc.mean()),
                lai_mean=float(d.lai.mean()),
                bias_sl2p_minus_cwc=float((d.cwc_sl2p - d.cwc).mean()),
                spearman_farm_cwc=float(fs("cwc", "cwc_sl2p")),
                spearman_farm_ccc=float(fs("ccc", "ccc_sl2p")),
                spearman_date_med=float(np.median(sp)),
                seasonal_pearson=float(reg.cwc.corr(reg.cwc_sl2p)),
                bare_cwc=float(bare.cwc.mean()),
                bare_ccc=float(bare.ccc.mean()),
                dense_cwc=float(dense.cwc.mean()),
                dust_cwc=float(dust.cwc.mean()),
                dust_jump=float(dust.cwc.mean() - neigh))


def eval_on(model_predict, xq, Yq, stress):
    clean = metrics(model_predict(xq), Yq)
    sms = [metrics(model_predict(v), Yq) for v in stress.values()]
    stress_mean = {t: {k: float(np.mean([m[t][k] for m in sms]))
                       for k in sms[0][t]} for t in sms[0]}
    return clean, stress_mean, score_from_metrics(clean, stress_mean)


def train_cfg(cfg, seed, x_tr, Y_tr, x_aux=None, Y_aux=None):
    if cfg.w_auxdata > 0 and x_aux is not None:
        x_all = np.vstack([x_tr, x_aux]); Y_all = np.vstack([Y_tr, Y_aux])
        w = np.r_[np.ones(len(x_tr)),
                  np.full(len(x_aux), cfg.w_auxdata)]
    else:
        x_all, Y_all, w = x_tr, Y_tr, None
    t0 = time.time()
    model = PGML(cfg, seed).fit(x_all, Y_all, w)
    return model, round(time.time() - t0, 1)



# ---------------- parallel training workers ----------------
_G = {}
def _worker_init(x_tr, Y_tr, x_va, Y_va, stress_va, x_aux, Y_aux):
    _G.update(x_tr=x_tr, Y_tr=Y_tr, x_va=x_va, Y_va=Y_va,
              stress_va=stress_va, x_aux=x_aux, Y_aux=Y_aux)

def _worker_eval(task):
    name, cfg = task
    model, secs = train_cfg(cfg, SEED, _G["x_tr"], _G["Y_tr"],
                            _G["x_aux"], _G["Y_aux"])
    clean, smean, score = eval_on(model.predict, _G["x_va"], _G["Y_va"],
                                  _G["stress_va"])
    der = metrics(structured(model.predict(_G["x_va"])), _G["Y_va"])
    return name, cfg, score, clean, smean, der, secs, int(model.n_iter_)

def _worker_member(task):
    cfg, seed, queries = task
    model, secs = train_cfg(cfg, seed, _G["x_tr"], _G["Y_tr"],
                            _G["x_aux"], _G["Y_aux"])
    return seed, int(model.n_iter_), secs, {k: model.predict(q)
                                           for k, q in queries.items()}

# ---------------- main experiment ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(EXP21 / "outputs/lut_v3.npz"))
    ap.add_argument("--params",
                    default=str(EXP21 / "outputs/lut_v3_parameters.csv"))
    ap.add_argument("--aux-dataset",
                    default=str(EXP20 / "outputs/lut_final_mix.npz"))
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--tag", default="model")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    t_start = time.time()
    OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)

    x, Y, y_raw = load_dataset(args.dataset, args.params)
    x_aux, Y_aux, _ = load_dataset(args.aux_dataset)
    rng = np.random.default_rng(SEED)
    idx = rng.permutation(len(x))
    n_tr, n_va = int(0.70 * len(x)), int(0.15 * len(x))
    tr, va, te = idx[:n_tr], idx[n_tr:n_tr + n_va], idx[n_tr + n_va:]
    fin = np.r_[tr, va]
    print(f"dataset {args.dataset} n={len(x)} split "
          f"{len(tr)}/{len(va)}/{len(te)} f_soil known "
          f"{np.isfinite(Y[:,5]).mean():.2f}", flush=True)
    stress_va = stress_spectra(x[va], np.random.default_rng(SEED + 2))
    stress_te = stress_spectra(x[te], np.random.default_rng(SEED + 2))

    # ---- stage A: physics-component ablation ladder (validation) ----
    base = Cfg(features="spectra", w_aux=0, w_cons=0, w_range=0, aug=0,
               max_epochs=150, patience=15)
    ladder = [
        ("base_spectra", base),
        ("+indices", replace(base, features="idx")),
        ("+ext_features", replace(base, features="ext")),
        ("+aux_targets", replace(base, features="idx", w_aux=0.3)),
        ("+consistency", replace(base, features="idx", w_aux=0.3,
                                 w_cons=0.1)),
        ("+range", replace(base, features="idx", w_aux=0.3, w_cons=0.1,
                           w_range=0.1)),
        ("+aug_weak", replace(base, features="idx", w_aux=0.3, w_cons=0.1,
                              w_range=0.1, aug=0.5)),
        ("+aug_strong", replace(base, features="idx", w_aux=0.3, w_cons=0.1,
                                w_range=0.1, aug=1.5)),
        ("aug_only_no_aux", replace(base, features="idx", aug=1.0)),
        ("full_aug1", replace(base, features="idx", w_aux=0.3, w_cons=0.1,
                              w_range=0.1, aug=1.0)),
        ("full_log_target", replace(base, features="idx", w_aux=0.3,
                                    w_cons=0.1, w_range=0.1, aug=1.0,
                                    transform="log")),
        ("full_plus_v2_w0.5", replace(base, features="idx", w_aux=0.3,
                                      w_cons=0.1, w_range=0.1, aug=1.0,
                                      w_auxdata=0.5)),
        ("full_plus_v2_w1", replace(base, features="idx", w_aux=0.3,
                                    w_cons=0.1, w_range=0.1, aug=1.0,
                                    w_auxdata=1.0)),
    ]
    if args.quick:
        ladder = ladder[:4]
    abl_rows = []
    with Pool(args.workers, initializer=_worker_init,
              initargs=(x[tr], Y[tr], x[va], Y[va], stress_va,
                        x_aux, Y_aux)) as pool:
        results = pool.map(_worker_eval, ladder)
    cfg_by_name = {}
    for name, cfg, score, clean, smean, der, secs, n_iter in results:
        cfg_by_name[name] = cfg
        abl_rows.append(dict(stage="ladder", name=name, cfg=cfg.label(),
                             score=score, train_s=secs, n_iter=n_iter,
                             cwc_rmse=clean["cwc"]["rmse"],
                             ccc_rmse=clean["ccc"]["rmse"],
                             cwc_stress=smean["cwc"]["rmse"],
                             ccc_stress=smean["ccc"]["rmse"],
                             cwc_derived_rmse=der["cwc"]["rmse"],
                             ccc_derived_rmse=der["ccc"]["rmse"]))
        print(f"[abl] {name:22s} score={score:.3f} clean "
              f"{clean['cwc']['rmse']:.3f}/{clean['ccc']['rmse']:.3f} stress "
              f"{smean['cwc']['rmse']:.3f}/{smean['ccc']['rmse']:.3f} "
              f"derived {der['cwc']['rmse']:.3f} ({secs}s)", flush=True)
    best_name = min(abl_rows, key=lambda r: r["score"])["name"]
    best_cfg = cfg_by_name[best_name]
    print("ladder best:", best_name, best_cfg.label(), flush=True)

    # ---- stage B: coordinate tuning around ladder best (validation) ----
    variants = []
    for h in [(128, 64), (256, 128), (192, 96, 48)]:
        if h != best_cfg.hidden:
            variants.append((f"hidden{h}", replace(best_cfg, hidden=h)))
    for a in [0.01, 0.1]:
        variants.append((f"alpha{a}", replace(best_cfg, alpha=a)))
    for lr in [0.0007, 0.0015]:
        variants.append((f"lr{lr}", replace(best_cfg, lr=lr)))
    if best_cfg.w_aux > 0:
        for w in [0.1, 1.0]:
            variants.append((f"w_aux{w}", replace(best_cfg, w_aux=w)))
    if best_cfg.w_cons > 0:
        for w in [0.03, 0.3, 1.0]:
            variants.append((f"w_cons{w}", replace(best_cfg, w_cons=w)))
    for aug in [0.75, 1.25]:
        if aug != best_cfg.aug:
            variants.append((f"aug{aug}", replace(best_cfg, aug=aug)))
    if args.quick:
        variants = variants[:3]
    with Pool(args.workers, initializer=_worker_init,
              initargs=(x[tr], Y[tr], x[va], Y[va], stress_va,
                        x_aux, Y_aux)) as pool:
        results = pool.map(_worker_eval, variants)
    for name, cfg, score, clean, smean, der, secs, n_iter in results:
        abl_rows.append(dict(stage="tuning", name=name, cfg=cfg.label(),
                             score=score, train_s=secs, n_iter=n_iter,
                             cwc_rmse=clean["cwc"]["rmse"],
                             ccc_rmse=clean["ccc"]["rmse"],
                             cwc_stress=smean["cwc"]["rmse"],
                             ccc_stress=smean["ccc"]["rmse"],
                             cwc_derived_rmse=der["cwc"]["rmse"],
                             ccc_derived_rmse=der["ccc"]["rmse"]))
        print(f"[tun] {name:22s} score={score:.3f} clean "
              f"{clean['cwc']['rmse']:.3f}/{clean['ccc']['rmse']:.3f} stress "
              f"{smean['cwc']['rmse']:.3f}/{smean['ccc']['rmse']:.3f} "
              f"({secs}s)", flush=True)
        if score < min(r["score"] for r in abl_rows[:-1]):
            best_cfg, best_name = cfg, name
            print("  new best:", name, cfg.label(), flush=True)
    pd.DataFrame(abl_rows).to_csv(OUT / f"{args.tag}_ablation.csv",
                                  index=False)
    print("FINAL CFG:", best_name, best_cfg.label(), flush=True)

    # blend weight on validation with a fresh single model of best cfg
    m_blend, _ = train_cfg(best_cfg, SEED + 7, x[tr], Y[tr], x_aux, Y_aux)
    P_va = m_blend.predict(x[va])
    blend_scores = {}
    for bw in [0, 0.25, 0.5, 0.75, 1.0]:
        Q = P_va.copy()
        Q[:, :2] = (1 - bw) * P_va[:, :2] + bw * structured(P_va)[:, :2]
        mm = metrics(Q, Y[va])
        blend_scores[bw] = mm["cwc"]["rmse"] / 0.15 + mm["ccc"]["rmse"] / 0.30
    best_blend = min(blend_scores, key=blend_scores.get)
    best_cfg = replace(best_cfg, blend=float(best_blend),
                       max_epochs=220, patience=20)
    print("blend scores", {k: round(v, 3) for k, v in blend_scores.items()},
          "->", best_blend, flush=True)

    # ---- stage C: final models, locked test once + real protocol ----
    m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
    queries = {"test": x[te], "real": X_real,
               **{f"stress_{k}": v for k, v in stress_te.items()}}
    final_preds, member_sd = {}, {}

    def ensemble_predict(cfg, n_seeds, seed0, name):
        members = {k: [] for k in queries}
        infos = []
        tasks = [(cfg, seed0 + s, queries) for s in range(n_seeds)]
        with Pool(args.workers, initializer=_worker_init,
                  initargs=(x[fin], Y[fin], x[va], Y[va], stress_va,
                            x_aux, Y_aux)) as pool:
            results = pool.map(_worker_member, tasks)
        for seed, n_iter, secs, preds in results:
            infos.append(dict(seed=seed, n_iter=n_iter, train_s=secs))
            for k in queries:
                members[k].append(preds[k])
            print(f"[final] {name} seed {seed} iter={n_iter} "
                  f"({secs}s)", flush=True)
        ens = {k: np.stack(v) for k, v in members.items()}
        final_preds[name] = {k: v.mean(0) for k, v in ens.items()}
        member_sd[name] = float(np.median(ens["real"].std(0)[:, 0]))
        final_preds[name + "_single"] = {k: v[0] for k, v in ens.items()}
        return infos

    infos_pgml = ensemble_predict(best_cfg, args.seeds, 500, "pgml_ens")
    # Exp22-style baseline: spectra+idx, main targets only, no physics terms
    base_cfg = Cfg(features="idx", w_aux=0, w_cons=0, w_range=0, aug=0)
    infos_base = ensemble_predict(base_cfg, 6, 600, "exp22_style_ens")

    # LUT_top40 (shape distance), ExtraTrees, heuristic v1 index ridge
    for k, q in queries.items():
        p, sd, dist, _, _ = lut_predict(x[fin], y_raw[fin], q, "shape")
        final_preds.setdefault("lut_top40", {})[k] = np.column_stack(
            [p[:, 2], p[:, 3], p[:, 4], p[:, 0], p[:, 1],
             np.full(len(q), np.nan)])
    from sklearn.ensemble import ExtraTreesRegressor
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    F_fin = build_features(x[fin], "idx")
    et = ExtraTreesRegressor(n_estimators=300, min_samples_leaf=2,
                             n_jobs=4, random_state=0).fit(F_fin, Y[fin][:, :3])
    sc = StandardScaler().fit(indices(x[fin]))
    ridge = Ridge(alpha=1.0).fit(sc.transform(indices(x[fin])), Y[fin][:, :3])
    for k, q in queries.items():
        for name, pred3 in [("extratrees", et.predict(build_features(q, "idx"))),
                            ("heuristic_v1",
                             ridge.predict(sc.transform(indices(q))))]:
            P = np.full((len(q), 6), np.nan)
            P[:, :3] = np.maximum(pred3, 0)
            final_preds.setdefault(name, {})[k] = P

    syn_rows, real_rows = [], []
    for name, preds in final_preds.items():
        for qname in ["test"] + [f"stress_{k}" for k in stress_te]:
            mm = metrics(preds[qname], Y[te])
            row = dict(model=name, condition=qname.replace("stress_", ""))
            for t in mm:
                for k2, v in mm[t].items():
                    row[f"{t}_{k2}"] = v
            syn_rows.append(row)
        r = real_metrics(m_real, preds["real"]); r["model"] = name
        r["ens_sd_med"] = member_sd.get(name, np.nan)
        real_rows.append(r)
    syn = pd.DataFrame(syn_rows); real = pd.DataFrame(real_rows)
    syn.to_csv(OUT / f"{args.tag}_synthetic.csv", index=False)
    real.to_csv(OUT / f"{args.tag}_real.csv", index=False)
    np.savez_compressed(OUT / f"{args.tag}_preds.npz",
                        **{f"{n}_{k}": v for n, p in final_preds.items()
                           for k, v in p.items()})

    clean = syn[syn.condition == "test"].set_index("model")
    stress = syn[syn.condition != "test"].groupby("model").mean(numeric_only=True)
    summary = dict(
        dataset=args.dataset, params=args.params, aux_dataset=args.aux_dataset,
        split=dict(train=len(tr), val=len(va), test=len(te), seed=SEED),
        ladder_best=best_name,
        best_cfg=dict(hidden=best_cfg.hidden, alpha=best_cfg.alpha,
                      lr=best_cfg.lr, features=best_cfg.features,
                      w_aux=best_cfg.w_aux, w_cons=best_cfg.w_cons,
                      w_range=best_cfg.w_range, aug=best_cfg.aug,
                      transform=best_cfg.transform,
                      w_auxdata=best_cfg.w_auxdata, blend=best_cfg.blend),
        blend_scores={str(k): v for k, v in blend_scores.items()},
        test_clean={m: dict(cwc_rmse=float(clean.loc[m, "cwc_rmse"]),
                            ccc_rmse=float(clean.loc[m, "ccc_rmse"]))
                    for m in clean.index},
        test_stress_mean={m: dict(cwc_rmse=float(stress.loc[m, "cwc_rmse"]),
                                  ccc_rmse=float(stress.loc[m, "ccc_rmse"]))
                          for m in stress.index},
        members_pgml=infos_pgml, members_baseline=infos_base,
        runtime_s=round(time.time() - t_start, 1),
        env=dict(python=sys.version.split()[0],
                 numpy=np.__version__, pandas=pd.__version__),
        note="Synthetic locked test + real farm protocol only; no field "
             "accuracy; SL2P comparison-only.")
    json.dump(summary, open(OUT / f"{args.tag}_summary.json", "w"), indent=1)
    print(clean[["cwc_rmse", "ccc_rmse"]].round(4).to_string())
    print(stress[["cwc_rmse", "ccc_rmse"]].round(4).to_string())
    print(real.round(3).to_string(index=False))
    print("runtime", summary["runtime_s"], "s")
    make_figures(syn, real, pd.DataFrame(abl_rows), args.tag)


def make_figures(syn, real, abl, tag):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.font_manager as fm, matplotlib.pyplot as plt
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / f).exists():
            fm.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"
    plt.rcParams["axes.unicode_minus"] = False

    def num(v, d=3):
        return f"{v:.{d}f}".translate(
            str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))

    labels = {"pgml_ens": "PGML\nآنسامبل", "pgml_ens_single": "PGML\nتک‌مدل",
              "exp22_style_ens": "MLP قبلی\nطیف+شاخص",
              "exp22_style_ens_single": "MLP قبلی\nتک‌مدل",
              "lut_top40": "LUT", "extratrees": "ExtraTrees",
              "heuristic_v1": "قاعده‌ای\nشاخص"}
    order = [m for m in labels if m in set(syn.model)]
    colors = {"pgml_ens": "#c25e1e", "pgml_ens_single": "#e8a06c",
              "exp22_style_ens": "#2a9d8f", "exp22_style_ens_single": "#7fc4b8",
              "lut_top40": "#146c43", "extratrees": "#b8a24a",
              "heuristic_v1": "#8a8d93"}
    clean = syn[syn.condition == "test"].set_index("model")
    stress = syn[syn.condition != "test"].groupby("model").mean(numeric_only=True)

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
    for ax, target, unit, title in [
            (axes[1], "cwc", "kg/m²", "آب کانوپی CWC"),
            (axes[0], "ccc", "g/m²", "کلروفیل کانوپی CCC")]:
        xx = np.arange(len(order))
        for off, df, lab, alpha in [(-0.2, clean, "سنتتیک پاک", 1.0),
                                    (0.2, stress, "میانگین تنش طیفی", 0.55)]:
            vals = [df.loc[m, f"{target}_rmse"] for m in order]
            bars = ax.bar(xx + off, vals, 0.4,
                          color=[colors[m] for m in order], alpha=alpha,
                          label=lab, edgecolor="white")
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + 0.004, num(v),
                        ha="center", fontsize=9)
        ax.set_xticks(xx)
        ax.set_xticklabels([labels[m] for m in order], fontsize=9)
        ax.set_ylabel(f"RMSE ({unit})", fontsize=11)
        ax.set_title(title, loc="right", fontsize=13)
        ax.set_ylim(0, max(clean[f"{target}_rmse"].max(),
                           stress[f"{target}_rmse"].max()) * 1.25)
        ax.legend(fontsize=10, loc="upper left"); ax.grid(axis="y", alpha=.3)
    fig.suptitle("PGML در برابر مدل‌های قبلی روی تست قفل‌شده سنتتیک (کمتر = بهتر)",
                 x=0.98, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(FIG / f"fig_{tag}_rmse.png", dpi=150); plt.close(fig)

    lad = abl[abl.stage == "ladder"].reset_index(drop=True)
    fa = {"base_spectra": "پایه: فقط طیف", "+indices": "+ شاخص طیفی",
          "+ext_features": "+ ویژگی گسترده", "+aux_targets": "+ هدف کمکی فیزیکی",
          "+consistency": "+ جریمه سازگاری", "+range": "+ جریمه بازه فیزیکی",
          "+aug_weak": "+ تقویت ضعیف", "+aug_strong": "+ تقویت قوی",
          "aug_only_no_aux": "فقط تقویت", "full_aug1": "کامل",
          "full_log_target": "کامل + هدف لگاریتمی",
          "full_plus_v2_w0.5": "کامل + داده v2 ‏(۰٫۵)",
          "full_plus_v2_w1": "کامل + داده v2 ‏(۱)"}
    fig, ax = plt.subplots(figsize=(13, 5.4))
    xx = np.arange(len(lad))
    for off, col, lab, colr in [(-0.2, "cwc_rmse", "پاک", "#c25e1e"),
                                (0.2, "cwc_stress", "تنش طیفی", "#e8a06c")]:
        bars = ax.bar(xx + off, lad[col], 0.4, label=lab, color=colr,
                      edgecolor="white")
        for b, v in zip(bars, lad[col]):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.002, num(v),
                    ha="center", fontsize=8.5)
    ax.set_xticks(xx)
    ax.set_xticklabels([fa.get(n, n) for n in lad.name], fontsize=9,
                       rotation=18, ha="right")
    ax.set_ylabel("خطای آب کانوپی CWC روی اعتبارسنجی (kg/m²)", fontsize=11)
    ax.set_title("سهم هر جزء فیزیکی PGML (ablation روی اعتبارسنجی، کمتر = بهتر)",
                 loc="right", fontsize=14, fontweight="bold")
    ax.set_ylim(0, lad[["cwc_rmse", "cwc_stress"]].max().max() * 1.22)
    ax.legend(fontsize=10); ax.grid(axis="y", alpha=.3)
    fig.tight_layout()
    fig.savefig(FIG / f"fig_{tag}_ablation.png", dpi=150); plt.close(fig)
    print("figures saved", FIG / f"fig_{tag}_rmse.png",
          FIG / f"fig_{tag}_ablation.png")


if __name__ == "__main__":
    main()
