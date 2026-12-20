"""Experiment 08: synthetic latent oracle and deployable spectral abstention detectors."""
from __future__ import annotations
import argparse, hashlib, json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score

ROOT=Path(__file__).resolve().parents[3]
E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src")); sys.path.insert(0,str(ROOT/"experiments/shared"))
import experiment as e
from retrieval_core import BOUNDS, sample_truths, forward
from paired_robustness import reconstruct_candidate,predict_candidate,load_ndmi_calibration,predict_ndmi

FEATURE_NAMES=[f"R_{b}" for b in e.BANDS]+list(e.build_indices(np.full((1,10),0.2)).columns)
def features(reflectance):
    x=np.asarray(reflectance,float)
    if x.ndim!=2 or x.shape[1]!=10: raise ValueError("reflectance must have shape (n,10)")
    idx=e.build_indices(x)
    return np.column_stack([x,idx.to_numpy(float)])
def hard_invalid(reflectance):
    x=np.asarray(reflectance,float)
    return (~np.isfinite(x).all(axis=1)) | (np.nanmin(np.where(np.isfinite(x),x,0),axis=1)<-0.1) | (np.nanmax(np.where(np.isfinite(x),x,0),axis=1)>1.2)
def latent_domain(train_latent, challenge_latent):
    """Oracle support check against the declared PROSAIL design bounds.

    Empirical sample extrema are not the training support: finite LHS samples
    almost never touch the declared endpoints and would mislabel valid
    near-boundary interpolation samples as extrapolation.
    """
    names=list(train_latent.columns)
    unknown=[name for name in names if name not in BOUNDS]
    if unknown:
        raise ValueError(f"No declared latent support bounds for parameters: {unknown}")
    test=challenge_latent[names].to_numpy(float)
    bounds=np.asarray([BOUNDS[name] for name in names],dtype=float)
    lo,hi=bounds[:,0],bounds[:,1]
    span=np.maximum(hi-lo,1e-12)
    below=np.maximum((lo-test)/span,0); above=np.maximum((test-hi)/span,0)
    violation=below+above
    return np.sqrt(np.mean(violation**2,axis=1)), violation>0, names
def make_challenge(n,seed,srf,changes=None,rank_rho=0.0):
    params=sample_truths(n,seed)
    rng=np.random.default_rng(seed+991)
    if changes:
        for p in params:
            for key,(lo,hi) in changes.items(): p[key]=float(rng.uniform(lo,hi))
    if rank_rho:
        cw=np.sort([p["cw"] for p in params])
        lai_rank=pd.Series([p["lai"] for p in params]).rank(method="first").to_numpy()
        score=rank_rho*(lai_rank-lai_rank.mean())/max(lai_rank.std(),1.0)+np.sqrt(1-rank_rho**2)*rng.normal(size=n)
        for rank,i in enumerate(np.argsort(score,kind="stable")): params[int(i)]["cw"]=float(cw[rank])
    spectra=np.vstack([forward(p,srf) for p in params])
    return pd.DataFrame(params),e.targets_from_parameters(params),spectra
def detector_scores(x_train,x_eval,seed):
    knn=NearestNeighbors(n_neighbors=min(10,len(x_train))).fit(x_train)
    knn_score=knn.kneighbors(x_eval)[0][:,-1]
    forest=IsolationForest(n_estimators=300,max_samples="auto",contamination="auto",
        random_state=seed,n_jobs=1).fit(x_train)
    forest_score=-forest.score_samples(x_eval)
    return knn,forest,knn_score,forest_score
def _binary_metrics(labels,scores,threshold):
    labels=np.asarray(labels,int); scores=np.asarray(scores,float)
    valid=np.isfinite(scores)
    y=labels[valid]; s=scores[valid]
    if len(y)==0 or len(np.unique(y))<2: return {"auroc":None,"average_precision":None,"balanced_accuracy":None}
    pred=(s>threshold).astype(int)
    return {"auroc":float(roc_auc_score(y,s)),"average_precision":float(average_precision_score(y,s)),
        "balanced_accuracy":float(balanced_accuracy_score(y,pred))}
def write_plots(predictions,risk,out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7,5))
    for label,name in ((0,"in-domain"),(1,"OOD challenges")):
        values=predictions.loc[(predictions.known_ood==label)&(~predictions.hard_invalid),"knn_score"].dropna().to_numpy()
        if len(values): ax.hist(values,bins=30,density=True,alpha=.5,label=name)
    ax.set_xlabel("Standardized 10-neighbour distance"); ax.set_ylabel("Density")
    ax.set_title("Spectral-domain score separation"); ax.legend(); fig.tight_layout()
    fig.savefig(out/"detector_score_distributions.png",dpi=160); plt.close(fig)
    fig,ax=plt.subplots(figsize=(6,5))
    ax.plot(risk["coverage"],risk["rmse"],marker="o")
    ax.set_xlabel("Coverage"); ax.set_ylabel("Accepted-sample RMSE (kg m$^{-2}$)")
    ax.set_title("Validation-threshold coverage-risk diagnostic"); ax.grid(alpha=.25)
    fig.tight_layout(); fig.savefig(out/"coverage_risk.png",dpi=160); plt.close(fig)

def run(a):
    t0=time.monotonic(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    srf=e.load_srf(a.srf)
    train_latent,train_y,train_r=e.make_design(a.n,a.seed,srf)
    val_latent,val_y,val_r=e.make_design(a.n,a.seed+1,srf)
    scaler=StandardScaler().fit(features(train_r))
    x_train=scaler.transform(features(train_r)); x_val=scaler.transform(features(val_r))
    knn,forest,val_knn,val_if=detector_scores(x_train,x_val,a.seed)
    thresholds={"knn_10":float(np.quantile(val_knn,0.99)),"isolation_forest":float(np.quantile(val_if,0.99))}
    cand=reconstruct_candidate(a.candidate); intercept,slope=load_ndmi_calibration(a.baseline)
    challenges=[]
    def add(name,latent,y,r,label,kind): challenges.append((name,latent,y,r,int(label),kind))
    latent,y,r=make_challenge(a.n,a.seed+2,srf); add("in_domain",latent,y,r,0,"in_domain")
    latent,y,r=make_challenge(a.n,a.seed+3,srf,{"cw":(0.047,0.05),"lai":(7.5,8.0)}); add("near_boundary",latent,y,r,0,"boundary")
    extrapolation=[
        ("cw_extrapolation",{"cw":(0.0505,0.060)}),
        ("lai_extrapolation",{"lai":(8.05,9.0)}),
        ("cab_extrapolation",{"cab":(101,120)}),
        ("cm_extrapolation",{"cm":(0.0305,0.036)}),
        ("n_extrapolation",{"n":(3.01,3.3)}),
        ("rsoil_extrapolation",{"rsoil":(2.01,2.4)}),
        ("psoil_extrapolation",{"psoil":(1.01,1.2)}),
    ]
    for i,(name,change) in enumerate(extrapolation):
        latent,y,r=make_challenge(a.n,a.seed+10+i,srf,change); add(name,latent,y,r,1,"single_parameter")
    latent,y,r=make_challenge(a.n,a.seed+30,srf,{"cw":(0.052,0.059),"lai":(8.1,9.0),"rsoil":(2.05,2.35)})
    add("joint_cw_lai_soil_extrapolation",latent,y,r,1,"joint_parameter")
    latent,y,r=make_challenge(a.n,a.seed+31,srf,rank_rho=0.7); add("cw_lai_positive_rank_shift",latent,y,r,1,"joint_distribution")
    latent,y,r=make_challenge(a.n,a.seed+32,srf); add("spectral_noise_0.005",latent,y,r+np.random.default_rng(a.seed+32).normal(0,.005,r.shape),1,"spectral_corruption")
    latent,y,r=make_challenge(a.n,a.seed+33,srf); biased=r.copy(); biased[:,8]+=0.015; add("b11_band_bias_0.015",latent,y,biased,1,"spectral_corruption")
    latent,y,r=make_challenge(a.n,a.seed+34,srf); missing=r.copy(); missing[:,0]=np.nan; add("missing_b2",latent,y,missing,1,"invalid_input")
    latent,y,r=make_challenge(a.n,a.seed+35,srf); invalid=r.copy(); invalid[:,0]=1.3; add("invalid_reflectance",latent,y,invalid,1,"invalid_input")
    rows=[]; challenge_meta=[]; in_domain_reference=[]
    for name,latent,y,r,label,kind in challenges:
        invalid_mask=hard_invalid(r)
        score_knn=np.full(len(r),np.nan); score_if=np.full(len(r),np.nan); oracle=np.full(len(r),np.nan)
        valid=~invalid_mask
        if valid.any():
            xf=scaler.transform(features(r[valid]))
            score_knn[valid]=knn.kneighbors(xf)[0][:,-1]
            score_if[valid]=-forest.score_samples(xf)
        oracle,flags,param_names=latent_domain(train_latent,latent)
        accepted_knn=valid&(score_knn<=thresholds["knn_10"])
        accepted_if=valid&(score_if<=thresholds["isolation_forest"])
        pred=np.full(len(r),np.nan); ndmi=np.full(len(r),np.nan)
        if accepted_knn.any():
            pred[accepted_knn]=predict_candidate(cand,r[accepted_knn])
            ndmi[accepted_knn]=predict_ndmi(r[accepted_knn],intercept,slope)
        for i in range(len(r)):
            rows.append({"challenge":name,"challenge_kind":kind,"sample_id":i,"known_ood":label,
                "hard_invalid":bool(invalid_mask[i]),"latent_domain_score_oracle":float(oracle[i]),
                "latent_outside_parameter_count":int(flags[i].sum()),"knn_score":score_knn[i],
                "isolation_forest_score":score_if[i],"accepted_knn":bool(accepted_knn[i]),
                "accepted_isolation_forest":bool(accepted_if[i]),
                "reason_code":1 if invalid_mask[i] else (0 if accepted_knn[i] else 2),
                "cwc_prediction_kg_m2":pred[i],"ndmi_prediction_kg_m2":ndmi[i],
                "reference_cwc_kg_m2":float(y["cwc_kg_m2"].iloc[i])})
        challenge_meta.append({"name":name,"kind":kind,"known_ood":label,"n":len(r),
            "invalid_count":int(invalid_mask.sum()),"latent_outside_counts":{k:int(flags[:,j].sum()) for j,k in enumerate(param_names)}})
        if name=="in_domain": in_domain_reference.append(pd.DataFrame({"score":score_knn,"accepted":accepted_knn,"prediction":pred,"truth":y["cwc_kg_m2"].to_numpy()}))
    df=pd.DataFrame(rows); df.to_csv(out/"challenge_predictions.csv",index=False)
    valid=df[~df.hard_invalid]
    detector_rows=[]
    for detector,score_col,threshold in (("knn_10","knn_score",thresholds["knn_10"]),("isolation_forest","isolation_forest_score",thresholds["isolation_forest"])):
        sub=valid[np.isfinite(valid[score_col])]
        labels=sub.known_ood.to_numpy(int); scores=sub[score_col].to_numpy(float)
        in_domain=sub[sub.known_ood==0]; ood=sub[sub.known_ood==1]
        detector_rows.append({"detector":detector,"threshold":threshold,"validation_quantile":.99,
            "false_rejection_in_domain":float((in_domain[score_col]>threshold).mean()),
            "false_acceptance_ood":float((ood[score_col]<=threshold).mean()),
            **_binary_metrics(labels,scores,threshold)})
    pd.DataFrame(detector_rows).to_csv(out/"detector_comparison.csv",index=False)
    challenge_metrics=[]
    for name,group in df.groupby("challenge",sort=True):
        label=int(group["known_ood"].iloc[0]); valid_group=group[~group["hard_invalid"]]
        challenge_metrics.append({"challenge":name,"known_ood":label,"n":len(group),
            "hard_invalid_fraction":float(group["hard_invalid"].mean()),
            "knn_acceptance_fraction":float(group["accepted_knn"].mean()),
            "isolation_forest_acceptance_fraction":float(group["accepted_isolation_forest"].mean()),
            "knn_false_acceptance_fraction":float(valid_group["accepted_knn"].mean()) if label and len(valid_group) else np.nan,
            "knn_false_rejection_fraction":float((~valid_group["accepted_knn"]).mean()) if not label and len(valid_group) else np.nan,
            "median_knn_score":float(valid_group["knn_score"].median()) if len(valid_group) else np.nan,
            "median_latent_oracle_score":float(group["latent_domain_score_oracle"].median())})
    pd.DataFrame(challenge_metrics).to_csv(out/"challenge_performance.csv",index=False)
    latent_rows=[]
    for item in challenge_meta:
        for parameter,count in item["latent_outside_counts"].items():
            latent_rows.append({"challenge":item["name"],"parameter":parameter,"outside_training_support":count,
                "n":item["n"],"outside_fraction":count/item["n"]})
    pd.DataFrame(latent_rows).to_csv(out/"latent_parameter_diagnostics.csv",index=False)
    # Risk is computed on an independent in-domain challenge set; thresholds are validation-only.
    ref=in_domain_reference[0]; risk=[]
    for q in (.5,.7,.8,.9,.95,.99,1.0):
        cutoff=float(np.quantile(val_knn,q)); keep=ref.accepted & (ref.score<=cutoff) & np.isfinite(ref.prediction)
        err=ref.prediction[keep]-ref.truth[keep]
        risk.append({"validation_score_quantile":q,"threshold":cutoff,"coverage":float(keep.mean()),
            "rmse":float(np.sqrt(np.mean(err**2))) if len(err) else None,
            "mae":float(np.mean(np.abs(err))) if len(err) else None,"n_accepted":int(keep.sum())})
    pd.DataFrame(risk).to_csv(out/"coverage_risk.csv",index=False)
    write_plots(df,pd.DataFrame(risk),out)
    candidate_hash=hashlib.sha256(a.candidate.read_bytes()).hexdigest()
    baseline_hash=hashlib.sha256(a.baseline.read_bytes()).hexdigest()
    srf_hash=hashlib.sha256(a.srf.read_bytes()).hexdigest()
    training_domain_hash=hashlib.sha256(np.ascontiguousarray(train_r,dtype=np.float64).tobytes()).hexdigest()
    np.savez_compressed(out/"detector_bundle.npz",bundle_version=np.asarray("1.0"),
        train_features=x_train,mean=scaler.mean_,scale=scaler.scale_,threshold=thresholds["knn_10"],
        threshold_quantile=np.asarray(.99),validation_seed=np.asarray(a.seed+1),
        training_seed=np.asarray(a.seed),feature_names=np.asarray(FEATURE_NAMES),
        feature_schema_version=np.asarray("s2_l2a_10band_8index_v1"),
        detector_name=np.asarray("knn_10"),training_domain_sha256=np.asarray(training_domain_hash),
        srf_sha256=np.asarray(srf_hash),candidate_sha256=np.asarray(candidate_hash),
        baseline_sha256=np.asarray(baseline_hash))
    (out/"challenge_manifest.json").write_text(json.dumps({"seed":a.seed,"n_per_challenge":a.n,
        "training_seed":a.seed,"validation_seed":a.seed+1,"thresholds_validation_only":thresholds,"candidate_sha256":candidate_hash,"baseline_sha256":baseline_hash,
        "srf_sha256":srf_hash,"training_domain_sha256":training_domain_hash,
        "challenges":challenge_meta,"feature_schema":FEATURE_NAMES,
        "limitations":["Synthetic PROSAIL challenges only.","Latent oracle is unavailable for real satellite pixels.",
        "kNN and IsolationForest thresholds are calibrated on independent in-domain validation only.",
        "Domain scores are not prediction intervals.","Numerical extrapolation supports are stress tests, not empirical crop priors."]},indent=2))
    summary={"experiment":"08_applicability_domain","status":"synthetic_execution","n_train":a.n,
        "thresholds":thresholds,"detector_comparison":"detector_comparison.csv","challenge_performance":"challenge_performance.csv",
        "latent_parameter_diagnostics":"latent_parameter_diagnostics.csv",
        "candidate_sha256":candidate_hash,"baseline_sha256":baseline_hash,"srf_sha256":srf_hash,
        "training_domain_sha256":training_domain_hash,"elapsed_seconds":time.monotonic()-t0,"limitations":["Synthetic-only domain calibration; not field or real-scene accuracy.",
        "Frozen candidate and NDMI calibration are used without refitting.","kNN is the deployable default; IsolationForest is a comparator.",
        "Latent-domain oracle is diagnostic only and cannot be deployed on imagery."]}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf",type=Path,default=ROOT/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    p.add_argument("--candidate",type=Path,default=E6/"outputs/main_s2a_20261219/symbolic_candidate.json")
    p.add_argument("--baseline",type=Path,default=E6/"outputs/main_s2a_20261219/baseline_benchmark.csv")
    p.add_argument("--n",type=int,default=512); p.add_argument("--seed",type=int,default=8008); p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.n<16: p.error("n must be >=16")
    if not a.candidate.is_file() or not a.baseline.is_file(): p.error("Frozen Experiment 06 candidate and baseline artifacts are required")
    print(json.dumps(run(a),indent=2))
if __name__=="__main__": main()
