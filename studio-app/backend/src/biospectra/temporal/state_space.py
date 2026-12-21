"""Daily canopy-water process primitives for temporal CWC retrieval."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable
import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]

def _vector(value: ArrayLike, size: int, name: str) -> FloatArray:
    out = np.asarray(value, dtype=np.float64)
    if out.shape != (size,) or not np.all(np.isfinite(out)):
        raise ValueError(f"{name} must be a finite vector of shape ({size},)")
    return out

def cwc_green_kg_m2(cw_cm: ArrayLike, lai: ArrayLike) -> FloatArray:
    """Leaf-green CWC = 10 * Cw[cm] * LAI, kg m-2 ground; excludes stems/sheaths."""
    cw, leaf_area = np.asarray(cw_cm, dtype=np.float64), np.asarray(lai, dtype=np.float64)
    if not np.all(np.isfinite(cw)) or not np.all(np.isfinite(leaf_area)):
        raise ValueError("Cw and LAI must be finite")
    if np.any(cw < 0) or np.any(leaf_area < 0):
        raise ValueError("Cw and LAI must be non-negative")
    return 10.0 * cw * leaf_area

@dataclass(frozen=True, slots=True)
class ProcessParameters:
    lai_max: float = 6.0
    lai_growth_per_gdd: float = 0.012
    lai_senescence_per_day: float = 0.002
    water_stress_threshold: float = 0.35
    cw_max_cm: float = 0.03
    cw_relaxation_days: float = 5.0
    soil_capacity_mm: float = 180.0
    kc_min: float = 0.25
    kc_max: float = 1.15

    def __post_init__(self) -> None:
        for name in ("lai_max","lai_growth_per_gdd","cw_max_cm","cw_relaxation_days","soil_capacity_mm","kc_max"):
            value = getattr(self,name)
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and > 0")
        if not np.isfinite(self.lai_senescence_per_day) or self.lai_senescence_per_day < 0:
            raise ValueError("lai_senescence_per_day must be finite and >= 0")
        if not 0 <= self.water_stress_threshold <= 1:
            raise ValueError("water_stress_threshold must be in [0, 1]")
        if not 0 <= self.kc_min <= self.kc_max:
            raise ValueError("Kc bounds are invalid")

@dataclass(frozen=True, slots=True)
class CanopyWaterProcess:
    """Daily process; forcing is [GDD, rain_mm, ET0_mm, optional irrigation_mm]."""
    parameters: ProcessParameters = ProcessParameters()

    @staticmethod
    def water_response(storage: float, threshold: float) -> float:
        if threshold >= 1.0:
            return float(storage >= 1.0)
        return float(np.clip((storage-threshold)/(1.0-threshold),0.0,1.0))

    def step(self,state:ArrayLike,forcing:ArrayLike,dt_days:float=1.0)->FloatArray:
        x=_vector(state,3,"state")
        u=np.asarray(forcing,dtype=np.float64)
        if u.shape not in ((3,),(4,)) or not np.all(np.isfinite(u)):
            raise ValueError("forcing must be finite [GDD, rain_mm, ET0_mm, optional irrigation_mm]")
        if dt_days<=0 or not np.isfinite(dt_days):
            raise ValueError("dt_days must be finite and > 0")
        lai,cw,storage=x; p=self.parameters
        if lai<0 or cw<0 or not 0<=storage<=1:
            raise ValueError("state must satisfy LAI>=0, Cw>=0 and S in [0, 1]")
        gdd,precipitation,et0=u[:3]
        irrigation=float(u[3]) if u.size==4 else 0.0
        if min(gdd,precipitation,et0,irrigation)<0:
            raise ValueError("forcing values must be non-negative")
        stress=self.water_response(storage,p.water_stress_threshold)
        growth=p.lai_growth_per_gdd*gdd*(1.0-min(lai/p.lai_max,1.0))*stress
        senescence=p.lai_senescence_per_day*lai*dt_days
        lai_next=max(0.0,lai+growth-senescence)
        cw_target=p.cw_max_cm*(0.65+0.35*stress)
        relaxation=1.0-np.exp(-dt_days/p.cw_relaxation_days)
        cw_next=max(0.0,cw+relaxation*(cw_target-cw))
        kc=p.kc_min+(p.kc_max-p.kc_min)*min(lai/p.lai_max,1.0)
        storage_next=np.clip(storage+(precipitation+irrigation-et0*kc*(0.35+0.65*stress))/p.soil_capacity_mm,0.0,1.0)
        return np.array([lai_next,cw_next,storage_next],dtype=np.float64)

    def simulate(self,initial_state:ArrayLike,forcings:ArrayLike)->FloatArray:
        inputs=np.asarray(forcings,dtype=np.float64)
        if inputs.ndim!=2 or inputs.shape[1] not in (3,4) or not np.all(np.isfinite(inputs)):
            raise ValueError("forcings must be a finite (time, 3) or (time, 4) array")
        states=np.empty((inputs.shape[0]+1,3),dtype=np.float64)
        states[0]=_vector(initial_state,3,"initial_state")
        for index,forcing in enumerate(inputs):
            states[index+1]=self.step(states[index],forcing)
        return states

def observe_canopy_state(state:ArrayLike)->FloatArray:
    """Satellite retrieval observation operator: [LAI, Cw], no direct S."""
    return _vector(state,3,"state")[:2].copy()

def finite_difference_jacobian(function:Callable[[FloatArray],ArrayLike],point:ArrayLike,*,step:float=1e-5)->FloatArray:
    """Central finite-difference Jacobian with scale-aware perturbations.

    Parameters constrained to a closed domain (e.g. ``lai_senescence_per_day >= 0``)
    cannot always be perturbed symmetrically without leaving the domain.  When a
    symmetric perturbation raises or returns non-finite values, a one-sided
    forward difference is used for that column, which is the mathematically
    correct derivative at a domain boundary.
    """
    x=np.asarray(point,dtype=np.float64)
    if x.ndim!=1 or not np.all(np.isfinite(x)) or not np.isfinite(step) or step<=0:
        raise ValueError("point must be a finite vector and step must be finite and > 0")
    base=np.asarray(function(x),dtype=np.float64)
    if base.ndim!=1 or not np.all(np.isfinite(base)):
        raise ValueError("function must return a finite vector")
    jac=np.empty((base.size,x.size),dtype=np.float64)
    for col in range(x.size):
        delta=step*max(1.0,abs(float(x[col])))
        plus,minus=x.copy(),x.copy(); plus[col]+=delta; minus[col]-=delta
        try:
            high=np.asarray(function(plus),dtype=np.float64)
        except Exception:
            high=None
        try:
            low=np.asarray(function(minus),dtype=np.float64)
        except Exception:
            low=None
        if high is None or low is None:
            if high is None and low is None:
                raise ValueError("function raised for both ± perturbations at column %d" % col)
            if high is None:
                # Only the plus side is valid: backward difference at an upper bound.
                jac[:,col]=(base-low)/delta
            else:
                # Only the minus side is valid: forward difference at a lower bound.
                jac[:,col]=(high-base)/delta
            continue
        if high.shape!=base.shape or low.shape!=base.shape:
            raise ValueError("function output shape changed during finite differences")
        if not np.all(np.isfinite(high)) or not np.all(np.isfinite(low)):
            raise ValueError("function returned non-finite finite-difference values")
        jac[:,col]=(high-low)/(2*delta)
    return jac
