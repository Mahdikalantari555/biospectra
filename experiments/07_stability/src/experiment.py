"""Experiment 07: repeated-design stability of the frozen Experiment 06 discovery procedure."""
from __future__ import annotations
import argparse, hashlib, json, platform, resource, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src"))
import experiment as e
from paired_robustness import load_ndmi_calibration

SCENARIOS={
 "reference_uniform": {},
 "cw_lai_independent": {"cw":(0.001,0.04),"lai":(0.2,6.0)},
 "midrange_support_sensitivity": {"cw":(0.001,0.04),"lai":(0.2,6.0)},
 "dense_canopy_stress": {"cw":(0.003,0.045),"lai":(4.0,8.0)},
}
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fit(train_r,train_y,val_r,val_y):
    ti=e.build_indices(train_r); vi=e.build_indices(val_r)
    tf,_=e._feature_matrix(ti,train_r); vf,_=e._feature_matrix(vi,val_r)
    model=e._symbolic_fit(tf,train_y, vf,val_y)
    return model,ti,vi,tf,vf
def evaluate(model, y, refl, ndmi_cal):
    idx=e.build_indices(refl); f,_=e._feature_matrix(idx,refl)
    pred=e._predict_symbolic(model,f); base=ndmi_cal[0]+ndmi_cal[1]*idx["NDMI_B8A_B11"].to_numpy()
    m=e._metrics(y,pred); b=e._metrics(y,base)
    boot=e.paired_bootstrap_difference(y,pred,base,seed=9127,n_boot=500)
    return pred,{"candidate":m,"ndmi":b,"delta_rmse":m["rmse"]-b["rmse"],
                 "delta_mae":m["mae"]-b["mae"],"delta_rmse_ci95":boot["delta_rmse_ci95"],
                 "delta_mae_ci95":boot["delta_mae_ci95"]}
def run(a):
    t0=time.monotonic(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    srf=e.load_srf(a.srf); rows=[]; terms=[]; coeff=[]; predictions=[]
    frozen_ndmi=load_ndmi_calibration(E6/"outputs/main_s2a_20261219/baseline_benchmark.csv")
    # Shared validation/test for Panel A; neither is used to fit scalers.
    _,vy,vr=e.make_design(a.n_validation,a.seed+700001,srf)
    _,ty,tr=e.make_design(a.n_test,a.seed+700002,srf)
    for i in range(a.replicates):
        seed=a.seed+1009*i
        _,yy,rr=e.make_design(a.n_train,seed,srf)
        model,ti,_,_,_=fit(rr,yy["cwc_kg_m2"].to_numpy(),vr,vy["cwc_kg_m2"].to_numpy())
        cal=frozen_ndmi
        pred,metrics=evaluate(model,ty["cwc_kg_m2"].to_numpy(),tr,cal)
        rows.append({"panel":"A_fixed_holdouts","replicate":i,"seed":seed,"alpha":model["alpha"],"n_terms":model["n_active_terms"],**metrics})
        predictions.append(pred)
        for term in model["terms"]:
            terms.append({"panel":"A","replicate":i,"term":term["term"]})
            coeff.append({"panel":"A","replicate":i,**term})
    # Panel B: independent train/validation/test triplets; no latent draw crosses splits.
    for i in range(a.replicates):
        seed=a.seed+200000+1009*i
        _,yy,rr=e.make_design(a.n_train,seed,srf)
        _,vy2,vr2=e.make_design(a.n_validation,seed+1,srf)
        _,ty2,tr2=e.make_design(a.n_test,seed+2,srf)
        model,ti,_,_,_=fit(rr,yy["cwc_kg_m2"].to_numpy(),vr2,vy2["cwc_kg_m2"].to_numpy())
        cal=e.fit_baseline_calibrations(ti,yy)["NDMI_B8A_B11"]
        _,metrics=evaluate(model,ty2["cwc_kg_m2"].to_numpy(),tr2,cal)
        rows.append({"panel":"B_independent_triplets","replicate":i,"seed":seed,"alpha":model["alpha"],"n_terms":model["n_active_terms"],**metrics})
        for term in model["terms"]:
            terms.append({"panel":"B","replicate":i,"term":term["term"]})
            coeff.append({"panel":"B","replicate":i,**term})
    # Panel C are explicitly labelled synthetic sensitivity supports, not crop priors.
    prior_rows=[]
    for j,(name,ranges) in enumerate(SCENARIOS.items()):
        seed=a.seed+400000+j
        _,yy,rr=e.make_design(a.n_train,seed,srf,parameter_ranges=ranges or None)
        _,vy3,vr3=e.make_design(a.n_validation,seed+1,srf,parameter_ranges=ranges or None)
        _,ty3,tr3=e.make_design(a.n_test,seed+2,srf,parameter_ranges=ranges or None)
        model,ti,_,_,_=fit(rr,yy["cwc_kg_m2"].to_numpy(),vr3,vy3["cwc_kg_m2"].to_numpy())
        cal=e.fit_baseline_calibrations(ti,yy)["NDMI_B8A_B11"]
        _,metrics=evaluate(model,ty3["cwc_kg_m2"].to_numpy(),tr3,cal)
        prior_rows.append({"scenario":name,"seed":seed,"interpretation":"synthetic sensitivity scenario; not an empirical crop prior","alpha":model["alpha"],"n_terms":model["n_active_terms"],**metrics})
    pd.DataFrame(rows).to_csv(out/"replicate_metrics.csv",index=False)
    td=pd.DataFrame(terms); td.groupby(["panel","term"]).size().rename("included").reset_index().to_csv(out/"term_inclusion.csv",index=False)
    pd.DataFrame(coeff).to_csv(out/"coefficient_stability.csv",index=False)
    pd.DataFrame(prior_rows).to_csv(out/"prior_scenario_metrics.csv",index=False)
    if predictions:
        p=np.asarray(predictions); agree=[]
        for i in range(len(p)):
            for j in range(i+1,len(p)):
                agree.append({"replicate_i":i,"replicate_j":j,"prediction_rmse":float(np.sqrt(np.mean((p[i]-p[j])**2))),"prediction_correlation":float(np.corrcoef(p[i],p[j])[0,1])})
        pd.DataFrame(agree).to_csv(out/"prediction_agreement.csv",index=False)
    summary={"experiment":"07_stability","status":"synthetic_execution","seed":a.seed,"replicates_per_panel":a.replicates,"n_train":a.n_train,"n_validation":a.n_validation,"n_test":a.n_test,"srf_sha256":sha(a.srf),"candidate_sha256":sha(E6/"outputs/main_s2a_20261219/symbolic_candidate.json"),"elapsed_seconds":time.monotonic()-t0,"peak_rss_kb":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"python":sys.version,"platform":platform.platform(),"limitations":["Synthetic PROSAIL evidence only.","Prior alternatives are sensitivity scenarios, not measured crop priors.","Panel A test is common; Panel B triplets are independent."]}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--srf",type=Path,default=ROOT/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    p.add_argument("--replicates",type=int,default=20); p.add_argument("--n-train",type=int,default=512); p.add_argument("--n-validation",type=int,default=256); p.add_argument("--n-test",type=int,default=512); p.add_argument("--seed",type=int,default=7007); p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.replicates<1 or min(a.n_train,a.n_validation,a.n_test)<8: p.error("replicates >=1 and each sample count >=8 required")
    print(json.dumps(run(a),indent=2))
if __name__=="__main__": main()
