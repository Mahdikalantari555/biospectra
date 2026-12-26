import numpy as np, pandas as pd
from pathlib import Path
from scipy.spatial import cKDTree
BANDS=["B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12"]
HOME=Path.home()
EXP19=HOME/"workspace/RS/Thesis/biospectra/experiments/19_prior_constrained_inversion"
EXP20=HOME/"workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
PKG=HOME/"workspace/RS/Thesis/docs/advisor-package"

def load_real():
    spec=pd.read_csv(EXP20/"outputs/farm_spectra.csv")
    sl=pd.read_csv(PKG/"figures-sl2p/farm_date_ndvi_sl2p.csv")
    m=spec.merge(sl[["date","farm","ndvi","cwc_sl2p","ccc_sl2p","lai_sl2p","cwc_u","ccc_u","flag1_frac"]],
                 on=["date","farm"],how="inner")
    return m

def transform(xtr,xq,mode):
    if mode=="std":
        mu,sd=xtr.mean(0),xtr.std(0); return (xtr-mu)/sd,(xq-mu)/sd
    if mode=="raw": return xtr*10,xq*10
    if mode=="log": return np.log(np.clip(xtr,1e-4,None)),np.log(np.clip(xq,1e-4,None))
    if mode=="shape": return xtr/xtr.mean(1,keepdims=True),xq/xq.mean(1,keepdims=True)
    if mode.startswith("sub"):
        idx=[int(c) for c in mode[3:].split("-")]
        mu,sd=xtr[:,idx].mean(0),xtr[:,idx].std(0)
        return (xtr[:,idx]-mu)/sd,(xq[:,idx]-mu)/sd
    if mode.startswith("w"):
        w=np.array([float(c) for c in mode[1:].split("-")])
        mu,sd=xtr.mean(0),xtr.std(0)
        return (xtr-mu)/sd*np.sqrt(w),(xq-mu)/sd*np.sqrt(w)
    raise ValueError(mode)

def lut_predict(xtr,y,xq,mode="std",k=40,weight="inv"):
    A,Q=transform(xtr,xq,mode)
    tree=cKDTree(A)
    d,idx=tree.query(Q,k=k,workers=4)
    if k==1: d,idx=d[:,None],idx[:,None]
    if weight=="inv": w=1.0/(d+1e-6)
    elif weight=="inv2": w=1.0/(d**2+1e-6)
    elif weight=="gauss":
        h=np.median(d[:,-1])/2+1e-9; w=np.exp(-0.5*(d/h)**2)
    elif weight=="uniform": w=np.ones_like(d)
    w=w/w.sum(1,keepdims=True)
    yn=y[idx]
    pred=np.einsum("ij,ijk->ik",w,yn)
    var=np.einsum("ij,ijk->ik",w,(yn-pred[:,None,:])**2)
    return pred,np.sqrt(var),d[:,0],idx,d

def evaluate(m,pred,dist=None):
    d=m[["date","farm","ndvi","cwc_sl2p","ccc_sl2p","lai_sl2p"]].copy()
    d["cwc"],d["ccc"],d["lai"]=pred[:,2],pred[:,3],pred[:,4]
    if dist is not None: d["dist"]=dist
    fs=lambda c,s: d.groupby("farm")[c].mean().corr(d.groupby("farm")[s].mean(),method="spearman")
    rp=lambda c,s: d.groupby("date")[c].mean().corr(d.groupby("date")[s].mean())
    # per-date across-farm spearman median
    sp=[]
    for _,g in d.groupby("date"):
        if len(g)>50: sp.append(g.cwc.corr(g.cwc_sl2p,method="spearman"))
    dust=d[d.date=="2020-09-02"]; bare=d[d.ndvi<0.15]; dense=d[d.ndvi>0.7]
    return dict(cwc=float(d.cwc.mean()),ccc=float(d.ccc.mean()),lai=float(d.lai.mean()),
        bias_cwc=float(d.cwc_sl2p.mean()-d.cwc.mean()),bias_ccc=float(d.ccc_sl2p.mean()-d.ccc.mean()),
        rmse_sl2p_cwc=float(np.sqrt(((d.cwc-d.cwc_sl2p)**2).mean())),
        spearman_farm_cwc=float(fs("cwc","cwc_sl2p")),spearman_farm_ccc=float(fs("ccc","ccc_sl2p")),
        spearman_date_med=float(np.median(sp)),regional_pearson=float(rp("cwc","cwc_sl2p")),
        dust_cwc=float(dust.cwc.mean()),bare_cwc=float(bare.cwc.mean()),bare_ccc=float(bare.ccc.mean()),
        bare_sl2p_cwc=float(bare.cwc_sl2p.mean()),dense_cwc=float(dense.cwc.mean()),
        dense_sl2p_cwc=float(dense.cwc_sl2p.mean()),
        dist_med=float(np.median(dist)) if dist is not None else np.nan)
