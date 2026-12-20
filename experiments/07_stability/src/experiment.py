"""Experiment 07: repeated-design stability of the frozen Experiment 06 procedure."""
from __future__ import annotations
import argparse, hashlib, json, platform, resource, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src"))
sys.path.insert(0,str(ROOT/"experiments/shared"))
import experiment as e
from paired_robustness import load_ndmi_calibration

SCENARIOS={
    "reference_uniform": {"ranges": None, "rank_rho": 0.0},
    "alternative_cw_lai_support": {"ranges": {"cw":(0.002,0.035),"lai":(0.3,5.5)}, "rank_rho": 0.0},
    "weak_positive_cw_lai_dependence": {"ranges": None, "rank_rho": 0.3},
    "moderate_positive_cw_lai_dependence": {"ranges": None, "rank_rho": 0.6},
    "dense_canopy_stress": {"ranges": {"cw":(0.003,0.045),"lai":(4.0,7.8)}, "rank_rho": 0.0},
}

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""): h.update(chunk)
    return h.hexdigest()

def design(n,seed,srf,scenario=None):
    spec=scenario or {"ranges":None,"rank_rho":0.0}
    latent,targets,refl=e.make_design(n,seed,srf,parameter_ranges=spec["ranges"])
    rho=float(spec["rank_rho"])
    if rho:
        params=latent.to_dict("records")
        rng=np.random.default_rng(seed+771)
        cw_sorted=np.sort(latent["cw"].to_numpy())
        lai_rank=pd.Series(latent["lai"]).rank(method="first").to_numpy()
        score=rho*(lai_rank-lai_rank.mean())/max(lai_rank.std(),1.0)+np.sqrt(1-rho*rho)*rng.normal(size=n)
        order=np.argsort(score,kind="stable")
        for rank,index in enumerate(order): params[int(index)]["cw"]=float(cw_sorted[rank])
        latent=pd.DataFrame(params)
        targets=e.targets_from_parameters(params)
        refl=np.vstack([e.forward(p,srf) for p in params])
    return latent,targets,refl

def fit(train_r,train_y,val_r,val_y):
    ti=e.build_indices(train_r); vi=e.build_indices(val_r)
    tf,_=e._feature_matrix(ti,train_r); vf,_=e._feature_matrix(vi,val_r)
    return e._symbolic_fit(tf,train_y,vf,val_y)

def evaluate(model,y,refl,ndmi_cal,seed):
    idx=e.build_indices(refl); f,_=e._feature_matrix(idx,refl)
    pred=e._predict_symbolic(model,f)
    base=ndmi_cal[0]+ndmi_cal[1]*idx["NDMI_B8A_B11"].to_numpy()
    m=e._metrics(y,pred); b=e._metrics(y,base)
    boot=e.paired_bootstrap_difference(y,pred,base,seed=seed,n_boot=1000)
    return pred,{"candidate":m,"ndmi_frozen":b,"delta_rmse":m["rmse"]-b["rmse"],
        "delta_mae":m["mae"]-b["mae"],"delta_rmse_ci95":boot["delta_rmse_ci95"],
        "delta_mae_ci95":boot["delta_mae_ci95"]}

def coefficient_summaries(coeff_rows,term_rows,replicate_counts,out):
    coeff=pd.DataFrame(coeff_rows)
    terms=pd.DataFrame(term_rows)
    if terms.empty:
        pd.DataFrame(columns=["panel","term","included","denominator","inclusion_frequency"]).to_csv(out/"term_inclusion.csv",index=False)
    else:
        inc=terms.groupby(["panel","term"]).size().rename("included").reset_index()
        inc["denominator"]=inc["panel"].map(replicate_counts)
        inc["inclusion_frequency"]=inc["included"]/inc["denominator"]
        inc.to_csv(out/"term_inclusion.csv",index=False)
    if coeff.empty:
        pd.DataFrame().to_csv(out/"coefficient_stability.csv",index=False)
    else:
        def stats(g):
            v=g["standardized_coefficient"].to_numpy(float)
            return pd.Series({"n_included":len(v),"positive_fraction":float(np.mean(v>0)),
                "negative_fraction":float(np.mean(v<0)),"median_standardized_coefficient":float(np.median(v)),
                "q025":float(np.quantile(v,.025)),"q25":float(np.quantile(v,.25)),
                "q75":float(np.quantile(v,.75)),"q975":float(np.quantile(v,.975)),
                "sign_consistency":float(max(np.mean(v>0),np.mean(v<0)))})
        coeff.groupby(["panel","term"],sort=True).apply(stats,include_groups=False).reset_index().to_csv(out/"coefficient_stability.csv",index=False)

def run(a):
    t0=time.monotonic(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    srf=e.load_srf(a.srf); candidate=E6/"outputs/main_s2a_20261219/symbolic_candidate.json"
    baseline=E6/"outputs/main_s2a_20261219/baseline_benchmark.csv"
    ndmi_cal=load_ndmi_calibration(baseline)
    rows=[]; term_rows=[]; coeff_rows=[]; failures=[]; models_A=[]
    # Shared validation and locked test are independent of every training draw.
    _,vy,vr=design(a.n_validation,a.seed+700001,srf)
    _,ty,tr=design(a.n_test,a.seed+700002,srf)
    _,ry,rr=design(a.n_reference,a.seed+700003,srf)
    for i in range(a.replicates):
        seed=a.seed+1009*i
        try:
            _,yy,train=design(a.n_train,seed,srf)
            model=fit(train,yy["cwc_kg_m2"].to_numpy(),vr,vy["cwc_kg_m2"].to_numpy())
            pred,metrics=evaluate(model,ty["cwc_kg_m2"].to_numpy(),tr,ndmi_cal,seed+31)
            rows.append({"panel":"A_fixed_holdouts","replicate":i,"seed":seed,"status":"success",
                "alpha":model["alpha"],"intercept":model["intercept"],"n_terms":model["n_active_terms"],
                "expression_complexity":sum(t["term"].count("*")+t["term"].count("/") + t["term"].count("sq(") for t in model["terms"]),),**metrics})
            models_A.append((i,model))
            for term in model["terms"]:
                term_rows.append({"panel":"A","replicate":i,"term":term["term"]})
                coeff_rows.append({"panel":"A","replicate":i,**term})
        except Exception as ex:
            failures.append({"panel":"A","replicate":i,"seed":seed,"error":f"{type(ex).__name__}: {ex}"})
            rows.append({"panel":"A_fixed_holdouts","replicate":i,"seed":seed,"status":"failed","error":str(ex)})
    # Panel B: independent train/validation/test triplets.
    for i in range(a.replicates):
        seed=a.seed+200000+1009*i
        try:
            _,yy,train=design(a.n_train,seed,srf)
            _,vy2,val=design(a.n_validation,seed+1,srf)
            _,ty2,test=design(a.n_test,seed+2,srf)
            model=fit(train,yy["cwc_kg_m2"].to_numpy(),val,vy2["cwc_kg_m2"].to_numpy())
            _,metrics=evaluate(model,ty2["cwc_kg_m2"].to_numpy(),test,ndmi_cal,seed+41)
            rows.append({"panel":"B_independent_triplets","replicate":i,"seed":seed,"status":"success",
                "alpha":model["alpha"],"intercept":model["intercept"],"n_terms":model["n_active_terms"],
                "expression_complexity":sum(t["term"].count("*")+t["term"].count("/") + t["term"].count("sq(") for t in model["terms"]),),**metrics})
            for term in model["terms"]:
                term_rows.append({"panel":"B","replicate":i,"term":term["term"]})
                coeff_rows.append({"panel":"B","replicate":i,**term})
        except Exception as ex:
            failures.append({"panel":"B","replicate":i,"seed":seed,"error":f"{type(ex).__name__}: {ex}"})
            rows.append({"panel":"B_independent_triplets","replicate":i,"seed":seed,"status":"failed","error":str(ex)})
    # Panel C: all alternative distributions are declared synthetic sensitivity scenarios.
    prior_rows=[]
    for j,(name,spec) in enumerate(SCENARIOS.items()):
        seed=a.seed+400000+j
        try:
            latent,yy,train=design(a.n_train,seed,srf,spec)
            _,vy3,val=design(a.n_validation,seed+1,srf,spec)
            _,ty3,test=design(a.n_test,seed+2,srf,spec)
            model=fit(train,yy["cwc_kg_m2"].to_numpy(),val,vy3["cwc_kg_m2"].to_numpy())
            _,metrics=evaluate(model,ty3["cwc_kg_m2"].to_numpy(),test,ndmi_cal,seed+51)
            prior_rows.append({"scenario":name,"seed":seed,"status":"success","rank_correlation_cw_lai":float(latent["cw"].corr(latent["lai"],method="spearman")),
                "interpretation":"synthetic sensitivity scenario; not an empirical crop prior","alpha":model["alpha"],
                "intercept":model["intercept"],"n_terms":model["n_active_terms"],**metrics})
            for term in model["terms"]:
                term_rows.append({"panel":"C:"+name,"replicate":0,"term":term["term"]})
                coeff_rows.append({"panel":"C:"+name,"replicate":0,**term})
        except Exception as ex:
            failures.append({"panel":"C:"+name,"replicate":0,"seed":seed,"error":f"{type(ex).__name__}: {ex}"})
            prior_rows.append({"scenario":name,"seed":seed,"status":"failed","error":str(ex)})
    pd.DataFrame(rows).to_csv(out/"replicate_metrics.csv",index=False)
    replicate_counts={"A":sum(r.get("panel")=="A_fixed_holdouts" and r.get("status")=="success" for r in rows),
                      "B":sum(r.get("panel")=="B_independent_triplets" and r.get("status")=="success" for r in rows)}
    for name in SCENARIOS: replicate_counts["C:"+name]=1
    coefficient_summaries(coeff_rows,term_rows,replicate_counts,out)
    pd.DataFrame(prior_rows).to_csv(out/"prior_scenario_metrics.csv",index=False)
    # Agreement is computed on an independent reference design, not on training samples.
    if models_A:
        reference_preds=[]
        for i,model in models_A:
            idx=e.build_indices(rr); feat,_=e._feature_matrix(idx,rr)
            reference_preds.append((i,e._predict_symbolic(model,feat)))
        agree=[]
        for x in range(len(reference_preds)):
            for y in range(x+1,len(reference_preds)):
                i,pi=reference_preds[x]; j,pj=reference_preds[y]
                agree.append({"replicate_i":i,"replicate_j":j,
                    "prediction_rmse":float(np.sqrt(np.mean((pi-pj)**2))),
                    "prediction_correlation":float(np.corrcoef(pi,pj)[0,1]),
                    "reference_n":len(pi)})
        pd.DataFrame(agree).to_csv(out/"prediction_agreement.csv",index=False)
    else: pd.DataFrame().to_csv(out/"prediction_agreement.csv",index=False)
    if failures: pd.DataFrame(failures).to_csv(out/"failed_replicates.csv",index=False)
    else: pd.DataFrame(columns=["panel","replicate","seed","error"]).to_csv(out/"failed_replicates.csv",index=False)
    summary={"experiment":"07_stability","status":"synthetic_execution","seed":a.seed,
        "replicates_per_panel":a.replicates,"n_train":a.n_train,"n_validation":a.n_validation,
        "n_test":a.n_test,"n_reference":a.n_reference,"successful_A":replicate_counts["A"],
        "successful_B":replicate_counts["B"],"failed_replicates":len(failures),
        "srf_sha256":sha(a.srf),"candidate_sha256":sha(candidate),"baseline_sha256":sha(baseline),
        "frozen_ndmi_calibration":{"intercept":ndmi_cal[0],"slope":ndmi_cal[1]},
        "elapsed_seconds":time.monotonic()-t0,"peak_rss_kb":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "python":sys.version,"platform":platform.platform(),
        "limitations":["Synthetic PROSAIL evidence only.","Alternative scenarios are not measured crop priors.",
        "Panel A uses common validation/test; Panel B uses independent triplets.",
        "All panels compare against the frozen Experiment 06 NDMI calibration."]}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf",type=Path,default=ROOT/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    p.add_argument("--replicates",type=int,default=20); p.add_argument("--n-train",type=int,default=512)
    p.add_argument("--n-validation",type=int,default=256); p.add_argument("--n-test",type=int,default=512)
    p.add_argument("--n-reference",type=int,default=512); p.add_argument("--seed",type=int,default=7007)
    p.add_argument("--out",type=Path,required=True); a=p.parse_args()
    if a.replicates<1 or min(a.n_train,a.n_validation,a.n_test,a.n_reference)<8: p.error("replicates >=1 and sample counts >=8 required")
    print(json.dumps(run(a),indent=2))
if __name__=="__main__": main()
