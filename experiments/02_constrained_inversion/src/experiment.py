"""Experiment 02: constrained PROSAIL inversion and Cw identifiability.

Synthetic-only experiment. It isolates the value of independent/noisy LAI
information and nuisance-parameter priors before any real-image inversion.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import qmc

ROOT = Path(__file__).resolve().parents[3]
EXP01 = ROOT / "experiments" / "01_parameter_identifiability" / "src" / "experiment.py"
spec = importlib.util.spec_from_file_location("biospectra_exp01", EXP01)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Cannot load Experiment 01 module: {EXP01}")
exp01 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp01)

PARAMS = list(exp01.PARAMETER_RANGES)
TARGETS = ["Cw", "Cab"]
NUISANCE = [p for p in PARAMS if p not in TARGETS]
BOUNDS = np.array([exp01.PARAMETER_RANGES[p] for p in PARAMS], dtype=float)
LOW, HIGH = BOUNDS[:, 0], BOUNDS[:, 1]
RANGE = HIGH - LOW
NOMINAL = np.array([exp01.DEFAULT_FIXED[p] for p in PARAMS], dtype=float)
DEFAULT_PRIOR_FRACTIONS = {
    "LAI": 0.10, "N": 0.10, "Cm": 0.20,
    "lidfa": 0.10, "hspot": 0.20, "psoil": 0.20,
}


def sample_design(n: int, seed: int) -> pd.DataFrame:
    """LHS over the same broad parameter ranges as Experiment 01."""
    unit = qmc.LatinHypercube(d=len(PARAMS), seed=seed).random(n=n)
    values = qmc.scale(unit, LOW, HIGH)
    return pd.DataFrame(values, columns=PARAMS)


def forward(theta: np.ndarray, srf: dict) -> np.ndarray:
    return exp01.convolve_spectra(
        exp01.WAVELENGTH_NM, exp01.run_prosail(dict(zip(PARAMS, theta))), srf
    )[0]


def scaled_jacobian(theta: np.ndarray, srf: dict, indices: list[int]) -> np.ndarray:
    """Finite-difference Jacobian with columns scaled by parameter ranges."""
    columns = []
    for idx in indices:
        step = max(RANGE[idx] * 1e-3, 1e-8)
        xp, xm = theta.copy(), theta.copy()
        xp[idx] = min(theta[idx] + step, HIGH[idx])
        xm[idx] = max(theta[idx] - step, LOW[idx])
        denom = xp[idx] - xm[idx]
        columns.append((forward(xp, srf) - forward(xm, srf)) / denom * RANGE[idx])
    return np.column_stack(columns)


def jacobian_diagnostics(jac: np.ndarray, noise_std: float) -> dict:
    """SVD/Fisher diagnostics; condition number is explicitly scale-dependent."""
    singular = np.linalg.svd(jac, compute_uv=False)
    tol = singular[0] * max(jac.shape) * np.finfo(float).eps if len(singular) else 0
    rank = int(np.sum(singular > tol))
    cond = float(singular[0] / singular[-1]) if len(singular) and singular[-1] > 0 else None
    fisher = jac.T @ jac / (noise_std ** 2)
    eig = np.linalg.eigvalsh(fisher)
    return {
        "scaled_jacobian_rank": rank,
        "n_parameters": int(jac.shape[1]),
        "singular_values": singular.tolist(),
        "condition_number": cond,
        "fisher_eigenvalues": eig.tolist(),
        "fisher_condition_number": (
            float(eig[-1] / eig[0]) if len(eig) and eig[0] > 0 else None
        ),
        "noise_std_reflectance": float(noise_std),
    }


def metrics(truth: np.ndarray, estimate: np.ndarray) -> dict:
    err = estimate - truth
    denom = np.sum((truth - np.mean(truth)) ** 2)
    return {
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": float(np.sqrt(np.mean(err ** 2))),
        "bias": float(np.mean(err)),
        "R2": float(1 - np.sum(err ** 2) / denom) if denom > 0 else None,
    }


def solve_one(
    observed: np.ndarray,
    srf: dict,
    noise_std: float,
    start: np.ndarray,
    free_indices: list[int],
    prior: dict[int, tuple[float, float]] | None = None,
    fixed: np.ndarray | None = None,
) -> tuple[np.ndarray, object]:
    """Bounded weighted least squares with optional Gaussian parameter priors."""
    fixed_theta = NOMINAL.copy() if fixed is None else fixed.copy()
    prior = prior or {}
    lo, hi = LOW[free_indices], HIGH[free_indices]

    def assemble(x):
        theta = fixed_theta.copy()
        theta[free_indices] = x
        return theta

    def residual(x):
        theta = assemble(x)
        pieces = [(forward(theta, srf) - observed) / noise_std]
        for idx, (mu, sigma) in prior.items():
            pieces.append(np.array([(theta[idx] - mu) / sigma]))
        return np.concatenate(pieces)

    x0 = np.clip(start[free_indices], lo + 1e-10, hi - 1e-10)
    fit = least_squares(residual, x0=x0, bounds=(lo, hi), max_nfev=250, method="trf")
    return assemble(fit.x), fit


def prior_center(value: float, idx: int, fraction: float, rng: np.random.Generator):
    sigma = max(abs(value) * fraction, RANGE[idx] * 1e-4)
    mu = float(np.clip(value + rng.normal(0, sigma), LOW[idx], HIGH[idx]))
    return mu, sigma


def run_static_experiment(data: pd.DataFrame, srf: dict, args, out: Path) -> dict:
    rng = np.random.default_rng(args.seed + 100)
    noise = args.noise_std
    results = []
    jac_records = []
    # A: oracle LAI; all other nuisance values are known to isolate the LAI effect.
    # B: LAI observed with relative Gaussian error; optimize LAI with that prior.
    # C: all nuisance parameters have noisy external priors.
    # E: unconstrained all-parameter inversion (no nuisance priors).
    cases = {
        "A_oracle_lai": {"free": [0, 1], "prior_mode": "none"},
        "B_noisy_lai_05": {"free": [0, 1, 2], "lai_fraction": 0.05},
        "B_noisy_lai_10": {"free": [0, 1, 2], "lai_fraction": 0.10},
        "B_noisy_lai_20": {"free": [0, 1, 2], "lai_fraction": 0.20},
        "C_constrained_nuisance": {"free": list(range(len(PARAMS))), "prior_mode": "all"},
        "E_unconstrained": {"free": list(range(len(PARAMS))), "prior_mode": "none"},
    }
    for case_name, cfg in cases.items():
        estimates, truths, costs, successes = [], [], [], []
        for row in data.itertuples(index=False):
            truth = np.array(row, dtype=float)
            observed = forward(truth, srf) + rng.normal(0, noise, len(srf))
            prior = {}
            fixed = truth.copy() if case_name == "A_oracle_lai" else NOMINAL.copy()
            if case_name.startswith("B_"):
                mu, sigma = prior_center(
                    truth[2], 2, cfg["lai_fraction"], rng
                )
                prior[2] = (mu, sigma)
                fixed[2] = truth[2]
            elif case_name == "C_constrained_nuisance":
                for idx, name in enumerate(PARAMS):
                    if name in TARGETS:
                        continue
                    fraction = DEFAULT_PRIOR_FRACTIONS[name]
                    mu, sigma = prior_center(truth[idx], idx, fraction, rng)
                    prior[idx] = (mu, sigma)
            # A is an oracle benchmark: nuisance values are fixed to truth.
            # B fixes non-LAI nuisance values to truth to isolate LAI prior quality.
            if case_name.startswith("B_"):
                for idx in range(len(PARAMS)):
                    if idx not in (0, 1, 2):
                        fixed[idx] = truth[idx]
            starts = [truth.copy()]
            if case_name == "E_unconstrained" or case_name == "C_constrained_nuisance":
                starts = [
                    np.clip(NOMINAL + rng.normal(0, RANGE * 0.15), LOW + 1e-7, HIGH - 1e-7)
                    for _ in range(args.multistart)
                ]
            best_theta, best_fit = None, None
            for start in starts:
                theta, fit = solve_one(
                    observed, srf, noise, start, cfg["free"], prior=prior, fixed=fixed
                )
                if best_fit is None or fit.cost < best_fit.cost:
                    best_theta, best_fit = theta, fit
            estimates.append(best_theta[[0, 1]])
            truths.append(truth[[0, 1]])
            costs.append(float(best_fit.cost))
            successes.append(bool(best_fit.success))
        estimates, truths = np.asarray(estimates), np.asarray(truths)
        results.append({
            "case": case_name,
            "n": len(data),
            "Cw": metrics(truths[:, 0], estimates[:, 0]),
            "Cab": metrics(truths[:, 1], estimates[:, 1]),
            "median_weighted_cost": float(np.median(costs)),
            "optimizer_success_rate": float(np.mean(successes)),
        })
    # Local full-parameter identifiability at median design point.
    center = data[PARAMS].median().to_numpy(dtype=float)
    jac_records.append({
        "location": "median_parameter_design",
        **jacobian_diagnostics(scaled_jacobian(center, srf, list(range(len(PARAMS)))), noise),
    })
    return {"static_cases": results, "local_identifiability": jac_records}


def run_temporal_experiment(srf: dict, args) -> dict:
    """Synthetic 12-date joint inversion: compare independent and smoothness-prior fits."""
    rng = np.random.default_rng(args.seed + 200)
    n_dates = args.n_dates
    if n_dates < 4:
        raise ValueError("--n-dates must be >=4")
    base = NOMINAL.copy()
    truth = np.tile(base, (n_dates, 1))
    # Smooth but non-constant synthetic trajectories; these are design assumptions,
    # not an empirical sugarcane phenology model.
    phase = np.linspace(0, 2 * np.pi, n_dates)
    truth[:, 0] = np.clip(base[0] * (1 + 0.20 * np.sin(phase)), LOW[0], HIGH[0])
    truth[:, 2] = np.clip(base[2] * (1 + 0.25 * np.sin(phase - 0.7)), LOW[2], HIGH[2])
    obs = np.vstack([forward(row, srf) for row in truth])
    obs += rng.normal(0, args.noise_std, obs.shape)

    # LAI prior is intentionally noisy; temporal regularization is applied to
    # Cw and LAI increments. This tests the prior's effect, not real crop dynamics.
    lai_sigma = np.maximum(np.abs(truth[:, 2]) * 0.10, RANGE[2] * 1e-4)
    lai_obs = np.clip(truth[:, 2] + rng.normal(0, lai_sigma, n_dates), LOW[2], HIGH[2])
    free = [0, 1, 2]
    lower = np.tile(LOW[free], n_dates)
    upper = np.tile(HIGH[free], n_dates)
    x0 = np.tile(NOMINAL[free], n_dates)

    def objective(x, smooth_lambda):
        theta = x.reshape(n_dates, len(free))
        pieces = []
        for t in range(n_dates):
            full = NOMINAL.copy()
            full[free] = theta[t]
            pieces.append((forward(full, srf) - obs[t]) / args.noise_std)
            pieces.append(np.array([(theta[t, 2] - lai_obs[t]) / lai_sigma[t]]))
        if smooth_lambda > 0:
            # First differences; endpoints are not forced to any fixed value.
            scale = np.array([RANGE[0], RANGE[1], RANGE[2]])
            delta = np.diff(theta, axis=0) / scale
            pieces.append(np.sqrt(smooth_lambda) * delta.ravel())
        return np.concatenate(pieces)

    fits = {}
    for label, lam in [("independent_dates", 0.0), ("temporal_prior", args.temporal_lambda)]:
        fit = least_squares(
            lambda x: objective(x, lam), x0=x0, bounds=(lower, upper),
            max_nfev=500, method="trf",
        )
        estimate = fit.x.reshape(n_dates, len(free))
        fits[label] = {
            "Cw": metrics(truth[:, 0], estimate[:, 0]),
            "LAI": metrics(truth[:, 2], estimate[:, 2]),
            "weighted_cost": float(fit.cost),
            "optimizer_success": bool(fit.success),
        }
    return {
        "n_dates": n_dates,
        "temporal_lambda": args.temporal_lambda,
        "synthetic_trajectory_note": "Illustrative smooth trajectories, not calibrated crop phenology.",
        "comparisons": fits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--srf", type=Path, required=True, help="SRF CSV: band,wavelength_nm,response")
    parser.add_argument("--samples", type=int, default=80)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--noise-std", type=float, default=0.001)
    parser.add_argument("--multistart", type=int, default=5)
    parser.add_argument("--n-dates", type=int, default=12)
    parser.add_argument("--temporal-lambda", type=float, default=0.05)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 8 or args.multistart < 1 or args.noise_std <= 0:
        parser.error("--samples >= 8, --multistart >= 1 and --noise-std > 0 are required")
    srf = exp01.load_srf(args.srf)
    args.out.mkdir(parents=True, exist_ok=False)
    design = sample_design(args.samples, args.seed)
    static = run_static_experiment(design, srf, args, args.out)
    temporal = run_temporal_experiment(srf, args)
    payload = {
        "experiment": "02_constrained_inversion",
        "seed": args.seed,
        "samples": args.samples,
        "noise_std_reflectance": args.noise_std,
        "multistart": args.multistart,
        "sensor_bands": list(srf),
        "python": sys.version,
        "platform": platform.platform(),
        "parameter_ranges": {p: list(exp01.PARAMETER_RANGES[p]) for p in PARAMS},
        "static": static,
        "temporal": temporal,
        "scientific_scope": "synthetic-only; no real imagery or field validation",
    }
    (args.out / "results.json").write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    design.to_csv(args.out / "parameter_design.csv", index=False)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
