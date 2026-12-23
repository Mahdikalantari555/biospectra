"""SMAPVEX16 field-grouped Sentinel-2 leaf-water index discovery."""
from __future__ import annotations
import argparse, json, math, warnings, html
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.base import clone
from sklearn.cross_decomposition import PLSRegression
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Lasso, LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR

BANDS=("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
TARGETS=("PLANT_WATER_CONTENT_AREA","pwc_area_kg_m2","pwc_area","target_pwc_area_kg_m2")
EXPOSED=("Selection-exposed exploratory evidence: the same SMAPVEX16 samples were used in Experiment 11 model/feature selection. Grouped CV does not restore an untouched test set.")
EPS=1e-8

def find_col(df, names, required=True):
    lut={str(c).strip().lower():c for c in df.columns}
    for n in names:
        if n.lower() in lut: return lut[n.lower()]
    if required: raise ValueError(f"Missing column; tried {names}; columns={list(df.columns)}")
    return None

def band_col(df,b):
    padded=f"B{int(b[1:]):02d}" if b[1:].isdigit() else b
    return find_col(df,(b,padded,f"R_{b}",f"{b}_reflectance",f"{b}_refl",f"reflectance_{b}"))

def load_data(path):
    raw=pd.read_csv(path); n0=len(raw)
    target=find_col(raw,TARGETS); date=find_col(raw,("sample_date","ground_date","measurement_date","date","date_utc","acquisition_date"))
    group=find_col(raw,("field_id","field","site","site_id","plot_id","sample_site"),False)
    crop=find_col(raw,("crop","crop_type","plant_species","species","crop_name"),False)
    sid=find_col(raw,("sample_id","site_date_id","site","site_id"),False)
    plant=find_col(raw,("plant_type","plant_typ","organ","plant_organ"),False)
    bbch=find_col(raw,("bbch","growth_stage","growthstage"),False)
    scl=find_col(raw,("scl_class","scl","scl_value"),False)
    qa=find_col(raw,("qa_valid","pixel_qa_valid","clear_pixel"),False)
    delta=find_col(raw,("delta_days","date_offset_days","abs_delta_days"),False)
    lat=find_col(raw,("latitude","lat"),False); lon=find_col(raw,("longitude","lon","long"),False)
    cols={b:band_col(raw,b) for b in BANDS}
    d=raw.copy()
    d["target_kg_m2"]=pd.to_numeric(d[target],errors="coerce")
    d["sample_date"]=pd.to_datetime(d[date],errors="coerce",utc=True).dt.date.astype("string")
    d["field_group"]=(d[group].astype("string").str.strip() if group else
                      (d[sid].astype("string").str.strip() if sid else pd.Series([f"row_{i}" for i in range(len(d))],index=d.index)))
    d["crop_group"]=(d[crop].astype("string").str.strip().fillna("unknown") if crop else "unknown")
    if plant: d=d[d[plant].astype(str).str.lower().str.strip().isin(["leaves","leaf"])].copy()
    sitecol=group or sid
    if sitecol: d=d[~d[sitecol].astype(str).str.strip().isin(["105r-4","202r-3","202r-4"])].copy()
    if bbch:
        stage=pd.to_numeric(d[bbch],errors="coerce")
        canola=d.crop_group.astype(str).str.contains("canola",case=False,na=False)
        d=d[~(canola & stage.between(60,69))].copy()
    d=d[np.isfinite(d.target_kg_m2)&(d.target_kg_m2>0)].copy()
    if delta: d=d[pd.to_numeric(d[delta],errors="coerce").abs().le(2)].copy()
    if scl: d=d[pd.to_numeric(d[scl],errors="coerce").isin([4,5])].copy()
    if qa:
        q=d[qa].astype(str).str.strip().str.lower().isin(["true","1","yes","valid","clear"])
        d=d[q].copy()
    for b,c in cols.items(): d[f"R_{b}"]=pd.to_numeric(d[c],errors="coerce")
    rc=[f"R_{b}" for b in BANDS]
    mx=float(d[rc].max().max())
    if mx>2:
        if mx<=20000: d[rc]=d[rc]/10000.
        else: raise ValueError(f"Unexpected reflectance magnitude {mx}")
    d=d.replace([np.inf,-np.inf],np.nan)
    valid=np.isfinite(d[rc].to_numpy(float)).all(axis=1)
    valid &= ((d[rc]>=-.05)&(d[rc]<=1.2)).all(axis=1)
    d=d[valid].copy()
    d=d[d.field_group.notna() & d.field_group.astype(str).str.strip().ne("") & d.sample_date.notna()].copy()
    d["sample_id"]=d[sid].astype("string") if sid else d.field_group.astype(str)+"_"+d.sample_date.astype(str)
    if lat: d["latitude"]=pd.to_numeric(d[lat],errors="coerce")
    if lon: d["longitude"]=pd.to_numeric(d[lon],errors="coerce")
    d=d.drop_duplicates(["sample_id","sample_date"]).reset_index(drop=True)
    if len(d)<12: raise ValueError(f"Only {len(d)} clean rows; need >=12")
    audit={"source":str(path),"rows_raw":n0,"rows_used":len(d),"rows_removed":n0-len(d),
      "target_column":target,"target":"SMAPVEX16 leaf PLANT_WATER_CONTENT_AREA","unit":"kg m-2",
      "not_equivalent_to":["leaf EWT","physiological RWC","total vegetation water content","automatically equivalent PROSAIL green-canopy CWC"],
      "field_column":group or sid,"n_fields":int(d.field_group.nunique()),"n_dates":int(d.sample_date.nunique()),
      "crop_counts":{str(k):int(v) for k,v in d.crop_group.value_counts().items()},
      "date_counts":{str(k):int(v) for k,v in d.sample_date.value_counts().items()},
      "prior_exposure":EXPOSED,"bands":cols,
      "optional_QA_columns":{"plant_type":bool(plant),"BBCH":bool(bbch),"SCL":bool(scl),"qa_valid":bool(qa),"date_offset":bool(delta),"coordinates":bool(lat and lon)},
      "scaling":"DN/10000 if maximum DN >2; confirm source processing baseline and offset."}
    return d,audit

def ratio(a,b):
    b=np.asarray(b,float); return np.asarray(a,float)/np.where(np.abs(b)<EPS,np.where(b<0,-EPS,EPS),b)

def features(d):
    b={k:d[f"R_{k}"].to_numpy(float) for k in BANDS}; nd=lambda x,y:ratio(x-y,x+y)
    indices=pd.DataFrame({
      "NDMI_B8A_B11":nd(b["B8A"],b["B11"]),"NDMI_B8_B11":nd(b["B8"],b["B11"]),
      "NDWI_B8A_B12":nd(b["B8A"],b["B12"]),"MSI_B11_B8A":ratio(b["B11"],b["B8A"]),
      "GVMI_B8A_B11":ratio((b["B8A"]+.1)-(b["B11"]+.02),(b["B8A"]+.1)+(b["B11"]+.02)),
      "NMDI_B8A_B11_B12":ratio(b["B8A"]-(b["B11"]-b["B12"]),b["B8A"]+(b["B11"]-b["B12"])),
      "NDVI_B8A_B4":nd(b["B8A"],b["B4"]),"NDVI_B8_B4":nd(b["B8"],b["B4"]),
      "NDRE_B8A_B5":nd(b["B8A"],b["B5"]),"NDRE_B8A_B6":nd(b["B8A"],b["B6"]),
      "NDRE_B8A_B7":nd(b["B8A"],b["B7"])},index=d.index)
    raw=pd.DataFrame({f"R_{k}":v for k,v in b.items()},index=d.index)
    base=pd.concat([indices,raw],axis=1)
    selected=["R_B5","R_B6","R_B7","R_B8A","R_B11","R_B12","NDMI_B8A_B11","NDWI_B8A_B12","MSI_B11_B8A","NDRE_B8A_B5","NDVI_B8A_B4"]
    f={c:base[c].to_numpy() for c in base}
    for x in selected: f[f"sq({x})"]=base[x].to_numpy()**2
    for i,x in enumerate(selected):
        for y in selected[i+1:]: f[f"({x})*({y})"]=base[x].to_numpy()*base[y].to_numpy()
    for x,y in [("NDMI_B8A_B11","NDRE_B8A_B5"),("NDWI_B8A_B12","NDRE_B8A_B5"),("NDMI_B8A_B11","NDVI_B8A_B4"),("R_B11","R_B8A"),("R_B12","R_B8A")]:
        f[f"({x})/({y})"]=ratio(base[x].to_numpy(),base[y].to_numpy())
    discover=pd.DataFrame(f,index=d.index).replace([np.inf,-np.inf],np.nan)
    discover=discover.loc[:,discover.notna().all(axis=0)]
    discover=discover.loc[:,discover.std(axis=0)>1e-10]
    return indices,discover

def score(y,p):
    rho=spearmanr(y,p).statistic if len(y)>2 and np.std(y)>EPS and np.std(p)>EPS else np.nan
    return {"n":int(len(y)),"rmse":float(np.sqrt(mean_squared_error(y,p))),"mae":float(mean_absolute_error(y,p)),
      "bias":float(np.mean(p-y)),"r2":float(r2_score(y,p)),"spearman":float(rho)}

def splits(groups,n=5):
    k=min(n,len(np.unique(groups)))
    if k<3: raise ValueError(f"Need >=3 independent groups; found {k}")
    return list(GroupKFold(k).split(np.zeros(len(groups)),groups=groups))

def fit_lasso(x,y,a):
    m=make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),Lasso(alpha=float(a),max_iter=50000))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore"); m.fit(x,y)
    return m

def choose_alpha(x,y,g):
    vals=[]
    for a in np.logspace(-3,.7,18):
        errs=[]; terms=[]
        for tr,va in splits(g,4):
            m=fit_lasso(x.iloc[tr],y[tr],a); p=m.predict(x.iloc[va])
            errs.append(np.sqrt(mean_squared_error(y[va],p))/max(np.std(y[tr]),1e-8))
            terms.append(np.count_nonzero(m[-1].coef_))
        vals.append((float(np.mean(errs)+.004*np.mean(terms)),float(a)))
    return sorted(vals,key=lambda z:(z[0],-z[1]))[0][1]

def model_bank(seed):
    return {"PLS":PLSRegression(n_components=2),"RandomForest":RandomForestRegressor(n_estimators=350,min_samples_leaf=2,max_features=.8,random_state=seed,n_jobs=-1),
      "ExtraTrees":ExtraTreesRegressor(n_estimators=350,min_samples_leaf=2,max_features=.8,random_state=seed,n_jobs=-1),
      "RBF_SVR":make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),SVR(C=3,epsilon=.05)),
      "HistGradientBoosting":HistGradientBoostingRegressor(max_iter=120,max_leaf_nodes=7,l2_regularization=1,random_state=seed)}

def run_cv(d,base,x,seed=42,nfold=5):
    y=d.target_kg_m2.to_numpy(float); g=d.field_group.astype(str).to_numpy()
    preds=[]; folds=[]; selected=[]; alphas=[]
    for fi,(tr,te) in enumerate(splits(g,nfold),1):
        a=choose_alpha(x.iloc[tr].reset_index(drop=True),y[tr],g[tr]); alphas.append(a)
        lm=fit_lasso(x.iloc[tr],y[tr],a); p=lm.predict(x.iloc[te])
        preds += [{"row":int(i),"model":"DiscoveredIndex_Lasso","observed":float(y[i]),"predicted":float(v)} for i,v in zip(te,p)]
        folds.append({"fold":fi,"model":"DiscoveredIndex_Lasso",**score(y[te],p)})
        for name in base:
            cal=LinearRegression().fit(base.iloc[tr][name].to_numpy().reshape(-1,1),y[tr])
            pb=cal.predict(base.iloc[te][name].to_numpy().reshape(-1,1))
            preds += [{"row":int(i),"model":f"Baseline:{name}","observed":float(y[i]),"predicted":float(v)} for i,v in zip(te,pb)]
            folds.append({"fold":fi,"model":f"Baseline:{name}",**score(y[te],pb)})
        for name,est in model_bank(seed+fi).items():
            m=clone(est)
            if name=="PLS": m.set_params(n_components=max(1,min(2,x.shape[1],len(tr)-1)))
            m.fit(x.iloc[tr],y[tr]); pm=np.asarray(m.predict(x.iloc[te])).reshape(-1)
            preds += [{"row":int(i),"model":name,"observed":float(y[i]),"predicted":float(v)} for i,v in zip(te,pm)]
            folds.append({"fold":fi,"model":name,**score(y[te],pm)})
        for name,c in zip(x.columns,lm[-1].coef_):
            if abs(c)>1e-8: selected.append({"fold":fi,"feature":name,"coefficient":float(c)})
    p=pd.DataFrame(preds); f=pd.DataFrame(folds); overall=[]
    for name,q in p.groupby("model"):
        q=q.sort_values("row"); overall.append({"model":name,**score(q.observed.to_numpy(),q.predicted.to_numpy())})
    return p,f,pd.DataFrame(overall).sort_values("rmse"),pd.DataFrame(selected),alphas

def holdouts(d,base,x):
    rows=[]; y=d.target_kg_m2.to_numpy(float)
    for dim,col in [("crop","crop_group"),("date","sample_date")]:
        for val,idx in d.groupby(col).groups.items():
            te=np.asarray(list(idx),int)
            if len(te)<5: continue
            tr=np.setdiff1d(np.arange(len(d)),te)
            if d.iloc[tr].field_group.nunique()<3: continue
            a=choose_alpha(x.iloc[tr].reset_index(drop=True),y[tr],d.iloc[tr].field_group.astype(str).to_numpy())
            m=fit_lasso(x.iloc[tr],y[tr],a); p=m.predict(x.iloc[te])
            rows.append({"dimension":dim,"held_out":str(val),"model":"DiscoveredIndex_Lasso",**score(y[te],p)})
            for name in base:
                c=LinearRegression().fit(base.iloc[tr][name].to_numpy().reshape(-1,1),y[tr])
                pb=c.predict(base.iloc[te][name].to_numpy().reshape(-1,1))
                rows.append({"dimension":dim,"held_out":str(val),"model":f"Baseline:{name}",**score(y[te],pb)})
    return pd.DataFrame(rows)

def cluster_bootstrap(d,pred,candidate,baseline,n=2000,seed=42):
    c=pred[pred.model==candidate].set_index("row"); b=pred[pred.model==baseline].set_index("row")
    ids=sorted(set(c.index)&set(b.index))
    if len(ids)<8:return {"status":"insufficient"}
    y=c.loc[ids].observed.to_numpy(); pc=c.loc[ids].predicted.to_numpy(); pb=b.loc[ids].predicted.to_numpy()
    g=d.iloc[ids].field_group.astype(str).to_numpy(); u=np.unique(g); rng=np.random.default_rng(seed); delta=[]
    for _ in range(n):
        sampled=rng.choice(u,len(u),replace=True); ix=np.concatenate([np.flatnonzero(g==z) for z in sampled])
        delta.append(np.sqrt(np.mean((pc[ix]-y[ix])**2))-np.sqrt(np.mean((pb[ix]-y[ix])**2)))
    return {"status":"computed","candidate":candidate,"baseline":baseline,"delta_definition":"candidate RMSE minus baseline RMSE; negative favours candidate",
      "n_fields":len(u),"n_bootstrap":n,"ci95":[float(z) for z in np.quantile(delta,[.025,.975])],
      "probability_candidate_better":float(np.mean(np.asarray(delta)<0))}

def figures(d,base,pred,overall,folds,terms,out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fd=out/"figures"; fd.mkdir(parents=True,exist_ok=True); made=[]
    def save(name): plt.tight_layout(); plt.savefig(fd/name,dpi=160); plt.close(); made.append(name)
    crops=list(d.crop_group.value_counts().index)
    plt.figure(figsize=(9,5)); plt.boxplot([d.loc[d.crop_group==c,"target_kg_m2"] for c in crops],tick_labels=crops)
    plt.ylabel("Leaf PWC_AREA (kg m-2)"); plt.title("Target by crop"); plt.xticks(rotation=20); save("01_target_by_crop.png")
    dates=sorted(d.sample_date.unique())
    plt.figure(figsize=(10,5)); plt.boxplot([d.loc[d.sample_date==z,"target_kg_m2"] for z in dates],tick_labels=dates)
    plt.ylabel("Leaf PWC_AREA (kg m-2)"); plt.title("Target by sample date"); plt.xticks(rotation=45); save("02_target_by_date.png")
    fig,axs=plt.subplots(3,4,figsize=(15,10)); axs=axs.ravel()
    for ax,name in zip(axs,base):
        ax.scatter(base[name],d.target_kg_m2,c=pd.Categorical(d.crop_group).codes,s=25); ax.set_title(name,fontsize=8); ax.set_xlabel("Index"); ax.set_ylabel("PWC_AREA")
    for ax in axs[len(base.columns):]: ax.axis("off")
    fig.suptitle("Established indices vs leaf water target"); save("03_indices_vs_target.png")
    z=overall.sort_values("rmse")
    plt.figure(figsize=(10,6)); plt.barh(z.model,z.rmse); plt.gca().invert_yaxis()
    plt.xlabel("Grouped OOF RMSE (kg m-2)"); plt.title("Model comparison"); save("04_model_rmse.png")
    q=pred[pred.model=="DiscoveredIndex_Lasso"]
    plt.figure(figsize=(6,6)); plt.scatter(q.observed,q.predicted,c=pd.Categorical(d.iloc[q.row].crop_group).codes,s=28)
    lo=min(q.observed.min(),q.predicted.min()); hi=max(q.observed.max(),q.predicted.max()); plt.plot([lo,hi],[lo,hi],"k--")
    plt.xlabel("Observed PWC_AREA"); plt.ylabel("Predicted PWC_AREA"); plt.title("Discovered index — grouped OOF"); save("05_candidate_observed_predicted.png")
    plt.figure(figsize=(8,5)); plt.scatter(q.predicted,q.predicted-q.observed,s=25); plt.axhline(0,color="black",ls="--")
    plt.xlabel("Predicted"); plt.ylabel("Residual"); plt.title("Candidate residuals"); save("06_candidate_residuals.png")
    top=z.head(8).model.tolist(); vals=[folds.loc[folds.model==m,"rmse"].to_numpy() for m in top]
    plt.figure(figsize=(10,5)); plt.boxplot(vals,tick_labels=top); plt.ylabel("Fold RMSE"); plt.xticks(rotation=25); plt.title("Fold stability"); save("07_fold_stability.png")
    if len(terms):
        fr=terms.groupby("feature").size().sort_values().tail(15)
        plt.figure(figsize=(9,6)); plt.barh(fr.index,fr.values); plt.xlabel("Outer folds selected"); plt.title("Term-selection stability"); save("08_feature_stability.png")
    if {"latitude","longitude"}.issubset(d.columns):
        plt.figure(figsize=(7,6)); plt.scatter(d.longitude,d.latitude,c=pd.Categorical(d.crop_group).codes,s=30)
        plt.xlabel("Longitude"); plt.ylabel("Latitude"); plt.title("Sample locations (no basemap)"); save("09_sample_locations.png")
    return made

def run(args):
    out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    d,audit=load_data(Path(args.input)); base,x=features(d)
    pred,folds,overall,terms,alphas=run_cv(d,base,x,args.seed,args.folds)
    held=holdouts(d,base,x)
    baseline_names=overall.loc[overall.model.str.startswith("Baseline:"),"model"].tolist()
    boot={name:cluster_bootstrap(d,pred,"DiscoveredIndex_Lasso",name,seed=args.seed)
          for name in baseline_names}
    alpha=float(np.median(alphas)); final=fit_lasso(x,d.target_kg_m2.to_numpy(),alpha)
    scaler=final[1]; reg=final[-1]; eq=[]
    for name,c,m,s in zip(x.columns,reg.coef_,scaler.mean_,scaler.scale_):
        if abs(c)>1e-8: eq.append({"feature":name,"standardized_coefficient":float(c),"mean":float(m),"scale":float(s)})
    eq.sort(key=lambda z:abs(z["standardized_coefficient"]),reverse=True)
    candidate={"target":"SMAPVEX16_leaf_PWC_AREA_kg_m2","intercept":float(reg.intercept_),"alpha":alpha,"terms":eq,
      "n_terms":len(eq),"equation":"y = intercept + sum(coef * (feature - mean) / scale)",
      "evidence":"full-data exploratory fit; not independent validation","prior_exposure":EXPOSED}
    stable=int((terms.groupby("feature").size()>=max(2,math.ceil(len(alphas)*.6))).sum()) if len(terms) else 0
    gate=bool(len(boot)>0 and all(v.get("status")=="computed" and v["ci95"][1]<0 for v in boot.values())
              and len(eq)<=6 and stable>=1)
    candidate["promotion_gate_passed"]=gate; candidate["stable_terms_ge_60pct_folds"]=stable
    imgs=figures(d,base,pred,overall,folds,terms,out)
    audit.update({"status":"PASS" if len(d)>=20 and d.field_group.nunique()>=5 else "LIMITED_SAMPLE",
      "discovery_features":x.shape[1],"baseline_features":base.shape[1],"outer_group":"field_group",
      "outer_folds":min(args.folds,d.field_group.nunique()),"evidence_class":"selection_exposed_exploratory",
      "bootstrap_vs_all_baselines":boot,"figures":imgs})
    summary={"status":"executed_selection_exposed_exploratory","n":len(d),"best_oof_model":str(overall.iloc[0].model),
      "candidate_promotion_gate_passed":gate,"bootstrap_comparisons":len(boot),"prior_exposure":EXPOSED}
    (out/"data_audit.json").write_text(json.dumps(audit,indent=2,default=str))
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    (out/"candidate_formula.json").write_text(json.dumps(candidate,indent=2))
    overall.to_csv(out/"metrics.csv",index=False); folds.to_csv(out/"fold_metrics.csv",index=False)
    pred.to_csv(out/"oof_predictions.csv",index=False); held.to_csv(out/"crop_date_holdouts.csv",index=False)
    terms.to_csv(out/"feature_stability.csv",index=False)
    lines=["# Experiment 16 — empirical finding","","**Evidence:** selection-exposed exploratory grouped evaluation.","",
      f"- n={len(d)}; fields={d.field_group.nunique()}; dates={d.sample_date.nunique()}.",
      "- Target: SMAPVEX16 leaf PLANT_WATER_CONTENT_AREA (kg m-2).",
      "- Not leaf EWT, physiological RWC, total VWC or automatically PROSAIL CWC.",
      f"- Prior exposure: {EXPOSED}","","## Grouped out-of-fold comparison","",overall.to_markdown(index=False),
      "","## Crop/date holdouts","",held.to_markdown(index=False) if len(held) else "Insufficient groups.",
      "","## Candidate equation","",json.dumps(candidate,indent=2),"","## Cluster bootstrap","",json.dumps(boot,indent=2),
      "","## Figures",""]+[f"![{z}](figures/{z})" for z in imgs]+["","## Limitations","","- Not independent validation: SMAPVEX16 was previously used for Experiment 11 model/feature selection.",
      "- Early-season/date imbalance and small crop groups limit transfer conclusions.",
      "- B11/B12 are native 20 m; pixel and sample spatial supports differ.",
      "- No Khuzestan transfer or field accuracy claim.",""]
    (out/"FINDING.md").write_text("\n".join(lines))
    cards="".join(f'<figure><img src="figures/{html.escape(z)}"><figcaption>{html.escape(z)}</figcaption></figure>' for z in imgs)
    (out/"index.html").write_text(f'<!doctype html><meta charset="utf-8"><title>Experiment 16 visual QA</title><style>body{{font:16px system-ui;max-width:1100px;margin:2rem auto}}figure{{display:inline-block;width:48%;vertical-align:top}}img{{width:100%}}</style><h1>Experiment 16 — visual QA</h1><p>{html.escape(EXPOSED)}</p>{cards}')
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--input",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path); p.add_argument("--seed",type=int,default=42)
    p.add_argument("--folds",type=int,default=5); a=p.parse_args()
    print(json.dumps(run(a),indent=2))
if __name__=="__main__": main()
