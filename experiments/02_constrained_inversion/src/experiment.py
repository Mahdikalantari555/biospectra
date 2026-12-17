"""Experiment 02: constrained PROSAIL inversion of Cw from Sentinel-2 bands.

Bounded nonlinear least-squares (MAP-style) inversion with Gaussian priors on
nuisance parameters, profile-likelihood intervals, Fisher-information
confidence intervals, multi-start consistency checks and temporal priors.

Synthetic experiment only: PROSAIL-generated observations are inverted. No real
Sentinel-2 images are touched and no field-level claims are made.

Single-date cases (run on identical synthetic observations where possible):

  A - Oracle LAI:        Cw, Cab free; LAI fixed at truth; remaining nuisance
                         fixed at nominal. Best case attainable with perfect LAI.
  B - Noisy LAI:         Cw, Cab free; LAI fixed at truth * (1 + noise), with
                         noise in {5%, 10%, 20%}. Quantifies LAI uncertainty impact.
  C - Constrained nuisance: all 8 parameters free; Gaussian priors on the six
                         nuisance parameters (mu = nominal, sigma = strength *
                         parameter range). Tests whether nuisance priors rescue
                         identifiability.
  E - Unconstrained:     all 8 parameters free, no priors. Baseline; expected to
                         fail, reproducing Experiment 01 scenario C.

Case D (temporal, separate ``temporal`` subcommand):
  T dates per field with a known Cw trajectory; static nuisance fixed; joint
  inversion of Cw per date with a temporal smoothness penalty, compared against
  per-date independent inversion. Tests whether temporal regularization improves
  recovery or merely oversmooths the trajectory.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

# Reuse Experiment 01 forward-model utilities (SRF loading, convolution,
# PROSAIL wrapper) so both experiments share one forward model and cannot
# diverge silently. Loaded via importlib under a unique name so it never
# collides with this module's own `experiment` sys.modules entry.
_EXP01_SRC = Path(__file__).resolve().parents[2] / "01_parameter_identifiability" / "src"
_EXP01_MODULE = _EXP01_SRC / "experiment.py"
if not _EXP01_MODULE.is_file():
    raise ImportError(
        f"Experiment 01 source file not found: {_EXP01_MODULE}. "
        "Experiment 02 reuses experiments/01_parameter_identifiability/src/experiment.py"
    )

import importlib.util as _importlib_util

_EXP01_SPEC = _importlib_util.spec_from_file_location("biospectra_experiment01_utils", _EXP01_MODULE)
_EXP01 = _importlib_util.module_from_spec(_EXP01_SPEC)
_EXP01_SPEC.loader.exec_module(_EXP01)

BANDS = _EXP01.BANDS
WAVELENGTH_NM = _EXP01.WAVELENGTH_NM
DEFAULT_FIXED = _EXP01.DEFAULT_FIXED
PARAMETER_RANGES = _EXP01.PARAMETER_RANGES
load_srf = _EXP01.load_srf
convolve_spectra = _EXP01.convolve_spectra
run_prosail = _EXP01.run_prosail
gaussian_demo_srf = _EXP01.gaussian_demo_srf

TARGETS = ("Cw", "Cab")
NUISANCE = ("LAI", "N", "Cm", "lidfa", "hspot", "psoil")
ALL_PARAMETERS = TARGETS + NUISANCE  # matches PARAMETER_RANGES insertion order

# Prior strength as fraction of each nuisance parameter's full range.
PRIOR_STRENGTHS = (0.05, 0.20, 0.50, 1.00)
# LAI noise levels for case B (fraction of true LAI).
LAI_NOISE_LEVELS = (0.05, 0.10, 0.20)
# Delta-chi2 threshold for a 95% profile-likelihood interval, one free parameter.
DELTA_CHI2_95 = 3.84


def _clean(value):
    """Recursively convert numpy types to JSON-safe Python values."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return v if math.isfinite(v) else None
    if isinstance(value, np.ndarray):
        return [_clean(v) for v in value.tolist()]
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean(v) for v in value]
    return value


def write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(_clean(payload), indent=2, allow_nan=False), encoding="utf-8"
    )


# Fixed geometry / ancillary PROSAIL arguments, mirroring Experiment 01's
# run_prosail call (car, cbrown, view/sun geometry, PROSPECT-5, soil brightness).
# Keys follow Experiment 01's parameter naming, which its run_prosail wrapper
# expects in a single dict argument.
_PROSAIL_FIXED = dict(
    car=8.0, cbrown=0.0, tts=30.0, tto=0.0, psi=0.0, ant=0.0, alpha=40.0,
    prospect_version="5", typelidf=2, rsoil=1.0, factor="SDR",
)


def forward_bands(params: dict, srf: dict) -> np.ndarray:
    """PROSAIL spectrum convolved to Sentinel-2 band reflectance (10-vector).

    `params` holds the 8 free/core parameters in Experiment 01's naming
    convention (N, Cab, Cw, Cm, LAI, lidfa, hspot, psoil); fixed geometry and
    ancillary arguments are added here. Delegates to Experiment 01's
    run_prosail wrapper, which validates output length and finiteness.
    """
    kw = dict(_PROSAIL_FIXED)
    kw["N"] = float(params["N"])
    kw["Cab"] = float(params["Cab"])
    kw["Cw"] = float(params["Cw"])
    kw["Cm"] = float(params["Cm"])
    kw["LAI"] = float(params["LAI"])
    kw["lidfa"] = float(params["lidfa"])
    kw["hspot"] = float(params["hspot"])
    kw["psoil"] = float(params["psoil"])
    spectrum = run_prosail(kw)
    return convolve_spectra(WAVELENGTH_NM, spectrum, srf)[0]


def build_residual(
    observed: np.ndarray,
    srf: dict,
    free: list[str],
    fixed: dict,
    priors: dict[str, tuple[float, float]],
    noise_std: float,
) -> Callable[[np.ndarray], np.ndarray]:
    """MAP residual: spectral misfit stacked with standardized prior deviations.

    residual = [(F(theta) - y) / noise_std] || [(theta_i - mu_i) / sigma_i]
    Minimizing its squared norm is the MAP estimate under Gaussian observation
    noise and Gaussian parameter priors. Fixed parameters are not optimized.
    """
    observed = np.asarray(observed, dtype=float)
    prior_names = [n for n in free if n in priors]

    def residual(x: np.ndarray) -> np.ndarray:
        params = dict(fixed)
        params.update(dict(zip(free, x)))
        predicted = forward_bands(params, srf)
        spectral = (predicted - observed) / float(noise_std)
        if prior_names:
            prior_terms = np.array(
                [(params[name] - priors[name][0]) / priors[name][1] for name in prior_names],
                dtype=float,
            )
            return np.concatenate([spectral, prior_terms])
        return spectral

    return residual


def invert_case(
    observed: np.ndarray,
    srf: dict,
    truth: dict,
    case: str,
    noise_std: float = 0.001,
    lai_noise: float | None = None,
    prior_strength: float | None = None,
    max_nfev: int = 300,
    x0_offset: str = "nominal",
) -> dict:
    """Run one constrained inversion and return estimates plus uncertainty info.

    x0_offset: "nominal" (start at DEFAULT_FIXED) or "truth" (oracle
    initialization, reported separately).
    """
    if case not in ("A", "B", "C", "E"):
        raise ValueError(f"unknown case {case!r}; expected one of A, B, C, E")
    nominal = DEFAULT_FIXED.copy()

    if case == "A":
        free = list(TARGETS)
        fixed = {**nominal, "LAI": float(truth["LAI"])}
        priors: dict[str, tuple[float, float]] = {}
    elif case == "B":
        if lai_noise is None:
            raise ValueError("case B requires lai_noise")
        free = list(TARGETS)
        fixed = {**nominal, "LAI": float(truth["LAI"]) * (1.0 + float(lai_noise))}
        priors = {}
    elif case == "C":
        if prior_strength is None:
            prior_strength = 0.20
        free = list(ALL_PARAMETERS)
        fixed = {}
        priors = {
            n: (nominal[n], prior_strength * (hi - lo))
            for n, (lo, hi) in PARAMETER_RANGES.items() if n in NUISANCE
        }
    else:  # case E
        free = list(ALL_PARAMETERS)
        fixed = {}
        priors = {}

    if x0_offset == "truth":
        x0 = np.array([float(truth[name]) for name in free], dtype=float)
    else:
        x0 = np.array([float(nominal[name]) for name in free], dtype=float)

    lower = np.array([PARAMETER_RANGES[name][0] for name in free], dtype=float)
    upper = np.array([PARAMETER_RANGES[name][1] for name in free], dtype=float)

    residual = build_residual(observed, srf, free, fixed, priors, noise_std)

    t0 = time.perf_counter()
    fit = least_squares(
        residual,
        x0=x0,
        bounds=(lower, upper),
        max_nfev=max_nfev,
    )
    wall_s = time.perf_counter() - t0

    estimates = dict(zip(free, map(float, fit.x)))
    full = dict(fixed)
    full.update(estimates)

    # --- Fisher-information (approximate posterior) covariance and intervals ---
    jac = np.asarray(fit.jac, dtype=float)
    n_resid, n_free = jac.shape
    dof = n_resid - n_free
    ssr = 2.0 * float(fit.cost)
    sigma2 = ssr / dof if dof > 0 else np.inf
    jtj = jac.T @ jac
    cond_j = float(np.linalg.cond(jtj)) if jtj.size else np.inf
    if dof <= 0 or not np.isfinite(sigma2):
        # Underdetermined or degenerate fit: no meaningful uncertainty.
        cov = np.full((n_free, n_free), np.inf)
        se = np.full(n_free, np.inf)
    else:
        try:
            cov = sigma2 * np.linalg.pinv(jtj, rcond=1e-10)
            se = np.sqrt(np.maximum(np.diag(cov), 0.0))
        except np.linalg.LinAlgError:
            cov = np.full((n_free, n_free), np.inf)
            se = np.full(n_free, np.inf)
            cond_j = np.inf

    ci = {}
    covered = {}
    for i, name in enumerate(free):
        half = 1.96 * float(se[i]) if np.isfinite(se[i]) else np.inf
        est = float(estimates[name])
        ci[name] = {"estimate": est, "se": float(se[i]),
                    "lo": est - half, "hi": est + half}
        covered[name] = bool(np.isfinite(half) and abs(float(truth[name]) - est) <= half)

    errors = {name: float(estimates[name]) - float(truth[name]) for name in free}

    return {
        "case": case,
        "success": bool(fit.success),
        "nfev": int(fit.nfev),
        "wall_s": float(wall_s),
        "cost": float(fit.cost),
        "ssr": float(ssr),
        "free": list(free),
        "fixed": fixed,
        "priors": {n: [float(m), float(s)] for n, (m, s) in priors.items()},
        "x0_offset": x0_offset,
        "estimates": estimates,
        "errors": errors,
        "truth": {n: float(truth[n]) for n in free},
        "ci": ci,
        "covered": covered,
        "cond_jti": None if cond_j == np.inf else cond_j,
        "dof": int(dof),
        "noise_std": float(noise_std),
        "lai_noise": lai_noise,
        "prior_strength": prior_strength,
    }


def metrics_for_case(results: list[dict]) -> dict:
    """Aggregate R2 / RMSE / bias over synthetic cases for Cw and Cab."""
    out = {}
    for name in TARGETS:
        truths = np.array([r["truth"][name] for r in results], dtype=float)
        ests = np.array([r["estimates"][name] for r in results], dtype=float)
        errs = ests - truths
        ss_res = float(np.sum(errs**2))
        ss_tot = float(np.sum((truths - truths.mean())**2))
        out[name] = {
            "R2": float(1 - ss_res / max(ss_tot, 1e-12)),
            "RMSE": float(np.sqrt(np.mean(errs**2))),
            "MAE": float(np.mean(np.abs(errs))),
            "bias": float(np.mean(errs)),
            "n": int(len(results)),
        }
    covered_cw = sum(r["covered"]["Cw"] for r in results if "Cw" in r["covered"])
    covered_cab = sum(r["covered"]["Cab"] for r in results if "Cab" in r["covered"])
    n = len(results)
    out["coverage"] = {
        "Cw_95": covered_cw / n if n else None,
        "Cab_95": covered_cab / n if n else None,
        "n": n,
    }
    out["median_wall_s"] = float(np.median([r["wall_s"] for r in results]))
    out["n_converged"] = int(sum(1 for r in results if r["success"]))
    return out


def simulate_sample_frame(samples: int, seed: int, scenario: str = "A") -> pd.DataFrame:
    """Reuse Experiment 01's Latin-hypercube sampler for identical designs."""
    return _EXP01.sample_parameters(samples, seed, scenario)


def simulate_observations(frame: pd.DataFrame, srf: dict, noise_std: float,
                          seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Forward-simulate Sentinel-2 reflectance for every sampled parameter set.

    Returns (reflectance matrix, noise matrix) so the *same* observations can be
    fed to every case (A/B/C/E) for a fair comparison.
    """
    rng = np.random.default_rng(seed)
    records = frame.to_dict(orient="records")
    first = forward_bands(records[0], srf)
    matrix = np.zeros((len(records), len(first)), dtype=float)
    matrix[0] = first
    for i in range(1, len(records)):
        matrix[i] = forward_bands(records[i], srf)
    noise = rng.normal(0.0, noise_std, size=matrix.shape)
    return matrix + noise, noise


def run_single_date_case(frame: pd.DataFrame, observations: np.ndarray, srf: dict,
                         case: str, seed: int, noise_std: float,
                         lai_noise: float | None = None,
                         prior_strength: float | None = None) -> list[dict]:
    """Run one case over all synthetic samples; returns per-sample results."""
    results = []
    for i, record in enumerate(frame.to_dict(orient="records")):
        result = invert_case(
            observations[i], srf, record, case,
            noise_std=noise_std, lai_noise=lai_noise,
            prior_strength=prior_strength, max_nfev=300,
        )
        result["sample_index"] = int(i)
        results.append(result)
    return results


# ---------------------------------------------------------------------------
# Profile likelihood for Cw (case C configuration)
# ---------------------------------------------------------------------------

def profile_likelihood_cw(observed: np.ndarray, srf: dict, truth: dict,
                          cw_grid: np.ndarray | None = None,
                          noise_std: float = 0.001,
                          prior_strength: float = 0.20,
                          max_nfev: int = 300) -> dict:
    """Profile likelihood of Cw: fix Cw on a grid, re-optimize the rest.

    Returns Delta chi^2 = SSR(cw) - min(SSR) and the 95% interval from
    Delta chi^2 <= 3.84 (one degree of freedom).
    """
    nominal = DEFAULT_FIXED.copy()
    if cw_grid is None:
        lo, hi = PARAMETER_RANGES["Cw"]
        cw_grid = np.linspace(lo, hi, 25)
    cw_grid = np.asarray(cw_grid, dtype=float)

    free = ["Cab"] + list(NUISANCE)
    priors = {
        n: (nominal[n], prior_strength * (hi - lo))
        for n, (lo, hi) in PARAMETER_RANGES.items() if n in NUISANCE
    }

    ssr = []
    for cw in cw_grid:
        fixed = dict(nominal)
        fixed["Cw"] = float(cw)
        residual = build_residual(observed, srf, free, fixed, priors, noise_std)
        x0 = np.array([nominal[n] for n in free], dtype=float)
        lower = np.array([PARAMETER_RANGES[n][0] for n in free], dtype=float)
        upper = np.array([PARAMETER_RANGES[n][1] for n in free], dtype=float)
        fit = least_squares(residual, x0=x0, bounds=(lower, upper), max_nfev=max_nfev)
        ssr.append(2.0 * float(fit.cost))

    ssr = np.asarray(ssr, dtype=float)
    dchi2 = ssr - float(ssr.min())
    best_idx = int(np.argmin(dchi2))
    inside = dchi2 <= DELTA_CHI2_95
    ci_lo = float(cw_grid[inside].min()) if inside.any() else float("nan")
    ci_hi = float(cw_grid[inside].max()) if inside.any() else float("nan")
    truth_covered = bool(
        np.isfinite(ci_lo) and ci_lo <= float(truth["Cw"]) <= ci_hi
    )

    return {
        "cw_grid": cw_grid.tolist(),
        "dchi2": dchi2.tolist(),
        "best_cw": float(cw_grid[best_idx]),
        "truth_cw": float(truth["Cw"]),
        "ci95_lo": ci_lo,
        "ci95_hi": ci_hi,
        "ci95_width": float(ci_hi - ci_lo) if inside.any() else None,
        "truth_covered": truth_covered,
        "delta_chi2_95": DELTA_CHI2_95,
    }


# ---------------------------------------------------------------------------
# Multi-start consistency
# ---------------------------------------------------------------------------

def multi_start_consistency(observed: np.ndarray, srf: dict, truth: dict,
                            n_starts: int = 4, seed: int = 42,
                            noise_std: float = 0.001,
                            prior_strength: float = 0.20) -> dict:
    """Invert one observation from several starting points under case C.

    Reports agreement across starts: fraction converged, spread of Cw
    estimates and fraction within tolerance of the truth.
    """
    nominal = DEFAULT_FIXED.copy()
    free = list(ALL_PARAMETERS)
    lo_hi = {n: PARAMETER_RANGES[n] for n in free}
    lower = np.array([lo_hi[n][0] for n in free], dtype=float)
    upper = np.array([lo_hi[n][1] for n in free], dtype=float)
    # Priors on nuisance parameters only (matches case C in invert_case);
    # targets Cw/Cab are identified from the spectral residuals.
    priors = {
        n: (nominal[n], prior_strength * (hi - lo))
        for n, (lo, hi) in PARAMETER_RANGES.items() if n in NUISANCE
    }

    rng = np.random.default_rng(seed)
    starts = [
        np.array([nominal[n] for n in free], dtype=float),  # nominal
        np.array([lo_hi[n][0] for n in free], dtype=float),  # low bounds
        np.array([lo_hi[n][1] for n in free], dtype=float),  # high bounds
    ]
    for _ in range(max(0, n_starts - 3)):
        unit = rng.random(len(free))
        starts.append(lower + unit * (upper - lower))

    estimates = []
    converged = 0
    for x0 in starts:
        residual = build_residual(observed, srf, free, {}, priors, noise_std)
        fit = least_squares(residual, x0=x0, bounds=(lower, upper), max_nfev=300)
        if fit.success:
            converged += 1
        estimates.append(dict(zip(free, map(float, fit.x))))

    cw_ests = np.array([e["Cw"] for e in estimates], dtype=float)
    tolerance = 0.10 * (PARAMETER_RANGES["Cw"][1] - PARAMETER_RANGES["Cw"][0])
    within_tol = np.abs(cw_ests - float(truth["Cw"])) <= tolerance

    return {
        "n_starts": int(len(starts)),
        "n_converged": int(converged),
        "cw_estimates": cw_ests.tolist(),
        "cw_std": float(np.std(cw_ests)),
        "cw_truth": float(truth["Cw"]),
        "fraction_within_tolerance": float(np.mean(within_tol)),
        "tolerance": float(tolerance),
        "truth": {n: float(truth[n]) for n in free},
    }


# ---------------------------------------------------------------------------
# Case D: temporal prior on Cw trajectory
# ---------------------------------------------------------------------------

def simulate_temporal_field(n_dates: int, seed: int) -> list[dict]:
    """One field observed on n_dates dates with a known Cw trajectory.

    Cw follows one sine wave across the season; LAI grows linearly; remaining
    static nuisance parameters are fixed at nominal. Returns truths per date.
    """
    nominal = DEFAULT_FIXED.copy()
    rng = np.random.default_rng(seed)
    truths = []
    for i in range(n_dates):
        cw = float(np.clip(
            0.0155 + 0.0055 * np.sin(2.0 * np.pi * i / n_dates)
            + rng.normal(0.0, 0.0008),
            PARAMETER_RANGES["Cw"][0], PARAMETER_RANGES["Cw"][1],
        ))
        lai = float(np.clip(
            1.5 + 4.0 * i / max(n_dates - 1, 1),
            PARAMETER_RANGES["LAI"][0], PARAMETER_RANGES["LAI"][1],
        ))
        record = dict(nominal)
        record["Cw"] = cw
        record["Cab"] = 40.0
        record["LAI"] = lai
        truths.append(record)
    return truths


def temporal_case(truths: list[dict], srf: dict, noise_std: float,
                  lam: float = 0.3, seed: int = 42) -> dict:
    """Joint temporal inversion of Cw with smoothness penalty vs independent dates.

    Per-date inversions use oracle per-date LAI (truth), so they are the
    per-date ceiling; the temporal fit shares smoothness information across
    dates with LAI fixed at truth per date as well.
    """
    n_dates = len(truths)
    nominal = DEFAULT_FIXED.copy()
    # Band count comes from the forward model output so mock forward models
    # with fewer bands work in tests as well as the real 10-band SRF.
    n_bands = len(forward_bands(truths[0], srf))
    lower = np.array([PARAMETER_RANGES["Cw"][0]] * n_dates, dtype=float)
    upper = np.array([PARAMETER_RANGES["Cw"][1]] * n_dates, dtype=float)
    x0 = np.array([nominal["Cw"]] * n_dates, dtype=float)

    noise_rng = np.random.default_rng(seed + 1)
    observed = np.zeros((n_dates, n_bands), dtype=float)
    for i, record in enumerate(truths):
        observed[i] = forward_bands(record, srf) + noise_rng.normal(
            0.0, noise_std, size=n_bands
        )

    def residual(x):
        params_base = dict(nominal)
        parts = []
        for i in range(n_dates):
            params = dict(params_base)
            params["LAI"] = truths[i]["LAI"]  # oracle LAI per date
            params["Cw"] = float(x[i])
            pred = forward_bands(params, srf)
            parts.append((pred - observed[i]) / noise_std)
        if lam > 0.0:
            parts.append(np.sqrt(lam) * np.diff(x))
        return np.concatenate(parts)

    fit = least_squares(residual, x0=x0, bounds=(lower, upper), max_nfev=500)
    est_cw = np.asarray(fit.x, dtype=float)

    # Independent per-date inversions (per-date ceiling with oracle LAI)
    indep_cw = np.zeros(n_dates, dtype=float)
    for i in range(n_dates):
        rec = truths[i]

        def resid_one(x, r=rec, o=observed[i]):
            params = dict(nominal)
            params["LAI"] = r["LAI"]
            params["Cab"] = nominal["Cab"]
            params["Cw"] = float(x[0])
            return (forward_bands(params, srf) - o) / noise_std

        f1 = least_squares(
            resid_one, x0=[nominal["Cw"]],
            bounds=([PARAMETER_RANGES["Cw"][0]], [PARAMETER_RANGES["Cw"][1]]),
            max_nfev=200,
        )
        indep_cw[i] = float(f1.x[0])

    truth_cw = np.array([r["Cw"] for r in truths], dtype=float)
    dates = np.arange(n_dates)

    def rmse(a, b):
        return float(np.sqrt(np.mean((a - b) ** 2)))

    def amplitude(a):
        return float(np.std(a))

    return {
        "n_dates": int(n_dates),
        "noise_std": float(noise_std),
        "lam": float(lam),
        "truth_cw": truth_cw.tolist(),
        "est_cw_temporal": est_cw.tolist(),
        "est_cw_independent": indep_cw.tolist(),
        "dates": dates.tolist(),
        "rmse_temporal": rmse(est_cw, truth_cw),
        "rmse_independent": rmse(indep_cw, truth_cw),
        "amplitude_truth": amplitude(truth_cw),
        "amplitude_temporal": amplitude(est_cw),
        "amplitude_independent": amplitude(indep_cw),
        "amplitude_ratio_temporal": amplitude(est_cw) / max(amplitude(truth_cw), 1e-12),
        "amplitude_ratio_independent": amplitude(indep_cw) / max(amplitude(truth_cw), 1e-12),
        "success": bool(fit.success),
        "nfev": int(fit.nfev),
        "truth_lai": [float(r["LAI"]) for r in truths],
    }


# ---------------------------------------------------------------------------
# Prior-strength sensitivity for case C
# ---------------------------------------------------------------------------

def prior_strength_sweep(frame: pd.DataFrame, observations: np.ndarray, srf: dict,
                         strengths: tuple[float, ...] = PRIOR_STRENGTHS,
                         seed: int = 42, noise_std: float = 0.001,
                         max_samples: int | None = None) -> list[dict]:
    """Case C Cw/Cab RMSE vs prior strength (first max_samples samples)."""
    subset = frame if max_samples is None else frame.head(max_samples)
    sub_obs = observations[: len(subset)]
    out = []
    for strength in strengths:
        results = run_single_date_case(
            subset, sub_obs, srf, "C", seed,
            noise_std=noise_std, prior_strength=strength,
        )
        m = metrics_for_case(results)
        out.append({
            "prior_strength": float(strength),
            "n": int(len(results)),
            "Cw_RMSE": m["Cw"]["RMSE"],
            "Cw_R2": m["Cw"]["R2"],
            "Cw_bias": m["Cw"]["bias"],
            "Cab_RMSE": m["Cab"]["RMSE"],
            "Cab_R2": m["Cab"]["R2"],
            "coverage_Cw_95": m["coverage"]["Cw_95"],
            "n_converged": m["n_converged"],
        })
    return out


# ---------------------------------------------------------------------------
# Run metadata
# ---------------------------------------------------------------------------

def write_run_metadata(output: Path, seed: int, samples: int, srf_path: str | None,
                       srf_mode: str, noise_std: float) -> None:
    metadata = {
        "experiment": "02_constrained_inversion",
        "seed": seed,
        "samples": samples,
        "srf_mode": srf_mode,
        "srf_path": srf_path,
        "noise_std_reflectance": float(noise_std),
        "python": sys.version,
        "platform": platform.platform(),
        "wavelength_range_nm": [400, 2500],
        "targets": list(TARGETS),
        "nuisance_parameters": list(NUISANCE),
        "scientific_status": "synthetic_only_no_ground_truth",
        "single_date_cases": ["A", "B", "C", "E"],
        "temporal_case": "D",
    }
    write_json(output / "run_metadata.json", metadata)


def save_plots(output: Path, summary: dict, temporal: dict | None = None,
               profile: bool = False, sweep: bool = False) -> None:
    """Optional diagnostic figures (matplotlib, Agg backend). Non-fatal on failure."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return

    plots_dir = output / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    def recovery_panel(ax, results: list[dict], title: str, target: str = "Cw"):
        truths = np.array([r["truth"][target] for r in results], dtype=float)
        ests = np.array([r["estimates"][target] for r in results], dtype=float)
        ax.scatter(truths, ests, s=14, alpha=0.6, edgecolor="none")
        lo = min(float(truths.min()), float(ests.min()))
        hi = max(float(truths.max()), float(ests.max()))
        ax.plot([lo, hi], [lo, hi], "r--", linewidth=1)
        ax.set_xlabel(f"True {target}")
        ax.set_ylabel(f"Estimated {target}")
        ax.set_title(title)
        ax.grid(True, alpha=0.3)
        ax.set_aspect("equal", adjustable="box")

    cases_present = {r["case"] for s in summary.values() for r in s.get("results", [])}
    if {"A", "C", "E"} & cases_present:
        fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
        for ax, case in zip(axes, ("A", "C", "E")):
            key = f"case_{case}"
            if key in summary and summary[key].get("results"):
                recovery_panel(ax, summary[key]["results"], f"Case {case}", "Cw")
            else:
                ax.set_visible(False)
        fig.suptitle("Cw recovery: true vs estimated (synthetic)")
        fig.tight_layout(rect=[0, 0.03, 1, 0.95])
        fig.savefig(plots_dir / "cw_recovery.png", dpi=120)
        plt.close(fig)

    if sweep:
        sweep_path = output / "prior_sweep.json"
        if sweep_path.exists():
            sweep_data = json.loads(sweep_path.read_text(encoding="utf-8"))
            fig, ax = plt.subplots(figsize=(5.6, 3.6))
            xs = [s["prior_strength"] for s in sweep_data]
            ax.plot(xs, [s["Cw_RMSE"] for s in sweep_data], "o-", label="Cw RMSE")
            ax.plot(xs, [s["Cab_RMSE"] for s in sweep_data], "s-", label="Cab RMSE")
            ax.set_xlabel("Prior strength (fraction of nuisance range)")
            ax.set_ylabel("RMSE")
            ax.set_title("Case C: prior-strength sensitivity")
            ax.grid(True, alpha=0.3)
            ax.legend()
            fig.tight_layout()
            fig.savefig(plots_dir / "prior_strength.png", dpi=120)
            plt.close(fig)

    if profile:
        profile_path = output / "profile_likelihood.json"
        if profile_path.exists():
            prof = json.loads(profile_path.read_text(encoding="utf-8"))
            fig, ax = plt.subplots(figsize=(5.6, 3.6))
            grid = np.asarray(prof["cw_grid"])
            dchi2 = np.asarray(prof["dchi2"])
            ax.plot(grid, dchi2, "-", lw=1.4)
            ax.axhline(DELTA_CHI2_95, color="r", ls="--", label="95% threshold (3.84)")
            ax.axvline(prof["truth_cw"], color="g", ls=":", label="Truth")
            ax.axvline(prof["best_cw"], color="k", ls=":", label="Best fit")
            ax.set_xlabel("Cw")
            ax.set_ylabel("Delta chi^2")
            ax.set_title("Cw profile likelihood (case C, representative sample)")
            ax.grid(True, alpha=0.3)
            ax.legend()
            fig.tight_layout()
            fig.savefig(plots_dir / "profile_likelihood.png", dpi=120)
            plt.close(fig)

    if temporal:
        fig, ax = plt.subplots(figsize=(6.4, 3.6))
        dates = np.asarray(temporal["dates"])
        ax.plot(dates, temporal["truth_cw"], "o-", label="True Cw", ms=5)
        ax.plot(dates, temporal["est_cw_independent"], "s--",
                label="Independent dates", ms=5)
        ax.plot(dates, temporal["est_cw_temporal"], "^-",
                label=f"Temporal (lambda={temporal['lam']})", ms=5)
        ax.set_xlabel("Date index")
        ax.set_ylabel("Cw")
        ax.set_title("Case D: Cw trajectory recovery")
        ax.grid(True, alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(plots_dir / "temporal.png", dpi=120)
        plt.close(fig)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_run(args) -> None:
    srf = gaussian_demo_srf() if args.demo_srf else load_srf(args.srf)
    srf_mode = "approximate_gaussian_demo_only" if args.demo_srf else "user_supplied_srf"

    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)
    write_run_metadata(output, args.seed, args.samples,
                       str(args.srf) if args.srf else None, srf_mode, args.noise_std)

    frame = simulate_sample_frame(args.samples, args.seed, scenario="A")
    observations, noise = simulate_observations(frame, srf, args.noise_std, args.seed + 1)
    frame.to_csv(output / "synthetic_samples.csv", index=False)
    np.save(output / "observations.npy", observations)
    np.save(output / "noise_draw.npy", noise)

    lai_levels = [args.lai_noise] if args.lai_noise is not None else LAI_NOISE_LEVELS

    summary = {}
    if args.case in ("A", "all"):
        summary["case_A"] = run_single_date_case(
            frame, observations, srf, "A", args.seed, args.noise_std)
    if args.case in ("B", "all"):
        for noise in lai_levels:
            key = f"case_B_lai_noise_{int(noise * 100):02d}pct"
            summary[key] = run_single_date_case(
                frame, observations, srf, "B", args.seed, args.noise_std,
                lai_noise=noise)
    if args.case in ("C", "all"):
        summary["case_C"] = run_single_date_case(
            frame, observations, srf, "C", args.seed, args.noise_std,
            prior_strength=args.prior_strength)
    if args.case in ("E", "all"):
        summary["case_E"] = run_single_date_case(
            frame, observations, srf, "E", args.seed, args.noise_std)

    # Aggregate metrics; keep per-sample detail (stripped of bulky fixed/priors).
    metrics = {}
    for key, results in summary.items():
        stripped = []
        for r in results:
            stripped.append({
                "sample_index": r["sample_index"],
                "case": r["case"], "success": r["success"], "nfev": r["nfev"],
                "wall_s": r["wall_s"], "cost": r["cost"], "ssr": r["ssr"],
                "estimates": r["estimates"], "errors": r["errors"],
                "truth": r["truth"], "ci": r["ci"], "covered": r["covered"],
                "cond_jti": r["cond_jti"], "dof": r["dof"],
                "noise_std": r["noise_std"], "lai_noise": r["lai_noise"],
                "prior_strength": r["prior_strength"],
            })
        metrics[key] = metrics_for_case(results)
        metrics[key]["results"] = stripped

    write_json(output / "summary_metrics.json", metrics)

    if args.profile_likelihood and "case_C" in summary:
        rep = summary["case_C"][len(summary["case_C"]) // 2]
        truth = {n: rep["truth"][n] for n in rep["truth"]}
        prof = profile_likelihood_cw(
            observations[rep["sample_index"]], srf, truth,
            noise_std=args.noise_std, prior_strength=args.prior_strength,
        )
        write_json(output / "profile_likelihood.json", prof)

    if args.prior_sweep:
        sweep = prior_strength_sweep(frame, observations, srf,
                                     seed=args.seed, noise_std=args.noise_std,
                                     max_samples=args.sweep_samples)
        write_json(output / "prior_sweep.json", sweep)

    if args.multi_start and "case_C" in summary:
        rep = summary["case_C"][0]
        truth = {n: rep["truth"][n] for n in rep["truth"]}
        ms = multi_start_consistency(
            observations[rep["sample_index"]], srf, truth,
            n_starts=args.ms_starts, seed=args.seed,
            noise_std=args.noise_std, prior_strength=args.prior_strength,
        )
        write_json(output / "multi_start.json", ms)

    save_plots(output, metrics,
               profile=args.profile_likelihood and "case_C" in summary,
               sweep=args.prior_sweep)

    print(f"Experiment completed. Outputs: {output.resolve()}")
    for key, m in metrics.items():
        print(f"  {key}: Cw R2={m['Cw']['R2']:.4f} RMSE={m['Cw']['RMSE']:.5f} "
              f"| Cab R2={m['Cab']['R2']:.4f} RMSE={m['Cab']['RMSE']:.3f} "
              f"| converged {m['n_converged']}/{m['Cw']['n']}")


def _parse_seeds(value: str) -> list[int]:
    return [int(part) for part in value.split(",") if part.strip()]


def cmd_batch(args) -> None:
    """Run every single-date case over a seed grid, sharing observations per seed."""
    satellites = {
        "S2A": load_srf(args.srf_a),
        "S2B": load_srf(args.srf_b),
        "S2C": load_srf(args.srf_c),
    }
    seeds = _parse_seeds(args.seeds)

    root = Path(args.out_root)
    root.mkdir(parents=True, exist_ok=True)

    all_rows = []
    for sat_name, srf in satellites.items():
        for seed in seeds:
            frame = simulate_sample_frame(args.samples, seed, scenario="A")
            observations, _ = simulate_observations(
                frame, srf, args.noise_std, seed + 1)

            case_runs = {
                "A": dict(),
                "B": dict(lai_noise=args.lai_noise),
                "C": dict(prior_strength=args.prior_strength),
                "E": dict(),
            }
            for label, kw in case_runs.items():
                results = run_single_date_case(
                    frame, observations, srf, label, seed,
                    noise_std=args.noise_std, **kw)
                m = metrics_for_case(results)
                row = {
                    "satellite": sat_name, "seed": int(seed), "case": label,
                    "samples": int(args.samples),
                    "Cw_R2": m["Cw"]["R2"], "Cw_RMSE": m["Cw"]["RMSE"],
                    "Cw_bias": m["Cw"]["bias"],
                    "Cab_R2": m["Cab"]["R2"], "Cab_RMSE": m["Cab"]["RMSE"],
                    "Cab_bias": m["Cab"]["bias"],
                    "coverage_Cw_95": m["coverage"]["Cw_95"],
                    "coverage_Cab_95": m["coverage"]["Cab_95"],
                    "n_converged": m["n_converged"],
                    "median_wall_s": m["median_wall_s"],
                }
                all_rows.append(row)
                print(f"{sat_name} seed={seed} case={label}: "
                      f"Cw R2={row['Cw_R2']:.4f} RMSE={row['Cw_RMSE']:.5f} "
                      f"Cab R2={row['Cab_R2']:.4f} RMSE={row['Cab_RMSE']:.3f}")

    frame_out = pd.DataFrame(all_rows)
    frame_out.to_csv(root / "batch_summary.csv", index=False)
    write_json(root / "batch_summary.json", all_rows)
    print(f"Batch summary written to {root.resolve()}")


def cmd_cross_satellite(args) -> None:
    """Cross-satellite comparison: batch over the three converted SRF CSVs."""
    import argparse
    ns = argparse.Namespace(
        srf_a=args.srf_a, srf_b=args.srf_b, srf_c=args.srf_c,
        out_root=args.out_root, seeds=args.seeds, samples=args.samples,
        noise_std=args.noise_std, lai_noise=args.lai_noise,
        prior_strength=args.prior_strength,
    )
    cmd_batch(ns)


def cmd_temporal(args) -> None:
    srf = gaussian_demo_srf() if args.demo_srf else load_srf(args.srf)
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)

    temporal_records = []
    for rep in range(args.reps):
        truths = simulate_temporal_field(args.n_dates, args.seed + rep)
        result = temporal_case(
            truths, srf, args.noise_std, lam=args.lam, seed=args.seed + rep)
        result["rep"] = int(rep)
        temporal_records.append(result)

    summary = {
        "n_dates": int(args.n_dates),
        "noise_std": float(args.noise_std),
        "lam": float(args.lam),
        "reps": int(args.reps),
        "mean_rmse_temporal": float(np.mean([r["rmse_temporal"] for r in temporal_records])),
        "mean_rmse_independent": float(np.mean([r["rmse_independent"] for r in temporal_records])),
        "mean_amplitude_ratio_temporal": float(np.mean([r["amplitude_ratio_temporal"] for r in temporal_records])),
        "mean_amplitude_ratio_independent": float(np.mean([r["amplitude_ratio_independent"] for r in temporal_records])),
        "all_success": bool(all(r["success"] for r in temporal_records)),
    }
    write_json(output / "temporal_summary.json", summary)
    write_json(output / "temporal_per_rep.json", temporal_records)
    save_plots(output, {}, temporal=temporal_records[0] if temporal_records else None)
    print(f"Temporal case completed. Outputs: {output.resolve()}")
    print(json.dumps(summary, indent=2))


def cmd_profile(args) -> None:
    """Profile likelihood for Cw on one representative synthetic sample (case C)."""
    srf = gaussian_demo_srf() if args.demo_srf else load_srf(args.srf)
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)

    frame = simulate_sample_frame(args.samples, args.seed, scenario="A")
    observations, _ = simulate_observations(frame, srf, args.noise_std, args.seed + 1)
    rep_index = args.sample_index if args.sample_index is not None else len(frame) // 2
    record = frame.iloc[rep_index]
    truth = {n: float(record[n]) for n in ALL_PARAMETERS}

    prof = profile_likelihood_cw(
        observations[rep_index], srf, truth,
        noise_std=args.noise_std, prior_strength=args.prior_strength,
    )
    write_json(output / "profile_likelihood.json", prof)
    save_plots(output, {}, profile=True)
    print(f"Profile likelihood completed. Outputs: {output.resolve()}")
    print(json.dumps({k: prof[k] for k in ("best_cw", "truth_cw", "ci95_lo",
                                          "ci95_hi", "ci95_width", "truth_covered")},
                     indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(run):
        run.add_argument("--srf", type=Path)
        run.add_argument("--demo-srf", action="store_true",
                         help="use approximate Gaussian SRFs (smoke tests only)")
        run.add_argument("--samples", type=int, default=100)
        run.add_argument("--seed", type=int, default=42)
        run.add_argument("--noise-std", type=float, default=0.001)
        run.add_argument("--out", type=Path, required=True)

    run = sub.add_parser("run", help="Run single-date cases on one SRF.")
    add_common(run)
    run.add_argument("--case", choices=["A", "B", "C", "E", "all"], default="all")
    run.add_argument("--lai-noise", type=float, default=None,
                     help="LAI noise fraction for case B (default: 0.05/0.10/0.20 grid)")
    run.add_argument("--prior-strength", type=float, default=0.20)
    run.add_argument("--profile-likelihood", action="store_true")
    run.add_argument("--prior-sweep", action="store_true")
    run.add_argument("--sweep-samples", type=int, default=40)
    run.add_argument("--multi-start", action="store_true")
    run.add_argument("--ms-starts", type=int, default=4)
    run.set_defaults(func=cmd_run)

    batch = sub.add_parser("batch", help="Run all single-date cases for S2A/S2B/S2C, sharing observations per seed.")
    batch.add_argument("--srf-a", type=Path, required=True)
    batch.add_argument("--srf-b", type=Path, required=True)
    batch.add_argument("--srf-c", type=Path, required=True)
    batch.add_argument("--out-root", type=Path, required=True)
    batch.add_argument("--seeds", type=str, default="42,123",
                       help="comma-separated seeds")
    batch.add_argument("--samples", type=int, default=60)
    batch.add_argument("--noise-std", type=float, default=0.001)
    batch.add_argument("--lai-noise", type=float, default=0.10)
    batch.add_argument("--prior-strength", type=float, default=0.20)
    batch.set_defaults(func=cmd_batch)

    cross = sub.add_parser("cross-satellite", help="Alias of batch for the three converted SRFs.")
    cross.add_argument("--srf-a", type=Path, required=True)
    cross.add_argument("--srf-b", type=Path, required=True)
    cross.add_argument("--srf-c", type=Path, required=True)
    cross.add_argument("--out-root", type=Path, required=True)
    cross.add_argument("--seeds", type=str, default="42,123")
    cross.add_argument("--samples", type=int, default=60)
    cross.add_argument("--noise-std", type=float, default=0.001)
    cross.add_argument("--lai-noise", type=float, default=0.10)
    cross.add_argument("--prior-strength", type=float, default=0.20)
    cross.set_defaults(func=cmd_cross_satellite)

    temp = sub.add_parser("temporal", help="Case D: temporal prior on the Cw trajectory.")
    temp.add_argument("--srf", type=Path)
    temp.add_argument("--demo-srf", action="store_true")
    temp.add_argument("--n-dates", type=int, default=6)
    temp.add_argument("--reps", type=int, default=5)
    temp.add_argument("--noise-std", type=float, default=0.001)
    temp.add_argument("--lam", type=float, default=0.3)
    temp.add_argument("--seed", type=int, default=42)
    temp.add_argument("--out", type=Path, required=True)
    temp.set_defaults(func=cmd_temporal)

    prof = sub.add_parser("profile", help="Cw profile likelihood for one synthetic sample (case C).")
    add_common(prof)
    prof.add_argument("--sample-index", type=int, default=None)
    prof.add_argument("--prior-strength", type=float, default=0.20)
    prof.set_defaults(func=cmd_profile)

    return parser


if __name__ == "__main__":
    arguments = build_parser().parse_args()
    arguments.func(arguments)
