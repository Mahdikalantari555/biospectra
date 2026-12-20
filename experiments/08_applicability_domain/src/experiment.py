"""Experiment 08: frozen-model applicability detection and selective prediction."""
from __future__ import annotations
import argparse, hashlib, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score
ROOT=Path(__file__).resolve().parents[3]; E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src"))
import experiment as e
from paired_robustness import reconstruct_candidate,predict_candidate,load_ndmi_calibration,predict_ndmi
def features(r):
    ix=e.build_indices(r); return np.column_stack([r,ix.to_numpy(float)])
def hard_invalid(r):
    x=np.asarray(r,float); return (~np.isfinite(x).all(axis=1)) | (x.min(axis=1)<-0.1) | (x.max(axis=1)>1.2)
def run(a):
    t=time.monotonic(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    srf=e.load_srf(a.srf)
    _,train_y,train_r=e.make_design(a.n,a.seed,srf)
    _,val_y,val_r=e.make_design(a.n,a.seed+1,srf)
    scaler=StandardScaler().fit(features(train_r))
    xt=scaler.transform(features(train_r)); xv=scaler.transform(features(val_r))
    nn=NearestNeighbors(n_neighbors=min(10,len(xt)),algorithm="auto").fit(xt)
    val_score=nn.kneighbors(xv)[0][:,-1]
    threshold=float(np.quantile(val_score,0.99))
    cand=reconstruct_candidate(a.candidate); intercept,slope=load_ndmi_calibration(a.baseline)
    challenges=[]
    # independent in-domain and near-boundary sets
    _,yin,rin=e.make_design(a.n,a.seed+2,srf); challenges.append(("in_domain",yin,rin,0))
    _,yb,rb=e.make_design(a.n,a.seed+3,srf,parameter_ranges={"cw":(0.045,0.05),"lai":(6.5,8.0)}); challenges.append(("near_boundary",yb,rb,0))
    # physically meaningful numerical extrapolation stress tests; not empirical crop ranges
    from retrieval_core import sample_truths,forward
    for name,key,lo,hi in [("cw_extrapolation","cw",0.0505,0.06),("lai_extrapolation","lai",8.05,9.0),("cab_extrapolation","cab",101,120)]:
        ps=sample_truths(a.n,a.seed+10+len(challenges))
        for q in ps: q[key]=float(np.random.default_rng(a.seed+99+len(challenges)).uniform(lo,hi))
        refl=np.vstack([forward(q,srf) for q in ps]); y=e.targets_from_parameters(ps)
        challenges.append((name,y,refl,1))
    # spectral corruption is a separate challenge class.
    _,yn,rn=e.make_design(a.n,a.seed+20,srf)
    corrupt=rn+np.random.default_rng(a.seed+21).normal(0,0.02,rn.shape)
    challenges.append(("spectral_noise_0.02",yn,corrupt,1))
    rows=[]
    for name,y,r,label in challenges:
        invalid=hard_invalid(r); score=nn.kneighbors(scaler.transform(features(np.nan_to_num(r,nan=0,posinf=0,neginf=0))))[0][:,-1]
        accepted=(score<=threshold)&(~invalid)
        pred=predict_candidate(cand,r)
        ndmi=predict_ndmi(r,intercept,slope)
        for i in range(len(r)):
            rows.append({"challenge":name,"sample_id":i,"known_ood":label,"domain_score":float(score[i]),"accepted":bool(accepted[i]),"hard_invalid":bool(invalid[i]),"reason_code":1 if invalid[i] else (0 if accepted[i] else 2),"cwc_prediction_kg_m2":float(pred[i]) if accepted[i] else np.nan,"ndmi_prediction_kg_m2":float(ndmi[i]) if accepted[i] else np.nan,"reference_cwc_kg_m2":float(y["cwc_kg_m2"].iloc[i])})
    df=pd.DataFrame(rows); df.to_csv(out/"challenge_predictions.csv",index=False)
    valid=df[~df.hard_invalid]; y=valid.known_ood.astype(int); s=valid.domain_score
    # Threshold calibration uses only the independent in-domain validation distribution.
    metrics={"threshold":threshold,"validation_quantile":0.99,"false_rejection_in_domain":float((valid[valid.known_ood==0].accepted==False).mean()),"false_acceptance_ood":float(valid[valid.known_ood==1].accepted.mean()),"ood_auroc":float(roc_auc_score(y,s)) if y.nunique()==2 else None,"ood_average_precision":float(average_precision_score(y,s)) if y.nunique()==2 else None,"balanced_accuracy":float(balanced_accuracy_score(y,(s>threshold).astype(int))) if y.nunique()==2 else None}
    # Coverage-risk curve over accepted predictions, no fitting on challenge labels.
    risk=[]
    for q in (0.5,0.7,0.8,0.9,0.95,0.99,1.0):
        cutoff=float(np.quantile(val_score,q)); keep=(valid.domain_score<=cutoff)&(valid.known_ood==0)
        sub=valid[keep].dropna(subset=["cwc_prediction_kg_m2"])
        err=sub.cwc_prediction_kg_m2-sub.reference_cwc_kg_m2
        risk.append({"validation_score_quantile":q,"threshold":cutoff,"coverage":float(len(sub)/max(1,(valid.known_ood==0).sum())),"rmse":float(np.sqrt(np.mean(err**2))) if len(err) else None,"mae":float(np.mean(np.abs(err))) if len(err) else None})
    pd.DataFrame(risk).to_csv(out/"coverage_risk.csv",index=False)
    np.savez_compressed(out/"detector_bundle.npz",train_features=xt,mean=scaler.mean_,scale=scaler.scale_,threshold=threshold,feature_count=xt.shape[1],candidate_sha256=hashlib.sha256(a.candidate.read_bytes()).hexdigest())
    (out/"summary.json").write_text(json.dumps({"experiment":"08_applicability_domain","status":"synthetic_execution","n_train":a.n,"threshold":metrics,"elapsed_seconds":time.monotonic()-t,"detector":"standardized 10-neighbour distance on 10 reflectance bands + 9 spectral indices","limitations":["Synthetic-only domain calibration; not field or real-scene accuracy.","Threshold is calibrated on in-domain validation only.","OOD challenge ranges are numerical stress tests, not crop priors.","Domain score is not a prediction interval."]},indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--srf",type=Path,default=ROOT/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv"); p.add_argument("--candidate",type=Path,default=E6/"outputs/main_s2a_20261219/symbolic_candidate.json"); p.add_argument("--baseline",type=Path,default=E6/"outputs/main_s2a_20261219/baseline_benchmark.csv"); p.add_argument("--n",type=int,default=512); p.add_argument("--seed",type=int,default=8008); p.add_argument("--out",type=Path,required=True); a=p.parse_args()
    if not a.candidate.is_file() or not a.baseline.is_file(): p.error("Frozen Experiment 06 candidate and baseline artifacts are required")
    run(a)
if __name__=="__main__": main()
