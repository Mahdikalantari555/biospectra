"""Run F2 local initial-state sensitivity twins; no data or PROSAIL required."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from biospectra.temporal import CanopyWaterProcess,identifiability_report,finite_difference_jacobian

def main():
    model=CanopyWaterProcess()
    dry=np.column_stack((np.full(30,8.),np.zeros(30),np.full(30,5.)))
    wet=np.column_stack((np.full(30,8.),np.full(30,8.),np.full(30,3.)))
    scenarios={}
    for name,forcing in (("drydown",dry),("wet",wet)):
        def output(initial): return model.simulate(initial,forcing)[1:,:2].ravel()
        scenarios[name]=identifiability_report(finite_difference_jacobian(output,[1.,.02,.75]))
    no_growth=np.zeros((30,3))
    def lai_only(initial): return model.simulate(initial,no_growth)[1:,0]
    scenarios["no_growth_lai_only_negative_control"]=identifiability_report(
        finite_difference_jacobian(lai_only,[1.,.02,.75]))
    payload={"experiment":"12_twin_identifiability","evidence":"synthetic_process_model_only",
        "seed":42,"scenarios":scenarios,"limitations":[
        "No PROSAIL forward model or real observations are used.",
        "Local initial-state sensitivity is not global parameter identifiability.",
        "Process parameters are illustrative and uncalibrated."]}
    out=Path("experiments/12_twin_identifiability/outputs/synthetic"); out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,indent=2,allow_nan=False)+"\\n",encoding="utf-8")
    print(json.dumps(payload,indent=2,allow_nan=False))

if __name__=="__main__": main()
