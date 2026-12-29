#!/usr/bin/env python3
"""Exp26: closed-loop physics-guided prototype + CPU feasibility.

Encoder spectrum -> bounded physical state; CWC/CCC derived analytically;
differentiable surrogate state+geometry -> spectrum; losses: synthetic
supervision + derived targets + reconstruction + weak prior + self-supervised
reconstruction on unlabeled real farm spectra (dust downweighted), synthetic
anchor in every batch. NumPy manual backprop (no torch/jax in priors-env).
Synthetic only for accuracy; real protocol is comparison-only, SL2P not truth.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME/"workspace/RS/Thesis/biospectra"
EXP = REPO/"experiments/26_closed_loop"; EXP20 = REPO/"experiments/20_domain_gap_repair"
EXP22 = REPO/"experiments/22_mlp_hybrid"; EXP25 = REPO/"experiments/25_pgml"
spec = importlib.util.spec_from_file_location("mh", EXP22/"src/mlp_hybrid.py")
mh = importlib.util.module_from_spec(spec); spec.loader.exec_module(mh)
sys.path.insert(0, str(EXP20/"src"))
from common20 import BANDS, load_real
SEED = 20261230
# bounded physical params: name, lo, hi
PARAMS = [("Cw", .003, .040), ("Cab", 5., 95.), ("LAI", .05, 7.),
          ("Cbrown", 0., .65), ("Cm", .002, .020), ("N", 1.2, 2.8),
          ("lidfa", 35., 75.), ("rsoil", .25, 1.15)]
LO = np.array([p[1] for p in PARAMS]); HI = np.array([p[2] for p in PARAMS])


class MLP:
    def __init__(self, dims, rng):
        self.W = [rng.normal(0, np.sqrt(2/dims[i]), (dims[i], dims[i+1]))
                  for i in range(len(dims)-1)]
        self.b = [np.zeros(dims[i+1]) for i in range(len(dims)-1)]
        self.mW = [np.zeros_like(w) for w in self.W]; self.vW = [np.zeros_like(w) for w in self.W]
        self.mb = [np.zeros_like(b) for b in self.b]; self.vb = [np.zeros_like(b) for b in self.b]
        self.t = 0
    @property
    def npar(self): return sum(w.size+b.size for w, b in zip(self.W, self.b))
    def forward(self, x):
        self.a = [x]; h = x
        for i, (w, b) in enumerate(zip(self.W, self.b)):
            z = h@w+b
            h = np.maximum(z, 0) if i < len(self.W)-1 else z
            self.a.append(h)
        return h
    def backward(self, dout):
        gW, gb, d = [None]*len(self.W), [None]*len(self.b), dout
        for i in reversed(range(len(self.W))):
            gW[i] = self.a[i].T@d; gb[i] = d.sum(0)
            d = d@self.W[i].T
            if i > 0: d = d*(self.a[i] > 0)
        return d, gW, gb
    def step(self, gW, gb, lr=1e-3, wd=1e-4):
        self.t += 1
        for i in range(len(self.W)):
            for P, G, M, V in [(self.W, gW, self.mW, self.vW), (self.b, gb, self.mb, self.vb)]:
                g = G[i] + (wd*P[i] if P is self.W else 0)
                M[i] = .9*M[i]+.1*g; V[i] = .999*V[i]+.001*g*g
                P[i] -= lr*(M[i]/(1-.9**self.t))/(np.sqrt(V[i]/(1-.999**self.t))+1e-8)


def sigmoid(z): return 1/(1+np.exp(-np.clip(z, -30, 30)))
def raw_to_state(raw):
    """raw (n,11) -> params (n,8), fractions (n,3) green/soil/residue."""
    par = LO + (HI-LO)*sigmoid(raw[:, :8])
    e = np.exp(raw[:, 8:]-raw[:, 8:].max(1, keepdims=True)); fr = e/e.sum(1, keepdims=True)
    return par, fr
def derived(par, fr):
    cwc = 10*par[:, 0]*par[:, 2]*fr[:, 0]; ccc = .01*par[:, 1]*par[:, 2]*fr[:, 0]
    lai = par[:, 2]*fr[:, 0]
    return np.column_stack([cwc, ccc, lai])


class ClosedLoop:
    def __init__(self, state_mu, state_sd, x_mu, x_sd, rng):
        self.smu, self.ssd, self.xmu, self.xsd = state_mu, state_sd, x_mu, x_sd
        self.enc = MLP([18, 128, 64, 11], rng)
        self.sur = MLP([13, 128, 128, 10], rng)
    def sur_input(self, par, fr, geom):
        st = np.column_stack([par, fr[:, 1], fr[:, 2], geom])
        return (st-self.smu)/self.ssd
    def encode(self, spec_in):
        raw = self.enc.forward(spec_in)
        return raw, *raw_to_state(raw)
    def reconstruct(self, par, fr, geom):
        return self.sur.forward(self.sur_input(par, fr, geom))*self.xsd+self.xmu


def enc_input(x): return np.column_stack([x*5, mh.indices(x)])
def true_state(p):
    par = p[[q[0] for q in PARAMS]].to_numpy(float)
    fr = np.column_stack([p.f_green, p.f_soil, p.f_trash+p.f_stem])
    geom = p[["tts", "tto", "psi"]].to_numpy(float)
    return par, fr, geom


def train_surrogate(model, X, par, fr, geom, tr, va, epochs=35, bs=1024, lr=3e-3):
    rng = np.random.default_rng(SEED+1); hist = []
    S = model.sur_input(par, fr, geom); T = (X-model.xmu)/model.xsd
    for ep in range(epochs):
        t0 = time.time(); idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i+bs]; pred = model.sur.forward(S[j])
            d = 2*(pred-T[j])/len(j)/10
            _, gW, gb = model.sur.backward(d); model.sur.step(gW, gb, lr)
        if ep % 10 == 9 or ep == 0:
            pv = model.sur.forward(S[va])*model.xsd+model.xmu
            hist.append(dict(epoch=ep+1, val_spec_rmse=float(np.sqrt(((pv-X[va])**2).mean())),
                             epoch_s=time.time()-t0))
    return hist


def encoder_batch_grad(model, xb, geom, par_t, fr_t, y_t, w_recon, w_prior,
                       sample_w=None):
    """One synthetic (supervised) or real (par_t=None) batch; returns grads, losses."""
    n = len(xb); raw, par, fr = model.encode(enc_input(xb))
    gpar = np.zeros_like(par); gfr = np.zeros_like(fr); losses = {}
    der = derived(par, fr)
    if par_t is not None:
        # supervised state (normalized) + derived targets
        scale = (HI-LO)/4
        dpar = (par-par_t)/scale; gpar += 2*dpar/n/8/scale
        dfr = fr-fr_t; gfr += 2*dfr/n/3
        losses["sup"] = float((dpar**2).mean()+(dfr**2).mean())
        tgt = y_t[:, :2]; sc = np.array([.3, .6]); dd = (der[:, :2]-tgt)/sc
        gder = np.zeros_like(der); gder[:, :2] = 2*dd/n/2/sc
        losses["der"] = float((dd**2).mean())
        gpar[:, 0] += gder[:, 0]*10*par[:, 2]*fr[:, 0]
        gpar[:, 1] += gder[:, 1]*.01*par[:, 2]*fr[:, 0]
        gpar[:, 2] += (gder[:, 0]*10*par[:, 0]+gder[:, 1]*.01*par[:, 1])*fr[:, 0]
        gfr[:, 0] += (gder[:, 0]*10*par[:, 0]*par[:, 2]+gder[:, 1]*.01*par[:, 1]*par[:, 2])
    if w_recon > 0:
        rec = model.reconstruct(par, fr, geom)
        w = np.ones(n) if sample_w is None else sample_w
        drec = (rec-xb)/.02
        losses["recon"] = float((w[:, None]*drec**2).mean())
        dout = w_recon*2*w[:, None]*drec/n/10/.02*model.xsd
        d_in, _, _ = model.sur.backward(dout)   # surrogate frozen
        dst = d_in/model.ssd
        gpar += dst[:, :8]; gfr[:, 1] += dst[:, 8]; gfr[:, 2] += dst[:, 9]
    if w_prior > 0:  # weak prior: nuisance params toward train means (smu)
        mu = model.smu[:8]; sd = model.ssd[:8]
        idxs = [3, 4, 5, 6, 7]
        dp = (par[:, idxs]-mu[idxs])/sd[idxs]
        losses["prior"] = float((dp**2).mean())
        gpar[:, idxs] += w_prior*2*dp/n/len(idxs)/sd[idxs]
    # through bounds + softmax
    s = sigmoid(raw[:, :8]); graw = np.empty_like(raw)
    graw[:, :8] = gpar*(HI-LO)*s*(1-s)
    graw[:, 8:] = fr*(gfr-(gfr*fr).sum(1, keepdims=True))
    _, gW, gb = model.enc.backward(graw)
    return gW, gb, losses


def train_encoder(model, data, arm, epochs=30, bs=512, lr=2e-3):
    X, par, fr, geom, Y, tr, Xreal, geom_r, w_real = data
    rng = np.random.default_rng(SEED+2); epoch_s = []
    w_recon = 0.0 if arm == "constraint_only" else 0.5
    w_prior = 0.0 if arm == "closed_noprior" else 0.02
    use_real = arm in ("closed_real", "closed_noprior")
    for ep in range(epochs):
        t0 = time.time(); idx = rng.permutation(tr)
        for i in range(0, len(idx), bs):
            j = idx[i:i+bs]
            gW, gb, _ = encoder_batch_grad(model, X[j], geom[j], par[j], fr[j], Y[j],
                                           w_recon, w_prior)
            if use_real:
                jr = rng.integers(0, len(Xreal), bs//2)
                gWr, gbr, _ = encoder_batch_grad(model, Xreal[jr], geom_r[jr],
                                                 None, None, None, w_recon*0.2, w_prior,
                                                 sample_w=w_real[jr])
                gW = [a+b for a, b in zip(gW, gWr)]; gb = [a+b for a, b in zip(gb, gbr)]
            gn = np.sqrt(sum((g**2).sum() for g in gW+gb))
            if gn > 5.0:
                gW = [g*5.0/gn for g in gW]; gb = [g*5.0/gn for g in gb]
            model.enc.step(gW, gb, lr)
        epoch_s.append(time.time()-t0)
    return epoch_s


def predict(model, X):
    outs = []
    for i in range(0, len(X), 8192):
        _, par, fr = model.encode(enc_input(X[i:i+8192]))
        outs.append(derived(par, fr))
    return np.vstack(outs)


def main():
    t_all = time.time()
    z = np.load(EXP25/"outputs/lut_v31.npz"); X, y = z["x"], z["y"]
    p = pd.read_csv(EXP25/"outputs/lut_v31_parameters.csv")
    par, fr, geom = true_state(p); Y = y[:, 2:5]
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(X))
    te, va, tr_all = idx[:6000], idx[6000:12000], idx[12000:]
    tr = tr_all[:30000]           # prototype subset; full = 48000 train
    st = np.column_stack([par, fr[:, 1], fr[:, 2], geom])
    smu, ssd = st[tr].mean(0), st[tr].std(0)+1e-9
    xmu, xsd = X[tr].mean(0), X[tr].std(0)
    m_real = load_real(); Xreal = m_real[BANDS].to_numpy(float)
    geom_r = np.column_stack([m_real.sun_zenith.fillna(35.), np.full(len(m_real), 4.),
                              150-np.abs(m_real.sun_azimuth.fillna(150.)-150)])
    w_real = np.where(m_real.date == "2020-09-02", .1,
                      np.where(Xreal[:, 0] > .12, .3, 1.0))
    print(f"synthetic {X.shape} train-subset {len(tr)} real {Xreal.shape}", flush=True)

    base = ClosedLoop(smu, ssd, xmu, xsd, np.random.default_rng(SEED+3))
    print("params enc", base.enc.npar, "sur", base.sur.npar, flush=True)
    t0 = time.time(); hist = train_surrogate(base, X, par, fr, geom, tr_all, va)
    sur_s = time.time()-t0
    pv = base.sur.forward(base.sur_input(par[te], fr[te], geom[te]))*xsd+xmu
    sur_test = dict(spec_rmse=float(np.sqrt(((pv-X[te])**2).mean())),
                    per_band_rmse=np.sqrt(((pv-X[te])**2).mean(0)).round(4).tolist())
    print("surrogate", sur_s, hist[-1], sur_test, flush=True)
    # surrogate-only inversion check: recon error at true state vs encoder state later
    data = (X, par, fr, geom, Y, tr, Xreal, geom_r, w_real)
    stress = mh.stress_spectra(X[te], np.random.default_rng(SEED+4))
    arms = ["constraint_only", "closed_synth", "closed_real", "closed_noprior"]
    syn_rows, real_rows, timing = [], [], {}
    import copy
    for arm in arms:
        model = copy.deepcopy(base)
        model.enc = MLP([18, 128, 64, 11], np.random.default_rng(SEED+5))
        t0 = time.time(); ep_s = train_encoder(model, data, arm)
        timing[arm] = dict(train_s=time.time()-t0, epoch_s_med=float(np.median(ep_s)),
                           epochs=len(ep_s), n_train=len(tr))
        for cond, qx in [("test", X[te])]+[(k, v) for k, v in stress.items()]:
            pred = predict(model, qx); mm = mh.metrics(pred, Y[te])
            row = dict(model=arm, condition=cond)
            for t in mh.TARGETS:
                for k2, v in mm[t].items(): row[f"{t}_{k2}"] = v
            if cond == "test":
                _, pp, ff = model.encode(enc_input(qx))
                rec = model.reconstruct(pp, ff, geom[te])
                row["recon_rmse"] = float(np.sqrt(((rec-qx)**2).mean()))
                for i, (nm, _, _) in enumerate(PARAMS):
                    row[f"par_{nm}_rmse"] = float(np.sqrt(((pp[:, i]-par[te, i])**2).mean()))
                row["fsoil_rmse"] = float(np.sqrt(((ff[:, 1]-fr[te, 1])**2).mean()))
            syn_rows.append(row)
        r = mh.real_metrics(m_real, predict(model, Xreal)); r["model"] = arm
        _, pp, ff = model.encode(enc_input(Xreal))
        rec = model.reconstruct(pp, ff, geom_r)
        r["real_recon_rmse"] = float(np.sqrt(((rec-Xreal)**2).mean()))
        dust = (m_real.date == "2020-09-02").to_numpy()
        r["dust_recon_rmse"] = float(np.sqrt(((rec[dust]-Xreal[dust])**2).mean()))
        real_rows.append(r)
        print(arm, timing[arm], {k: round(v, 3) for k, v in r.items()
                                 if isinstance(v, float)}, flush=True)
    # inference timing: encoder only + encoder+surrogate, 100k spectra
    Xb = np.tile(X[te][:10000], (10, 1)); gb = np.tile(geom[te][:10000], (10, 1))
    t0 = time.time(); _ = predict(base, Xb); inf_enc = time.time()-t0
    t0 = time.time()
    for i in range(0, len(Xb), 8192):
        _, pp, ff = base.encode(enc_input(Xb[i:i+8192]))
        _ = base.reconstruct(pp, ff, gb[i:i+8192])
    inf_full = time.time()-t0
    syn = pd.DataFrame(syn_rows); real = pd.DataFrame(real_rows)
    syn.to_csv(EXP/"outputs/synthetic_metrics.csv", index=False)
    real.to_csv(EXP/"outputs/real_metrics.csv", index=False)
    summary = dict(
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, torch="absent", jax="absent",
                 note="NumPy manual backprop; 4 CPUs shared with parallel streams"),
        params=dict(encoder=base.enc.npar, surrogate=base.sur.npar),
        surrogate=dict(train_s=sur_s, epochs=35, n_train=len(tr_all),
                       epoch_s_med=float(np.median([h["epoch_s"] for h in hist])),
                       hist=hist, test=sur_test),
        timing=timing,
        inference=dict(n=100000, encoder_s=inf_enc, encoder_surrogate_s=inf_full,
                       encoder_26p8M_min=inf_enc*268/60,
                       full_26p8M_min=inf_full*268/60),
        extrapolation=dict(
            note="linear in n_train x epochs at measured epoch time; shared-CPU caveat",
            surrogate_full_60k_50ep_min=sur_s*(60000/len(tr_all))/60,
            closed_real_full_48k_min=timing["closed_real"]["train_s"]*(48000/len(tr))/60),
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        total_s=time.time()-t_all,
        note="Prototype subset 30k synthetic; synthetic accuracy only; real comparison-only.")
    json.dump(summary, open(EXP/"outputs/summary.json", "w"), indent=1)
    print(syn[syn.condition == "test"][["model", "cwc_rmse", "ccc_rmse", "recon_rmse"]].round(4).to_string(index=False))
    print(syn[syn.condition != "test"].groupby("model")[["cwc_rmse", "ccc_rmse"]].mean().round(4).to_string())
    print(json.dumps(summary["inference"], indent=1), json.dumps(summary["extrapolation"], indent=1))
    print("total", summary["total_s"], "rss_mb", summary["peak_rss_mb"])

if __name__ == "__main__":
    main()
