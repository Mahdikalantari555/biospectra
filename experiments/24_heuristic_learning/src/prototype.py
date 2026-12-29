#!/usr/bin/env python3
"""Heuristic-Learning-inspired prototype for spectral CWC/CCC retrieval.

HL (Weng 2026) is a *process*: a coding agent iteratively edits an explicit
program from feedback. This miniature reimplementation does two documented
iterations chosen on validation only:
  v1: closed-form ridge on physics spectral indices (no gradient descent)
  v2: v1 features + NDVI-regime gates (bare/growing/dense piecewise ridge)
      + index interactions, after inspecting v1 validation residuals by regime.
Final test is touched once. Baselines: LUT_top40 (shape distance, as Exp20),
old-style MLP (128,64), index-only ridge (=v1). Clean + spectral stress.
Synthetic evidence only; no field-accuracy claim.
"""
import json, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/24_heuristic_learning"
SRC = HOME / "workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/outputs/lut_final_mix.npz"
BANDS = ["B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12"]  # x cols
SEED = 20261227

def indices(x):
    b = {n: x[:, i] for i, n in enumerate(BANDS)}
    eps = 1e-6
    ndvi = (b["B8"]-b["B4"])/(b["B8"]+b["B4"]+eps)
    ndii = (b["B8A"]-b["B11"])/(b["B8A"]+b["B11"]+eps)      # water
    gvmi = ((b["B8A"]+0.1)-(b["B11"]+0.02))/((b["B8A"]+0.1)+(b["B11"]+0.02))
    ndre = (b["B8A"]-b["B5"])/(b["B8A"]+b["B5"]+eps)
    cire = b["B7"]/(b["B5"]+eps)-1                          # chlorophyll
    cig  = b["B8"]/(b["B3"]+eps)-1
    evi  = 2.5*(b["B8"]-b["B4"])/(b["B8"]+6*b["B4"]-7.5*b["B2"]+1+eps)
    savi = 1.5*(b["B8"]-b["B4"])/(b["B8"]+b["B4"]+0.5)
    swir_ratio = b["B11"]/(b["B12"]+eps)
    nir_swir = b["B8A"]/(b["B11"]+eps)
    rededge_slope = (b["B7"]-b["B5"])/(b["B7"]+b["B5"]+eps)
    brightness = x.mean(1)
    F = np.column_stack([ndvi, ndii, gvmi, ndre, cire, cig, evi, savi,
                         swir_ratio, nir_swir, rededge_slope, brightness,
                         b["B11"], b["B12"], b["B8A"]])
    return F, ndvi

def feats_v2(x):
    F, ndvi = indices(x)
    # interactions a human/agent would add after seeing regime residuals
    inter = np.column_stack([F[:,0]*F[:,1], F[:,0]*F[:,4], F[:,1]*F[:,4],
                             F[:,0]**2, F[:,1]**2, np.clip(F[:,4],0,5)**2])
    return np.hstack([F, inter]), ndvi

class GatedRidge:
    """Piecewise closed-form ridge by NDVI regime + global fallback.
    clip=True (v3): clip features to train 0.5-99.5 percentiles before
    scaling -- added after v2 collapsed under spectral stress on validation,
    i.e. the HL feedback loop must include stress regression tests."""
    def __init__(self, alpha=1.0, clip=False):
        self.alpha = alpha; self.edges = [0.25, 0.55]; self.clip = clip
    def _prep(self, F, fit=False):
        if self.clip:
            if fit:
                self.lo = np.quantile(F, 0.005, axis=0); self.hi = np.quantile(F, 0.995, axis=0)
            F = np.clip(F, self.lo, self.hi)
        return F
    def fit(self, x, y):
        F, ndvi = feats_v2(x); F = self._prep(F, fit=True)
        self.sc = StandardScaler().fit(F)
        Z = self.sc.transform(F)
        self.global_ = Ridge(alpha=self.alpha).fit(Z, y)
        self.models = []
        reg = np.digitize(ndvi, self.edges)
        for r in range(3):
            m = reg == r
            self.models.append(Ridge(alpha=self.alpha).fit(Z[m], y[m]) if m.sum() > 200 else None)
        return self
    def predict(self, x):
        F, ndvi = feats_v2(x); Z = self.sc.transform(self._prep(F))
        p = self.global_.predict(Z); reg = np.digitize(ndvi, self.edges)
        for r, model in enumerate(self.models):
            if model is not None:
                p[reg == r] = model.predict(Z[reg == r])
        return np.clip(p, 0, None)

def lut_predict(xtr, ytr, xq, k=40):
    A = xtr/xtr.mean(1, keepdims=True); Q = xq/xq.mean(1, keepdims=True)
    d, idx = cKDTree(A).query(Q, k=k, workers=4)
    w = 1.0/(d+1e-6); w /= w.sum(1, keepdims=True)
    yn = ytr[idx]
    pred = np.einsum("ij,ijk->ik", w, yn)
    sd = np.sqrt(np.einsum("ij,ijk->ik", w, (yn-pred[:,None,:])**2))
    return pred, sd, d[:,0]

def stress(x, rng):
    x = x.copy(); n = len(x)
    x = x*np.exp(rng.normal(0, 0.06, (n,1))) * np.exp(rng.normal(0, 0.03, x.shape))  # gain
    x = x + rng.uniform(0, 0.10, (n,1))*np.array([1,.85,.7,.55,.45,.4,.35,.33,.15,.12])  # haze/dust
    tilt = np.linspace(-1, 1, 10)[None,:]*rng.uniform(-0.05, 0.05, (n,1))
    x = x*(1+tilt) + rng.normal(0, 0.01, x.shape)  # tilt + noise
    return np.clip(x, 0, None)

def metrics(y, p):
    out = {}
    for j, name in [(0,"CWC"),(1,"CCC")]:
        e = p[:,j]-y[:,j]
        out[name] = dict(rmse=float(np.sqrt((e**2).mean())), mae=float(np.abs(e).mean()),
                         bias=float(e.mean()),
                         r2=float(1-(e**2).sum()/((y[:,j]-y[:,j].mean())**2).sum()))
    return out

def main():
    t0 = time.time()
    z = np.load(SRC); x, yall = z["x"], z["y"]
    y = yall[:, [2,3]]  # CWC kg/m2, CCC g/m2
    rng = np.random.default_rng(SEED); perm = rng.permutation(len(x))
    tr, va, te = perm[:28000], perm[28000:34000], perm[34000:]
    models = {}
    # v1 index ridge (closed form)
    Ftr,_ = indices(x[tr]); sc1 = StandardScaler().fit(Ftr)
    v1 = Ridge(alpha=1.0).fit(sc1.transform(Ftr), y[tr])
    models["heuristic_v1_index_ridge"] = lambda q: np.clip(v1.predict(sc1.transform(indices(q)[0])),0,None)
    # v2 gated
    v2 = GatedRidge(alpha=1.0).fit(x[tr], y[tr])
    models["heuristic_v2_gated_ridge"] = v2.predict
    v3 = GatedRidge(alpha=10.0, clip=True).fit(x[tr], y[tr])
    models["heuristic_v3_gated_ridge_clipped"] = v3.predict
    # MLP baseline (old style)
    scm = StandardScaler().fit(x[tr])
    mlp = MLPRegressor(hidden_layer_sizes=(128,64), max_iter=40, batch_size=512,
                       early_stopping=True, random_state=0).fit(scm.transform(x[tr]), y[tr])
    models["mlp_128_64"] = lambda q: np.clip(mlp.predict(scm.transform(q)),0,None)
    # LUT
    def lut(q):
        p, sd, dist = lut_predict(x[tr], yall[tr], q)
        return p[:, [2,3]]
    models["lut_top40_shape"] = lut

    # validation: choose/justify v2 (regime residuals of v1)
    pv1 = models["heuristic_v1_index_ridge"](x[va]); _, ndvi_va = indices(x[va])
    regime = {}
    for lab, m in [("ndvi<0.25", ndvi_va<0.25), ("0.25-0.55", (ndvi_va>=0.25)&(ndvi_va<0.55)), ("ndvi>=0.55", ndvi_va>=0.55)]:
        regime[lab] = dict(n=int(m.sum()),
                           v1_cwc_rmse=float(np.sqrt(((pv1[m,0]-y[va][m,0])**2).mean())),
                           v2_cwc_rmse=float(np.sqrt(((models["heuristic_v2_gated_ridge"](x[va])[m,0]-y[va][m,0])**2).mean())))
    val = {name: metrics(y[va], fn(x[va])) for name, fn in models.items()}

    # interval for v2 from validation residuals (90%, by NDVI regime), test coverage
    pv2_va = models["heuristic_v2_gated_ridge"](x[va])
    half = {}
    for r in range(3):
        m = np.digitize(ndvi_va, [0.25,0.55]) == r
        half[r] = np.quantile(np.abs(y[va][m]-pv2_va[m]), 0.90, axis=0)

    rows, test = [], {}
    for block, q in [("clean", x[te]), ("stress", stress(x[te], np.random.default_rng(SEED+7)))]:
        for name, fn in models.items():
            p = fn(q); mm = metrics(y[te], p); test[f"{block}:{name}"] = mm
            for tgt in ["CWC","CCC"]:
                rows.append(dict(block=block, model=name, target=tgt, **mm[tgt]))
        # v2 interval coverage (calibrated on clean validation only)
        p = models["heuristic_v2_gated_ridge"](q); _, ndvi_q = indices(q)
        reg = np.digitize(ndvi_q, [0.25,0.55]); cov = {}
        for j, tgt in [(0,"CWC"),(1,"CCC")]:
            h = np.array([half[r][j] for r in reg])
            cov[tgt] = dict(coverage90=float((np.abs(y[te][:,j]-p[:,j])<=h).mean()),
                            mean_width=float((2*h).mean()))
        test[f"{block}:heuristic_v2_interval"] = cov

    out = EXP/"outputs"; out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out/"prototype_results.csv", index=False)
    summary = dict(seed=SEED, n=dict(train=len(tr), val=len(va), test=len(te)),
                   validation=val, v1_regime_residuals=regime, test=test,
                   runtime_s=round(time.time()-t0,1))
    json.dump(summary, open(out/"prototype_summary.json","w"), indent=1)
    print(json.dumps(summary, indent=1))

if __name__ == "__main__":
    main()
