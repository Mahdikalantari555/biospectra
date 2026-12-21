"""Run F3 synthetic EKF/RTS gap-reconstruction smoke experiment."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from biospectra.temporal import CanopyWaterProcess,ekf_rts_smoother,observe_canopy_state

def main():
    rng=np.random.default_rng(42); model=CanopyWaterProcess()
    forcing=np.column_stack((np.full(120,9.),np.where(np.arange(120)%17==0,12.,.5),np.full(120,3.5)))
    truth=model.simulate([.6,.018,.82],forcing)
    observations=truth[1:,:2]+rng.normal(0.,[.08,.002],size=(120,2))
    observations[25:43]=np.nan; observations[80:91,1]=np.nan
    result=ekf_rts_smoother(observations,forcing,[.55,.019,.78],
        np.diag([.1,1e-5,.08]),np.diag([.001,1e-7,.001]),
        np.diag([.08**2,.002**2]),lambda x,u:model.step(x,u),observe_canopy_state)
    error=result.smoothed_state-truth
    metrics={
        "lai_rmse":float(np.sqrt(np.mean(error[:,0]**2))),
        "cw_rmse_cm":float(np.sqrt(np.mean(error[:,1]**2))),
        "storage_rmse_fraction":float(np.sqrt(np.mean(error[:,2]**2))),
        "missing_full_observation_days":int(np.count_nonzero(~result.observed.any(axis=1))),
        "partial_or_full_missing_channels":int(np.count_nonzero(~result.observed)),
        "minimum_smoothed_covariance_eigenvalue":float(min(np.linalg.eigvalsh(p).min() for p in result.smoothed_covariance)),
    }
    payload={"experiment":"13_kalman_smoother","evidence":"synthetic_process_model_only",
        "seed":42,"metrics":metrics,"limitations":[
        "Same process model generates and filters the twin.",
        "No field or satellite accuracy is implied.",
        "Gaussian filter covariance is not empirically calibrated."]}
    out=Path("experiments/13_kalman_smoother/outputs/synthetic"); out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,indent=2)+"\\n",encoding="utf-8")
    print(json.dumps(payload,indent=2))

if __name__=="__main__": main()
