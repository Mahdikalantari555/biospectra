"""Batched EKF/RTS for pixel ensembles (CPU-friendly temporal CWC assimilation).

The single-pixel ``ekf_rts_smoother`` remains the reference implementation. This
module vectorises the same equations over a leading pixel/ensemble dimension and
loops only over time. It supports full or partial observation channels per pixel
and keeps NaNs as missing values. Covariances are Gaussian model covariances
and require external calibration before being interpreted as empirical intervals.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .state_space import ProcessParameters, cwc_green_kg_m2

FloatArray = NDArray[np.float64]


def _as_covariance(value: ArrayLike, size: int, name: str,
                   batch: int | None = None) -> FloatArray:
    matrix = np.asarray(value, dtype=np.float64)
    if batch is None:
        if matrix.shape != (size, size):
            raise ValueError(f"{name} must have shape ({size}, {size})")
    else:
        if matrix.shape not in ((size, size), (batch, size, size)):
            raise ValueError(f"{name} must have shape ({size}, {size}) or ({batch}, {size}, {size})")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{name} must be finite")
    if np.any(np.abs(matrix - np.swapaxes(matrix, -1, -2)) > 1e-10):
        raise ValueError(f"{name} must be symmetric")
    return matrix


def _stabilize(matrix: FloatArray) -> FloatArray:
    out = 0.5 * (matrix + np.swapaxes(matrix, -1, -2))
    values, vectors = np.linalg.eigh(out)
    values = np.maximum(values, 0.0)
    out = (vectors * values[..., None, :]) @ np.swapaxes(vectors, -1, -2)
    return 0.5 * (out + np.swapaxes(out, -1, -2))


def _solve_batched(matrix: FloatArray, rhs: FloatArray) -> FloatArray:
    """Solve SPD/singular batched systems ``matrix @ x = rhs``.

    ``matrix`` has shape ``(N, m, m)`` and ``rhs`` has shape ``(N, m, k)``.
    """
    try:
        chol = np.linalg.cholesky(matrix)
        solved = np.linalg.solve(chol, rhs)
        solved = np.linalg.solve(chol.swapaxes(-1, -2), solved)
        if np.all(np.isfinite(solved)):
            return solved
    except np.linalg.LinAlgError:
        pass
    flattened = matrix.reshape(-1, matrix.shape[-1], matrix.shape[-1])
    rhs_flat = rhs.reshape(-1, matrix.shape[-1], rhs.shape[-1])
    solved = np.stack([np.linalg.pinv(m, hermitian=True) @ r for m, r in zip(flattened, rhs_flat)])
    return solved.reshape(rhs.shape)


def _process_step_vec(state: FloatArray, forcing: FloatArray,
                      params: ProcessParameters, dt_days: float) -> FloatArray:
    """Vectorised daily step; state/forcing have shape (N, 3)/(N, 4)."""
    lai, cw, storage = state[:, 0], state[:, 1], state[:, 2]
    gdd = forcing[:, 0]
    precipitation = forcing[:, 1]
    et0 = forcing[:, 2]
    irrigation = forcing[:, 3] if forcing.shape[1] > 3 else np.zeros_like(lai)
    stress = np.clip((storage - params.water_stress_threshold)
                     / (1.0 - params.water_stress_threshold), 0.0, 1.0)
    growth = (params.lai_growth_per_gdd * gdd
              * (1.0 - np.minimum(lai / params.lai_max, 1.0)) * stress)
    senescence = params.lai_senescence_per_day * lai * dt_days
    lai_next = np.maximum(0.0, lai + growth - senescence)
    cw_target = params.cw_max_cm * (0.65 + 0.35 * stress)
    relaxation = 1.0 - np.exp(-dt_days / params.cw_relaxation_days)
    cw_next = np.maximum(0.0, cw + relaxation * (cw_target - cw))
    kc = params.kc_min + (params.kc_max - params.kc_min) * np.minimum(lai / params.lai_max, 1.0)
    storage_next = np.clip(
        storage + (precipitation + irrigation - et0 * kc * (0.35 + 0.65 * stress))
        / params.soil_capacity_mm, 0.0, 1.0)
    return np.column_stack([lai_next, cw_next, storage_next])


def _transition_jacobian(state: FloatArray, forcing: FloatArray,
                        params: ProcessParameters, dt_days: float) -> FloatArray:
    """Central finite-difference Jacobian, vectorised over the leading axis."""
    base = _process_step_vec(state, forcing, params, dt_days)
    jac = np.empty((state.shape[0], 3, 3), dtype=np.float64)
    for column in range(3):
        delta = 1e-6 * max(1.0, abs(float(state[:, column].mean())))
        plus = state.copy(); minus = state.copy()
        plus[:, column] += delta
        minus[:, column] -= delta
        high = _process_step_vec(plus, forcing, params, dt_days)
        low = _process_step_vec(minus, forcing, params, dt_days)
        jac[:, :, column] = (high - low) / (2.0 * delta)
    return jac


@dataclass(frozen=True, slots=True)
class BatchSmootherResult:
    filtered_state: FloatArray
    filtered_covariance: FloatArray
    predicted_state: FloatArray
    predicted_covariance: FloatArray
    smoothed_state: FloatArray
    smoothed_covariance: FloatArray
    innovations: FloatArray
    innovation_covariance: FloatArray
    observed: NDArray[np.bool_]


def batch_ekf_rts_smoother(
    observations: ArrayLike,
    forcings: ArrayLike,
    initial_state: ArrayLike,
    initial_covariance: ArrayLike,
    process_covariance: ArrayLike,
    observation_covariance: ArrayLike,
    *,
    parameters: ProcessParameters | None = None,
    dt_days: float = 1.0,
    observation_dims: int = 2,
) -> BatchSmootherResult:
    """EKF/RTS over a leading pixel axis.

    observations: (T, N, m) with NaN for missing channels.
    forcings: (T, N, 3) or (T, N, 4) with [GDD, rain, ET0, irrigation].
    initial_state: (N, 3); initial_covariance: (N, 3, 3) or (3, 3).
    process_covariance: (3, 3) or (N, 3, 3).
    observation_covariance: (m, m) or (N, m, m).
    """
    y = np.asarray(observations, dtype=np.float64)
    u = np.asarray(forcings, dtype=np.float64)
    if y.ndim != 3 or u.ndim != 3 or y.shape[0] != u.shape[0]:
        raise ValueError("observations/forcings must be 3-D with equal time length")
    n_steps, n_pixels, n_obs = y.shape
    if n_obs != observation_dims:
        raise ValueError(f"expected {observation_dims} observation channels, got {n_obs}")
    if u.shape[1] != n_pixels or u.shape[2] not in (3, 4):
        raise ValueError("forcings must be (time, pixels, 3 or 4)")
    if not np.all(np.isfinite(u)):
        raise ValueError("forcings must be finite (use separate observation masks for gaps)")
    if np.isinf(y).any():
        raise ValueError("observations may contain NaN for missing values, not infinity")
    params = parameters or ProcessParameters()
    x0 = np.asarray(initial_state, dtype=np.float64)
    if x0.shape != (n_pixels, 3):
        raise ValueError("initial_state must have shape (pixels, 3)")
    p0 = _as_covariance(initial_covariance, 3, "initial_covariance", n_pixels)
    q = _as_covariance(process_covariance, 3, "process_covariance", n_pixels)
    r = _as_covariance(observation_covariance, n_obs, "observation_covariance", n_pixels)
    if not np.all(np.isfinite(x0)):
        raise ValueError("initial_state must be finite")

    xf = np.empty((n_steps + 1, n_pixels, 3))
    pf = np.empty((n_steps + 1, n_pixels, 3, 3))
    xp = np.empty((n_steps + 1, n_pixels, 3))
    pp = np.empty((n_steps + 1, n_pixels, 3, 3))
    innovations = np.full((n_steps, n_pixels, n_obs), np.nan)
    innovation_cov = np.full((n_steps, n_pixels, n_obs, n_obs), np.nan)
    observed = np.zeros((n_steps, n_pixels, n_obs), dtype=bool)
    xf[0], pf[0], xp[0], pp[0] = x0, p0, x0, p0

    valid = np.isfinite(y)

    for k in range(n_steps):
        forcing = u[k]
        fk = lambda s: _process_step_vec(s, forcing, params, dt_days)
        fj = _transition_jacobian(xf[k], forcing, params, dt_days)
        xp[k + 1] = fk(xf[k])
        pp[k + 1] = _stabilize(np.einsum("nij,njk,nlk->nil", fj, pf[k], fj) + q)
        xf[k + 1] = xp[k + 1].copy()
        pf[k + 1] = pp[k + 1].copy()
        valid_k = valid[k]
        observed[k] = valid_k
        groups = {
            "both": np.flatnonzero(np.all(valid_k, axis=1)),
            "lai": np.flatnonzero(valid_k[:, 0] & ~valid_k[:, 1]),
            "cw": np.flatnonzero(~valid_k[:, 0] & valid_k[:, 1]),
        }
        h_rows = {"both": np.array([0, 1]), "lai": np.array([0]), "cw": np.array([1])}
        for name, indices in groups.items():
            if indices.size == 0:
                continue
            rows = h_rows[name]
            h = np.array([np.eye(3)[row] for row in rows])  # (m, 3)
            xp_k = xp[k + 1][indices]
            pp_k = pp[k + 1][indices]
            predicted = xp_k @ h.T  # (N_g, m)
            residual = y[k, indices][:, rows] - predicted  # (N_g, m)
            if r.ndim == 3:
                rk = r[indices][:, rows][:, :, rows]
            else:
                rk = np.broadcast_to(r, (indices.size, n_obs, n_obs))[:, rows][:, :, rows]
            sph = np.einsum("ij,njk,lk->nil", h, pp_k, h)
            s = _stabilize(sph + rk)
            pht = np.einsum("nij,jk->nik", pp_k, h.T)
            gain = _solve_batched(s, pht.swapaxes(-1, -2)).swapaxes(-1, -2)  # (N_g, 3, m)
            xf[k + 1][indices] = xp_k + (gain @ residual[..., None])[..., 0]
            ik = np.eye(3)[None, :, :].repeat(indices.size, axis=0)
            temp = ik - gain @ h[None, :, :]
            pf[k + 1][indices] = _stabilize(
                np.einsum("nij,njk,nlk->nil", temp, pp_k, temp)
                + np.einsum("nij,njk,nlk->nil", gain, rk, gain)
            )
            innovations[k][np.ix_(indices, rows)] = residual
            innovation_cov[k][np.ix_(indices, rows, rows)] = s
        # Pixels with no observation keep the prediction (already assigned).
    # RTS smoother (vectorised over pixels).
    xs = xf.copy()
    ps = pf.copy()
    for k in range(n_steps - 1, -1, -1):
        forcing = u[k]
        fj = _transition_jacobian(xf[k], forcing, params, dt_days)
        a = np.einsum("nij,njk->nik", pf[k], fj.swapaxes(-1, -2))
        # c = pf F^T (pp_{k+1})^-1; solve pp^T c^T = a^T, then transpose.
        c = _solve_batched(pp[k + 1], a.swapaxes(-1, -2)).swapaxes(-1, -2)
        xs[k] = xf[k] + np.einsum("nij,nj->ni", c, xs[k + 1] - xp[k + 1])
        ps[k] = _stabilize(pf[k] + np.matmul(np.matmul(c, ps[k + 1] - pp[k + 1]),
                                             c.swapaxes(-1, -2)))
    return BatchSmootherResult(xf, pf, xp, pp, xs, ps, innovations, innovation_cov, observed)