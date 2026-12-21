"""Run F4 validation-only abstention calibration and held-out synthetic check."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from biospectra.temporal import apply_abstention,calibrate_abstention,coverage_risk_curve

def main():
    rng=np.random.default_rng(42); n=1000
    validation_score=rng.uniform(0,1,n)
    validation_error=np.maximum(0,.02+.55*validation_score**2+rng.normal(0,.015,n))
    calibrated=calibrate_abstention(validation_score,validation_error,
        maximum_empirical_risk=.08,minimum_accepted=50)
    test_score=rng.uniform(0,1,n)
    test_error=np.maximum(0,.02+.55*test_score**2+rng.normal(0,.015,n))
    accepted=apply_abstention(test_score,float(calibrated["threshold"]))
    curve=coverage_risk_curve(test_score,test_error)
    payload={"experiment":"14_abstention","evidence":"synthetic_score_error_relation","seed":42,
        "calibration":calibrated,"held_out_test":{
        "coverage":float(accepted.mean()),
        "empirical_risk":float(test_error[accepted].mean()) if accepted.any() else None,
        "accepted":int(accepted.sum()),"n":n},
        "test_curve_points":len(curve["coverage"]),
        "limitations":["Synthetic score-error relation is controlled.",
        "No finite-sample risk guarantee is provided.",
        "Real thresholds require validation data and locked independent testing."]}
    out=Path("experiments/14_abstention/outputs/synthetic"); out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,indent=2)+"\\n",encoding="utf-8")
    print(json.dumps(payload,indent=2))

if __name__=="__main__": main()
