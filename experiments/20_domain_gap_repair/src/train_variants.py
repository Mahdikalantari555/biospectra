#!/usr/bin/env python3
"""Exp20 training variants. Same estimator (LUT_top40), different training
distributions / observation models. All choices are physics-motivated and
fixed before looking at final metrics; every arm is reported."""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
HOME=Path.home(); REPO=HOME/"workspace/RS/Thesis/biospectra"
EXP=REPO/"experiments/20_domain_gap_repair"; OUT=EXP/"outputs"
sys.path.insert(0,str(REPO/"experiments/19_prior_constrained_inversion/src"))
sys.path.insert(0,str(REPO/"experiments/17_target_feasibility_and_screening/src"))
sys.path.insert(0,str(EXP/"src"))
from common import DEFAULT_SRF_DIR, WAVELENGTH_NM, ident
from priors import sample_prior
from common20 import BANDS, load_real, lut_predict, evaluate

SEED=20261227; N=40000; SIGMA=0.003
_SRF=None
def _init():
    global _SRF; _SRF=ident.load_srf(DEFAULT_SRF_DIR/"srf_v5_s2a_msi.csv")
def _chunk(recs):
    specs=np.array([ident.run_prosail_d_spectrum(r,geometry={k:r[k] for k in ("tts","tto","psi")}) for r in recs])
    return ident.convolve_spectra(WAVELENGTH_NM,specs,_SRF)
def simulate(df,pool):
    recs=df.to_dict("records"); chunks=[recs[i:i+250] for i in range(0,len(recs),250)]
    return np.vstack(pool.map(_chunk,chunks))
def targets(df):
    return np.column_stack([df.Cw,df.Cab,10*df.Cw*df.LAI,0.01*df.Cab*df.LAI,df.LAI])
def tn(rng,mu,sd,lo,hi,n):
    return stats.truncnorm.rvs((lo-mu)/sd,(hi-mu)/sd,loc=mu,scale=sd,size=n,random_state=rng)

def sample_v2(n,rng,flat_targets=True,sl2p_like=False):
    """Sugarcane prior v2: flat free targets, wider Cm/Cw, small hspot,
    erectophile lidfa, local soil, real-scene geometry distribution."""
    df=sample_prior(n,rng)
    if flat_targets:
        df["Cw"]=rng.uniform(0.004,0.035,n)
        df["Cab"]=rng.uniform(10,90,n)
        df["Car"]=np.clip(df.Cab/tn(rng,5.2,1.6,2.8,10,n),1,25)
    df["Cm"]=tn(rng,0.008,0.004,0.002,0.025,n)
    df["hspot"]=rng.uniform(0.01,0.10,n)
    df["lidfa"]=tn(rng,65,8,45,82,n)
    # real geometry: sun zenith from MTL range approx 26-57, azimuth 130-160,
    # view zenith small; psi = relative azimuth approx 120-170
    df["tts"]=rng.uniform(26,57,n); df["tto"]=rng.uniform(0,8,n); df["psi"]=rng.uniform(115,170,n)
    if sl2p_like:
        # SL2P training prior approximation (ATBD): LAI lognormal-ish mode 2,
        # Cab>=20 mode45, Cw tied to Cm (rel water 0.75), ALA~60, hspot big
        df["LAI"]=np.clip(rng.lognormal(np.log(2.0)+0.55,0.85,n),0.05,10)
        df["Cab"]=tn(rng,45,22,20,90,n); df["Car"]=np.clip(df.Cab/5.2,1,25)
        df["Cm"]=tn(rng,0.005,0.0025,0.003,0.011,n)
        rel=tn(rng,0.75,0.05,0.60,0.85,n); df["Cw"]=df.Cm*rel/(1-rel)
        df["lidfa"]=tn(rng,60,10,30,80,n); df["hspot"]=rng.uniform(0.1,0.5,n)
        df["N"]=tn(rng,1.5,0.15,1.2,1.8,n)
    return df

def domain_randomize(x,df,rng,soil_spectra):
    """Observation model: subpixel bare-soil mixing, shadow scaling, haze.
    Target stays the canopy target of the vegetated part; mixed spectra are
    labelled with area-weighted canopy water/chlorophyll (soil part = 0)."""
    n=len(x); x=x.copy(); y=targets(df)
    f=rng.beta(1.2,3.0,n)[:,None]          # bare-soil fraction, mean ~0.29
    soil=soil_spectra[rng.integers(0,len(soil_spectra),n)]
    x=(1-f)*x+f*soil
    y[:,2]*=(1-f[:,0]); y[:,3]*=(1-f[:,0]); y[:,4]*=(1-f[:,0])
    sh=rng.uniform(0.85,1.0,n)[:,None]; x=x*sh
    haze=rng.uniform(0,0.02,n)[:,None]*np.array([1,.85,.7,.55,.45,.4,.35,.33,.15,.12])[None,:]
    x=x+haze
    return x,y

def main():
    t0=time.time(); rng=np.random.default_rng(SEED)
    m=load_real(); X=m[BANDS].to_numpy(float)
    bare=m[m.ndvi<0.12][BANDS].to_numpy(float)
    print("bare soil spectra",bare.shape,flush=True)
    arms={}
    with Pool(4,initializer=_init) as pool:
        df_v2=sample_v2(N,np.random.default_rng(SEED+1))
        x_v2=simulate(df_v2,pool); y_v2=targets(df_v2)
        arms["v2_flat"]=(x_v2,y_v2,df_v2)
        df_sl=sample_v2(N,np.random.default_rng(SEED+2),sl2p_like=True)
        x_sl=simulate(df_sl,pool); arms["sl2p_prior"]=(x_sl,targets(df_sl),df_sl)
        x_dr,y_dr=domain_randomize(x_v2.copy(),df_v2,np.random.default_rng(SEED+3),bare)
        arms["v2_domainrand"]=(x_dr,y_dr,df_v2)
        # synthetic truth sets
        truths={}
        df_t=sample_v2(2000,np.random.default_rng(SEED+10)); truths["truth_v2"]=(simulate(df_t,pool),targets(df_t))
        df_t2=sample_prior(2000,np.random.default_rng(SEED+11)); truths["truth_prior19"]=(simulate(df_t2,pool),targets(df_t2))
        x_mix,y_mix=domain_randomize(truths["truth_v2"][0].copy(),df_t,np.random.default_rng(SEED+12),bare)
        truths["truth_mixed"]=(x_mix,y_mix)
    rows=[]; synth=[]
    for name,(x,y,df) in arms.items():
        xn=x+rng.normal(0,SIGMA,x.shape)
        np.savez_compressed(OUT/f"lut_{name}.npz",x=xn,y=y,cols=np.array(["Cw","Cab","CWC_green","CCC","LAI"]),bands=np.array(BANDS))
        for mode in ["std","raw","sub3-4-5-6-7-8-9","sub1-2-3-4-5-7-8-9","shape"]:
            p,sd,dist,_,_=lut_predict(xn,y,X,mode)
            r=evaluate(m,p,dist); r.update(arm=name,mode=mode); rows.append(r)
            print(name,mode,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
            for tname,(xt,yt) in truths.items():
                pt,sdt,dt,_,_=lut_predict(xn,y,xt+rng.normal(0,SIGMA,xt.shape),mode)
                for j,tgt in [(2,"CWC"),(3,"CCC"),(4,"LAI")]:
                    err=pt[:,j]-yt[:,j]
                    synth.append(dict(arm=name,mode=mode,truth=tname,target=tgt,
                        rmse=float(np.sqrt((err**2).mean())),bias=float(err.mean()),
                        r2=float(1-(err**2).sum()/((yt[:,j]-yt[:,j].mean())**2).sum()),
                        spearman=float(pd.Series(yt[:,j]).corr(pd.Series(pt[:,j]),method="spearman"))))
    pd.DataFrame(rows).to_csv(OUT/"variant_training.csv",index=False)
    pd.DataFrame(synth).to_csv(OUT/"variant_synthetic.csv",index=False)
    print("done",round(time.time()-t0,1))
if __name__=="__main__": main()
