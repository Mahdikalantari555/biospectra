"""Profile-likelihood analysis for selected free parameters."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ModelExecutionError, ValidationError
from biospectra.core.provenance import base_provenance
from biospectra.inversion.local import OptimizerConfig
from biospectra.inversion.problem import RetrievalProblem
from biospectra.uncertainty.labels import LOCAL_APPROXIMATION_LABEL, PROFILE_INTERVAL_LABEL


def _profile_objective(
    problem: RetrievalProblem,
    fixed_index: int,
    grid_value: float,
    start_vector: NDArray[np.float64],
    config: OptimizerConfig,
) -> tuple[float, float, float, NDArray[np.float64], bool, int]:
    """Optimize all free parameters except ``fixed_index`` at ``grid_value``."""
    from scipy.optimize import least_squares

    free = problem.free
    mask = np.arange(free.size) != fixed_index
    reduced_ids = [pid for i, pid in enumerate(free.ids) if i != fixed_index]
    if not reduced_ids:
        vector = start_vector.copy()
        vector[fixed_index] = grid_value
        total, spectral, prior = problem.objective_parts(vector)
        return total, spectral, prior, vector, True, 1

    lower = free.lower[mask]
    upper = free.upper[mask]
    x0 = np.clip(start_vector[mask], lower, upper)
    spans = np.where(upper - lower > 0, upper - lower, 1.0)

    def assemble(reduced: NDArray[np.float64]) -> NDArray[np.float64]:
        full = start_vector.copy()
        full[fixed_index] = grid_value
        full[mask] = reduced
        return full

    evaluations = {"n": 0}

    def residuals(reduced: NDArray[np.float64]) -> NDArray[np.float64]:
        evaluations["n"] += 1
        return problem.residuals(assemble(reduced))

    try:
        result = least_squares(
            residuals,
            x0,
            bounds=(lower, upper),
            x_scale=spans,
            ftol=config.tolerance,
            xtol=config.tolerance,
            gtol=config.tolerance,
            max_nfev=config.max_nfev,
        )
        final = assemble(np.asarray(result.x, dtype=np.float64))
        success = bool(result.success)
        nfev = int(result.nfev)
    except (ValidationError, ModelExecutionError):
        final = assemble(x0)
        total, spectral, prior = problem.objective_parts(final)
        return total, spectral, prior, final, False, evaluations["n"]
    total, spectral, prior = problem.objective_parts(final)
    return total, spectral, prior, final, success, nfev


def profile_likelihood(
    problem: RetrievalProblem,
    parameter_id: str,
    estimates: dict[str, float] | None = None,
    *,
    n_steps: int = 15,
    threshold: float = 1.0,
    config: OptimizerConfig | None = None,
    run_id: str = "",
    ctx: Any = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> dict[str, Any]:
    """Profile the objective over one free parameter.

    At every grid point the remaining free parameters are re-optimized. The
    reported interval is where Δobjective ≤ ``threshold`` around the grid
    minimum — an approximate likelihood-ratio interval under regularity
    assumptions, explicitly not a calibrated posterior interval.
    """
    free = problem.free
    if parameter_id not in free.ids:
        raise ValidationError(
            f"پارامتر '{parameter_id}' در بردار آزاد نیست و پروفایل ندارد.",
            details={"free": list(free.ids)},
        )
    if n_steps < 3:
        raise ValidationError("n_steps must be >= 3")
    if threshold <= 0:
        raise ValidationError("threshold must be positive")
    config = config or OptimizerConfig()
    started = time.perf_counter()

    def noise_scale(best_spectral: float) -> tuple[float, str]:
        """Map the user threshold (Δχ² units) onto raw weighted-SSR units.

        When the observation records its noise sigma, ΔSSR ≤ σ²·threshold is the
        classical likelihood-ratio rule. With plain unit weights the residual
        variance at the optimum is used instead; with arbitrary weights the
        objective is assumed to already be χ²-like (inverse-variance weights).
        """
        source_sigma = problem.observation.source.get("noise_sigma")
        if isinstance(source_sigma, (int, float)) and source_sigma > 0:
            return float(source_sigma) ** 2, "observation_noise_sigma"
        weights = problem.observation.weights
        if np.allclose(weights, weights[0]):
            n_points = problem.observation.size
            dof = max(n_points - free.size, 1)
            return max(best_spectral / dof, 1e-12), "residual_variance_estimate"
        return 1.0, "weights_assumed_inverse_variance"

    index = list(free.ids).index(parameter_id)
    if estimates is None:
        base = free.initial.copy()
    else:
        base = free.pack(estimates)
    grid = np.linspace(free.lower[index], free.upper[index], n_steps)

    points: list[dict[str, Any]] = []
    best_vector = base.copy()
    best_objective = float("inf")
    best_index = 0
    any_success = False
    p0, p1 = progress_range
    for step, value in enumerate(grid):
        if ctx is not None:
            ctx.check_cancelled()
            frac = p0 + (p1 - p0) * (step / max(len(grid), 1))
            ctx.progress(frac, f"پروفایل {parameter_id}: گام {step + 1}/{len(grid)}")
        total, spectral, prior, vector, success, nfev = _profile_objective(
            problem, index, float(value), base, config
        )
        base = vector  # warm start for the neighbouring grid point
        points.append(
            {
                "value": float(value),
                "objective": total,
                "spectral": spectral,
                "prior": prior,
                "success": success,
                "nfev": nfev,
            }
        )
        any_success = any_success or success
        if total < best_objective:
            best_objective = total
            best_vector = vector.copy()
            best_index = step

    if not any_success:
        raise ValidationError("پروفایل‌سازی در هیچ نقطه‌ای از شبکه همگرا نشد")

    sigma2, sigma2_source = noise_scale(points[best_index]["spectral"])
    threshold_ssr = threshold * sigma2
    deltas = [point["objective"] - best_objective for point in points]
    # Contiguous region around the minimum with ΔSSR ≤ threshold (Δχ² units).
    left = best_index
    while left - 1 >= 0 and deltas[left - 1] <= threshold_ssr:
        left -= 1
    right = best_index
    while right + 1 < len(points) and deltas[right + 1] <= threshold_ssr:
        right += 1
    interval = [points[left]["value"], points[right]["value"]]
    at_boundary = left == 0 or right == len(points) - 1

    warnings = list(problem.warnings)
    if at_boundary:
        warnings.append(
            f"بازه پروفایل برای '{parameter_id}' به مرز دامنه رسید؛ آستانه در محدوده جستجو "
            "بسته نشده است."
        )
    if right - left == 0:
        warnings.append(
            f"بازه پروفایل برای '{parameter_id}' تنها یک نقطه شبکه را پوشش می‌دهد؛ شبکه را ریزتر کنید."
        )

    return {
        "kind": "profile_likelihood",
        "run_id": run_id,
        "parameter_id": parameter_id,
        "grid": points,
        "best": {
            "value": points[best_index]["value"],
            "objective": best_objective,
            "estimates": {key: float(v) for key, v in zip(free.ids, best_vector)},
        },
        "delta": deltas,
        "threshold": threshold,
        "threshold_ssr": threshold_ssr,
        "sigma2": sigma2,
        "sigma2_source": sigma2_source,
        "interval": interval,
        "interval_closed": not at_boundary,
        "n_steps": n_steps,
        "seed": config.seed,
        "warnings": warnings,
        "method": {
            "kind": "profile_likelihood",
            "reoptimization": "bounded_local_least_squares",
            "delta_rule": f"delta_objective <= {threshold} * sigma2 ({sigma2_source})",
            "objective": "weighted_spectral_ssr_plus_prior",
        },
        "labels": {
            "interval": PROFILE_INTERVAL_LABEL,
            "uncertainty": LOCAL_APPROXIMATION_LABEL,
        },
        "provenance": {**base_provenance(), "observation": problem.observation.to_dict()},
        "runtime_seconds": time.perf_counter() - started,
    }
