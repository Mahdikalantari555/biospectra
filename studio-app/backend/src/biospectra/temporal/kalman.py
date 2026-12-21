"""Extended Kalman filtering and Rauch–Tung–Striebel smoothing."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable
import numpy as np
from numpy.typing import ArrayLike, NDArray
from .state_space import finite_difference_jacobian

FloatArray = NDArray[np.float64]

def _covariance(value: ArrayLike, size: int, name: str) -> FloatArray:
    matrix = np.asarray(value, dtype=np.float64)
    if matrix.shape != (size, size) or not np.all(np.isfinite(matrix)):
        raise ValueError(f"{name} must be a finite ({size}, {size}) matrix")
    if not np.allclose(matrix, matrix.T, atol=1e-10):
        raise ValueError(f"{name} must be symmetric")
    if np.linalg.eigvalsh(matrix).min() < -1e-10:
        raise ValueError(f"{name} must be positive semidefinite")
    return matrix.copy()

def _stabilize(matrix: FloatArray) -> FloatArray:
    out = 0.5 * (matrix + matrix.T)
    values, vectors = np.linalg.eigh(out)
    if values.min() < 0:
        out = (vectors * np.maximum(values, 0.0)) @ vectors.T
    return 0.5 * (out + out.T)

def _solve_psd(matrix: FloatArray, rhs: FloatArray) -> FloatArray:
    """Solve a symmetric PSD system, including deterministic/singular cases."""
    eigenvalues = np.linalg.eigvalsh(matrix)
    scale = max(float(np.max(np.abs(eigenvalues))), 1.0)
    if eigenvalues.min() > np.finfo(np.float64).eps * scale * matrix.shape[0]:
        return np.linalg.solve(matrix, rhs)
    return np.linalg.pinv(matrix, hermitian=True) @ rhs

@dataclass(frozen=True, slots=True)
class SmootherResult:
    filtered_state: FloatArray
    filtered_covariance: FloatArray
    predicted_state: FloatArray
    predicted_covariance: FloatArray
    smoothed_state: FloatArray
    smoothed_covariance: FloatArray
    innovations: FloatArray
    innovation_covariance: FloatArray
    observed: NDArray[np.bool_]

def ekf_rts_smoother(
    observations: ArrayLike, forcings: ArrayLike, initial_state: ArrayLike,
    initial_covariance: ArrayLike, process_covariance: ArrayLike,
    observation_covariance: ArrayLike,
    transition: Callable[[FloatArray, FloatArray], ArrayLike],
    observation: Callable[[FloatArray], ArrayLike], *,
    transition_jacobian: Callable[[FloatArray, FloatArray], ArrayLike] | None = None,
    observation_jacobian: Callable[[FloatArray], ArrayLike] | None = None,
) -> SmootherResult:
    """EKF + RTS smoother. NaN channels are missing; infinite observations are invalid.

    Covariances are Gaussian approximations and require external calibration
    before they can be interpreted as empirical uncertainty intervals.
    """
    y, u = np.asarray(observations, dtype=np.float64), np.asarray(forcings, dtype=np.float64)
    x0 = np.asarray(initial_state, dtype=np.float64)
    if y.ndim != 2 or u.ndim != 2 or y.shape[0] != u.shape[0]:
        raise ValueError("observations and forcings must be 2-D with equal time length")
    if y.shape[0] == 0 or y.shape[1] == 0 or u.shape[1] == 0:
        raise ValueError("at least one time step, observation channel and forcing are required")
    if np.isinf(y).any():
        raise ValueError("observations may contain NaN for missing values, not infinity")
    if not np.all(np.isfinite(u)):
        raise ValueError("forcings must be finite")
    if x0.ndim != 1 or x0.size == 0 or not np.all(np.isfinite(x0)):
        raise ValueError("initial_state must be a non-empty finite vector")
    n, m, count = x0.size, y.shape[1], y.shape[0]
    p0 = _covariance(initial_covariance, n, "initial_covariance")
    q = _covariance(process_covariance, n, "process_covariance")
    r = _covariance(observation_covariance, m, "observation_covariance")
    h0 = np.asarray(observation(x0), dtype=np.float64)
    if h0.shape != (m,) or not np.all(np.isfinite(h0)):
        raise ValueError("observation function output does not match observation width")
    xf, pf = np.empty((count+1,n)), np.empty((count+1,n,n))
    xp, pp = np.empty((count+1,n)), np.empty((count+1,n,n))
    innovations = np.full((count,m), np.nan)
    innovation_cov = np.full((count,m,m), np.nan)
    observed = np.zeros((count,m), dtype=bool)
    xf[0], pf[0], xp[0], pp[0] = x0, p0, x0, p0
    for k in range(count):
        f = lambda state: np.asarray(transition(state, u[k]), dtype=np.float64)
        fj = (np.asarray(transition_jacobian(xf[k],u[k]),dtype=np.float64)
              if transition_jacobian else finite_difference_jacobian(f,xf[k]))
        if fj.shape != (n,n) or not np.all(np.isfinite(fj)):
            raise ValueError("transition Jacobian has invalid shape or values")
        xp[k+1] = f(xf[k])
        if xp[k+1].shape != (n,) or not np.all(np.isfinite(xp[k+1])):
            raise ValueError("transition returned invalid state")
        pp[k+1] = _stabilize(fj@pf[k]@fj.T+q)
        valid = np.isfinite(y[k])
        observed[k] = valid
        if not np.any(valid):
            xf[k+1], pf[k+1] = xp[k+1], pp[k+1]
            continue
        h = lambda state: np.asarray(observation(state),dtype=np.float64)
        predicted_observation = h(xp[k+1])
        if predicted_observation.shape != (m,) or not np.all(np.isfinite(predicted_observation)):
            raise ValueError("observation function returned invalid values")
        hj = (np.asarray(observation_jacobian(xp[k+1]),dtype=np.float64)
              if observation_jacobian else finite_difference_jacobian(h,xp[k+1]))
        if hj.shape != (m,n) or not np.all(np.isfinite(hj)):
            raise ValueError("observation Jacobian has invalid shape or values")
        indices = np.flatnonzero(valid)
        hs, rs = hj[indices], r[np.ix_(indices,indices)]
        innovation = y[k,indices]-predicted_observation[indices]
        si = _stabilize(hs@pp[k+1]@hs.T+rs)
        gain = _solve_psd(si,hs@pp[k+1]).T
        xf[k+1] = xp[k+1]+gain@innovation
        identity = np.eye(n)
        pf[k+1] = _stabilize((identity-gain@hs)@pp[k+1]@(identity-gain@hs).T+gain@rs@gain.T)
        innovations[k,indices] = innovation
        innovation_cov[k][np.ix_(indices,indices)] = si
    xs, ps = xf.copy(), pf.copy()
    for k in range(count-1,-1,-1):
        f = lambda state: np.asarray(transition(state,u[k]),dtype=np.float64)
        fj = (np.asarray(transition_jacobian(xf[k],u[k]),dtype=np.float64)
              if transition_jacobian else finite_difference_jacobian(f,xf[k]))
        gain = _solve_psd(pp[k+1],fj@pf[k]).T
        xs[k] = xf[k]+gain@(xs[k+1]-xp[k+1])
        ps[k] = _stabilize(pf[k]+gain@(ps[k+1]-pp[k+1])@gain.T)
    return SmootherResult(xf,pf,xp,pp,xs,ps,innovations,innovation_cov,observed)
