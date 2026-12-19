"""Experiment 03: PROSAIL-D hierarchical retrieval robustness benchmark (synthetic)."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"shared"))
from retrieval_core import (load_srf,load_detector_srfs,forward,invert_hierarchical,
                            sample_truths,write_json,cwc_kg_m2,DEFAULTS,BOUNDS)

def run(args):
    srf=load_srf(args.srf)
    out=Path(args.out); out.mkdir(parents=True,exist_ok=False)
    truths=sample_truths(args.samples,args.seed)
    scenarios=("matched","geometry_mismatch","soil_mismatch","cross_model","combined_mismatch")
    rows=[]; coverage=[]
    for scenario in scenarios:
        for i,truth in enumerate(truths):
            actual={**DEFAULTS,**truth}
            version="D"
            if scenario in ("geometry_mismatch","combined_mismatch"):
                actual.update(tts=42.0,tto=8.0,psi=25.0)
            if scenario in ("soil_mismatch","combined_mismatch"):
                actual.update(rsoil=min(2.0,truth["rsoil"]*1.25),psoil=np.clip(truth["psoil"]+0.15,0,1))
            if scenario=="cross_model": version="5"
            if scenario=="combined_mismatch": version="5"
            obs=forward(actual,srf,version)
            obs=obs+np.random.default_rng(args.seed*10000+i).normal(0,args.noise_sigma,10)
            result=invert_hierarchical(obs,srf,geometry={"tts":30,"tto":0,"psi":0},
                noise_sigma=args.noise_sigma,n_starts=args.starts,seed=args.seed+i,
                prior_scale=args.prior_scale,forward_version="D")
            est=result["estimates"]
            err=est["cw"]-truth["cw"]
            se=result["uncertainty_local_se"].get("cw",float("nan"))
            rows.append({"scenario":scenario,"sample":i,"truth_cw_cm":truth["cw"],
                "retrieved_cw_cm":est["cw"],"cw_error_cm":err,"abs_error_cm":abs(err),
                "truth_lai":truth["lai"],"retrieved_lai":est["lai"],
                "truth_cwc_kg_m2":cwc_kg_m2(truth["cw"],truth["lai"]),
                "retrieved_cwc_kg_m2":cwc_kg_m2(est["cw"],est["lai"]),
                "spectral_rmse":result["spectral_rmse"],"local_se_cw":se,
                "multistart_sd_cw":result["multistart_sd"]["cw"],
                "success":result["success"],"n_successful_starts":result["n_successful"]})
            coverage.append(abs(err)<=1.96*se if np.isfinite(se) else False)
    frame=pd.DataFrame(rows); frame.to_csv(out/"case_results.csv",index=False)
    # Reporting-only boundary flag: the optimizer may declare success while Cw sits on a bound.
    tol=1e-9
    frame["cw_lower_bound_hit"]=frame.retrieved_cw_cm<=BOUNDS["cw"][0]+tol
    frame["cw_upper_bound_hit"]=frame.retrieved_cw_cm>=BOUNDS["cw"][1]-tol
    frame["cw_boundary_hit"]=frame.cw_lower_bound_hit|frame.cw_upper_bound_hit
    frame.to_csv(out/"case_results.csv",index=False)
    # Summary metrics use converged fits only; failures stay visible in case_results.csv and counts.
    ok=frame[frame.success]
    summary=[]
    for name,g in frame.groupby("scenario"):
        c=g[g.success]; e=c.cw_error_cm.to_numpy()
        summary.append({"scenario":name,"n":len(g),"n_converged":len(c),
            "n_failed":int((~g.success).sum()),
            "n_boundary_hits":int(g.cw_boundary_hit.sum()),
            "bias_cm":float(e.mean()) if len(c) else None,
            "mae_cm":float(np.abs(e).mean()) if len(c) else None,
            "rmse_cm":float(np.sqrt(np.mean(e**2))) if len(c) else None,
            "r2":float(1-np.sum(e**2)/max(np.sum((c.truth_cw_cm-c.truth_cw_cm.mean())**2),1e-12)) if len(c) else None,
            "mean_spectral_rmse":float(c.spectral_rmse.mean()) if len(c) else None,
            "local_95_coverage":float(np.mean(np.abs(e)<=1.96*c.local_se_cw.to_numpy())) if len(c) else None,
            "success_rate":float(g.success.mean()),
            "boundary_hit_rate":float(g.cw_boundary_hit.mean())})
    write_json(out/"summary.json",{"experiment":"03_robustness_benchmark","seed":args.seed,
        "forward_model":"prosail==2.0.5; inversion PROSPECT-D + 4SAIL",
        "srf":str(args.srf),"noise_sigma_absolute_reflectance":args.noise_sigma,
        "hierarchical_stages":[["cw"],["cw","cab","car","cm","n"],
          ["cw","cab","car","cm","n","lai","lidfa","hspot"],
          ["cw","cab","car","cm","n","lai","lidfa","hspot","rsoil","psoil"]],
        "prior_scale_fraction_of_parameter_range":args.prior_scale,"scenarios":summary,
        "limitations":["Synthetic only; no field accuracy claim.","Cross-model mismatch is PROSPECT-5 truth vs PROSPECT-D inversion, not an independent field reference.",
        "Local covariance intervals are approximate; coverage is empirical and sample-size dependent."]})
    fig,ax=plt.subplots(figsize=(9,4.8))
    frame.boxplot(column="abs_error_cm",by="scenario",ax=ax,rot=20)
    ax.set_title("Cw absolute retrieval error by mismatch scenario"); ax.set_xlabel("")
    ax.set_ylabel("Absolute Cw error (cm)"); fig.suptitle("")
    fig.tight_layout(); fig.savefig(out/"cw_error_by_scenario.png",dpi=160); plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,5))
    for name,g in frame.groupby("scenario"):
        ax.scatter(g.truth_cw_cm,g.retrieved_cw_cm,s=18,alpha=.65,label=name)
    lim=[0,.05]; ax.plot(lim,lim,"k--",lw=1); ax.set(xlim=lim,ylim=lim,
        xlabel="True Cw (cm)",ylabel="Retrieved Cw (cm)",title="Cw recovery")
    ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(out/"cw_recovery.png",dpi=160); plt.close(fig)
    if args.detector_npz:
        detector_rows=[]
        # Detector perturbation is evaluated on a small, reproducible subset.
        detector_cases=truths[:min(args.detector_cases,len(truths))]
        for d in range(12):
            dsrf=load_detector_srfs(args.detector_npz,d)
            for i,t in enumerate(detector_cases):
                obs=forward(t,dsrf)+np.random.default_rng(args.seed+i).normal(0,args.noise_sigma,10)
                r=invert_hierarchical(obs,dsrf,noise_sigma=args.noise_sigma,n_starts=1,
                    seed=args.seed+i,prior_scale=args.prior_scale)
                detector_rows.append({"detector":d,"sample":i,"true_cw_cm":t["cw"],
                    "retrieved_cw_cm":r["estimates"]["cw"],"spectral_rmse":r["spectral_rmse"]})
        pd.DataFrame(detector_rows).to_csv(out/"detector_sensitivity.csv",index=False)
        fig,ax=plt.subplots(figsize=(8,4))
        pd.DataFrame(detector_rows).boxplot(column="retrieved_cw_cm",by="detector",ax=ax)
        ax.set_title("Per-detector ISRF sensitivity (relative-shape perturbation)")
        ax.set_xlabel("Detector index"); ax.set_ylabel("Retrieved Cw (cm)")
        fig.suptitle(""); fig.tight_layout(); fig.savefig(out/"detector_sensitivity.png",dpi=160); plt.close(fig)
    print(json.dumps({"out":str(out.resolve()),"summary":summary},indent=2))

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf",type=Path,required=True)
    p.add_argument("--detector-npz",type=Path)
    p.add_argument("--detector-cases",type=int,default=4)
    p.add_argument("--samples",type=int,default=24)
    p.add_argument("--starts",type=int,default=3)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--noise-sigma",type=float,default=.001)
    p.add_argument("--prior-scale",type=float,default=.35)
    p.add_argument("--out",type=Path,required=True)
    return p
if __name__=="__main__": run(parser().parse_args())
