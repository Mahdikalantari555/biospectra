"""Train the F1 12-member five-neuron LAI/Cw MLP on synthetic PROSAIL-D.

From repository root:
  PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/11_retrieval_mlp/train.py \
    --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
    --out experiments/11_retrieval_mlp/outputs/main_20261221/model.joblib
"""
from __future__ import annotations
import argparse,json,sys,time
from pathlib import Path
import joblib
import numpy as np
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments"/"shared"))
from retrieval_core import forward,load_srf,sample_truths
from biospectra.retrieval import MLPEnsemble,build_features

def run(args):
    started=time.perf_counter()
    if args.samples<100: raise ValueError("--samples must be >= 100")
    if args.models<2 or args.max_iter<1: raise ValueError("--models>=2 and --max-iter>=1 required")
    srf=load_srf(args.srf); truths=sample_truths(args.samples,args.seed)
    rng=np.random.default_rng(args.seed+101)
    reflectance=np.empty((args.samples,10),np.float32)
    geometry=np.empty((args.samples,3),np.float64)
    targets=np.empty((args.samples,2),np.float32)
    for i,params in enumerate(truths):
        geometry[i]=[rng.uniform(5,60),rng.uniform(0,15),rng.uniform(0,180)]
        reflectance[i]=forward({**params,"tts":geometry[i,0],"tto":geometry[i,1],"psi":geometry[i,2]},srf)
        targets[i]=[params["lai"],params["cw"]]
        if (i+1)%5000==0 or i+1==args.samples: print(f"PROSAIL {i+1}/{args.samples}",flush=True)
    features=build_features(reflectance,geometry); order=rng.permutation(args.samples)
    train_end=int(args.samples*.70); validation_end=int(args.samples*.85)
    train_ids,validation_ids,test_ids=order[:train_end],order[train_end:validation_end],order[validation_end:]
    model=MLPEnsemble.fit(features[train_ids],targets[train_ids],n_models=args.models,
                          hidden_neurons=5,seed=args.seed,max_iter=args.max_iter)
    metrics={}
    for label,ids in (("validation",validation_ids),("locked_test",test_ids)):
        pred=model.predict(features[ids])["mean"]; metrics[label]={}
        for j,name in enumerate(("LAI","Cw_cm")):
            metrics[label][name]={
                "rmse":float(np.sqrt(mean_squared_error(targets[ids,j],pred[:,j]))),
                "mae":float(mean_absolute_error(targets[ids,j],pred[:,j])),
                "r2":float(r2_score(targets[ids,j],pred[:,j])),
            }
    model.metadata.update({
        "seed":args.seed,"prosail_version":"D","srf":str(args.srf),
        "synthetic_sample_count":args.samples,
        "split":{"train":len(train_ids),"validation":len(validation_ids),"locked_test":len(test_ids)},
        "metrics":metrics,"elapsed_seconds":round(time.perf_counter()-started,2),
        "evidence_scope":"synthetic PROSAIL-D holdout only; no field or satellite validation",
    })
    args.out.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump(model.to_artifact(),args.out,compress=3)
    report=args.out.with_suffix(".training.json")
    report.write_text(json.dumps(model.metadata,indent=2)+"\\n",encoding="utf-8")
    return {"model":str(args.out),"report":str(report),**model.metadata}

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    p.add_argument("--samples",type=int,default=80460); p.add_argument("--models",type=int,default=12)
    p.add_argument("--max-iter",type=int,default=500); p.add_argument("--seed",type=int,default=42)
    return p

if __name__=="__main__":
    print(json.dumps(run(parser().parse_args()),indent=2),flush=True)
