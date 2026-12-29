#!/usr/bin/env python3
"""Val-selected variant: spectra+indices MLP ensemble (best ablation on
validation). Same split/final protocol as mlp_hybrid.py; appends rows to
outputs/*.csv. Selection was on validation, test evaluated once here."""
import importlib.util, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
EXP = Path.home()/"workspace/RS/Thesis/biospectra/experiments/22_mlp_hybrid"
EXP20 = Path.home()/"workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
spec = importlib.util.spec_from_file_location("mh", EXP/"src/mlp_hybrid.py")
mh = importlib.util.module_from_spec(spec); spec.loader.exec_module(mh)
sys.path.insert(0, str(EXP20/"src"))
from common20 import BANDS, load_real
z = np.load(EXP20/"outputs/lut_final_mix.npz"); x, y = z["x"], z["y"]; Y = y[:,2:5]
rng = np.random.default_rng(mh.SEED); idx = rng.permutation(len(x))
tr, va, te = idx[:28000], idx[28000:34000], idx[34000:]
fin = np.r_[tr, va]
cfg = dict(hidden=(192,96), alpha=0.03, lr=0.001)
m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
stress = mh.stress_spectra(x[te], np.random.default_rng(mh.SEED+2))
queries = {"test": x[te], "real": X_real, **{f"stress_{k}": v for k,v in stress.items()}}
# spectra+indices needs no LUT features
Xtr = mh.build_features(x[fin], None, "spectra_idx")
Xq = [mh.build_features(queries[k], None, "spectra_idx") for k in queries]
members = {k: [] for k in queries}; infos=[]
for s in range(6):
    preds, info = mh.fit_predict_mlp(cfg, 300+s, Xtr, Y[fin], Xq); infos.append(info)
    for k,p in zip(queries,preds): members[k].append(p)
    print("seed",s,info,flush=True)
ens = {k: np.stack(v) for k,v in members.items()}
pred = {k: v.mean(0) for k,v in ens.items()}
# interval calibration: reuse hybrid calib coefficients (conservative, documented)
calib = json.load(open(EXP/"outputs/summary.json"))["calib"]
rows=[]
for qname in ["test"]+[f"stress_{k}" for k in stress]:
    mm = mh.metrics(pred[qname], Y[te]); row=dict(model="mlp_spectra_idx_ens",condition=qname.replace("stress_",""))
    for t in mh.TARGETS:
        for k2,v in mm[t].items(): row[f"{t}_{k2}"]=v
    mean, sd = ens[qname].mean(0), ens[qname].std(0)
    for j,t in enumerate(mh.TARGETS):
        sig=np.sqrt(calib[t]["a"]*sd[:,j]**2+calib[t]["b"])
        lo=np.maximum(mean[:,j]-calib[t]["k90"]*sig,0); hi=mean[:,j]+calib[t]["k90"]*sig
        row[f"{t}_cov90"]=float(np.mean((Y[te,j]>=lo)&(Y[te,j]<=hi)))
        row[f"{t}_width"]=float(np.median(hi-lo))
    rows.append(row)
syn=pd.read_csv(EXP/"outputs/synthetic_metrics.csv")
syn=pd.concat([syn[syn.model!="mlp_spectra_idx_ens"],pd.DataFrame(rows)],ignore_index=True)
syn.to_csv(EXP/"outputs/synthetic_metrics.csv",index=False)
syn[syn.condition!="test"].groupby("model").mean(numeric_only=True).to_csv(EXP/"outputs/synthetic_stress_pooled.csv")
r=mh.real_metrics(m_real,pred["real"]); r["model"]="mlp_spectra_idx_ens"
mean,sd=ens["real"].mean(0),ens["real"].std(0)
sig=np.sqrt(calib["cwc"]["a"]*sd[:,0]**2+calib["cwc"]["b"])
r["flag_good"]=float(np.mean(sig<=.12));r["flag_caution"]=float(np.mean((sig>.12)&(sig<=.18)));r["flag_uncertain"]=float(np.mean(sig>.18))
r["interval_width_med"]=float(np.median(2*calib["cwc"]["k90"]*sig))
dust=(m_real.date=="2020-09-02").to_numpy();r["dust_flag_uncertain"]=float(np.mean(sig[dust]>.18))
real=pd.read_csv(EXP/"outputs/real_metrics.csv")
real=pd.concat([real[real.model!="mlp_spectra_idx_ens"],pd.DataFrame([r])],ignore_index=True)
real.to_csv(EXP/"outputs/real_metrics.csv",index=False)
reg=pd.read_csv(EXP/"outputs/real_regional_cwc.csv",index_col=0)
reg["mlp_spectra_idx_ens"]=pd.Series(pred["real"][:,0]).groupby(m_real["date"].to_numpy()).mean().to_numpy()
reg.to_csv(EXP/"outputs/real_regional_cwc.csv")
print(json.dumps(r,indent=1));print(pd.DataFrame(rows)[["condition","cwc_rmse","ccc_rmse","cwc_cov90"]].round(4).to_string(index=False))
print("infos",infos)
