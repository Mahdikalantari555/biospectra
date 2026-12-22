"""Experiment 03 scientific audit: contracts, CPU profile, sensitivity, covariance, Jacobian, profile likelihood, and per-detector ISRF."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import chi2

SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"
if str(SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(SHARED_DIR))

from retrieval_core import (  # noqa: E402
    BANDS,
    BOUNDS,
    DEFAULTS,
    STAGES,
    convolve,
    cwc_kg_m2,
    forward,
    load_detector_srfs,
    load_srf,
    sample_truths,
    write_json,
)

FREE_NAMES = STAGES[-1]
NUISANCE_NAMES = tuple(k for k in FREE_NAMES if k != "cw")
SCENARIOS = ("matched", "geometry_mismatch", "soil_mismatch", "cross_model", "combined_mismatch")
MISMATCH_GEOMETRY = {"tts": 42.0, "tto": 8.0, "psi": 25.0}
INVERSE_GEOMETRY = {"tts": 30.0, "tto": 0.0, "psi": 0.0}
BOUNDS_MIDPOINTS = {k: 0.5 * (lo + hi) for k, (lo, hi) in BOUNDS.items()}
BOUNDS_MIDPOINTS_FULL = {**DEFAULTS, **BOUNDS_MIDPOINTS}
CHI2_95_DF1 = float(chi2.ppf(0.95, df=1))
Z_95 = 1.959963984540054


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build_scenario_config(truth: dict[str, float], scenario: str) -> tuple[dict[str, float], str, dict[str, float]]:
    """Return (actual_truth_params, forward_version, inverse_geometry) matching experiment.py."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario!r}; expected one of {SCENARIOS}")
    actual = {**DEFAULTS, **truth}
    version = "D"
    if scenario in ("geometry_mismatch", "combined_mismatch"):
        actual.update(MISMATCH_GEOMETRY)
    if scenario in ("soil_mismatch", "combined_mismatch"):
        actual.update(
            rsoil=float(min(2.0, float(truth["rsoil"]) * 1.25)),
            psoil=float(np.clip(float(truth["psoil"]) + 0.15, 0.0, 1.0)),
        )
    if scenario in ("cross_model", "combined_mismatch"):
        version = "5"
    return actual, version, dict(INVERSE_GEOMETRY)


def ar1_covariance(n_bands: int, sigma: float, rho: float) -> np.ndarray:
    """Toeplitz AR(1) covariance matrix across ordered bands (NOT generic sensor noise)."""
    if not (-1.0 < rho < 1.0):
        raise ValueError(f"AR(1) rho must be in (-1, 1), got {rho}")
    idx = np.arange(n_bands)
    return (sigma ** 2) * (rho ** np.abs(idx[:, None] - idx[None, :]))


def sample_noise(
    rng: np.random.Generator,
    n_bands: int,
    sigma: float,
    noise_model: str = "white",
    rho: float = 0.0,
) -> np.ndarray:
    """Sample additive reflectance noise for either white Gaussian or AR(1) ordered-band covariance."""
    if noise_model == "white":
        return rng.normal(0.0, sigma, n_bands)
    if noise_model == "ar1":
        cov = ar1_covariance(n_bands, sigma, rho)
        chol = np.linalg.cholesky(cov)
        return chol @ rng.normal(0.0, 1.0, n_bands)
    raise ValueError(f"Unknown noise_model: {noise_model!r}")


def wilson_ci(k: int, n: int, z: float = Z_95) -> tuple[float | None, float | None]:
    """Wilson score confidence interval for binomial proportion k/n."""
    if n <= 0:
        return None, None
    p = k / n
    denom = 1.0 + (z ** 2) / n
    center = (p + (z ** 2) / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + (z ** 2) / (4.0 * n)) / n) / denom
    return max(0.0, center - half), min(1.0, center + half)


def detect_boundary_hits(estimates: dict[str, float], bounds: dict[str, tuple[float, float]] = BOUNDS, tol: float = 1e-9) -> dict[str, Any]:
    """Flag lower/upper/any boundary hits for Cw and across all 10 retrieved parameters."""
    hits = []
    for k, (lo, hi) in bounds.items():
        val = float(estimates[k])
        if val <= lo + tol:
            hits.append(f"{k}:lower")
        elif val >= hi - tol:
            hits.append(f"{k}:upper")
    cw_val = float(estimates["cw"])
    cw_lo = cw_val <= bounds["cw"][0] + tol
    cw_hi = cw_val >= bounds["cw"][1] - tol
    return {
        "cw_lower_bound_hit": bool(cw_lo),
        "cw_upper_bound_hit": bool(cw_hi),
        "cw_boundary_hit": bool(cw_lo or cw_hi),
        "n_any_param_boundary_hits": len(hits),
        "boundary_params": ";".join(hits),
    }


def compute_local_covariances(
    jac: np.ndarray,
    cost: float,
    free_names: tuple[str, ...] = FREE_NAMES,
    bounds: dict[str, tuple[float, float]] = BOUNDS,
) -> dict[str, Any]:
    """Compare unscaled Laplace (J^T J)^+, reduced-chi2 scaled s^2 (J^T J)^+, and range-scaled equivalents."""
    jac = np.asarray(jac, float)
    m, p = jac.shape
    dof = max(1, m - p)
    s2_raw = float(2.0 * cost / dof)
    s2_clamped = max(s2_raw, 1e-12)

    jtj = jac.T @ jac
    cov_unscaled_pinv = np.linalg.pinv(jtj)
    cov_reduced_pinv = cov_unscaled_pinv * s2_clamped

    ranges = np.array([bounds[k][1] - bounds[k][0] for k in free_names], dtype=float)
    jac_scaled = jac * ranges[None, :]
    jtj_scaled = jac_scaled.T @ jac_scaled
    cov_s_unscaled = np.linalg.pinv(jtj_scaled)
    cov_range_unscaled = (ranges[:, None] * cov_s_unscaled) * ranges[None, :]
    cov_range_reduced = cov_range_unscaled * s2_clamped

    _, sv_unscaled, _ = np.linalg.svd(jac, full_matrices=False)
    _, sv_scaled, _ = np.linalg.svd(jac_scaled, full_matrices=False)
    eps = np.finfo(float).eps
    tol_scaled = max(m, p) * eps * (sv_scaled[0] if sv_scaled.size else 1.0)
    rank_scaled = int(np.sum(sv_scaled > tol_scaled))
    cond_scaled = float(sv_scaled[0] / sv_scaled[-1]) if sv_scaled.size and sv_scaled[-1] > 0 else None
    cond_unscaled_jtj_raw = float(np.linalg.cond(jtj))
    cond_unscaled_jtj = cond_unscaled_jtj_raw if math.isfinite(cond_unscaled_jtj_raw) else None

    cw_idx = free_names.index("cw")

    def se_cw(mat: np.ndarray) -> float:
        return float(math.sqrt(max(float(mat[cw_idx, cw_idx]), 0.0)))

    return {
        "dof": int(dof),
        "n_residuals": int(m),
        "n_params": int(p),
        "s2_reduced_chi2_raw": s2_raw,
        "s2_reduced_chi2_clamped": s2_clamped,
        "cov_unscaled_pinv": cov_unscaled_pinv,
        "cov_reduced_pinv": cov_reduced_pinv,
        "cov_range_unscaled": cov_range_unscaled,
        "cov_range_reduced": cov_range_reduced,
        "se_cw_unscaled_pinv": se_cw(cov_unscaled_pinv),
        "se_cw_reduced_chi2_pinv": se_cw(cov_reduced_pinv),
        "se_cw_range_scaled_unscaled": se_cw(cov_range_unscaled),
        "se_cw_range_scaled_reduced_chi2": se_cw(cov_range_reduced),
        "cond_unscaled_jtj": cond_unscaled_jtj,
        "cond_scaled_jac": cond_scaled,
        "rank_scaled_jac": rank_scaled,
        "sv_min_scaled": float(sv_scaled[-1]) if sv_scaled.size else float("nan"),
        "sv_max_scaled": float(sv_scaled[0]) if sv_scaled.size else float("nan"),
        "sv_ratio_unscaled_jac": float(sv_unscaled[0] / sv_unscaled[-1]) if sv_unscaled.size and sv_unscaled[-1] > 0 else None,
    }


def _compute_chi2_parts(
    estimates: dict[str, float],
    observed: np.ndarray,
    srf: dict,
    geometry: dict[str, float],
    noise_sigma: float,
    prior_scale: float,
    prior_center: dict[str, float],
    forward_version: str,
    include_prior: bool = True,
) -> tuple[float, float, float]:
    pred = forward({**estimates, **geometry}, srf, forward_version)
    denom = max(noise_sigma, 1e-5)
    spectral_res = (pred - observed) / denom
    chi2_spec = float(np.sum(spectral_res ** 2))
    if include_prior:
        prior_res = np.array(
            [
                (estimates[k] - prior_center[k]) / (prior_scale * (BOUNDS[k][1] - BOUNDS[k][0]))
                for k in NUISANCE_NAMES
            ],
            dtype=float,
        )
        chi2_prior = float(np.sum(prior_res ** 2))
    else:
        chi2_prior = 0.0
    rmse = float(np.sqrt(np.mean((pred - observed) ** 2)))
    return chi2_spec, chi2_prior, rmse


def run_instrumented_hierarchical(
    observed: np.ndarray,
    srf: dict,
    geometry: dict[str, float] | None = None,
    noise_sigma: float = 0.001,
    n_starts: int = 1,
    seed: int = 42,
    prior_scale: float = 0.35,
    forward_version: str = "D",
    prior_center: dict[str, float] | None = None,
    max_nfev: int = 100,
    include_prior: bool = True,
) -> dict[str, Any]:
    """Mirror retrieval_core.invert_hierarchical while exposing full optimizer & covariance diagnostics."""
    t0 = time.perf_counter()
    geom = {k: float(v) for k, v in (geometry or {}).items()}
    center = DEFAULTS if prior_center is None else prior_center
    rng = np.random.default_rng(seed)
    solutions: list[dict[str, Any]] = []

    for start_id in range(max(1, n_starts)):
        estimate = {**DEFAULTS, **geom}
        if start_id:
            for key in FREE_NAMES:
                lo, hi = BOUNDS[key]
                estimate[key] = float(rng.uniform(lo, hi))
        last_fit = None
        stage_logs = []
        for stage_index, free in enumerate(STAGES):
            ts = time.perf_counter()
            lo = np.array([BOUNDS[k][0] for k in free], dtype=float)
            hi = np.array([BOUNDS[k][1] for k in free], dtype=float)
            x0 = np.clip(np.array([estimate[k] for k in free], dtype=float), lo + 1e-10, hi - 1e-10)

            def residual(x: np.ndarray) -> np.ndarray:
                p = {**estimate, **dict(zip(free, x)), **geom}
                spectral = (forward(p, srf, forward_version) - observed) / max(noise_sigma, 1e-5)
                if stage_index == 0 or not include_prior:
                    return spectral
                prior = np.array(
                    [
                        (x[j] - center[k]) / (prior_scale * (BOUNDS[k][1] - BOUNDS[k][0]))
                        for j, k in enumerate(free)
                        if k != "cw"
                    ],
                    dtype=float,
                )
                return np.r_[spectral, prior]

            last_fit = least_squares(
                residual,
                x0,
                bounds=(lo, hi),
                method="trf",
                max_nfev=max_nfev,
                x_scale="jac",
                ftol=1e-7,
                xtol=1e-7,
                gtol=1e-7,
            )
            estimate.update({k: float(v) for k, v in zip(free, last_fit.x)})
            stage_logs.append(
                {
                    "stage": stage_index + 1,
                    "n_free": len(free),
                    "nfev": int(last_fit.nfev),
                    "njev": int(last_fit.njev) if last_fit.njev is not None else None,
                    "status": int(last_fit.status),
                    "success": bool(last_fit.success),
                    "message": str(last_fit.message),
                    "elapsed_s": float(time.perf_counter() - ts),
                }
            )
        chi2_spec, chi2_prior, rmse = _compute_chi2_parts(
            estimate, observed, srf, geom, noise_sigma, prior_scale, center, forward_version, include_prior
        )
        solutions.append(
            {
                "start_id": start_id,
                "estimates": estimate,
                "rmse": rmse,
                "success": bool(last_fit.success),
                "status": int(last_fit.status),
                "message": str(last_fit.message),
                "nfev": int(last_fit.nfev),
                "njev": int(last_fit.njev) if last_fit.njev is not None else None,
                "optimality": float(last_fit.optimality),
                "active_mask": [int(v) for v in last_fit.active_mask],
                "jac": np.asarray(last_fit.jac, float),
                "cost": float(last_fit.cost),
                "chi2_spectral": chi2_spec,
                "chi2_prior": chi2_prior,
                "total_chi2": float(2.0 * last_fit.cost),
                "stage_logs": stage_logs,
            }
        )

    successful = [x for x in solutions if x["success"]]
    pool = successful or solutions
    best = min(pool, key=lambda x: x["rmse"])
    cov_diag = compute_local_covariances(best["jac"], best["cost"], FREE_NAMES, BOUNDS)
    se_vec = np.sqrt(np.maximum(np.diag(cov_diag["cov_reduced_pinv"]), 0.0))
    uncertainty = {k: float(se_vec[i]) for i, k in enumerate(FREE_NAMES)}
    starts_arr = np.array([[s["estimates"][k] for k in ("cw", "lai")] for s in pool], dtype=float)
    dispersion = {
        k: float(np.std(starts_arr[:, i], ddof=1)) if len(starts_arr) > 1 else 0.0
        for i, k in enumerate(("cw", "lai"))
    }
    bounds_info = detect_boundary_hits(best["estimates"], BOUNDS)
    elapsed_s = float(time.perf_counter() - t0)
    return {
        "estimates": best["estimates"],
        "spectral_rmse": best["rmse"],
        "success": best["success"],
        "status": best["status"],
        "message": best["message"],
        "nfev": best["nfev"],
        "njev": best["njev"],
        "optimality": best["optimality"],
        "active_mask": best["active_mask"],
        "cost": best["cost"],
        "chi2_spectral": best["chi2_spectral"],
        "chi2_prior": best["chi2_prior"],
        "total_chi2": best["total_chi2"],
        "n_successful": len(successful),
        "n_starts": len(solutions),
        "uncertainty_local_se": uncertainty,
        "multistart_sd": dispersion,
        "cov_diag": cov_diag,
        "bounds_info": bounds_info,
        "stage_logs": best["stage_logs"],
        "starts_summary": [
            {
                "start_id": s["start_id"],
                "success": s["success"],
                "status": s["status"],
                "message": s["message"],
                "nfev": s["nfev"],
                "njev": s["njev"],
                "optimality": s["optimality"],
                "cost": s["cost"],
                "rmse": s["rmse"],
                "cw": s["estimates"]["cw"],
                "lai": s["estimates"]["lai"],
                "stage_logs": s["stage_logs"],
            }
            for s in solutions
        ],
        "elapsed_s": elapsed_s,
    }


def _record_fit_row(
    arm: str,
    group: str,
    scenario: str,
    sample_id: int,
    truth: dict[str, float],
    res: dict[str, Any],
    noise_sigma: float,
    noise_model: str,
    noise_rho: float,
    prior_scale: float,
    prior_center_name: str,
    max_nfev: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    est = res["estimates"]
    err = float(est["cw"] - truth["cw"])
    cd = res["cov_diag"]
    bi = res["bounds_info"]
    row = {
        "arm": arm,
        "group": group,
        "scenario": scenario,
        "sample": int(sample_id),
        "truth_cw_cm": float(truth["cw"]),
        "retrieved_cw_cm": float(est["cw"]),
        "cw_error_cm": err,
        "abs_error_cm": abs(err),
        "truth_lai": float(truth["lai"]),
        "retrieved_lai": float(est["lai"]),
        "truth_cm": float(truth["cm"]),
        "retrieved_cm": float(est["cm"]),
        "truth_hspot": float(truth["hspot"]),
        "retrieved_hspot": float(est["hspot"]),
        "truth_psoil": float(truth["psoil"]),
        "retrieved_psoil": float(est["psoil"]),
        "truth_rsoil": float(truth["rsoil"]),
        "retrieved_rsoil": float(est["rsoil"]),
        "truth_cwc_kg_m2": cwc_kg_m2(truth["cw"], truth["lai"]),
        "retrieved_cwc_kg_m2": cwc_kg_m2(est["cw"], est["lai"]),
        "noise_sigma": float(noise_sigma),
        "noise_model": noise_model,
        "noise_rho": float(noise_rho),
        "prior_scale": float(prior_scale),
        "prior_center": prior_center_name,
        "max_nfev": int(max_nfev),
        "spectral_rmse": float(res["spectral_rmse"]),
        "cost": float(res["cost"]),
        "total_chi2": float(res["total_chi2"]),
        "chi2_spectral": float(res["chi2_spectral"]),
        "chi2_prior": float(res["chi2_prior"]),
        "dof": int(cd["dof"]),
        "s2_reduced_chi2_raw": float(cd["s2_reduced_chi2_raw"]),
        "s2_reduced_chi2_clamped": float(cd["s2_reduced_chi2_clamped"]),
        "se_cw_unscaled_pinv": float(cd["se_cw_unscaled_pinv"]),
        "se_cw_reduced_chi2_pinv": float(cd["se_cw_reduced_chi2_pinv"]),
        "se_cw_range_scaled_unscaled": float(cd["se_cw_range_scaled_unscaled"]),
        "se_cw_range_scaled_reduced_chi2": float(cd["se_cw_range_scaled_reduced_chi2"]),
        "cond_unscaled_jtj": float(cd["cond_unscaled_jtj"]),
        "cond_scaled_jac": float(cd["cond_scaled_jac"]),
        "rank_scaled_jac": int(cd["rank_scaled_jac"]),
        "covered_95_unscaled_pinv": bool(abs(err) <= 1.96 * cd["se_cw_unscaled_pinv"]),
        "covered_95_reduced_chi2_pinv": bool(abs(err) <= 1.96 * cd["se_cw_reduced_chi2_pinv"]),
        "covered_95_range_scaled_unscaled": bool(abs(err) <= 1.96 * cd["se_cw_range_scaled_unscaled"]),
        "covered_95_range_scaled_reduced_chi2": bool(abs(err) <= 1.96 * cd["se_cw_range_scaled_reduced_chi2"]),
        "success": bool(res["success"]),
        "status": int(res["status"]),
        "message": str(res["message"]),
        "nfev": int(res["nfev"]),
        "njev": res["njev"],
        "optimality": float(res["optimality"]),
        "n_successful_starts": int(res["n_successful"]),
        "n_starts": int(res["n_starts"]),
        "multistart_sd_cw": float(res["multistart_sd"]["cw"]),
        "elapsed_s": float(res["elapsed_s"]),
        **bi,
    }
    if extra:
        row.update(extra)
    return row


def summarize_arm(df: pd.DataFrame) -> dict[str, Any]:
    """Summarize one audit arm over converged fits plus full-sample counts and unscaled vs scaled SE coverage."""
    n = len(df)
    conv = df[df["success"]]
    n_conv = len(conv)
    n_fail = int((~df["success"]).sum())
    e_conv = conv["cw_error_cm"].to_numpy(float) if n_conv else np.array([], float)
    e_all = df["cw_error_cm"].to_numpy(float)

    def cov_block(frame: pd.DataFrame, col: str) -> dict[str, Any]:
        k = int(frame[col].sum()) if len(frame) else 0
        lo, hi = wilson_ci(k, len(frame))
        return {
            "coverage": float(k / len(frame)) if len(frame) else None,
            "k": k,
            "n": int(len(frame)),
            "wilson_ci_95": [lo, hi],
        }

    r2 = (
        float(1.0 - np.sum(e_conv ** 2) / max(np.sum((conv["truth_cw_cm"] - conv["truth_cw_cm"].mean()) ** 2), 1e-12))
        if n_conv
        else None
    )
    return {
        "arm": str(df["arm"].iloc[0]),
        "group": str(df["group"].iloc[0]),
        "scenario": str(df["scenario"].iloc[0]),
        "noise_model": str(df["noise_model"].iloc[0]),
        "noise_sigma": float(df["noise_sigma"].iloc[0]),
        "noise_rho": float(df["noise_rho"].iloc[0]),
        "prior_scale": float(df["prior_scale"].iloc[0]),
        "prior_center": str(df["prior_center"].iloc[0]),
        "n": int(n),
        "n_converged": int(n_conv),
        "n_failed": n_fail,
        "n_cw_boundary_hits": int(df["cw_boundary_hit"].sum()),
        "n_cw_lower_hits": int(df["cw_lower_bound_hit"].sum()),
        "n_cw_upper_hits": int(df["cw_upper_bound_hit"].sum()),
        "n_any_param_boundary_hits": int((df["n_any_param_boundary_hits"] > 0).sum()),
        "bias_cm": float(e_conv.mean()) if n_conv else None,
        "mae_cm": float(np.abs(e_conv).mean()) if n_conv else None,
        "rmse_cm": float(np.sqrt(np.mean(e_conv ** 2))) if n_conv else None,
        "r2": r2,
        "all_fits_bias_cm": float(e_all.mean()),
        "all_fits_mae_cm": float(np.abs(e_all).mean()),
        "all_fits_rmse_cm": float(np.sqrt(np.mean(e_all ** 2))),
        "mean_spectral_rmse": float(conv["spectral_rmse"].mean()) if n_conv else None,
        "mean_chi2_spectral": float(conv["chi2_spectral"].mean()) if n_conv else None,
        "mean_chi2_prior": float(conv["chi2_prior"].mean()) if n_conv else None,
        "mean_s2_reduced_chi2": float(conv["s2_reduced_chi2_raw"].mean()) if n_conv else None,
        "median_s2_reduced_chi2": float(conv["s2_reduced_chi2_raw"].median()) if n_conv else None,
        "mean_se_cw_unscaled_pinv": float(conv["se_cw_unscaled_pinv"].mean()) if n_conv else None,
        "mean_se_cw_reduced_chi2_pinv": float(conv["se_cw_reduced_chi2_pinv"].mean()) if n_conv else None,
        "mean_se_cw_range_scaled_unscaled": float(conv["se_cw_range_scaled_unscaled"].mean()) if n_conv else None,
        "mean_se_cw_range_scaled_reduced_chi2": float(conv["se_cw_range_scaled_reduced_chi2"].mean()) if n_conv else None,
        "max_abs_diff_pinv_vs_range_scaled_unscaled_se": float(
            np.max(np.abs(conv["se_cw_unscaled_pinv"] - conv["se_cw_range_scaled_unscaled"]))
        ) if n_conv else None,
        "cov_95_unscaled_pinv": cov_block(conv, "covered_95_unscaled_pinv"),
        "cov_95_reduced_chi2_pinv": cov_block(conv, "covered_95_reduced_chi2_pinv"),
        "cov_95_range_scaled_unscaled": cov_block(conv, "covered_95_range_scaled_unscaled"),
        "cov_95_range_scaled_reduced_chi2": cov_block(conv, "covered_95_range_scaled_reduced_chi2"),
        "cov_95_all_fits_unscaled_pinv": cov_block(df, "covered_95_unscaled_pinv"),
        "cov_95_all_fits_reduced_chi2_pinv": cov_block(df, "covered_95_reduced_chi2_pinv"),
        "mean_elapsed_s": float(df["elapsed_s"].mean()),
        "median_elapsed_s": float(df["elapsed_s"].median()),
        "min_elapsed_s": float(df["elapsed_s"].min()),
        "max_elapsed_s": float(df["elapsed_s"].max()),
        "total_elapsed_s": float(df["elapsed_s"].sum()),
    }


def compute_scaled_jacobian_analysis(
    params: dict[str, float],
    srf: dict,
    geometry: dict[str, float] | None = None,
    noise_sigma: float = 0.001,
    prior_scale: float = 0.35,
    forward_version: str = "D",
) -> dict[str, Any]:
    """Central-difference range-scaled Jacobian, rank, condition number, singular vectors, and correlations."""
    geom = {k: float(v) for k, v in (geometry or {}).items()}
    base = {**DEFAULTS, **params, **geom}
    n_p = len(FREE_NAMES)
    n_b = len(BANDS)
    jac_spec_unit = np.empty((n_b, n_p), dtype=float)
    denom = max(noise_sigma, 1e-5)

    for j, name in enumerate(FREE_NAMES):
        lo, hi = BOUNDS[name]
        span = hi - lo
        val = float(base[name])
        h_u = 1e-4
        h = h_u * span
        if val - h >= lo and val + h <= hi:
            p_plus = {**base, name: val + h}
            p_minus = {**base, name: val - h}
            dy = (forward(p_plus, srf, forward_version) - forward(p_minus, srf, forward_version)) / (2.0 * h_u)
        elif val + h <= hi:
            p_plus = {**base, name: val + h}
            dy = (forward(p_plus, srf, forward_version) - forward(base, srf, forward_version)) / h_u
        else:
            p_minus = {**base, name: val - h}
            dy = (forward(base, srf, forward_version) - forward(p_minus, srf, forward_version)) / h_u
        jac_spec_unit[:, j] = dy / denom

    jac_prior_unit = np.zeros((len(NUISANCE_NAMES), n_p), dtype=float)
    for i, name in enumerate(NUISANCE_NAMES):
        j = FREE_NAMES.index(name)
        jac_prior_unit[i, j] = 1.0 / prior_scale

    jac_aug_unit = np.vstack([jac_spec_unit, jac_prior_unit])

    def analyze(mat: np.ndarray) -> dict[str, Any]:
        m, p = mat.shape
        _, sv, vt = np.linalg.svd(mat, full_matrices=False)
        eps = np.finfo(float).eps
        tol_num = max(m, p) * eps * sv[0]
        tol_1e6 = 1e-6 * sv[0]
        rank_num = int(np.sum(sv > tol_num))
        rank_1e6 = int(np.sum(sv > tol_1e6))
        cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else None
        cov_unit = np.linalg.pinv(mat.T @ mat)
        diag = np.sqrt(np.maximum(np.diag(cov_unit), 0.0))
        corr = np.zeros_like(cov_unit)
        for a in range(p):
            for b in range(p):
                if diag[a] > 0 and diag[b] > 0:
                    corr[a, b] = cov_unit[a, b] / (diag[a] * diag[b])
        cw_idx = FREE_NAMES.index("cw")
        cw_span = BOUNDS["cw"][1] - BOUNDS["cw"][0]
        cw_se_laplace = float(diag[cw_idx] * cw_span)
        v_min = vt[-1]
        top_loadings = sorted(
            [(FREE_NAMES[k], float(v_min[k])) for k in range(p)],
            key=lambda kv: abs(kv[1]),
            reverse=True,
        )[:4]
        return {
            "shape": [int(m), int(p)],
            "singular_values": [float(v) for v in sv],
            "rank_numerical": rank_num,
            "rank_tol_1e6": rank_1e6,
            "condition_number": cond,
            "cw_se_laplace_unscaled_cm": cw_se_laplace,
            "smallest_sv_top_loadings": [{"param": k, "loading": v} for k, v in top_loadings],
            "cw_correlations": {FREE_NAMES[k]: float(corr[cw_idx, k]) for k in range(p)},
            "corr_matrix": corr.tolist(),
        }

    return {
        "params": {k: float(base[k]) for k in FREE_NAMES},
        "geometry": geom,
        "noise_sigma": float(noise_sigma),
        "prior_scale": float(prior_scale),
        "free_names": list(FREE_NAMES),
        "spectral_only": analyze(jac_spec_unit),
        "prior_augmented": analyze(jac_aug_unit),
    }


def _interp_crossings(xs: np.ndarray, ys: np.ndarray, threshold: float, mle_cw: float) -> tuple[float | None, float | None, bool, bool]:
    """Interpolate lower/upper Cw where profile delta_chi2 crosses threshold relative to mle_cw."""
    order = np.argsort(xs)
    xs = xs[order]
    ys = ys[order]

    # Lower side: scan from nearest point <= mle_cw leftward
    left_mask = xs <= mle_cw + 1e-12
    lx, ly = xs[left_mask], ys[left_mask]
    lower = None
    lower_censored = False
    if len(lx) >= 1:
        for i in range(len(lx) - 1, 0, -1):
            if ly[i] <= threshold and ly[i - 1] > threshold:
                frac = (threshold - ly[i]) / max(ly[i - 1] - ly[i], 1e-15)
                lower = float(lx[i] + frac * (lx[i - 1] - lx[i]))
                break
        if lower is None:
            lower = float(lx[0])
            lower_censored = bool(ly[0] <= threshold)

    # Upper side: scan from nearest point >= mle_cw rightward
    right_mask = xs >= mle_cw - 1e-12
    rx, ry = xs[right_mask], ys[right_mask]
    upper = None
    upper_censored = False
    if len(rx) >= 1:
        for i in range(len(rx) - 1):
            if ry[i] <= threshold and ry[i + 1] > threshold:
                frac = (threshold - ry[i]) / max(ry[i + 1] - ry[i], 1e-15)
                upper = float(rx[i] + frac * (rx[i + 1] - rx[i]))
                break
        if upper is None:
            upper = float(rx[-1])
            upper_censored = bool(ry[-1] <= threshold)

    return lower, upper, lower_censored, upper_censored


def compute_profile_likelihood_cw(
    case_id: str,
    observed: np.ndarray,
    srf: dict,
    geometry: dict[str, float],
    noise_sigma: float,
    prior_scale: float,
    forward_version: str,
    mle_result: dict[str, Any],
    cw_grid_base: list[float],
    prior_center: dict[str, float] | None = None,
    max_nfev: int = 200,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Re-optimize all 9 nuisance parameters at each fixed Cw point; record optimizer status and bound hits."""
    center = DEFAULTS if prior_center is None else prior_center
    mle_cw = float(mle_result["estimates"]["cw"])
    grid = sorted(set([round(float(v), 8) for v in cw_grid_base] + [mle_cw]))
    # Deduplicate points within 1e-5 except keep exact MLE
    dedup: list[float] = []
    for v in grid:
        if v == mle_cw:
            if dedup and abs(dedup[-1] - mle_cw) < 1e-5:
                dedup[-1] = mle_cw
            else:
                dedup.append(mle_cw)
        elif not dedup or abs(v - dedup[-1]) >= 1e-5:
            dedup.append(v)

    mle_idx = min(range(len(dedup)), key=lambda i: abs(dedup[i] - mle_cw))
    lo = np.array([BOUNDS[k][0] for k in NUISANCE_NAMES], dtype=float)
    hi = np.array([BOUNDS[k][1] for k in NUISANCE_NAMES], dtype=float)
    mle_nuis = np.array([mle_result["estimates"][k] for k in NUISANCE_NAMES], dtype=float)

    def solve_at(cw_val: float, x_init: np.ndarray) -> tuple[dict[str, Any], np.ndarray]:
        ts = time.perf_counter()
        x0 = np.clip(x_init, lo + 1e-10, hi - 1e-10)

        def residual(x: np.ndarray) -> np.ndarray:
            p = {**DEFAULTS, **geometry, "cw": float(cw_val), **dict(zip(NUISANCE_NAMES, x))}
            spectral = (forward(p, srf, forward_version) - observed) / max(noise_sigma, 1e-5)
            prior = np.array(
                [
                    (x[j] - center[k]) / (prior_scale * (BOUNDS[k][1] - BOUNDS[k][0]))
                    for j, k in enumerate(NUISANCE_NAMES)
                ],
                dtype=float,
            )
            return np.r_[spectral, prior]

        fit = least_squares(
            residual,
            x0,
            bounds=(lo, hi),
            method="trf",
            max_nfev=max_nfev,
            x_scale="jac",
            ftol=1e-7,
            xtol=1e-7,
            gtol=1e-7,
        )
        est = {**DEFAULTS, **geometry, "cw": float(cw_val), **dict(zip(NUISANCE_NAMES, [float(v) for v in fit.x]))}
        chi2_spec, chi2_prior, rmse = _compute_chi2_parts(
            est, observed, srf, geometry, noise_sigma, prior_scale, center, forward_version, True
        )
        nuis_hits = []
        for k in NUISANCE_NAMES:
            if est[k] <= BOUNDS[k][0] + 1e-9:
                nuis_hits.append(f"{k}:lower")
            elif est[k] >= BOUNDS[k][1] - 1e-9:
                nuis_hits.append(f"{k}:upper")
        rec = {
            "case_id": case_id,
            "cw_fixed_cm": float(cw_val),
            "is_mle_anchor": bool(abs(cw_val - mle_cw) < 1e-12),
            "total_chi2": float(2.0 * fit.cost),
            "chi2_spectral": chi2_spec,
            "chi2_prior": chi2_prior,
            "spectral_rmse": rmse,
            "success": bool(fit.success),
            "status": int(fit.status),
            "message": str(fit.message),
            "nfev": int(fit.nfev),
            "optimality": float(fit.optimality),
            "n_nuisance_boundary_hits": len(nuis_hits),
            "nuisance_boundary_params": ";".join(nuis_hits),
            "retrieved_lai": float(est["lai"]),
            "retrieved_cm": float(est["cm"]),
            "retrieved_rsoil": float(est["rsoil"]),
            "retrieved_psoil": float(est["psoil"]),
            "elapsed_s": float(time.perf_counter() - ts),
        }
        return rec, np.asarray(fit.x, float)

    # Sweep outward from MLE in both directions for smooth warm starts
    rows_map: dict[int, dict[str, Any]] = {}
    rec_mle, x_mle = solve_at(dedup[mle_idx], mle_nuis)
    rows_map[mle_idx] = rec_mle

    x_prev = x_mle.copy()
    for i in range(mle_idx - 1, -1, -1):
        rec, x_fit = solve_at(dedup[i], x_prev)
        rows_map[i] = rec
        if rec["success"]:
            x_prev = x_fit

    x_prev = x_mle.copy()
    for i in range(mle_idx + 1, len(dedup)):
        rec, x_fit = solve_at(dedup[i], x_prev)
        rows_map[i] = rec
        if rec["success"]:
            x_prev = x_fit

    rows = [rows_map[i] for i in range(len(dedup))]
    min_chi2 = min(r["total_chi2"] for r in rows)
    mle_anchor_chi2 = float(mle_result["total_chi2"])
    ref_chi2 = min(min_chi2, mle_anchor_chi2)
    for r in rows:
        r["delta_chi2_vs_profile_min"] = float(r["total_chi2"] - min_chi2)
        r["delta_chi2_vs_mle"] = float(r["total_chi2"] - mle_anchor_chi2)
        r["delta_chi2"] = float(r["total_chi2"] - ref_chi2)

    xs = np.array([r["cw_fixed_cm"] for r in rows], float)
    ys = np.array([r["delta_chi2"] for r in rows], float)
    min_idx = int(np.argmin(ys))
    lo_ci, hi_ci, lo_cens, hi_cens = _interp_crossings(xs, ys, CHI2_95_DF1, float(xs[min_idx]))
    cd = mle_result["cov_diag"]
    summary = {
        "case_id": case_id,
        "mle_cw_cm": mle_cw,
        "mle_total_chi2": mle_anchor_chi2,
        "profile_min_cw_cm": float(xs[min_idx]),
        "profile_min_total_chi2": float(min_chi2),
        "profile_found_lower_chi2_than_mle": bool(min_chi2 < mle_anchor_chi2 - 1e-4),
        "n_grid": len(rows),
        "n_failed_grid": int(sum(not r["success"] for r in rows)),
        "n_grid_with_nuisance_boundary_hits": int(sum(r["n_nuisance_boundary_hits"] > 0 for r in rows)),
        "profile_ci95_cm": [lo_ci, hi_ci],
        "lower_censored_at_bound": lo_cens,
        "upper_censored_at_bound": hi_cens,
        "wald_unscaled_ci95_cm": [
            max(BOUNDS["cw"][0], mle_cw - 1.96 * cd["se_cw_unscaled_pinv"]),
            min(BOUNDS["cw"][1], mle_cw + 1.96 * cd["se_cw_unscaled_pinv"]),
        ],
        "wald_reduced_chi2_ci95_cm": [
            max(BOUNDS["cw"][0], mle_cw - 1.96 * cd["se_cw_reduced_chi2_pinv"]),
            min(BOUNDS["cw"][1], mle_cw + 1.96 * cd["se_cw_reduced_chi2_pinv"]),
        ],
        "se_cw_unscaled_pinv": float(cd["se_cw_unscaled_pinv"]),
        "se_cw_reduced_chi2_pinv": float(cd["se_cw_reduced_chi2_pinv"]),
    }
    return rows, summary


def _make_plots(
    out: Path,
    arm_summaries: dict[str, dict[str, Any]],
    all_df: pd.DataFrame,
    jacobian_results: dict[str, Any],
    profile_df: pd.DataFrame,
    profile_summaries: list[dict[str, Any]],
    det_df: pd.DataFrame,
) -> None:
    # 1. Prior & noise sensitivity
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    prior_arms = [
        ("prior_weak_1.0", "weak\n(1.0)"),
        ("matched_med_0.35_w0001", "med\n(0.35)"),
        ("prior_strong_0.15", "strong\n(0.15)"),
        ("prior_midpoint_0.35", "midpoint\n(0.35)"),
    ]
    x = np.arange(len(prior_arms))
    axes[0].bar(x - 0.18, [arm_summaries[k]["mae_cm"] for k, _ in prior_arms], width=0.35, label="MAE (cm)")
    axes[0].bar(x + 0.18, [arm_summaries[k]["bias_cm"] for k, _ in prior_arms], width=0.35, label="Bias (cm)")
    axes[0].axhline(0.0, color="k", lw=0.8)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([lbl for _, lbl in prior_arms], fontsize=8)
    axes[0].set_ylabel("Cw (cm)")
    axes[0].set_title("Prior-scale & center sensitivity (matched, σ=0.001)")
    axes[0].legend(fontsize=8)

    noise_arms = [
        ("noise_white_0.0005", "white\n5e-4"),
        ("matched_med_0.35_w0001", "white\n1e-3"),
        ("noise_white_0.003", "white\n3e-3"),
        ("noise_white_0.005", "white\n5e-3"),
        ("noise_ar1_rho0.6_0.001", "AR(1) ρ=0.6\n1e-3*"),
    ]
    xn = np.arange(len(noise_arms))
    axes[1].bar(xn - 0.18, [arm_summaries[k]["mae_cm"] for k, _ in noise_arms], width=0.35, label="MAE (cm)")
    axes[1].bar(xn + 0.18, [arm_summaries[k]["rmse_cm"] for k, _ in noise_arms], width=0.35, label="RMSE (cm)")
    axes[1].set_xticks(xn)
    axes[1].set_xticklabels([lbl for _, lbl in noise_arms], fontsize=8)
    axes[1].set_ylabel("Cw (cm)")
    axes[1].set_title("Noise sensitivity (*correlated AR(1) cov model)")
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "prior_and_noise_sensitivity.png", dpi=160)
    plt.close(fig)

    # 2. Covariance calibration (empirical 95% coverage with Wilson CIs + s^2)
    cov_arms = [
        ("matched_med_0.35_w0001", "matched"),
        ("geometry_mismatch", "geom"),
        ("soil_mismatch", "soil"),
        ("cross_model", "cross"),
        ("combined_mismatch", "comb"),
        ("noise_white_0.0005", "σ=5e-4"),
        ("noise_white_0.003", "σ=3e-3"),
        ("noise_white_0.005", "σ=5e-3"),
        ("noise_ar1_rho0.6_0.001", "AR(1)"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    xc = np.arange(len(cov_arms))
    for offset, key, lbl in [
        (-0.16, "cov_95_unscaled_pinv", "Unscaled (JᵀJ)⁺"),
        (0.16, "cov_95_reduced_chi2_pinv", "Scaled s²(JᵀJ)⁺"),
    ]:
        pts = np.array([arm_summaries[a][key]["coverage"] for a, _ in cov_arms], float)
        los = np.array([arm_summaries[a][key]["wilson_ci_95"][0] for a, _ in cov_arms], float)
        his = np.array([arm_summaries[a][key]["wilson_ci_95"][1] for a, _ in cov_arms], float)
        axes[0].errorbar(xc + offset, pts, yerr=[pts - los, his - pts], fmt="o", capsize=3, label=lbl)
    axes[0].axhline(0.95, color="k", ls="--", lw=1.0, label="Nominal 0.95")
    axes[0].set_xticks(xc)
    axes[0].set_xticklabels([l for _, l in cov_arms], rotation=25, fontsize=8)
    axes[0].set_ylim(0.0, 1.05)
    axes[0].set_ylabel("Empirical 95% coverage (converged)")
    axes[0].set_title("Local SE calibration (Wilson 95% CIs)")
    axes[0].legend(fontsize=8)

    s2_data = [all_df[(all_df["arm"] == a) & (all_df["success"])]["s2_reduced_chi2_raw"].to_numpy(float) for a, _ in cov_arms]
    axes[1].boxplot(s2_data, showfliers=True)
    axes[1].set_xticks(range(1, len(cov_arms) + 1))
    axes[1].set_xticklabels([l for _, l in cov_arms], rotation=25, fontsize=8)
    axes[1].axhline(1.0, color="k", ls="--", lw=1.0)
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Reduced χ² = 2·cost / dof")
    axes[1].set_title("Residual variance scale factor s² across arms")
    fig.tight_layout()
    fig.savefig(out / "covariance_calibration.png", dpi=160)
    plt.close(fig)

    # 3. Jacobian correlation heatmaps (prior-augmented)
    regimes = [("low_lai_0.5", "LAI=0.5"), ("mid_lai_3.0", "LAI=3.0"), ("high_lai_6.5", "LAI=6.5")]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2))
    labels = list(FREE_NAMES)
    for ax, (rk, title) in zip(axes, regimes):
        mat = np.asarray(jacobian_results[rk]["prior_augmented"]["corr_matrix"], float)
        im = ax.imshow(mat, vmin=-1.0, vmax=1.0, cmap="coolwarm")
        ax.set_xticks(range(len(labels)))
        ax.set_yticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
        ax.set_yticklabels(labels, fontsize=7)
        cond = jacobian_results[rk]["prior_augmented"]["condition_number"]
        ax.set_title(f"{title} (prior-aug cond={cond:.1f})", fontsize=9)
    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.82, label="Local correlation")
    fig.subplots_adjust(left=0.05, right=0.89, bottom=0.18, top=0.88, wspace=0.28)
    fig.savefig(out / "jacobian_diagnostics.png", dpi=160)
    plt.close(fig)

    # 4. Profile likelihood curves
    n_cases = len(profile_summaries)
    ncols = 4
    nrows = math.ceil(n_cases / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(14, 3.6 * nrows))
    axes_flat = np.atleast_1d(axes).ravel()
    for ax, ps in zip(axes_flat, profile_summaries):
        cid = ps["case_id"]
        sub = profile_df[profile_df["case_id"] == cid].sort_values("cw_fixed_cm")
        ok = sub[sub["success"]]
        bad = sub[~sub["success"]]
        ax.plot(ok["cw_fixed_cm"], ok["delta_chi2"], "-o", ms=3.5, lw=1.2, label="profile Δχ²")
        if len(bad):
            ax.scatter(bad["cw_fixed_cm"], bad["delta_chi2"], marker="x", s=45, color="red", zorder=5, label="failed fit")
        ax.axhline(CHI2_95_DF1, color="k", ls="--", lw=0.8, label="3.84")
        ax.axvline(ps["mle_cw_cm"], color="tab:green", ls=":", lw=1.0)
        ax.set_title(cid, fontsize=9)
        ax.set_xlabel("Fixed Cw (cm)", fontsize=8)
        ax.set_ylabel("Δχ²", fontsize=8)
        y_cap = min(max(float(sub["delta_chi2"].max()), 8.0), 40.0)
        ax.set_ylim(-0.5, y_cap)
        ax.tick_params(labelsize=7)
    for ax in axes_flat[n_cases:]:
        ax.axis("off")
    axes_flat[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out / "profile_likelihood_cw.png", dpi=160)
    plt.close(fig)

    # 5. Per-detector ISRF sensitivity
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), sharey=True)
    for ax, mode, title in [
        (axes[0], "matched_detector", "Matched detector (existing contract)"),
        (axes[1], "detector_vs_average_mismatch", "Detector obs vs avg SRF inverse"),
    ]:
        sub = det_df[det_df["mode"] == mode]
        data = [sub[sub["detector"] == d]["cw_error_cm"].to_numpy(float) for d in range(12)]
        ax.boxplot(data)
        ax.set_xticks(range(1, 13))
        ax.set_xticklabels([str(d) for d in range(12)], fontsize=8)
        ax.axhline(0.0, color="k", ls="--", lw=0.8)
        ax.set_xlabel("Detector index")
        ax.set_title(title, fontsize=10)
    axes[0].set_ylabel("Cw error (cm)")
    fig.tight_layout()
    fig.savefig(out / "detector_isrf_sensitivity.png", dpi=160)
    plt.close(fig)


def run_audit(args: argparse.Namespace) -> None:
    t_total = time.perf_counter()
    out = Path(args.out)
    if args.resume_fits_csv is not None:
        out.mkdir(parents=True, exist_ok=True)
    else:
        out.mkdir(parents=True, exist_ok=False)

    # 1. Cold prosail import profiling
    t_imp = time.perf_counter()
    import prosail  # noqa: F401
    import rasterio
    import scipy
    import sklearn
    prosail_import_s = float(time.perf_counter() - t_imp)

    srf_path = Path(args.srf)
    det_path = Path(args.detector_npz)
    srf = load_srf(srf_path)
    truths = sample_truths(args.samples, args.seed)
    det_cases = truths[: min(args.detector_cases, len(truths))]

    # Quick forward CPU micro-profile
    t_f0 = time.perf_counter()
    _ = forward(truths[0], srf, "D")
    forward_first_ms = float((time.perf_counter() - t_f0) * 1000.0)
    t_fw = time.perf_counter()
    for _ in range(50):
        _ = forward(truths[0], srf, "D")
    forward_warm_ms = float(((time.perf_counter() - t_fw) / 50.0) * 1000.0)

    print(f"[profile] prosail import={prosail_import_s:.2f}s, fwd first={forward_first_ms:.2f}ms, warm={forward_warm_ms:.2f}ms", flush=True)

    # Helper to generate matched observations with exact experiment.py seed convention
    def make_obs(sample_idx: int, scenario: str, sigma: float, noise_model: str = "white", rho: float = 0.0, srf_obs: dict | None = None, seed_base: int | None = None) -> tuple[np.ndarray, dict[str, float], str, dict[str, float]]:
        actual, version, inv_geom = build_scenario_config(truths[sample_idx], scenario)
        clean = forward(actual, srf if srf_obs is None else srf_obs, version)
        n_seed = (args.seed * 10000 + sample_idx) if seed_base is None else (seed_base + sample_idx)
        noise = sample_noise(np.random.default_rng(n_seed), len(BANDS), sigma, noise_model=noise_model, rho=rho)
        return clean + noise, actual, version, inv_geom

    all_rows: list[dict[str, Any]] = []
    cached_matched_results: dict[int, dict[str, Any]] = {}
    cached_mismatch_results: dict[tuple[str, int], dict[str, Any]] = {}
    arm_timings: dict[str, float] = {}

    def run_arm(
        arm: str,
        group: str,
        scenario: str,
        sigma: float,
        prior_scale: float,
        prior_center: dict[str, float] | None = None,
        prior_center_name: str = "DEFAULTS",
        noise_model: str = "white",
        noise_rho: float = 0.0,
        max_nfev: int = 100,
    ) -> None:
        ta = time.perf_counter()
        for i, truth in enumerate(truths):
            obs, _, _, inv_geom = make_obs(i, scenario, sigma, noise_model=noise_model, rho=noise_rho)
            res = run_instrumented_hierarchical(
                obs,
                srf,
                geometry=inv_geom,
                noise_sigma=sigma,
                n_starts=1,
                seed=args.seed + i,
                prior_scale=prior_scale,
                forward_version="D",
                prior_center=prior_center,
                max_nfev=max_nfev,
            )
            all_rows.append(
                _record_fit_row(
                    arm=arm,
                    group=group,
                    scenario=scenario,
                    sample_id=i,
                    truth=truth,
                    res=res,
                    noise_sigma=sigma,
                    noise_model=noise_model,
                    noise_rho=noise_rho,
                    prior_scale=prior_scale,
                    prior_center_name=prior_center_name,
                    max_nfev=max_nfev,
                )
            )
            if arm == "matched_med_0.35_w0001":
                cached_matched_results[i] = res
            if group == "mismatch":
                cached_mismatch_results[(scenario, i)] = res
        dt = float(time.perf_counter() - ta)
        arm_timings[arm] = dt
        print(f"[arm] {arm}: {len(truths)} fits in {dt:.1f}s ({dt/len(truths):.2f}s/fit)", flush=True)

    if args.resume_fits_csv is not None:
        all_df = pd.read_csv(args.resume_fits_csv)
        if not (out / "audit_all_fits.csv").exists():
            all_df.to_csv(out / "audit_all_fits.csv", index=False)
        print(f"[resume] Loaded {len(all_df)} fits from {args.resume_fits_csv}", flush=True)
        for idx in (3, 20):
            obs_i, _, _, inv_geom_i = make_obs(idx, "matched", sigma=0.001)
            cached_matched_results[idx] = run_instrumented_hierarchical(
                obs_i, srf, geometry=inv_geom_i, noise_sigma=0.001, n_starts=1, seed=args.seed + idx, prior_scale=0.35, forward_version="D"
            )
        obs_4, _, _, inv_geom_4 = make_obs(4, "cross_model", sigma=0.001)
        cached_mismatch_results[("cross_model", 4)] = run_instrumented_hierarchical(
            obs_4, srf, geometry=inv_geom_4, noise_sigma=0.001, n_starts=1, seed=args.seed + 4, prior_scale=0.35, forward_version="D"
        )
        for arm_name, g_arm in all_df.groupby("arm", sort=False):
            arm_timings[str(arm_name)] = float(g_arm["elapsed_s"].sum())
    else:
        # 2. Anchor arm (reused across prior, noise, and mismatch comparisons)
        run_arm("matched_med_0.35_w0001", "baseline", "matched", sigma=0.001, prior_scale=0.35)

        # 3. Prior-scale & prior-center sensitivity
        run_arm("prior_weak_1.0", "prior", "matched", sigma=0.001, prior_scale=1.0)
        run_arm("prior_strong_0.15", "prior", "matched", sigma=0.001, prior_scale=0.15)
        run_arm(
            "prior_midpoint_0.35",
            "prior",
            "matched",
            sigma=0.001,
            prior_scale=0.35,
            prior_center=BOUNDS_MIDPOINTS_FULL,
            prior_center_name="BOUNDS_MIDPOINTS",
        )

        # 4. Spectral-noise sensitivity (white + explicitly labeled AR(1) rho=0.6)
        run_arm("noise_white_0.0005", "noise", "matched", sigma=0.0005, prior_scale=0.35)
        run_arm("noise_white_0.003", "noise", "matched", sigma=0.003, prior_scale=0.35)
        run_arm("noise_white_0.005", "noise", "matched", sigma=0.005, prior_scale=0.35)
        run_arm(
            "noise_ar1_rho0.6_0.001",
            "noise",
            "matched",
            sigma=0.001,
            prior_scale=0.35,
            noise_model="ar1",
            noise_rho=0.6,
        )

        # 5. Mismatch arms for covariance/exit-status/boundary audit & comparison vs r3
        for sc in ("geometry_mismatch", "soil_mismatch", "cross_model", "combined_mismatch"):
            run_arm(sc, "mismatch", sc, sigma=0.001, prior_scale=0.35)

        all_df = pd.DataFrame(all_rows)
        all_df.to_csv(out / "audit_all_fits.csv", index=False)

    arm_summaries = {arm: summarize_arm(g) for arm, g in all_df.groupby("arm", sort=False)}
    # Check bias correlation with (truth - DEFAULTS) in baseline & mismatch
    base_df = all_df[all_df["arm"] == "matched_med_0.35_w0001"]
    bias_diagnostics = {
        "defaults_vs_bounds_midpoints": {
            k: {
                "default": float(DEFAULTS[k]),
                "midpoint": float(BOUNDS_MIDPOINTS[k]),
                "sample24_mean": float(np.mean([t[k] for t in truths])),
                "range": float(BOUNDS[k][1] - BOUNDS[k][0]),
                "default_minus_midpoint_frac_range": float((DEFAULTS[k] - BOUNDS_MIDPOINTS[k]) / (BOUNDS[k][1] - BOUNDS[k][0])),
            }
            for k in FREE_NAMES
        },
        "matched_cw_error_pearson_r_vs_truth": {
            k: float(
                np.corrcoef(
                    base_df["cw_error_cm"].to_numpy(float),
                    base_df["truth_cw_cm" if k == "cw" else f"truth_{k}"].to_numpy(float),
                )[0, 1]
            )
            for k in ("cw", "lai", "cm", "hspot", "psoil", "rsoil")
        },
        "matched_lai_lt3_mean_cw_error_cm": float(base_df[base_df["truth_lai"] < 3.0]["cw_error_cm"].mean()),
        "matched_lai_ge3_mean_cw_error_cm": float(base_df[base_df["truth_lai"] >= 3.0]["cw_error_cm"].mean()),
        "matched_lai_lt3_mean_lai_shift": float((base_df[base_df["truth_lai"] < 3.0]["retrieved_lai"] - base_df[base_df["truth_lai"] < 3.0]["truth_lai"]).mean()),
        "matched_lai_ge3_mean_lai_shift": float((base_df[base_df["truth_lai"] >= 3.0]["retrieved_lai"] - base_df[base_df["truth_lai"] >= 3.0]["truth_lai"]).mean()),
    }

    # Reconcile 1-start audit vs r3 (3-start)
    r3_path = Path(args.r3_csv)
    r3_recon = {}
    if r3_path.exists():
        r3_df = pd.read_csv(r3_path)
        for sc in SCENARIOS:
            a_sc = all_df[(all_df["scenario"] == sc) & (all_df["group"].isin(["baseline", "mismatch"]))].sort_values("sample")
            r_sc = r3_df[r3_df["scenario"] == sc].sort_values("sample")
            diffs = np.abs(a_sc["retrieved_cw_cm"].to_numpy(float) - r_sc["retrieved_cw_cm"].to_numpy(float))
            r3_recon[sc] = {
                "max_abs_diff_cw_1start_vs_r3_3start": float(diffs.max()),
                "mean_abs_diff_cw_1start_vs_r3_3start": float(diffs.mean()),
                "n_failed_audit_1start": int((~a_sc["success"]).sum()),
                "n_failed_r3_3start": int((~r_sc["success"]).sum()),
            }

    # 5b. Re-run the 2 failed r3 fits (cross_model sample 18, combined_mismatch sample 17)
    ta = time.perf_counter()
    failed_reruns = []
    failed_high_nfev_best: dict[tuple[str, int], dict[str, Any]] = {}
    for sc, idx in [("cross_model", 18), ("combined_mismatch", 17)]:
        obs, _, _, inv_geom = make_obs(idx, sc, sigma=0.001)
        for max_nfev in (100, 400):
            for n_starts in (1, 3):
                res = run_instrumented_hierarchical(
                    obs,
                    srf,
                    geometry=inv_geom,
                    noise_sigma=0.001,
                    n_starts=n_starts,
                    seed=args.seed + idx,
                    prior_scale=0.35,
                    forward_version="D",
                    max_nfev=max_nfev,
                )
                failed_reruns.append(
                    {
                        "scenario": sc,
                        "sample": idx,
                        "truth_cw_cm": float(truths[idx]["cw"]),
                        "truth_lai": float(truths[idx]["lai"]),
                        "max_nfev": max_nfev,
                        "n_starts": n_starts,
                        "success": bool(res["success"]),
                        "status": int(res["status"]),
                        "message": str(res["message"]),
                        "nfev": int(res["nfev"]),
                        "njev": res["njev"],
                        "optimality": float(res["optimality"]),
                        "n_successful_starts": int(res["n_successful"]),
                        "retrieved_cw_cm": float(res["estimates"]["cw"]),
                        "retrieved_lai": float(res["estimates"]["lai"]),
                        "spectral_rmse": float(res["spectral_rmse"]),
                        "total_chi2": float(res["total_chi2"]),
                        "se_cw_unscaled_pinv": float(res["cov_diag"]["se_cw_unscaled_pinv"]),
                        "se_cw_reduced_chi2_pinv": float(res["cov_diag"]["se_cw_reduced_chi2_pinv"]),
                        "cw_boundary_hit": bool(res["bounds_info"]["cw_boundary_hit"]),
                        "boundary_params": res["bounds_info"]["boundary_params"],
                        "multistart_sd_cw": float(res["multistart_sd"]["cw"]),
                        "elapsed_s": float(res["elapsed_s"]),
                        "stage_logs": res["stage_logs"],
                        "starts_summary": res["starts_summary"],
                    }
                )
                if max_nfev == 400 and n_starts == 3:
                    failed_high_nfev_best[(sc, idx)] = res
    arm_timings["failed_r3_reruns"] = float(time.perf_counter() - ta)
    write_json(out / "failed_r3_reruns.json", {"runs": failed_reruns})
    print(f"[arm] failed_r3_reruns: {len(failed_reruns)} runs in {arm_timings['failed_r3_reruns']:.1f}s", flush=True)

    # 6. Scaled Jacobian rank, condition number, and parameter correlation across LAI regimes
    ta = time.perf_counter()
    jacobian_results = {}
    for label, lai_val, base_p in [
        ("low_lai_0.5", 0.5, DEFAULTS),
        ("mid_lai_3.0", 3.0, DEFAULTS),
        ("high_lai_6.5", 6.5, DEFAULTS),
        ("low_lai_0.5_midpoint", 0.5, BOUNDS_MIDPOINTS_FULL),
        ("mid_lai_3.0_midpoint", 3.0, BOUNDS_MIDPOINTS_FULL),
        ("high_lai_6.5_midpoint", 6.5, BOUNDS_MIDPOINTS_FULL),
    ]:
        p = {**base_p, "lai": lai_val}
        jacobian_results[label] = compute_scaled_jacobian_analysis(
            p, srf, geometry=INVERSE_GEOMETRY, noise_sigma=0.001, prior_scale=0.35, forward_version="D"
        )
    arm_timings["jacobian_analysis"] = float(time.perf_counter() - ta)
    write_json(out / "jacobian_diagnostics.json", jacobian_results)
    print(f"[arm] jacobian_analysis: {len(jacobian_results)} regimes in {arm_timings['jacobian_analysis']:.2f}s", flush=True)

    # 7. Constrained profile-likelihood intervals for Cw on representative subset
    ta = time.perf_counter()
    cw_grid_base = [0.0001, 0.002, 0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035, 0.040, 0.045, 0.050]
    profile_rows: list[dict[str, Any]] = []
    profile_summaries: list[dict[str, Any]] = []

    profile_targets: list[tuple[str, np.ndarray, dict[str, Any]]] = []
    # Canonical noiseless regimes
    for label, lai_val in [("canon_low_lai_0.5", 0.5), ("canon_mid_lai_3.0", 3.0), ("canon_high_lai_6.5", 6.5)]:
        p = {**DEFAULTS, "lai": lai_val}
        obs_c = forward(p, srf, "D")
        mle_c = run_instrumented_hierarchical(
            obs_c, srf, geometry=INVERSE_GEOMETRY, noise_sigma=0.001, n_starts=1, seed=args.seed, prior_scale=0.35, forward_version="D"
        )
        profile_targets.append((label, obs_c, mle_c))
    # Key r3 samples
    obs_m3, _, _, _ = make_obs(3, "matched", 0.001)
    profile_targets.append(("matched_s03", obs_m3, cached_matched_results[3]))
    obs_m20, _, _, _ = make_obs(20, "matched", 0.001)
    profile_targets.append(("matched_s20_lobound", obs_m20, cached_matched_results[20]))
    obs_x4, _, _, _ = make_obs(4, "cross_model", 0.001)
    profile_targets.append(("cross_s04_hibound", obs_x4, cached_mismatch_results[("cross_model", 4)]))
    obs_x18, _, _, _ = make_obs(18, "cross_model", 0.001)
    profile_targets.append(("cross_s18_r3fail", obs_x18, failed_high_nfev_best[("cross_model", 18)]))
    obs_c17, _, _, _ = make_obs(17, "combined_mismatch", 0.001)
    profile_targets.append(("combined_s17_r3fail", obs_c17, failed_high_nfev_best[("combined_mismatch", 17)]))

    for cid, obs_t, mle_t in profile_targets:
        prows, psum = compute_profile_likelihood_cw(
            case_id=cid,
            observed=obs_t,
            srf=srf,
            geometry=INVERSE_GEOMETRY,
            noise_sigma=0.001,
            prior_scale=0.35,
            forward_version="D",
            mle_result=mle_t,
            cw_grid_base=cw_grid_base,
            max_nfev=200,
        )
        profile_rows.extend(prows)
        profile_summaries.append(psum)
    profile_df = pd.DataFrame(profile_rows)
    profile_df.to_csv(out / "profile_likelihood_cw.csv", index=False)
    write_json(out / "profile_likelihood_summary.json", {"chi2_threshold_95_df1": CHI2_95_DF1, "cases": profile_summaries})
    arm_timings["profile_likelihood"] = float(time.perf_counter() - ta)
    print(f"[arm] profile_likelihood: {len(profile_rows)} grid fits in {arm_timings['profile_likelihood']:.1f}s", flush=True)

    # 8. Per-detector ISRF sensitivity: BOTH matched-detector (existing contract) AND detector-vs-average mismatch
    ta = time.perf_counter()
    det_data = np.load(det_path)
    det_wave = np.asarray(det_data["wavelength_nm"], float)
    max_av_diff = 0.0
    for band in BANDS:
        w_csv, r_csv = srf[band]
        r_interp = np.interp(det_wave, w_csv, r_csv, left=0.0, right=0.0)
        max_av_diff = max(max_av_diff, float(np.max(np.abs(r_interp - np.asarray(det_data[f"{band}_avg"], float)))))

    # Average-SRF baseline on the exact same 4 cases & experiment.py noise seed (seed + i)
    det_rows: list[dict[str, Any]] = []
    avg_base_cw: dict[int, float] = {}
    for i, t in enumerate(det_cases):
        actual = {**DEFAULTS, **t}
        clean_avg = forward(actual, srf, "D")
        obs_avg = clean_avg + np.random.default_rng(args.seed + i).normal(0.0, 0.001, len(BANDS))
        r_avg = run_instrumented_hierarchical(
            obs_avg, srf, geometry=INVERSE_GEOMETRY, noise_sigma=0.001, n_starts=1, seed=args.seed + i, prior_scale=0.35
        )
        avg_base_cw[i] = float(r_avg["estimates"]["cw"])

    noiseless_diffs = []
    for d in range(12):
        dsrf = load_detector_srfs(det_path, d)
        for i, t in enumerate(det_cases):
            actual = {**DEFAULTS, **t}
            clean_d = forward(actual, dsrf, "D")
            clean_avg = forward(actual, srf, "D")
            refl_rmse = float(np.sqrt(np.mean((clean_d - clean_avg) ** 2)))
            refl_max = float(np.max(np.abs(clean_d - clean_avg)))
            noiseless_diffs.append(refl_rmse)
            obs_d = clean_d + np.random.default_rng(args.seed + i).normal(0.0, 0.001, len(BANDS))

            for mode, inv_srf in [
                ("matched_detector", dsrf),
                ("detector_vs_average_mismatch", srf),
            ]:
                r = run_instrumented_hierarchical(
                    obs_d,
                    inv_srf,
                    geometry=INVERSE_GEOMETRY,
                    noise_sigma=0.001,
                    n_starts=1,
                    seed=args.seed + i,
                    prior_scale=0.35,
                    forward_version="D",
                )
                err = float(r["estimates"]["cw"] - t["cw"])
                det_rows.append(
                    {
                        "mode": mode,
                        "detector": int(d),
                        "sample": int(i),
                        "truth_cw_cm": float(t["cw"]),
                        "truth_lai": float(t["lai"]),
                        "retrieved_cw_cm": float(r["estimates"]["cw"]),
                        "cw_error_cm": err,
                        "abs_error_cm": abs(err),
                        "delta_vs_avg_baseline_cm": float(r["estimates"]["cw"] - avg_base_cw[i]),
                        "noiseless_refl_rmse_d_vs_avg": refl_rmse,
                        "noiseless_refl_max_abs_d_vs_avg": refl_max,
                        "spectral_rmse": float(r["spectral_rmse"]),
                        "se_cw_unscaled_pinv": float(r["cov_diag"]["se_cw_unscaled_pinv"]),
                        "se_cw_reduced_chi2_pinv": float(r["cov_diag"]["se_cw_reduced_chi2_pinv"]),
                        "success": bool(r["success"]),
                        "status": int(r["status"]),
                        "nfev": int(r["nfev"]),
                        "cw_boundary_hit": bool(r["bounds_info"]["cw_boundary_hit"]),
                        "elapsed_s": float(r["elapsed_s"]),
                    }
                )
    det_df = pd.DataFrame(det_rows)
    det_df.to_csv(out / "detector_isrf_sensitivity.csv", index=False)
    det_summary = {}
    for mode, g in det_df.groupby("mode"):
        conv = g[g["success"]]
        e = conv["cw_error_cm"].to_numpy(float)
        det_summary[mode] = {
            "n": int(len(g)),
            "n_converged": int(len(conv)),
            "n_failed": int((~g["success"]).sum()),
            "n_cw_boundary_hits": int(g["cw_boundary_hit"].sum()),
            "bias_cm": float(e.mean()),
            "mae_cm": float(np.abs(e).mean()),
            "rmse_cm": float(np.sqrt(np.mean(e ** 2))),
            "max_abs_delta_vs_avg_baseline_cm": float(conv["delta_vs_avg_baseline_cm"].abs().max()),
            "mean_abs_delta_vs_avg_baseline_cm": float(conv["delta_vs_avg_baseline_cm"].abs().mean()),
            "mean_spectral_rmse": float(conv["spectral_rmse"].mean()),
            "between_detector_cw_std_mean_cm": float(conv.groupby("sample")["retrieved_cw_cm"].std(ddof=1).mean()),
            "between_detector_cw_range_max_cm": float((conv.groupby("sample")["retrieved_cw_cm"].max() - conv.groupby("sample")["retrieved_cw_cm"].min()).max()),
        }
    det_summary["max_abs_diff_avg_srf_csv_vs_npz"] = max_av_diff
    det_summary["noiseless_refl_rmse_d_vs_avg_mean"] = float(np.mean(noiseless_diffs))
    det_summary["noiseless_refl_rmse_d_vs_avg_max"] = float(np.max(noiseless_diffs))
    det_summary["noise_seed_convention"] = "rng(seed + sample_idx), matching experiment.py line 97"
    write_json(out / "detector_isrf_summary.json", det_summary)
    arm_timings["detector_isrf"] = float(time.perf_counter() - ta)
    print(f"[arm] detector_isrf: {len(det_rows)} fits (+4 avg baseline) in {arm_timings['detector_isrf']:.1f}s", flush=True)

    # Plots
    _make_plots(out, arm_summaries, all_df, jacobian_results, profile_df, profile_summaries, det_df)

    # Git revision & environment metadata
    try:
        git_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        git_commit = "unknown"
    total_elapsed_s = float(time.perf_counter() - t_total)
    peak_rss_kb = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

    summary_payload = {
        "experiment": "03_robustness_benchmark_audit",
        "evidence_class": "synthetic_only",
        "limitations": [
            "Synthetic PROSAIL evidence only; not field or satellite validation.",
            "Local Jacobian rank and condition number do not prove global identifiability.",
            "Local SE (unscaled Laplace or reduced-chi2 scaled) is not a calibrated posterior under nonlinearity, bounds, or model mismatch.",
            "AR(1) rho=0.6 is a specific correlated ordered-band covariance stress test, not generic Sentinel-2 sensor noise.",
            "Cross-model mismatch tests PROSPECT-5 truth vs PROSPECT-D inverse only.",
            "Cw [cm] is leaf EWT; CWC = 10 * Cw * LAI [kg m-2] is leaf-canopy water excluding stem/sheath water.",
        ],
        "arm_summaries": arm_summaries,
        "bias_diagnostics": bias_diagnostics,
        "r3_reconciliation": r3_recon,
        "detector_isrf_summary": det_summary,
        "profile_likelihood_cases": profile_summaries,
        "failed_r3_rerun_summary": [
            {k: v for k, v in r.items() if k not in ("stage_logs", "starts_summary")}
            for r in failed_reruns
        ],
    }
    write_json(out / "audit_summary.json", summary_payload)

    meta_payload = {
        "command": " ".join(sys.argv),
        "git_commit": git_commit,
        "python_executable": sys.executable,
        "python_version": sys.version,
        "platform": platform.platform(),
        "packages": {
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pandas": pd.__version__,
            "sklearn": sklearn.__version__,
            "prosail": getattr(__import__("prosail"), "__version__", "unknown"),
            "rasterio": rasterio.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "seed": int(args.seed),
        "samples": int(args.samples),
        "detector_cases": int(len(det_cases)),
        "srf_path": str(srf_path),
        "srf_sha256": sha256_file(srf_path),
        "detector_npz_path": str(det_path),
        "detector_npz_sha256": sha256_file(det_path),
        "prosail_import_s": prosail_import_s,
        "forward_first_ms": forward_first_ms,
        "forward_warm_mean_ms": forward_warm_ms,
        "arm_timings_s": arm_timings,
        "total_elapsed_s": total_elapsed_s,
        "peak_rss_kb": peak_rss_kb,
        "total_hierarchical_fits": int(len(all_df) + len(det_df) + len(det_cases) + sum(r["n_starts"] for r in failed_reruns) + 3),
        "total_profile_grid_fits": int(len(profile_df)),
    }
    write_json(out / "run_metadata.json", meta_payload)
    print(
        json.dumps(
            {
                "out": str(out.resolve()),
                "total_elapsed_s": total_elapsed_s,
                "peak_rss_kb": peak_rss_kb,
                "prosail_import_s": prosail_import_s,
                "arm_timings_s": arm_timings,
            },
            indent=2,
        ),
        flush=True,
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf", type=Path, required=True)
    p.add_argument("--detector-npz", type=Path, required=True)
    p.add_argument("--r3-csv", type=Path, default=Path("experiments/03_robustness_benchmark/outputs/agent_main_20261219_r3/case_results.csv"))
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--detector-cases", type=int, default=4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--resume-fits-csv", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    return p


if __name__ == "__main__":
    run_audit(build_parser().parse_args())
