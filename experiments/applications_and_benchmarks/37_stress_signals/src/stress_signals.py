"""Exp37: stress-signal methods, Landsat 8/9 unified + thermal.
Reuses thesis_implementation detection methods (robust_zscore,
isolation_forest_scores, causal_temporal_deviation_scores) and Exp36
paired synthetic + farm extraction design. Validation = synthetic
injection on real farm series; no ground truth, no cause claim."""
import importlib.util, json, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import nnls
from scipy.spatial import cKDTree
from sklearn.metrics import roc_auc_score

HOME = Path.home(); REPO = HOME/"workspace/RS/Thesis/biospectra"
EXP = REPO/"experiments/applications_and_benchmarks/37_stress_signals"; OUT = EXP/"outputs"; FIG = EXP/"figures"
LANDSAT = HOME/"workspace/RS/Thesis/data/landsat-data"
SEED = 20261229

def load(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

e36 = load("e36", REPO/"experiments/applications_and_benchmarks/36_landsat_stress/src/landsat_stress.py")
ti = load("ti_methods", HOME/"workspace/RS/Thesis/thesis_implementation/cropstress_agent/backend/app/detection/methods.py")

def extract_series():
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import transform_geom
    farms = json.load(open(REPO/"data/Farms.geojson"))["features"]
    scenes = sorted(LANDSAT.glob("*/*/qa_pixel.tif"))
    cache = {}
    rows = []
    for qa_path in scenes:
        d = qa_path.parent
        with rasterio.open(qa_path) as s:
            qa, transform, crs, shape = s.read(1), s.transform, s.crs, s.shape
        key = (str(crs), shape, tuple(transform)[:6])
        if key not in cache:
            shapes = [(transform_geom("EPSG:4326", crs, f["geometry"]), i+1) for i, f in enumerate(farms)]
            cache[key] = rasterize(shapes, out_shape=shape, transform=transform)
        fid = cache[key]
        clear = ((qa >> 6) & 1) == 1  # QA_PIXEL bit6 = clear
        bands = []
        for fn in ["blue","green","red","nir08","swir16","swir22"]:
            with rasterio.open(d/f"{fn}.tif") as s:
                bands.append(0.0000275*s.read(1).astype(float)-0.2)
        with rasterio.open(d/"lwir11.tif") as s:
            lst = 0.00341802*s.read(1).astype(float)+149.0-273.15
        stack = np.dstack(bands+[lst])
        sel = clear & (fid > 0)
        ids, cnt = np.unique(fid[sel], return_counts=True)
        flat = stack[sel]; fids = fid[sel]
        order = np.argsort(fids); fids, flat = fids[order], flat[order]
        starts = np.searchsorted(fids, ids)
        for j, (fid_, c) in enumerate(zip(ids, cnt)):
            if c < 5: continue
            seg = flat[starts[j]:starts[j]+c]
            med = np.median(seg, axis=0)
            rows.append(dict(date=d.name[8:16], scene=d.name, farm=int(fid_-1), n_pix=int(c),
                             lst_c=float(med[6]), **{f"r{i}": float(med[i]) for i in range(6)}))
    return pd.DataFrame(rows)

def main():
    t0 = time.time(); OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    z = np.load(REPO/"experiments/applications_and_benchmarks/36_landsat_stress/outputs/paired_synthetic.npz")
    x_l = np.vstack([z["x_l8"], z["x_l9"]]); y = np.vstack([z["y"], z["y"]])  # L8/L9 unified
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(x_l))
    tr, te = idx[:30000], idx[30000:]
    # recalibrate Landsat flag on synthetic test
    p_te, sd_te = e36.train_eval(x_l[tr], y[tr], x_l[te], y[te], "l", seed0=7)
    ref, ref_y = x_l[tr][::4], y[tr][::4]
    mu, sdv = ref.mean(0), ref.std(0)+1e-6
    tree = cKDTree((ref-mu)/sdv)
    dist, nn = tree.query((x_l[te]-mu)/sdv, k=40)
    spread = ref_y[nn,2].std(1); disagree = np.abs(p_te[:,0]-ref_y[nn,2].mean(1))
    A = np.column_stack([spread**2, np.maximum(dist[:,0]-0.05,0)**2, disagree**2, np.ones(len(te))])
    coef, _ = nnls(A, (p_te[:,0]-y[te,2])**2)
    rmse_hat = np.sqrt(A@coef)
    cover = float(np.mean(np.abs(p_te[:,0]-y[te,2]) <= 1.645*rmse_hat))
    print("flag coef", coef, "synthetic 90% cover", cover, "rmse", float(np.sqrt(np.mean((p_te[:,0]-y[te,2])**2))))

    cache_f = OUT/"farm_series_landsat.csv"
    fr = pd.read_csv(cache_f, dtype={"date":str}) if cache_f.exists() else extract_series()
    if "cwc" in fr.columns:
        print("cached series", len(fr))
        return finish(fr, coef, cover, t0)
    print("series rows", len(fr), "dates", fr.date.nunique(), fr.date.min(), fr.date.max())
    Xf = np.clip(fr[[f"r{i}" for i in range(6)]].to_numpy(float), 0.001, None)
    p, ens_sd = e36.train_eval(x_l, y, Xf, None, "l", seed0=99)
    dist, nn = tree.query((Xf-mu)/sdv, k=40)
    spread = ref_y[nn,2].std(1); disagree = np.abs(p[:,0]-ref_y[nn,2].mean(1))
    A = np.column_stack([spread**2, np.maximum(dist[:,0]-0.05,0)**2, disagree**2, np.ones(len(fr))])
    fr["cwc"], fr["rmse_hat"] = p[:,0], np.sqrt(A@coef)
    fr["flag"] = np.where(fr.rmse_hat<=0.12,"good",np.where(fr.rmse_hat<=0.18,"caution","uncertain"))
    b,g,r,nir,s1,s2 = [Xf[:,i] for i in range(6)]
    fr["ndvi"]=(nir-r)/(nir+r+1e-6); fr["ndwi"]=(nir-s1)/(nir+s1+1e-6)
    fr["evi"]=2.5*(nir-r)/(nir+6*r-7.5*b+1+1e-6)
    fr["dt"]=pd.to_datetime(fr.date, format="%Y%m%d"); fr["doy"]=fr.dt.dt.dayofyear
    fr.to_csv(OUT/"farm_series_landsat.csv", index=False)
    print(fr.flag.value_counts(normalize=True).round(3).to_dict())
    return finish(fr, coef, cover, t0)

def finish(fr, coef, cover, t0):
    # matrices farm x date (median if duplicate scenes same date)
    dates = np.sort(fr.date.unique())
    def mat(col):
        piv = fr.groupby(["farm","date"])[col].median().unstack().reindex(columns=dates)
        return piv.to_numpy(float), piv.index.to_numpy()
    C,_ = mat("cwc"); L,_ = mat("lst_c"); ND,_ = mat("ndvi"); NW,_ = mat("ndwi"); EV,_ = mat("evi"); RH,_ = mat("rmse_hat")
    doy = pd.to_datetime(dates, format="%Y%m%d").dayofyear.to_numpy()
    # phenology archetype: population median by DOY bin (leave farm via population, robust)
    def archetype(M):
        # fast: 10-day DOY bins, farm's own median per bin (phenology archetype)
        bins = (doy//10)%37
        out = np.full_like(M, np.nan)
        for b in range(37):
            cols = bins==b
            if cols.any():
                out[:,cols] = np.nanmedian(M[:,cols], axis=1, keepdims=True)
        return out
    def pop_anom(M, sign=1):
        med = np.nanmedian(M,axis=0); mad = np.nanmedian(np.abs(M-med),axis=0)*1.4826+1e-6
        return sign*(M-med)/mad
    def self_dev(M, sign=-1):  # vs own archetype
        A = archetype(M); resid = sign*(M-A)
        bins=(doy//10)%37; scale=np.full(M.shape[1],np.nan)
        for b in range(37):
            cols=bins==b
            if cols.any(): scale[cols]=np.nanmedian(np.abs(resid[:,cols]-np.nanmedian(resid[:,cols])))*1.4826+1e-6
        return resid/scale[None,:]
    # CWSI-like: LST normalized by same-date population wet/dry edges per NDVI bin approx: global percentiles
    lo = np.nanpercentile(L,5,axis=0); hi = np.nanpercentile(L,95,axis=0)
    cwsi = np.clip((L-lo)/(hi-lo+1e-6),0,1.5)

    def scores(C,L,ND,NW,EV,cwsi,RH):
        s = {}
        s["cwc_drop_unc"] = self_dev(C,-1)/(1+RH/0.12)
        s["lst_pop"] = pop_anom(L,1)
        s["combined"] = 0.5*np.nan_to_num(s["cwc_drop_unc"])+0.5*np.nan_to_num(s["lst_pop"])
        s["ndvi_dev"] = self_dev(ND,-1); s["ndwi_dev"] = self_dev(NW,-1); s["evi_dev"] = self_dev(EV,-1)
        s["cwsi_like"] = pop_anom(cwsi,1)
        def temporal(M, sign):
            prev = np.full_like(M, np.nan)
            for k in (1,2,3):
                prev[:,k:] = np.nanmedian(np.dstack([M[:,:-k]]+[np.full_like(M[:,:-k],np.nan)]*0),axis=2) if False else prev[:,k:]
            # rolling median of previous 3 observations
            stack = np.dstack([np.roll(M,k,axis=1) for k in (1,2,3)])
            stack[:,:3,:] = np.nan
            base_m = np.nanmedian(stack,axis=2)
            resid = sign*(M-base_m)
            scale = np.nanmedian(np.abs(resid-np.nanmedian(resid)))*1.4826+1e-6
            return resid/scale
        s["cwc_temporal"] = temporal(C,-1)/(1+RH/0.12)
        s["lst_temporal"] = temporal(L,1)
        s["combined_temporal"] = 0.5*np.nan_to_num(s["cwc_temporal"])+0.5*np.nan_to_num(s["lst_temporal"])
        s["zscore_ti"] = np.array([ti.robust_zscore(np.column_stack([C[:,j],L[:,j],ND[:,j]])) for j in range(C.shape[1])]).T
        # causal temporal deviation from thesis_implementation on CWC series
        try:
            s["causal_ti"] = ti.causal_temporal_deviation_scores(-C.T)[0].T
        except Exception as e:
            print("causal_ti failed", e); s["causal_ti"] = self_dev(C,-1)
        return s
    base = scores(C,L,ND,NW,EV,cwsi,RH)
    # isolation forest on per-obs features (thesis_implementation)
    feats = np.column_stack([C.ravel(),L.ravel(),ND.ravel(),NW.ravel()])
    ok = np.isfinite(feats).all(1)
    iso = np.full(len(feats), np.nan); sub=np.where(ok)[0][::5]; iso[sub] = ti.isolation_forest_scores(feats[sub], seed=42)
    base["isolation_ti"] = iso.reshape(C.shape)

    # synthetic injection: growing season, 2 consecutive obs
    rng = np.random.default_rng(SEED+5)
    cand = np.argwhere(np.isfinite(C) & (doy[None,:]>=120) & (doy[None,:]<=300) & (C>0.35))
    cand = cand[(cand[:,1] < C.shape[1]-1)]
    sel = cand[rng.choice(len(cand), size=min(800,len(cand)), replace=False)]
    Ci,L_i,NDi,NWi,EVi = [M.copy() for M in (C,L,ND,NW,EV)]
    for i,j in sel:
        for k in (j,j+1):
            Ci[i,k]-=0.25; L_i[i,k]+=3.0; NDi[i,k]-=0.15; NWi[i,k]-=0.12; EVi[i,k]-=0.10
    lo = np.nanpercentile(L_i,5,axis=0); hi = np.nanpercentile(L_i,95,axis=0)
    cwsi_i = np.clip((L_i-lo)/(hi-lo+1e-6),0,1.5)
    inj = scores(Ci,L_i,NDi,NWi,EVi,cwsi_i,RH)
    feats = np.column_stack([Ci.ravel(),L_i.ravel(),NDi.ravel(),NWi.ravel()])
    ok = np.isfinite(feats).all(1); iso = np.full(len(feats),np.nan)
    sub=np.where(ok)[0][::5]; iso[sub] = ti.isolation_forest_scores(feats[sub], seed=42); inj["isolation_ti"]=iso.reshape(C.shape)

    rows=[]
    for name in base:
        b, s = base[name], inj[name]
        pos = np.array([s[i,j] for i,j in sel]); pos2 = np.array([s[i,j+1] for i,j in sel])
        neg_mask = np.isfinite(b) & (doy[None,:]>=120) & (doy[None,:]<=300); neg = b[neg_mask]
        thr = np.nanpercentile(neg, 95)
        y_true = np.r_[np.ones(len(pos)), np.zeros(len(neg))]
        y_score = np.r_[pos, neg]; m=np.isfinite(y_score)
        auc = roc_auc_score(y_true[m], y_score[m]) if m.sum()>10 else np.nan
        rows.append(dict(method=name, auc=float(auc), detect_obs1=float(np.nanmean(pos>thr)),
                         detect_obs2=float(np.nanmean(pos2>thr)), thr95=float(thr)))
        print(rows[-1])
    res = pd.DataFrame(rows).sort_values("auc",ascending=False)
    res.to_csv(OUT/"method_ranking.csv", index=False)
    summary = dict(seed=SEED, runtime_s=round(time.time()-t0,1), n_rows=len(fr),
                   n_dates=int(fr.date.nunique()), date_range=[str(fr.date.min()),str(fr.date.max())],
                   flag_coef=coef.tolist(), flag_synth_cover90=cover,
                   flag_shares=fr.flag.value_counts(normalize=True).round(4).to_dict(),
                   ranking=res.round(4).to_dict("records"),
                   reuse="thesis_implementation detection/methods.py: robust_zscore, isolation_forest_scores, causal_temporal_deviation_scores",
                   note="Injection validation on real series; output=visit priority, not cause.")
    json.dump(summary, open(OUT/"summary.json","w"), indent=1, ensure_ascii=False)
    make_fig(res)
    print("done", summary["runtime_s"])


def make_fig(res):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fonts = HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf","Vazirmatn-Bold.ttf"]:
        if (fonts/f).exists(): font_manager.fontManager.addfont(str(fonts/f))
    plt.rcParams["font.family"]="Vazirmatn"
    labels = {"cwc_drop_unc":"افت آب کانوپی وزن‌دار با عدم‌قطعیت","lst_pop":"ناهنجاری دمای سطح",
      "combined":"ترکیب آب کانوپی و دما","ndvi_dev":"انحراف NDVI","ndwi_dev":"انحراف NDWI",
      "evi_dev":"انحراف EVI","cwsi_like":"شاخص حرارتی شبیه CWSI","zscore_ti":"امتیاز z مقاوم",
      "causal_ti":"انحراف زمانی علّی","isolation_ti":"جنگل ایزوله","cwc_temporal":"افت زمانی آب کانوپی","lst_temporal":"خیز زمانی دمای سطح","combined_temporal":"ترکیب زمانی آب و دما"}
    r = res.iloc[::-1]
    fig, ax = plt.subplots(figsize=(10,5.5))
    ax.barh([labels.get(m,m) for m in r.method], r.auc, color="#2e7d6b")
    for i,v in enumerate(r.auc): ax.text(v+0.005,i,f"{v:.3f}",va="center")
    ax.set_xlim(0.4,1.02); ax.set_xlabel("AUC تزریق مصنوعی تنش (بیشتر = بهتر)")
    ax.set_title("رتبه‌بندی روش‌های کشف سیگنال تنش — لندست یکپارچه با باند حرارتی")
    ax.grid(axis="x",alpha=.3); fig.tight_layout()
    fig.savefig(FIG/"fig1-fa-stress-methods.png", dpi=200)

if __name__=="__main__":
    main()
