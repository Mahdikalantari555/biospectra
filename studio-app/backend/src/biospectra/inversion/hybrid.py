"""Hybrid retrieval orchestration: LUT/global initialization + local refinement.

Deterministic stages for a fixed seed and identical inputs. Convergence is
reported as an optimizer status — never as proof of physical correctness.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError
from biospectra.core.provenance import base_provenance, utc_now_iso
from biospectra.inversion.local import (
    OptimizeOutcome,
    OptimizerConfig,
    downsample_history,
    run_algorithm,
    run_lut,
    run_local,
)
from biospectra.inversion.problem import RetrievalProblem
from biospectra.parameters.registry import REGISTRY_VERSION


@dataclass(slots=True)
class InversionResult:
    run_id: str
    algorithm: str
    seed: int
    estimates: dict[str, float]
    fixed: dict[str, float]
    free_ids: list[str]
    predicted: NDArray[np.float64]
    observed: NDArray[np.float64]
    residual: NDArray[np.float64]
    metrics: dict[str, float]
    convergence: dict[str, Any]
    optimizer_settings: dict[str, Any]
    warnings: list[str]
    provenance: dict[str, Any]
    timings: dict[str, float]
    diagnostics: dict[str, Any] = field(default_factory=dict)
    objective_components: dict[str, float] = field(default_factory=dict)

    def to_dict(self, *, include_series: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": self.run_id,
            "algorithm": self.algorithm,
            "seed": self.seed,
            "estimates": self.estimates,
            "fixed": self.fixed,
            "free": self.free_ids,
            "metrics": self.metrics,
            "objective_components": self.objective_components,
            "convergence": self.convergence,
            "optimizer_settings": self.optimizer_settings,
            "warnings": self.warnings,
            "provenance": self.provenance,
            "timings": self.timings,
            "diagnostics": self.diagnostics,
            "labels": {
                "uncertainty": "مقادیر موضعی/تشخیصی‌اند؛ توزیع پسین محسوب نشده است.",
                "validation": "نتایج مصنوعی فقط پیاده‌سازی نرم‌افزار را آزموده‌اند.",
            },
        }
        if include_series:
            payload["series"] = {
                "observed": np.round(self.observed, 8).tolist(),
                "predicted": np.round(self.predicted, 8).tolist(),
                "residual": np.round(self.residual, 8).tolist(),
            }
        return payload


def _active_bounds(vector: NDArray[np.float64], problem: RetrievalProblem, tol: float = 1e-6) -> list[str]:
    free = problem.free
    hits = []
    for key, value, lo, hi in zip(free.ids, vector, free.lower, free.upper):
        span = hi - lo
        if span <= 0:
            continue
        if abs(value - lo) <= tol * span or abs(value - hi) <= tol * span:
            hits.append(key)
    return hits


def _weak_identifiability_warnings(problem: RetrievalProblem, vector: NDArray[np.float64]) -> list[str]:
    """Cheap scaled-sensitivity screen at the solution (diagnostic evidence)."""
    from biospectra.diagnostics.identifiability import quick_sensitivity_screen

    try:
        return quick_sensitivity_screen(problem, vector)
    except Exception:  # diagnostics must never break a finished retrieval
        return ["ارزیابی شناسایی‌پذیری در دسترس نبود؛ هشدار شناسایی‌پذیری صادر نشد."]


def invert(
    problem: RetrievalProblem,
    config: OptimizerConfig | None = None,
    *,
    run_id: str = "",
    compute_diagnostics: bool = True,
    ctx: Any = None,
) -> InversionResult:
    config = config or OptimizerConfig()
    if config.algorithm not in {"hybrid", "lut", "local", "de", "anneal"}:
        raise ValidationError(f"Unknown algorithm: {config.algorithm}")
    if problem.free.size == 0:
        raise ValidationError(
            "هیچ پارامتر آزادی وجود ندارد؛ حداقل یک پارامتر را در حالت free/bounded/prior قرار دهید."
        )

    started = time.perf_counter()
    warnings = list(problem.warnings)

    # --- staged optimization ---------------------------------------------
    if config.algorithm == "hybrid":
        if ctx is not None:
            ctx.check_cancelled()
            ctx.progress(0.1, "اجرای جستجوی اولیه LUT")
        lut_outcome = run_lut(problem, config)
        outcomes: list[OptimizeOutcome] = [lut_outcome]
        candidates = lut_outcome.extra.get("candidates", [])
        # Refine the best LUT candidate as the primary seed and additionally
        # try the plain initial point for robustness; keep the best objective.
        seeds = [("lut-best", lut_outcome.vector), ("initial", problem.free.initial)]
        best_local: OptimizeOutcome | None = None
        for idx, (label, seed_vector) in enumerate(seeds, start=1):
            if ctx is not None:
                ctx.check_cancelled()
                ctx.progress(0.35 + 0.25 * idx, f"پالایش محلی ({label})")
            local_out = run_local(problem, seed_vector, config)
            outcomes.append(local_out)
            if best_local is None or local_out.objective < best_local.objective:
                best_local = local_out
        best = min(outcomes, key=lambda item: item.objective)
        # Merge LUT + winning local trace so history is monotonically numbered.
        merged_history: list[dict[str, Any]] = []
        best_so_far = float("inf")
        lut_hist = list(lut_outcome.extra.get("history", []))
        for item in lut_hist:
            obj = float(item["objective"])
            if obj < best_so_far:
                best_so_far = obj
            merged_history.append(
                {
                    "eval": int(item["eval"]),
                    "objective": obj,
                    "spectral": float(item["spectral"]),
                    "prior": float(item["prior"]),
                    "stage": str(item.get("stage", "lut")),
                    "best": best_so_far,
                }
            )
        offset = int(lut_outcome.nfev)
        if best_local is not None:
            for item in best_local.extra.get("history", []):
                obj = float(item["objective"])
                if obj < best_so_far:
                    best_so_far = obj
                merged_history.append(
                    {
                        "eval": offset + int(item["eval"]),
                        "objective": obj,
                        "spectral": float(item["spectral"]),
                        "prior": float(item["prior"]),
                        "stage": str(item.get("stage", "local")),
                        "best": best_so_far,
                    }
                )
        history = downsample_history(merged_history)
        stages = {
            "lut_evaluations": lut_outcome.nfev,
            "lut_candidates_objective": candidates,
            "stages_run": ["lut", "local"],
        }
    else:
        if ctx is not None:
            ctx.check_cancelled()
            ctx.progress(0.15, f"اجرای بهینه‌ساز {config.algorithm}")
        best = run_algorithm(problem, config)
        history = downsample_history(list(best.extra.get("history", [])))
        stages = {"stages_run": [config.algorithm]}

    if ctx is not None:
        ctx.check_cancelled()
        ctx.progress(0.85, "محاسبه معیارها و تشخیص‌های پس‌برازش")

    elapsed = time.perf_counter() - started

    # --- reporting --------------------------------------------------------
    predicted = problem.predict(best.vector)
    observed = problem.observation.values
    residual = predicted - observed
    weights = problem.observation.weights
    weighted_ssr = float(np.sum(weights * residual**2))
    rmse = float(np.sqrt(np.mean(residual**2)))
    mae = float(np.mean(np.abs(residual)))

    estimates = {key: float(value) for key, value in zip(problem.free.ids, best.vector)}
    fixed = dict(problem.free.fixed)
    active = _active_bounds(best.vector, problem)

    convergence = {
        "success": bool(best.success),
        "status": best.status,
        "message": best.message,
        "nfev": int(best.nfev),
        "active_bounds": active,
        "history": history,
        **stages,
    }
    metrics = {
        "rmse": rmse,
        "mae": mae,
        "weighted_ssr": weighted_ssr,
        "total_objective": float(best.objective),
        "n_points": int(observed.size),
    }
    objective_components = {"spectral": float(best.spectral), "prior": float(best.prior)}

    if not best.success:
        warnings.append(f"بهینه‌ساز همگرا نشد: {best.message}")
    if active:
        warnings.append(
            "پارامترها روی مرز فعال متوقف شدند: " + ", ".join(active) +
            "؛ بازیابی ممکن است به قیود حساس باشد."
        )
    failed_warning = problem.failed_evaluation_warning()
    if failed_warning:
        warnings.append(failed_warning)
    if config.algorithm == "lut":
        warnings.append("نتیجه LUT بدون پالایش محلی گزارش شده است.")

    diagnostics: dict[str, Any] = {}
    if compute_diagnostics:
        warnings.extend(_weak_identifiability_warnings(problem, best.vector))
        from biospectra.diagnostics.jacobian import jacobian_diagnostics

        try:
            diagnostics = jacobian_diagnostics(problem, best.vector)
        except Exception as exc:  # pragma: no cover - defensive
            diagnostics = {"error": str(exc)}

    provenance = base_provenance()
    provenance.update(
        {
            "model_id": problem.model.model_id,
            "model_version": problem.model.model_version,
            "registry_version": REGISTRY_VERSION,
            "srf": None if problem.srf_set is None else problem.srf_set.to_dict(),
            "observation": problem.observation.to_dict(),
            "free_vector": problem.free.to_dict(),
            "finished_at": utc_now_iso(),
        }
    )

    return InversionResult(
        run_id=run_id,
        algorithm=config.algorithm,
        seed=config.seed,
        estimates=estimates,
        fixed=fixed,
        free_ids=list(problem.free.ids),
        predicted=predicted,
        observed=observed,
        residual=residual,
        metrics=metrics,
        convergence=convergence,
        optimizer_settings=config.to_dict(),
        warnings=list(dict.fromkeys(warnings)),
        provenance=provenance,
        timings={
            "total_seconds": elapsed,
            "model_seconds": problem.stats.model_seconds,
        },
        diagnostics=diagnostics,
        objective_components=objective_components,
    )
