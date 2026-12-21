"""Scale-aware local identifiability diagnostics for synthetic twin studies."""
from __future__ import annotations
import numpy as np
from numpy.typing import ArrayLike

def identifiability_report(
    sensitivity: ArrayLike, *, parameter_scales: ArrayLike | None = None,
    relative_tolerance: float = 1e-6,
) -> dict[str, object]:
    """Assess local sensitivity rank after scaling; not global identifiability."""
    jac = np.asarray(sensitivity, dtype=np.float64)
    if jac.ndim != 2 or min(jac.shape) < 1 or not np.all(np.isfinite(jac)):
        raise ValueError("sensitivity must be a finite 2-D matrix")
    if not 0 < relative_tolerance < 1:
        raise ValueError("relative_tolerance must be in (0, 1)")
    scales = np.ones(jac.shape[1]) if parameter_scales is None else np.asarray(parameter_scales,dtype=np.float64)
    if scales.shape != (jac.shape[1],) or not np.all(np.isfinite(scales)) or np.any(scales<=0):
        raise ValueError("parameter_scales must be positive finite values per column")
    singular = np.linalg.svd(jac*scales[None,:],compute_uv=False)
    threshold = relative_tolerance*singular[0] if singular.size else 0.0
    rank = int(np.count_nonzero(singular>threshold))
    full_rank = rank == jac.shape[1]
    condition = float(singular[0]/singular[-1]) if full_rank and singular.size and singular[-1]>0 else None
    return {
        "n_observables": int(jac.shape[0]), "n_parameters": int(jac.shape[1]),
        "rank": rank, "full_column_rank": full_rank,
        "singular_values": singular.tolist(), "condition_number": condition,
        "condition_number_finite": condition is not None,
        "relative_tolerance": relative_tolerance, "parameter_scales": scales.tolist(),
        "interpretation": "local sensitivity rank only; not global identifiability or calibrated uncertainty",
    }
