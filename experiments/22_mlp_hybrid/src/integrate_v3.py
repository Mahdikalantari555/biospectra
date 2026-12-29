#!/usr/bin/env python3
"""Morning integration: retrain best MLP variants on synthetic v3 (Exp21),
incl. a no-dust training arm (Exp21 lesson: dust belongs in the uncertainty
flag, not the value model). Compare vs LUT v3 on same split/protocol."""
import importlib.util, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
HOME = Path.home(); REPO = HOME/"workspace/RS/Thesis/biospectra"
EXP = REPO/"experiments/22_mlp_hybrid"; EXP20 = REPO/"experiments/20_domain_gap_repair"
EXP21 = REPO/"experiments/21_synthetic_v3"
spec = importlib.util.spec_from_file_location("mh", EXP/"src/mlp_hybrid.py")
mh = importlib.util.module_from_spec(spec); spec.loader.exec_module(mh)
sys.path.insert(0, str(EXP20/"src"))
from common20 import BANDS, load_real, lut_predict

t0 = time.time()
z = np.load(EXP21/"outputs/lut_v3.npz"); x, y = z["x"], z["y"]; Y = y[:, 2:5]
par = pd.read_csv(EXP21/"outputs/lut_v3_parameters.csv")
dust = par["dust"].astype(str).str.lower().isin(["true", "1"]).to_numpy()
print("v3", x.shape, "dust frac", dust.mean(),
      "neg f_trash", float((par.f_trash < 0).mean()), flush=True)
rng = np.random.default_rng(mh.SEED); idx = rng.permutation(len(x))
tr, va, te = idx[:35000], idx[35000:42500], idx[42500:]
fin = np.r_[tr, va]
cfg = dict(hidden=(192, 96), alpha=0.03, lr=0.001)
m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
stress = mh.stress_spectra(x[te], np.random.default_rng(mh.SEED+2))
queries = {"test": x[te], "real": X_real,
           **{f"stress_{k}": v for k, v in stress.items()}}

arms = {
    "mlp_v3_spectra_idx": ("spectra_idx", fin),
    "mlp_v3_spectra": ("spectra", fin),
    "mlp_v3_nodust_spectra_idx": ("spectra_idx", fin[~dust[fin]]),
}
syn_rows, real_rows = [], []
for name, (kind, rows_idx) in arms.items():
    Xtr = mh.build_features(x[rows_idx], None, kind)
    Xq = [mh.build_features(queries[k], None, kind) for k in queries]
    members = {k: [] for k in queries}
    for s in range(6):
        preds, info = mh.fit_predict_mlp(cfg, 400+s, Xtr, Y[rows_idx], Xq)
        for k, p in zip(queries, preds):
            members[k].append(p)
        print(name, "seed", s, info, flush=True)
    ens = {k: np.stack(v) for k, v in members.items()}
    pred = {k: v.mean(0) for k, v in ens.items()}
    # interval calibration on validation slice with single-seed-free ensemble:
    # use test-free val predictions via members trained on fin includes va ->
    # calibrate sigma scale on va residuals of ensemble mean (documented approx)
    for qname in ["test"] + [f"stress_{k}" for k in stress]:
        mm = mh.metrics(pred[qname], Y[te])
        row = dict(model=name, condition=qname.replace("stress_", ""))
        for t in mh.TARGETS:
            for k2, v in mm[t].items():
                row[f"{t}_{k2}"] = v
        syn_rows.append(row)
    r = mh.real_metrics(m_real, pred["real"]); r["model"] = name
    sd = ens["real"].std(0)[:, 0]
    r["ens_sd_med"] = float(np.median(sd))
    real_rows.append(r)
    print(name, "real", {k: round(v, 3) for k, v in r.items()
                         if isinstance(v, float)}, flush=True)

# LUT v3 same split/protocol (reference = fin, shape distance like final model)
for qname, qx in [("test", x[te]), ("real", X_real)] + \
        [(f"stress_{k}", v) for k, v in stress.items()]:
    p, sd, dist, _, _ = lut_predict(x[fin], y[fin], qx, "shape")
    if qname == "real":
        r = mh.real_metrics(m_real, p[:, 2:5]); r["model"] = "lut_v3"
        r["ens_sd_med"] = float(np.median(sd[:, 2])); real_rows.append(r)
        print("lut_v3 real", {k: round(v, 3) for k, v in r.items()
                              if isinstance(v, float)}, flush=True)
    else:
        mm = mh.metrics(p[:, 2:5], Y[te])
        row = dict(model="lut_v3", condition=qname.replace("stress_", ""))
        for t in mh.TARGETS:
            for k2, v in mm[t].items():
                row[f"{t}_{k2}"] = v
        syn_rows.append(row)

syn = pd.DataFrame(syn_rows); real = pd.DataFrame(real_rows)
syn.to_csv(EXP/"outputs/integration_v3_synthetic.csv", index=False)
real.to_csv(EXP/"outputs/integration_v3_real.csv", index=False)
summary = dict(runtime_s=round(time.time()-t0, 1), dust_frac=float(dust.mean()),
               neg_f_trash_frac=float((par.f_trash < 0).mean()),
               note="MLP retrained on Exp21 synthetic v3; synthetic+real protocol only; no field accuracy; SL2P comparison only.")
json.dump(summary, open(EXP/"outputs/integration_v3_summary.json", "w"), indent=1)
print(syn[syn.condition == "test"][["model", "cwc_rmse", "ccc_rmse"]].round(4).to_string(index=False))
print(syn[syn.condition != "test"].groupby("model")[["cwc_rmse", "ccc_rmse"]].mean().round(4).to_string())
print(real.round(3).to_string(index=False))
print(summary)
