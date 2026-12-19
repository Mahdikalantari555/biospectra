"""Shared CPU-oriented PROSAIL-D / Sentinel-2 inversion utilities for Experiments 03–04."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import qmc

WAVELENGTHS = np.arange(400.0, 2501.0, 1.0)
BANDS = ("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
BOUNDS = {
    "cw": (0.0001, 0.05), "cab": (0.0,100.0), "car": (0.0,30.0),
    "cm": (0.001,0.03), "n": (1.0,3.0), "lai": (0.05,8.0),
    "lidfa": (0.0,90.0), "hspot": (0.0,1.0), "rsoil": (0.0,2.0),
    "psoil": (0.0,1.0),
}
DEFAULTS = {"cw":0.015,"cab":40.0,"car":8.0,"cm":0.009,"n":1.5,
            "lai":3.0,"lidfa":50.0,"hspot":0.1,"rsoil":1.0,"psoil":1.0,
            "tts":30.0,"tto":0.0,"psi":0.0}
STAGES = (("cw",), ("cw","cab","car","cm","n"),
          ("cw","cab","car","cm","n","lai","lidfa","hspot"),
          ("cw","cab","car","cm","n","lai","lidfa","hspot","rsoil","psoil"))

def load_srf(path):
    frame=pd.read_csv(path)
    required={"band","wavelength_nm","response"}
    if not required.issubset(frame.columns): raise ValueError(f"SRF needs columns {sorted(required)}")
    result={}
    for band in BANDS:
        g=frame[frame.band.astype(str)==band].sort_values("wavelength_nm")
        w=g.wavelength_nm.to_numpy(float); r=g.response.to_numpy(float)
        if len(w)<2 or np.any(np.diff(w)<=0) or not np.isfinite(r).all() or np.trapezoid(r,w)<=0:
            raise ValueError(f"Invalid SRF for {band}")
        result[band]=(w,r)
    return result

def load_detector_srfs(path, detector=0):
    data=np.load(path)
    result={}
    wave=np.asarray(data["wavelength_nm"],float)
    for band in BANDS:
        key=f"{band}_detectors"
        if key not in data: raise ValueError(f"Missing {key} in detector archive")
        curves=np.asarray(data[key],float)
        if curves.ndim!=2 or curves.shape[0]<=detector: raise ValueError(f"Invalid detector array {key}")
        result[band]=(wave,curves[detector])
    return result

# The Sentinel-2 observation operator is invariant throughout a retrieval run.
# Build its normalized trapezoidal integration weights once per process/SRF.
_FORWARD_OPERATOR_CACHE = {}

def _forward_operator(srf):
    key = id(srf)
    cached = _FORWARD_OPERATOR_CACHE.get(key)
    if cached is not None and cached[0] is srf:
        return cached[1]
    trap = np.ones(WAVELENGTHS.size, dtype=float)
    trap[[0, -1]] = 0.5
    operator = np.empty((len(BANDS), WAVELENGTHS.size), dtype=float)
    for index, band in enumerate(BANDS):
        wave, response = srf[band]
        response_grid = np.interp(WAVELENGTHS, wave, response, left=0.0, right=0.0)
        weights = response_grid * trap
        area = float(weights.sum())
        if area <= 0:
            raise ValueError(f"No SRF overlap for {band}")
        operator[index] = weights / area
    operator.setflags(write=False)
    _FORWARD_OPERATOR_CACHE.clear()
    _FORWARD_OPERATOR_CACHE[key] = (srf, operator)
    return operator

def convolve(spectrum,srf):
    spectrum = np.asarray(spectrum, dtype=float).reshape(-1)
    if spectrum.shape != WAVELENGTHS.shape:
        raise ValueError(f"Expected spectrum shape {WAVELENGTHS.shape}, got {spectrum.shape}")
    # Equivalent to the previous per-band trapezoidal integral, but avoids
    # ten interp + ten reductions for every optimizer function evaluation.
    return _forward_operator(srf) @ spectrum

def forward(params,srf,version="D"):
    try: import prosail
    except ImportError as exc: raise RuntimeError("Install prosail==2.0.5 (see experiment pyproject.toml)") from exc
    p={**DEFAULTS,**params}
    spectrum=np.asarray(prosail.run_prosail(
        n=float(p["n"]),cab=float(p["cab"]),car=float(p["car"]),cbrown=0.0,
        cw=float(p["cw"]),cm=float(p["cm"]),lai=float(p["lai"]),
        lidfa=float(p["lidfa"]),hspot=float(p["hspot"]),
        tts=float(p["tts"]),tto=float(p["tto"]),psi=float(p["psi"]),
        ant=0.0,alpha=40.0,prospect_version=version,typelidf=2,lidfb=0.0,
        rsoil=float(p["rsoil"]),psoil=float(p["psoil"]),factor="SDR"
    ),float).reshape(-1)
    if spectrum.shape!=WAVELENGTHS.shape or not np.isfinite(spectrum).all():
        raise ValueError("PROSAIL returned invalid spectrum")
    # PROSAIL can marginally overshoot [0,1] at parameter extremes (numerical
    # artifact of the canopy/soil model); reflectance is physically bounded.
    spectrum=np.clip(spectrum,0.0,1.0)
    return convolve(spectrum,srf)

def invert_hierarchical(observed,srf,geometry=None,noise_sigma=0.001,n_starts=4,seed=42,
                        prior_scale=0.35,forward_version="D"):
    """Progressively release Cw -> leaf traits -> canopy -> soil; geometry stays observed/fixed."""
    geometry={k:float(v) for k,v in (geometry or {}).items()}
    rng=np.random.default_rng(seed)
    solutions=[]
    for start_id in range(max(1,n_starts)):
        estimate={**DEFAULTS,**geometry}
        if start_id:
            for key in ("cw","cab","car","cm","n","lai","lidfa","hspot","rsoil","psoil"):
                lo,hi=BOUNDS[key]; estimate[key]=float(rng.uniform(lo,hi))
        last_fit=None
        for stage_index,free in enumerate(STAGES):
            lo=np.array([BOUNDS[k][0] for k in free]); hi=np.array([BOUNDS[k][1] for k in free])
            x0=np.clip(np.array([estimate[k] for k in free]),lo+1e-10,hi-1e-10)
            def residual(x):
                p={**estimate,**dict(zip(free,x)),**geometry}
                spectral=(forward(p,srf,forward_version)-observed)/max(noise_sigma,1e-5)
                # Weak regularisation only after stage 1; disclose as stabilising priors.
                if stage_index==0: return spectral
                prior=np.array([(x[j]-DEFAULTS[k])/(prior_scale*(BOUNDS[k][1]-BOUNDS[k][0])) for j,k in enumerate(free) if k!="cw"])
                return np.r_[spectral,prior]
            last_fit=least_squares(residual,x0,bounds=(lo,hi),method="trf",max_nfev=100,
                                   x_scale="jac",ftol=1e-7,xtol=1e-7,gtol=1e-7)
            estimate.update({k:float(v) for k,v in zip(free,last_fit.x)})
        pred=forward({**estimate,**geometry},srf,forward_version)
        rmse=float(np.sqrt(np.mean((pred-observed)**2)))
        solutions.append({"estimates":estimate,"rmse":rmse,"success":bool(last_fit.success),
                          "nfev":int(last_fit.nfev),"jac":last_fit.jac,"cost":float(last_fit.cost)})
    successful=[x for x in solutions if x["success"]]
    pool=successful or solutions
    best=min(pool,key=lambda x:x["rmse"])
    starts=np.array([[s["estimates"][k] for k in ("cw","lai")] for s in pool])
    # Local covariance is diagnostic only; bounds/priors/nonlinearity can invalidate Gaussian intervals.
    jac=np.asarray(best["jac"],float)
    dof=max(1,jac.shape[0]-jac.shape[1])
    covariance=np.linalg.pinv(jac.T@jac)*max(2*best["cost"]/dof,1e-12)
    se=np.sqrt(np.maximum(np.diag(covariance),0.0))
    free=STAGES[-1]
    uncertainty={k:float(se[i]) for i,k in enumerate(free)}
    dispersion={k:float(np.std(starts[:,i],ddof=1)) if len(starts)>1 else 0.0
                for i,k in enumerate(("cw","lai"))}
    return {"estimates":best["estimates"],"spectral_rmse":best["rmse"],
            "success":best["success"],"nfev":best["nfev"],"n_successful":len(successful),
            "n_starts":len(solutions),"uncertainty_local_se":uncertainty,
            "multistart_sd":dispersion,"starts": [{k:v for k,v in s["estimates"].items()} for s in solutions]}

def cwc_kg_m2(cw_cm,lai):
    """Approximate leaf-water CWC: Cw[cm] * LAI * 10; excludes stem/sheath water."""
    return float(cw_cm)*float(lai)*10.0

def sample_truths(n,seed):
    names=("cw","cab","car","cm","n","lai","lidfa","hspot","rsoil","psoil")
    sampler=qmc.LatinHypercube(d=len(names),seed=seed)
    u=sampler.random(n)
    return [{k:float(BOUNDS[k][0]+u[i,j]*(BOUNDS[k][1]-BOUNDS[k][0]))
             for j,k in enumerate(names)} for i in range(n)]

def write_json(path,payload):
    Path(path).write_text(json.dumps(payload,indent=2,allow_nan=False),encoding="utf-8")
