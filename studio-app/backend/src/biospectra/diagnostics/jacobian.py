"""Finite-difference Jacobian, scaled sensitivity and conditioning diagnostics.

The Jacobian is taken of the *weighted spectral residuals* with respect to the
free parameters (prior terms are excluded: priors are user assumptions, not
information carried by the observation). Column scaling multiplies each column
by its parameter span so sensitivities are comparable across units.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ModelExecutionError, ValidationError
from biospectra.inversion.problem import RetrievalProblem
from biospectra.parameters.registry import REGISTRY, REGISTRY_VERSION

_RELATIVE_STEP = 1.0e-4
CORRELATION_WARNING_THRESHOLD = 0.95
CONDITION_WARNING_THRESHOLD = 1.0e6
WEAK_SENSITIVITY_RELATIVE = 1.0e-3


def _fd_step(vector: NDArray[np.float64], spans: NDArray[np.float64]) -> NDArray[np.float64]:
    return np.maximum(_RELATIVE_STEP * spans, 1.0e-9)


def finite_difference_jacobian(
    problem: RetrievalProblem,
    vector: NDArray[np.float64] | list[float],
) -> tuple[NDArray[np.float64], list[str]]:
    """Central-difference Jacobian of weighted spectral residuals.

    Returns (J, warnings). Shape: (n_observations, n_free).
    """
    free = problem.free
    x = np.clip(np.asarray(vector, dtype=np.float64), free.lower, free.upper)
    warnings: list[str] = []
    if free.size == 0:
        return np.zeros((problem.observation.size, 0)), warnings
    base = problem.spectral_residuals(x)
    columns: list[NDArray[np.float64]] = []
    steps = _fd_step(x, free.spans)
    for index in range(free.size):
        step = steps[index]
        lo, hi = free.lower[index], free.upper[index]
        forward = min(x[index] + step, hi)
        backward = max(x[index] - step, lo)
        x_plus, x_minus = x.copy(), x.copy()
        x_plus[index] = forward
        x_minus[index] = backward
        span = forward - backward
        if span <= 0:
            columns.append(np.zeros_like(base))
            warnings.append(f"{free.ids[index]}: گام تفاضلی معتبری در مرز موجود نیست.")
            continue
        try:
            r_plus = problem.spectral_residuals(x_plus)
            r_minus = problem.spectral_residuals(x_minus)
            columns.append((r_plus - r_minus) / span)
        except (ValidationError, ModelExecutionError):
            # Fall back to a one-sided difference from the base point.
            try:
                r_side = problem.spectral_residuals(x_plus)
                columns.append((r_side - base) / span)
            except (ValidationError, ModelExecutionError):
                columns.append(np.zeros_like(base))
                warnings.append(
                    f"{free.ids[index]}: ارزیابی تفاضلی مدل ناموفق بود؛ ستون حساسیت صفر شد."
                )
    jacobian = np.column_stack(columns) if columns else np.zeros((base.size, 0))
    return jacobian, warnings


def jacobian_diagnostics(
    problem: RetrievalProblem,
    vector: NDArray[np.float64] | list[float],
) -> dict[str, Any]:
    """Rank, conditioning, scaled sensitivity and correlation diagnostics."""
    started = time.perf_counter()
    free = problem.free
    jacobian, warnings = finite_difference_jacobian(problem, vector)
    spans = free.spans
    scaled = jacobian * spans[None, :] if jacobian.size else jacobian

    n_obs, n_free = scaled.shape
    if n_free == 0:
        return {
            "n_observations": n_obs,
            "n_free": 0,
            "parameters": [],
            "warnings": ["پارامتر آزادی برای تشخیص وجود ندارد."],
            "method": _method_block(),
        }

    column_norms = np.linalg.norm(scaled, axis=0)
    max_norm = float(column_norms.max()) if column_norms.size else 0.0
    relative = (
        column_norms / max_norm if max_norm > 0 else np.zeros_like(column_norms)
    )

    singular_values = np.linalg.svd(scaled, compute_uv=False)
    tolerance = (
        float(singular_values[0]) * max(scaled.shape) * np.finfo(np.float64).eps
        if singular_values.size and singular_values[0] > 0
        else 0.0
    )
    rank = int(np.sum(singular_values > tolerance)) if singular_values.size else 0
    smallest = float(singular_values[-1]) if singular_values.size else 0.0
    condition = float(singular_values[0] / smallest) if smallest > 0 else float("inf")

    correlation = np.full((n_free, n_free), np.nan)
    strong_pairs: list[dict[str, Any]] = []
    norms = np.linalg.norm(scaled, axis=0)
    for i in range(n_free):
        for j in range(n_free):
            denominator = norms[i] * norms[j]
            if denominator <= 0:
                continue
            value = float(scaled[:, i] @ scaled[:, j] / denominator)
            correlation[i, j] = value
            if i < j and abs(value) >= CORRELATION_WARNING_THRESHOLD:
                strong_pairs.append(
                    {"a": free.ids[i], "b": free.ids[j], "correlation": round(value, 4)}
                )

    parameters = []
    for index, param_id in enumerate(free.ids):
        definition = REGISTRY.get(param_id)
        parameters.append(
            {
                "id": param_id,
                "symbol": definition.symbol,
                "unit": definition.unit,
                "scaled_sensitivity": float(column_norms[index]),
                "relative_sensitivity": float(relative[index]),
                "weak": bool(relative[index] < WEAK_SENSITIVITY_RELATIVE),
            }
        )

    if rank < n_free:
        warnings.append(
            f"رتبه ماتریس حساسیت ({rank}) کمتر از تعداد پارامتر آزاد ({n_free}) است؛ "
            "پارامترها به‌طور مشترک از مشاهده قابل تشخیص نیستند."
        )
    if not np.isfinite(condition) or condition > CONDITION_WARNING_THRESHOLD:
        warnings.append(
            f"شرط ماتریس حساسیت بالاست ({condition:.2e})؛ تخمین‌ها ممکن است بی‌ثبات باشد."
        )
    for item in parameters:
        if item["weak"]:
            warnings.append(
                f"حساسیت مقیاس‌شده '{item['id']}' بسیار کم است؛ این پارامتر از این مشاهده "
                "تقریباً قابل تشخیص نیست."
            )
    for pair in strong_pairs:
        warnings.append(
            f"هم‌بستگی شدید بین '{pair['a']}' و '{pair['b']}' ({pair['correlation']}): "
            "بازیابی هم‌زمان آن‌ها نامشخص است."
        )

    return {
        "n_observations": n_obs,
        "n_free": n_free,
        "parameters": parameters,
        "singular_values": [float(value) for value in singular_values],
        "rank": rank,
        "condition_number": condition if np.isfinite(condition) else None,
        "condition_number_infinite": not np.isfinite(condition),
        "tolerance": tolerance,
        "correlation": {
            free.ids[i]: {
                free.ids[j]: (None if np.isnan(correlation[i, j]) else float(correlation[i, j]))
                for j in range(n_free)
            }
            for i in range(n_free)
        },
        "strong_correlations": strong_pairs,
        "warnings": warnings,
        "method": _method_block(),
        "labels": {
            "sensitivity": "حساسیت‌های مقیاس‌شده بر اساس تفاضل محدود و دامنه پارامتر محاسبه شده‌اند.",
            "identifiability": "رتبه/شرط/هم‌بستگی شواهد موضعی‌اند؛ اثبات شناسایی‌پذیری نیستند.",
        },
        "runtime_seconds": time.perf_counter() - started,
    }


def _method_block() -> dict[str, Any]:
    return {
        "kind": "finite_difference",
        "scheme": "central",
        "relative_step": _RELATIVE_STEP,
        "residual_space": "weighted_spectral",
        "column_scaling": "parameter_span",
        "registry_version": REGISTRY_VERSION,
    }
