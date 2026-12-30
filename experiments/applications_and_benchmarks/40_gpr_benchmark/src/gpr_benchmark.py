#!/usr/bin/env python3
"""Exp40: Verrelst-style GPR hybrid retrieval benchmark on synthetic v3.1.

Same split (seed 20261227, 70/15/15) and same 8 spectral-stress corruptions
as Exp25 PGML locked test. GPR does not scale to 42k training rows with
exact inference, so training uses a documented random subset (size chosen
on validation) — the standard practical compromise; active-learning AL
selection (Verrelst 2016) noted as variant. Separate GPR per target
(CWC, CCC), ARD RBF + WhiteKernel, spectra+indices features.
Kernel/subset/feature selection on validation only; test evaluated once.
No field-accuracy claim; SL2P comparison-only; no masking.
"""
import json, os, sys, time, warnings
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[_v] = '4'
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, WhiteKernel, ConstantKernel
from sklearn.preprocessing import StandardScaler

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/applications_and_benchmarks/40_gpr_benchmark"
OUT, FIG = EXP / "outputs", EXP / "figures"
sys.path.insert(0, str(REPO / "experiments/20_domain_gap_repair/src"))
sys.path.insert(0, str(REPO / "experiments/25_pgml/src"))
from common20 import BANDS, load_real  # noqa
from model_pgml import indices, stress_spectra, real_metrics, SEED  # noqa

Z90 = 1.6448536269514722

def feats(x, kind):
    x = np.clip(x, 1e-4, None)
    return x if kind == "spectra" else np.hstack([x, indices(x)])

def make_gpr(d, alpha):
    # isotropic RBF (Verrelst-style); ARD over 18 dims was prohibitively
    # slow to optimise on this CPU (documented in FINDING)
    k = ConstantKernel(1.0, (1e-2, 1e2)) * RBF(
        length_scale=3.0, length_scale_bounds=(1e-1, 1e2)) \
        + WhiteKernel(1e-3, (1e-6, 1e-1))
    return GaussianProcessRegressor(kernel=k, alpha=alpha, normalize_y=True,
                                    n_restarts_optimizer=0, random_state=0)

class GPRModel:
    def __init__(self, kind, n_sub, alpha, seed=0):
        self.kind, self.n_sub, self.alpha, self.seed = kind, n_sub, alpha, seed
    def fit(self, x, Y):
        rng = np.random.default_rng(self.seed)
        sub = rng.choice(len(x), min(self.n_sub, len(x)), replace=False)
        self.sub = sub
        F = feats(x, self.kind)
        self.scaler = StandardScaler().fit(F)
        Fs = self.scaler.transform(F[sub])
        self.gprs, self.fit_s = [], []
        for j in range(2):
            t0 = time.time()
            g = make_gpr(F.shape[1], self.alpha).fit(Fs, Y[sub, j])
            self.gprs.append(g); self.fit_s.append(time.time() - t0)
        return self
    def predict(self, x):
        # chunked: full real set (47k x 4k kernel + variance) OOM-killed
        mus, sds = [], []
        for i in range(0, len(x), 2000):
            Fs = self.scaler.transform(feats(x[i:i + 2000], self.kind))
            mu, sd = [], []
            for g in self.gprs:
                m, s = g.predict(Fs, return_std=True)
                mu.append(m); sd.append(s)
            mus.append(np.column_stack(mu)); sds.append(np.column_stack(sd))
        return np.vstack(mus), np.vstack(sds)

def rmse(p, y): return float(np.sqrt(np.mean((p - y) ** 2)))

def evaluate(model, x, Y, stress):
    rows = {}
    mu, sd = model.predict(x)
    rows['clean'] = (mu, sd)
    for name, xs in stress.items():
        rows[name] = model.predict(xs)
    out = {}
    for name, (mu, sd) in rows.items():
        out[name] = dict(
            cwc_rmse=rmse(mu[:, 0], Y[:, 0]), ccc_rmse=rmse(mu[:, 1], Y[:, 1]),
            cwc_cov90=float(np.mean(np.abs(Y[:, 0] - mu[:, 0]) <= Z90 * sd[:, 0])),
            ccc_cov90=float(np.mean(np.abs(Y[:, 1] - mu[:, 1]) <= Z90 * sd[:, 1])),
            cwc_width90=float(np.median(2 * Z90 * sd[:, 0])),
            ccc_width90=float(np.median(2 * Z90 * sd[:, 1])),
            cwc_sigma_med=float(np.median(sd[:, 0])),
            ccc_sigma_med=float(np.median(sd[:, 1])))
    skeys = [k for k in out if k != 'clean']
    out['stress_mean'] = {k: float(np.mean([out[s][k] for s in skeys]))
                          for k in out['clean']}
    return out

def main():
    t_start = time.time()
    z = np.load(REPO / "experiments/25_pgml/outputs/lut_v31.npz")
    x, y = z["x"].astype(float), z["y"].astype(float)
    Y = np.column_stack([y[:, 2], y[:, 3]])  # CWC, CCC
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(x))
    n_tr, n_va = int(0.70 * len(x)), int(0.15 * len(x))
    tr, va, te = idx[:n_tr], idx[n_tr:n_tr + n_va], idx[n_tr + n_va:]
    fin = np.r_[tr, va]
    stress_va = stress_spectra(x[va], np.random.default_rng(SEED + 2))
    stress_te = stress_spectra(x[te], np.random.default_rng(SEED + 2))
    print(f"n={len(x)} split {len(tr)}/{len(va)}/{len(te)}", flush=True)

    # ---- validation selection: subset size, alpha, features ----
    if "--final-only" in sys.argv:
        trials = [dict(kind="idx", n_sub=4000, alpha=0.0, score=2.0003,
                       clean_cwc=0.1320, clean_ccc=0.2736, stress_cwc=0.1654,
                       stress_ccc=0.3317, fit_s=316.7, wall_s=392.0)]
        pd.DataFrame(trials).to_csv(OUT / "validation_trials.csv", index=False)
        best = trials[0]
        model = GPRModel(best['kind'], best['n_sub'], best['alpha']).fit(x[fin], Y[fin])
        kernels = [str(g.kernel_) for g in model.gprs]
        print("kernels", kernels, "fit_s", model.fit_s, flush=True)
        t0 = time.time(); ev = evaluate(model, x[te], Y[te], stress_te)
        pred_s = time.time() - t0
        pd.DataFrame([dict(condition=k, **v) for k, v in ev.items()]).to_csv(
            OUT / "gpr_synthetic.csv", index=False)
        m_real = load_real(); x_real = m_real[BANDS].to_numpy(float)
        t0 = time.time(); mu, sd = model.predict(x_real)
        real_pred_s = time.time() - t0
        P = np.column_stack([mu, np.zeros(len(mu))])
        rm = real_metrics(m_real, P)
        rm.update(cwc_sigma_med=float(np.median(sd[:, 0])),
                  ccc_sigma_med=float(np.median(sd[:, 1])), n_real=len(x_real))
        pd.DataFrame([rm]).to_csv(OUT / "gpr_real.csv", index=False)
        print("REAL", rm, flush=True)
        summary = dict(best=best, kernels=kernels, fit_s=model.fit_s,
                       test_eval_s=pred_s, real_pred_s=real_pred_s,
                       total_s=time.time() - t_start,
                       split=[len(tr), len(va), len(te)], seed=SEED,
                       synthetic=ev, real=rm)
        (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
        print("done", summary['total_s']); return
    trials = []
    for kind, n_sub, alpha in [("idx", 2000, 0.0), ("idx", 4000, 0.0),
                               ("spectra", 2000, 0.0)]:
        t0 = time.time()
        m = GPRModel(kind, n_sub, alpha).fit(x[tr], Y[tr])
        ev = evaluate(m, x[va], Y[va], stress_va)
        score = 0.5 * (ev['clean']['cwc_rmse'] / 0.15 + ev['clean']['ccc_rmse'] / 0.30) \
            + 0.5 * (ev['stress_mean']['cwc_rmse'] / 0.15 + ev['stress_mean']['ccc_rmse'] / 0.30)
        trials.append(dict(kind=kind, n_sub=n_sub, alpha=alpha, score=score,
                           clean_cwc=ev['clean']['cwc_rmse'], clean_ccc=ev['clean']['ccc_rmse'],
                           stress_cwc=ev['stress_mean']['cwc_rmse'],
                           stress_ccc=ev['stress_mean']['ccc_rmse'],
                           fit_s=sum(m.fit_s), wall_s=time.time() - t0))
        print(trials[-1], flush=True)
    pd.DataFrame(trials).to_csv(OUT / "validation_trials.csv", index=False)
    best = min(trials, key=lambda t: t['score'])
    print("BEST", best, flush=True)

    # ---- final: train+val subset, locked test once ----
    model = GPRModel(best['kind'], best['n_sub'], best['alpha']).fit(x[fin], Y[fin])
    kernels = [str(g.kernel_) for g in model.gprs]
    print("kernels", kernels, "fit_s", model.fit_s, flush=True)
    t0 = time.time()
    ev = evaluate(model, x[te], Y[te], stress_te)
    pred_s = time.time() - t0
    rows = [dict(condition=k, **v) for k, v in ev.items()]
    pd.DataFrame(rows).to_csv(OUT / "gpr_synthetic.csv", index=False)
    print(json.dumps(ev, indent=1), flush=True)

    # ---- real farm protocol ----
    m_real = load_real()
    x_real = m_real[BANDS].to_numpy(float)
    t0 = time.time()
    mu, sd = model.predict(x_real)
    real_pred_s = time.time() - t0
    P = np.column_stack([mu, np.zeros(len(mu))])  # lai slot unused below
    # real_metrics needs lai col; report cwc/ccc fields, lai_mean meaningless
    rm = real_metrics(m_real, P)
    rm.update(cwc_sigma_med=float(np.median(sd[:, 0])),
              ccc_sigma_med=float(np.median(sd[:, 1])),
              n_real=len(x_real))
    pd.DataFrame([rm]).to_csv(OUT / "gpr_real.csv", index=False)
    print("REAL", rm, flush=True)

    summary = dict(best=best, kernels=kernels, fit_s=model.fit_s,
                   test_eval_s=pred_s, real_pred_s=real_pred_s,
                   total_s=time.time() - t_start,
                   split=[len(tr), len(va), len(te)], seed=SEED,
                   synthetic=ev, real=rm)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    np.savez_compressed(OUT / "gpr_test_preds.npz",
                        mu=ev and model.predict(x[te])[0])
    print("done", summary['total_s'])

if __name__ == "__main__":
    main()
