#!/usr/bin/env python3
"""Final Exp20 model: v2 flat-target prior + bare-soil spectral mixing
(domain randomization) + shape distance LUT_top40. Abstention v2."""
import sys, json
sys.path.insert(0,"/home/hatch/workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/src")
from common20 import *
m=load_real(); X=m[BANDS].to_numpy(float); bare=m[m.ndvi<0.12][BANDS].to_numpy(float)
z=np.load(EXP20/"outputs/lut_v2_flat.npz"); x0,y0=z["x"],z["y"]
rng=np.random.default_rng(1); n=len(x0)
f=rng.beta(1.2,3.0,n)[:,None]; soil=bare[rng.integers(0,len(bare),n)]
x=(1-f)*x0+f*soil; y=y0.copy(); y[:,2:5]*=(1-f)
np.savez_compressed(EXP20/"outputs/lut_final_mix.npz",x=x,y=y)
for mode in ["shape","raw"]:
    p,sd,dist,idx,d=lut_predict(x,y,X,mode)
    # closure: weighted neighbour spectra vs observed
    w=1/(d+1e-6); w/=w.sum(1,keepdims=True)
    recon=np.einsum("ij,ijk->ik",w,x[idx])
    resid=X-recon
    print(mode,"closure RMSE per band",dict(zip(BANDS,np.sqrt((resid**2).mean(0)).round(4))))
    print(mode,"closure bias per band",dict(zip(BANDS,resid.mean(0).round(4))))
    if mode=="shape":
        out=m[["date","farm","ndvi","cwc_sl2p","ccc_sl2p","lai_sl2p","flag1_frac"]].copy()
        out["cwc"],out["ccc"],out["lai"]=p[:,2],p[:,3],p[:,4]
        out["sd_cwc"],out["dist"],out["B2"]=sd[:,2],dist,X[:,0]
        out.to_csv(EXP20/"outputs/final_farm_date.csv",index=False)
        # abstention thresholds: synthetic self-consistency via LUT leave-in approx
        # use quantiles of dist/sd on non-dust real as operating point + B2 haze
        for name,rule in {
            "dist_q90": out.dist>out.dist.quantile(0.90),
            "sd_q90": out.sd_cwc>out.sd_cwc.quantile(0.90),
            "b2_haze": out.B2>0.08,
            "combined": (out.dist>out.dist.quantile(0.95))|(out.sd_cwc>out.sd_cwc.quantile(0.90))|(out.B2>0.08),
        }.items():
            dust=rule[out.date=="2020-09-02"].mean(); overall=rule.mean()
            kept=out[~rule]
            print(name,f"abstain overall {overall:.3f} dust {dust:.3f} kept CWC {kept.cwc.mean():.3f} kept biasSL {kept.cwc_sl2p.mean()-kept.cwc.mean():+.3f}")
        print(evaluate(m,p,dist))
        for yr in ["2020","2021"]:
            mm=m[m.date.str.startswith(yr)]; pp=p[m.date.str.startswith(yr).to_numpy()]
            print(yr,{k:round(v,3) for k,v in evaluate(mm,pp).items() if isinstance(v,float)})
        reg=out.groupby("date").agg(cwc=("cwc","mean"),ccc=("ccc","mean"),lai=("lai","mean"),
            cwc_sl2p=("cwc_sl2p","mean"),ccc_sl2p=("ccc_sl2p","mean"),ndvi=("ndvi","mean")).reset_index()
        reg.to_csv(EXP20/"outputs/final_regional.csv",index=False)
