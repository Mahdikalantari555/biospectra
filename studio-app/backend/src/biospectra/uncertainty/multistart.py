"""Multi-start dispersion analysis for sensitivity to initialization."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from biospectra.core.errors import ValidationError
from biospectra.core.provenance import base_provenance
from biospectra.inversion.lut import latin_hypercube
from biospectra.inversion.local import OptimizerConfig, run_local
from biospectra.inversion.problem import RetrievalProblem
from biospectra.uncertainty.labels import LOCAL_APPROXIMATION_LABEL


def multistart(
    problem: RetrievalProblem,
    config: OptimizerConfig | None = None,
    *,
    n_starts: int = 20,
    seed: int = 0,
    ctx: Any = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> dict[str, Any]:
    """Run bounded local optimization from ``n_starts`` seeded starting points.

    Reports dispersion of the retrieved parameters across successful starts —
    a practical stability diagnostic, not a posterior distribution.
    """
    if problem.free.size == 0:
        raise ValidationError("Multi-start requires at least one free parameter")
    if n_starts < 2:
        raise ValidationError("n_starts must be >= 2")
    config = config or OptimizerConfig()
    local_config = OptimizerConfig(**{**config.to_dict(), "algorithm": "local"})
    started = time.perf_counter()

    starts = latin_hypercube(problem.free.lower, problem.free.upper, n_starts - 1, seed + 1)
    starts = np.vstack([problem.free.initial[None, :], starts])

    p0, p1 = progress_range
    runs: list[dict[str, Any]] = []
    vectors: list[np.ndarray] = []
    objectives: list[float] = []
    for index, start in enumerate(starts):
        if ctx is not None:
            ctx.check_cancelled()
            frac = p0 + (p1 - p0) * (index / max(len(starts), 1))
            ctx.progress(frac, f"تحلیل چندشروع {index + 1}/{len(starts)}")
        outcome = run_local(problem, start, local_config)
        runs.append(
            {
                "start_index": index,
                "start": {k: float(v) for k, v in zip(problem.free.ids, start)},
                "estimates": {k: float(v) for k, v in zip(problem.free.ids, outcome.vector)},
                "objective": float(outcome.objective),
                "nfev": int(outcome.nfev),
                "success": bool(outcome.success),
                "message": outcome.message,
            }
        )
        if outcome.success:
            vectors.append(outcome.vector)
            objectives.append(float(outcome.objective))

    if not vectors:
        raise ValidationError("هیچ‌یک از اجراهای چندشروع با موفقیت همگرا نشد")

    matrix = np.vstack(vectors)
    best_index = int(np.argmin(objectives))
    dispersion = {}
    for column, param_id in enumerate(problem.free.ids):
        values = matrix[:, column]
        dispersion[param_id] = {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)) if values.size > 1 else 0.0,
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "range": float(np.max(values) - np.min(values)),
        }

    warnings = list(problem.warnings)
    success_rate = len(vectors) / len(starts)
    if success_rate < 1.0:
        warnings.append(
            f"تنها {len(vectors)} از {len(starts)} شروع همگرا شدند؛ پراکندگی ممکن است ناقص باشد."
        )
    wide = [
        pid
        for pid, stats in dispersion.items()
        if stats["range"] > 0.05 * max(abs(stats["mean"]), 1e-12)
    ]
    if wide:
        warnings.append(
            "پراکندگی چندشروع برای پارامترها زیاد است: " + ", ".join(wide) +
            "؛ نتیجه به مقدار اولیه حساس است."
        )

    payload = {
        "kind": "multistart",
        "n_starts": len(starts),
        "n_successful": len(vectors),
        "success_rate": success_rate,
        "seed": seed,
        "dispersion": dispersion,
        "best": {
            "estimates": {
                key: float(value)
                for key, value in zip(problem.free.ids, vectors[best_index])
            },
            "objective": objectives[best_index],
        },
        "runs": runs,
        "warnings": warnings,
        "method": {
            "start_design": "latin_hypercube_plus_initial",
            "optimizer": "bounded_local_least_squares",
        },
        "labels": {
            "uncertainty": LOCAL_APPROXIMATION_LABEL,
            "dispersion": "انحراف معیار بین شروع‌ها؛ تخمین عدم‌قطعیت آماری نیست.",
        },
        "provenance": {**base_provenance(), "observation": problem.observation.to_dict()},
        "runtime_seconds": time.perf_counter() - started,
    }
    return payload
