"""Validation-only empirical abstention and coverage-risk diagnostics."""
from __future__ import annotations
import numpy as np
from numpy.typing import ArrayLike,NDArray

def coverage_risk_curve(scores:ArrayLike,errors:ArrayLike)->dict[str,list[float]]:
    """Return empirical risk at unique score thresholds; tied scores stay together."""
    score,error=np.asarray(scores,dtype=np.float64),np.asarray(errors,dtype=np.float64)
    if score.ndim!=1 or error.shape!=score.shape or score.size==0:
        raise ValueError("scores and errors must be non-empty 1-D arrays of equal length")
    if not np.all(np.isfinite(score)) or not np.all(np.isfinite(error)) or np.any(error<0):
        raise ValueError("scores/errors must be finite and errors non-negative")
    order=np.argsort(score,kind="mergesort")
    sorted_scores,sorted_errors=score[order],error[order]
    starts=np.r_[0,np.flatnonzero(np.diff(sorted_scores))+1]
    counts=np.diff(np.r_[starts,score.size])
    grouped_errors=np.add.reduceat(sorted_errors,starts)
    accepted=np.cumsum(counts); cumulative_error=np.cumsum(grouped_errors)
    return {"threshold":sorted_scores[starts].tolist(),"coverage":(accepted/score.size).tolist(),
            "risk":(cumulative_error/accepted).tolist(),"accepted_count":accepted.tolist()}

def calibrate_abstention(validation_scores:ArrayLike,validation_errors:ArrayLike,*,
    maximum_empirical_risk:float,minimum_accepted:int=10)->dict[str,float|int|str|None]:
    """Choose highest validation coverage meeting a mean-error cap; no future guarantee."""
    if not np.isfinite(maximum_empirical_risk) or maximum_empirical_risk<0:
        raise ValueError("maximum_empirical_risk must be finite and >= 0")
    if minimum_accepted<1: raise ValueError("minimum_accepted must be >= 1")
    curve=coverage_risk_curve(validation_scores,validation_errors)
    candidates=[i for i,risk in enumerate(curve["risk"])
        if curve["accepted_count"][i]>=minimum_accepted and risk<=maximum_empirical_risk]
    if not candidates:
        return {"threshold":None,"validation_coverage":0.0,"validation_risk":None,
                "accepted_count":0,"status":"no_threshold_meets_empirical_risk"}
    index=candidates[-1]
    return {"threshold":float(curve["threshold"][index]),
        "validation_coverage":float(curve["coverage"][index]),
        "validation_risk":float(curve["risk"][index]),
        "accepted_count":int(curve["accepted_count"][index]),
        "status":"calibrated_on_validation_only"}

def apply_abstention(scores:ArrayLike,threshold:float|None)->NDArray[np.bool_]:
    score=np.asarray(scores,dtype=np.float64)
    if score.ndim!=1 or not np.all(np.isfinite(score)):
        raise ValueError("scores must be a finite 1-D array")
    if threshold is None: return np.zeros(score.shape,dtype=bool)
    if np.isnan(threshold): raise ValueError("threshold must not be NaN")
    return score<=threshold
