#!/usr/bin/env python3
"""Exp41: synthetic v4 candidate with measured priors.

Changes vs v3.1 (observation model, geometry, fractions, levers identical):
- LAI: EcoFi sugarcane, sampled by crop age x cycle (plant/ratoon) from
  empirical quantiles in ecofi_prior_summary.json. Stage sets age range.
- Cm: EcoFi implied leaf Cm (mslv/LAI, n=326, median 0.0103 g/cm2),
  lognormal from p5/p95. Sugarcane-specific, overrides generic LMA.
- Cab/Car/Cw(EWT)/N: joint empirical tuples from LOPEX93+ANGERS leaf data,
  reflectance rows only, species-balanced weights (ANGERS is 181/276 maple
  unweighted; each species gets equal total weight, datasets equal total).
  Cab stage-scaled for phenology correlation. humaer/humtig never used.
No field-accuracy claim; SL2P comparison only; no masking.
"""
import importlib.util, json, sys, time, platform
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/applications_and_benchmarks/41_ecofi_lopex_synthetic"
OUT, FIG = EXP / "outputs", EXP / "figures"
PRIORS = HOME / "workspace/RS/Thesis/data/priors"
SEED = 20261229  # same as v3.1 for paired comparison
BANDS = ["B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12"]

def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m
    spec.loader.exec_module(m); return m

v31 = load_mod("synthetic_v31", REPO/"experiments/25_pgml/src/synthetic_v31.py")
v3 = v31.v3
sys.path.insert(0, str(REPO/"experiments/20_domain_gap_repair/src"))
from common20 import load_real  # noqa

# ---------- priors ----------
def leaf_pool():
    frames = []
    for ds in ["lopex", "angers"]:
        df = pd.read_csv(PRIORS/ds/"export.csv", low_memory=False)
        df = df[df.Measurement_type == "reflectance"]
        def col(*keys):
            for c in df.columns:
                if all(k in c.lower() for k in keys): return pd.to_numeric(df[c], errors="coerce")
            raise KeyError(keys)
        d = pd.DataFrame(dict(
            Cab=col("chlorophyll_a+b"), Car=col("carotenoid"),
            Cw=col("equivalent", "water"), N=col("structure"),
            species=df["Latin Name"].astype(str), dataset=ds))
        d = d[(d.Cab > 0) & (d.Car > 0) & (d.Cw > 0) & (d.N > 0.5)]
        # species-balanced: equal total weight per species, per dataset
        cnt = d.groupby("species")["species"].transform("count")
        d["w"] = 1.0 / cnt; d["w"] /= d["w"].sum()
        frames.append(d)
    pool = pd.concat(frames, ignore_index=True)
    pool["w"] = pool.groupby("dataset")["w"].transform(lambda s: s / s.sum()) / 2
    return pool

ECOFI = json.load(open(PRIORS/"ecofi/ecofi_prior_summary.json"))
AGE_BINS = [(0,60),(60,120),(120,180),(180,240),(240,300),(300,365),(365,730)]
STAGE_AGE = {"bare":(0,90),"emergence":(30,150),"growth":(90,270),
             "peak":(180,430),"senescence":(270,520)}
CAB_STAGE = {"bare":0.55,"emergence":0.80,"growth":1.0,"peak":1.05,"senescence":0.60}
CM_STAGE = {"bare":1.0,"emergence":0.85,"growth":1.0,"peak":1.0,"senescence":1.15}

def _quantile_sample(qdict, u):
    qs = [0.05,0.25,0.5,0.75,0.95]
    vals = [qdict[k] for k in ["p5","p25","median","p75","p95"]]
    return np.interp(u, qs, vals)

def sample_lai_ecofi(stage, flat, rng):
    n = len(stage)
    cycle = np.where(rng.random(n) < 376/(376+245), "plant", "ratoon")
    age = np.array([rng.uniform(*STAGE_AGE[s]) for s in stage])
    age[flat] = rng.uniform(0, 430, flat.sum())
    lai = np.empty(n)
    for cyc in ["plant","ratoon"]:
        table = ECOFI["lai_by_age_and_cycle"][cyc]
        for (lo,hi),key in zip(AGE_BINS, table.keys()):
            m = (cycle==cyc) & (age>=lo) & (age<hi if hi<730 else age>=lo)
            if m.any(): lai[m] = _quantile_sample(table[key], rng.random(m.sum()))
    return np.clip(lai, 0.02, 8.9), age, cycle

def apply_priors(df, rng, pool):
    df = df.copy(); n = len(df)
    stage = df.stage.to_numpy(); flat = df.flat_arm.to_numpy()
    lai, age, cycle = sample_lai_ecofi(stage, flat, rng)
    df["LAI"] = lai; df["crop_age_d"] = age; df["cycle"] = cycle
    # Cm: EcoFi implied, lognormal median .0103, sigma from p5/p95
    imp = ECOFI["implied_leaf_Cm_g_cm2_from_mslv_over_lai"]
    sigma = (np.log(imp["p95"]) - np.log(imp["p5"])) / (2*1.645)
    cm = np.exp(rng.normal(np.log(imp["median"]), sigma, n))
    cm *= np.array([CM_STAGE[s] for s in stage])
    df["Cm"] = np.clip(cm, 0.004, 0.022)
    # joint leaf tuples, species-balanced
    idx = rng.choice(len(pool), n, p=pool.w.to_numpy()/pool.w.sum())
    leaf = pool.iloc[idx].reset_index(drop=True)
    cab_scale = np.where(flat, 1.0, np.array([CAB_STAGE[s] for s in stage]))
    df["Cab"] = np.clip(leaf.Cab.to_numpy()*cab_scale, 5, 95)
    df["Car"] = np.clip(leaf.Car.to_numpy()*np.sqrt(cab_scale), 1, 25)
    cw = leaf.Cw.to_numpy().copy()
    stressed = rng.random(n) < 0.15
    cw[stressed] *= rng.uniform(0.55, 0.8, stressed.sum())
    df["Cw"] = np.clip(cw, 0.003, 0.040)
    df["N"] = leaf.N.to_numpy()
    df["leaf_dataset"] = leaf.dataset.to_numpy()
    return df

def build(n=60000):
    t0=time.time(); OUT.mkdir(parents=True,exist_ok=True); FIG.mkdir(parents=True,exist_ok=True)
    pool = leaf_pool()
    pool.to_csv(OUT/"leaf_prior_pool.csv", index=False)
    m = load_real(); X = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = v31.pools(X, m); scenes = v3.load_scenes()
    with Pool(4, initializer=v3._init) as pp:
        df = v3.sample_v3(n, np.random.default_rng(SEED+1), scenes)
        df = apply_priors(df, np.random.default_rng(SEED+21), pool)
        df = v31.apply_levers(df, v31.CHOSEN)  # N+0.35, lidfa-12, stem: unchanged
        x_pure = v3.simulate(df, pp)
        x, y, frac = v31.observe31(x_pure, df, np.random.default_rng(SEED+2),
                                   soil_pool, trash_pool, v31.CHOSEN)
    np.savez_compressed(OUT/"lut_v4.npz", x=x, y=y,
        cols=np.array(["Cw","Cab","CWC_green","CCC","LAI"]), bands=np.array(BANDS))
    par = df.copy()
    for k,v in frac.items(): par[k]=v
    par.to_csv(OUT/"lut_v4_parameters.csv", index=False)
    print("generated", x.shape, round(time.time()-t0,1),"s", flush=True)
    print(par[["LAI","Cab","Cw","Cm","N"]].describe().loc[["mean","50%"]].round(4).to_string())
    return x, y, par

# ---------- monthly realism / fig2b ----------
def monthly_stats(x_syn, par, x_v31, par31):
    real = pd.read_csv(REPO/"experiments/20_domain_gap_repair/outputs/farm_spectra.csv",
                       parse_dates=["date"])
    r_med = real.groupby("date")[BANDS].median().reset_index()
    r_med["month"] = r_med.date.dt.month
    dust = pd.Timestamp("2020-09-02")
    monthly = r_med[r_med.date!=dust].groupby(
        [r_med.date.dt.to_period("M"),"month"])[BANDS].median().reset_index()
    def syn_med(x, p):
        keep = (~p.dust & ~p.flat_arm).to_numpy()
        return {mo: np.median(x[keep & (p.month==mo).to_numpy()],0) for mo in range(1,13)}, keep
    med4,_ = syn_med(x_syn, par); med31,_ = syn_med(x_v31, par31)
    rows=[]
    for mo in range(1,13):
        sub = monthly[monthly.month==mo]
        for i,b in enumerate(BANDS):
            d4 = med4[mo][i]-sub[b].to_numpy(); d31 = med31[mo][i]-sub[b].to_numpy()
            rows.append(dict(month=mo,band=b,real_med=float(sub[b].median()),
                v4_med=float(med4[mo][i]), v31_med=float(med31[mo][i]),
                v4_bias=float(d4.mean()), v31_bias=float(d31.mean()),
                v4_rmse=float(np.sqrt((d4**2).mean())), v31_rmse=float(np.sqrt((d31**2).mean()))))
    tab=pd.DataFrame(rows); tab.to_csv(OUT/"monthly_band_comparison.csv",index=False)
    return tab, real, med4, med31

def fig2b_v4(x_syn, par, x_v31, par31):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt, matplotlib.dates as mdates
    from matplotlib import font_manager
    from matplotlib.lines import Line2D
    font = HOME/"workspace/RS/Thesis/docs/advisor-package/presentation/fonts/Vazirmatn-Regular.ttf"
    font_manager.fontManager.addfont(str(font)); plt.rcParams["font.family"]="Vazirmatn"
    tab, real, med4, med31 = monthly_stats(x_syn, par, x_v31, par31)
    WL=[490,560,665,705,740,783,842,865,1610,2190]; DUST=pd.Timestamp("2020-09-02")
    r_med=real.groupby("date")[BANDS].median(); r_q1=real.groupby("date")[BANDS].quantile(.25)
    r_q3=real.groupby("date")[BANDS].quantile(.75)
    keep=(~par.dust & ~par.flat_arm).to_numpy()
    syn_dates=[pd.Timestamp(y,mo,15) for y in (2020,2021) for mo in range(1,13)]
    fig,axes=plt.subplots(5,2,figsize=(16,13.5),sharex=True)
    for i,(ax,band,wl) in enumerate(zip(axes.ravel(),BANDS,WL)):
        s_q1=np.array([np.quantile(x_syn[keep&(par.month==d.month).to_numpy(),i],.25) for d in syn_dates])
        s_q3=np.array([np.quantile(x_syn[keep&(par.month==d.month).to_numpy(),i],.75) for d in syn_dates])
        ax.fill_between(r_med.index,r_q1[band],r_q3[band],color="#1f6fb2",alpha=.14,lw=0)
        ax.fill_between(syn_dates,s_q1,s_q3,color="#c0392b",alpha=.12,lw=0)
        ax.plot(r_med.index,r_med[band],"o-",color="#1f6fb2",lw=1.8,ms=3.5)
        ax.plot(syn_dates,[med4[d.month][i] for d in syn_dates],"s--",color="#c0392b",lw=1.8,ms=4)
        ax.plot(syn_dates,[med31[d.month][i] for d in syn_dates],":",color="#7f8c8d",lw=1.6)
        ax.axvline(DUST,color="#7d3c98",lw=1.6,ls=":")
        ax.plot([DUST],[r_med.loc[DUST,band]],"*",color="#7d3c98",ms=13,zorder=5)
        ax.axvline(pd.Timestamp("2021-01-01"),color="0.75",lw=1,ls="--",zorder=0)
        sub=tab[tab.band==band]
        rmse4=np.sqrt((sub.v4_bias**2).mean()); rmse31=np.sqrt((sub.v31_bias**2).mean())
        ax.set_title(f"{band} ({wl} nm)  RMSE ماهانه v4={rmse4:.3f} | v3.1={rmse31:.3f}",
                     loc="right",fontsize=12)
        ax.grid(alpha=.25); ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.legend(handles=[Line2D([],[],color="#1f6fb2",marker="o",label="واقعی: میانه حدود ۴۹۰ مزرعه، ۹۶ تاریخ"),
        Line2D([],[],color="#c0392b",marker="s",ls="--",label="سنتتیک v4 هم‌ماه (EcoFi + LOPEX/ANGERS)"),
        Line2D([],[],color="#7f8c8d",ls=":",label="سنتتیک v3.1 هم‌ماه"),
        Line2D([],[],color="#7d3c98",marker="*",ls=":",label="روز غبار ۲۰۲۰-۰۹-۰۲")],
        loc="upper center",bbox_to_anchor=(0.5,0.985),ncol=2,fontsize=12,frameon=False)
    fig.suptitle("سری زمانی دو ساله هر باند: واقعی در برابر سنتتیک v4",y=1.0,fontsize=17,fontweight="bold")
    fig.tight_layout(rect=[0,0,1,.94])
    fig.savefig(FIG/"fig2b-fa-band-timeseries-2yr-v4.png",dpi=160,bbox_inches="tight")
    plt.close(fig)
    return tab

# ---------- model head-to-head ----------
def evaluate_models(x, y, par):
    mp = load_mod("model_pgml", REPO/"experiments/25_pgml/src/model_pgml.py")
    from dataclasses import replace
    cfg = replace(mp.Cfg(), hidden=(192,96), alpha=0.03, lr=0.001, features="idx",
                  w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5, blend=0.25)
    x_, Y, _ = mp.load_dataset(OUT/"lut_v4.npz", OUT/"lut_v4_parameters.csv")
    rng=np.random.default_rng(mp.SEED); idx=rng.permutation(len(x_))
    n_tr,n_va=int(.70*len(x_)),int(.15*len(x_))
    tr,va,te=idx[:n_tr],idx[n_tr:n_tr+n_va],idx[n_tr+n_va:]; fin=np.r_[tr,va]
    stress_te=mp.stress_spectra(x_[te],np.random.default_rng(mp.SEED+2))
    m_real=load_real(); X_real=m_real[BANDS].to_numpy(float)
    queries={"test":x_[te],"real":X_real,**{f"stress_{k}":v for k,v in stress_te.items()}}
    members={k:[] for k in queries}
    with Pool(4, initializer=mp._worker_init,
              initargs=(x_[fin],Y[fin],x_[va],Y[va],{},None,None)) as pp:
        results=pp.map(mp._worker_member,[(cfg,500+s,queries) for s in range(8)])
    for seed,n_iter,secs,preds in results:
        for k in queries: members[k].append(preds[k])
        print("member",seed,n_iter,secs,flush=True)
    def ens(k):
        P=np.mean(members[k],0); Q=P.copy()
        Q[:,:2]=0.75*P[:,:2]+0.25*mp.structured(P)[:,:2]; return Q
    clean=mp.metrics(ens("test"),Y[te])
    sms=[mp.metrics(ens(f"stress_{k}"),Y[te]) for k in stress_te]
    stress={t:{kk:float(np.mean([s[t][kk] for s in sms])) for kk in sms[0][t]} for t in sms[0]}
    real=mp.real_metrics(m_real,ens("real"))
    # frozen D+nob11 same protocol: v4 locked test + stress + real
    inf=load_mod("frozen_inf",REPO/"experiments/robustness/35_frozen_bundle_d_nob11/src/inference.py")
    frozen=inf.load_bundle(str(REPO/"experiments/robustness/35_frozen_bundle_d_nob11/outputs/bundle"))
    def fmetrics(Xq):
        o=frozen.predict(Xq)
        P=np.column_stack([o["cwc"],o["ccc"],np.zeros(len(Xq))])
        return mp.metrics(P,Y[te]), o
    f_clean,f_out=fmetrics(x_[te])
    f_sms=[fmetrics(v)[0] for v in stress_te.values()]
    f_stress={t:{kk:float(np.mean([s[t][kk] for s in f_sms])) for kk in f_sms[0][t]} for t in f_sms[0]}
    fo=frozen.predict(X_real)
    f_real=mp.real_metrics(m_real,np.column_stack([fo["cwc"],fo["ccc"],np.zeros(len(X_real))]))
    cov=float(np.mean((Y[te,0]>=f_out["cwc_lo"])&(Y[te,0]<=f_out["cwc_hi"])))
    out=dict(v4_model=dict(clean=clean,stress=stress,real=real),
             frozen_d=dict(clean=f_clean,stress=f_stress,real=f_real,
                           cwc_coverage_on_v4_test=cov,
                           flag_shares_real=np.bincount(fo["flag"],minlength=3).tolist()))
    json.dump(out,open(OUT/"model_comparison.json","w"),indent=1,default=float)
    print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk!="real"} for k,v in out.items()},indent=1,default=float))
    print("v4 real",{k:round(v,3) for k,v in real.items()})
    print("frozen real",{k:round(v,3) for k,v in f_real.items() if isinstance(v,float)})
    return out

def main():
    t0=time.time()
    if (OUT/"lut_v4.npz").exists():
        z=np.load(OUT/"lut_v4.npz"); x,y=z["x"],z["y"]
        par=pd.read_csv(OUT/"lut_v4_parameters.csv"); print("loaded v4",x.shape)
    else:
        x,y,par=build()
    z31=np.load(REPO/"experiments/25_pgml/outputs/lut_v31.npz")
    par31=pd.read_csv(REPO/"experiments/25_pgml/outputs/lut_v31_parameters.csv")
    tab=fig2b_v4(x,par,z31["x"],par31)
    piv=tab.pivot(index="month",columns="band",values="v4_bias")
    print("monthly v4 bias\n",piv.round(3).to_string())
    for label,months in [("winter Dec-Feb",[12,1,2]),("all",list(range(1,13)))]:
        s=tab[tab.month.isin(months)]
        print(label,"RMSE v4",round(float(np.sqrt((s.v4_bias**2).mean())),4),
              "v31",round(float(np.sqrt((s.v31_bias**2).mean())),4))
    for b in ["B7","B8A"]:
        s=tab[tab.band==b]
        print(b,"monthly RMSE v4",round(float(np.sqrt((s.v4_bias**2).mean())),4),
              "v31",round(float(np.sqrt((s.v31_bias**2).mean())),4))
    res=evaluate_models(x,y,par)
    # uncertainty calibration on v4 (own ensemble, Exp25 machinery)
    unc=load_mod("uncertainty_pgml",REPO/"experiments/25_pgml/src/uncertainty_pgml.py")
    unc.run_calibrate(str(OUT/"lut_v4.npz"),out_dir=str(OUT))
    summary=dict(runtime_s=round(time.time()-t0,1),seed=SEED,
        env=dict(python=platform.python_version(),numpy=np.__version__,
                 interpreter=sys.executable))
    json.dump(summary,open(OUT/"run_summary.json","w"),indent=1)
    print("DONE",summary)

if __name__=="__main__":
    main()
