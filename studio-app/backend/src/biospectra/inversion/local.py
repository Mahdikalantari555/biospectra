"""Bounded local least-squares refinement and global optimizer wrappers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError
from biospectra.inversion.problem import RetrievalProblem


@dataclass(slots=True)
class OptimizerConfig:
    algorithm: str = "hybrid"  # hybrid | lut | local | de | anneal
    seed: int = 0
    lut_samples: int = 400
    top_k: int = 3
    max_nfev: int = 600
    de_popsize: int = 15
    de_maxiter: int = 60
    anneal_maxiter: int = 150
    tolerance: float = 1e-10

    def to_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "seed": self.seed,
            "lut_samples": self.lut_samples,
            "top_k": self.top_k,
            "max_nfev": self.max_nfev,
            "de_popsize": self.de_popsize,
            "de_maxiter": self.de_maxiter,
            "anneal_maxiter": self.anneal_maxiter,
            "tolerance": self.tolerance,
        }

    @classmethod
    def from_mapping(cls, payload: dict[str, Any] | None) -> "OptimizerConfig":
        if not payload:
            return cls()
        known = {field_name for field_name in cls.__dataclass_fields__}
        unknown = set(payload) - known
        if unknown:
            raise ValidationError(f"Unknown optimizer settings: {', '.join(sorted(unknown))}")
        config = cls(**payload)
        if config.algorithm not in {"hybrid", "lut", "local", "de", "anneal"}:
            raise ValidationError(f"Unknown algorithm: {config.algorithm}")
        for name in ("lut_samples", "top_k", "max_nfev", "de_popsize", "de_maxiter",
                     "anneal_maxiter"):
            if getattr(config, name) < 1:
                raise ValidationError(f"{name} must be >= 1")
        if config.seed < 0:
            raise ValidationError("seed must be non-negative")
        return config


@dataclass(slots=True)
class OptimizeOutcome:
    vector: NDArray[np.float64]
    objective: float
    spectral: float
    prior: float
    nfev: int
    success: bool
    status: str
    message: str
    method: str
    extra: dict[str, Any] = field(default_factory=dict)


MAX_CONVERGENCE_POINTS = 300


def downsample_history(
    history: list[dict[str, Any]],
    max_points: int = MAX_CONVERGENCE_POINTS,
) -> list[dict[str, Any]]:
    """Keep a bounded convergence trace preserving first, last and key samples."""
    if len(history) <= max_points:
        return history
    if max_points <= 2:
        return [history[0], history[-1]][:max_points]
    indices = np.linspace(0, len(history) - 1, num=max_points, dtype=int)
    seen: set[int] = set()
    selected: list[dict[str, Any]] = []
    for idx in indices.tolist():
        if idx not in seen:
            seen.add(idx)
            selected.append(history[idx])
    return selected


def _record_point(
    history: list[dict[str, Any]],
    eval_index: int,
    total: float,
    spectral: float,
    prior: float,
    stage: str,
    best_so_far: float,
) -> float:
    best = total if total < best_so_far else best_so_far
    history.append(
        {
            "eval": int(eval_index),
            "objective": float(total),
            "spectral": float(spectral),
            "prior": float(prior),
            "stage": stage,
            "best": float(best),
        }
    )
    return best


def run_local(
    problem: RetrievalProblem,
    x0: NDArray[np.float64],
    config: OptimizerConfig,
) -> OptimizeOutcome:
    """Bounded trust-region least squares (NLS/LM family) on the full objective."""
    from scipy.optimize import least_squares

    free = problem.free
    if free.size == 0:
        total, spectral, prior = problem.objective_parts(x0)
        return OptimizeOutcome(
            x0,
            total,
            spectral,
            prior,
            1,
            True,
            "trivial",
            "no free parameters",
            "local",
            extra={
                "history": [
                    {
                        "eval": 1,
                        "objective": float(total),
                        "spectral": float(spectral),
                        "prior": float(prior),
                        "stage": "local",
                        "best": float(total),
                    }
                ]
            },
        )
    spans = np.where(free.spans > 0, free.spans, 1.0)
    history: list[dict[str, Any]] = []
    state = {"n": 0, "best": float("inf")}

    def fun(vector: NDArray[np.float64]) -> NDArray[np.float64]:
        state["n"] += 1
        spectral_res = problem._safe_spectral_residuals(vector)
        prior_res = problem.prior_residuals(vector)
        spectral = float(np.sum(spectral_res ** 2))
        prior = float(np.sum(prior_res ** 2))
        total = spectral + prior
        state["best"] = _record_point(
            history, state["n"], total, spectral, prior, "local", state["best"]
        )
        return np.concatenate([spectral_res, prior_res])

    result = least_squares(
        fun,
        np.clip(np.asarray(x0, dtype=np.float64), free.lower, free.upper),
        bounds=(free.lower, free.upper),
        x_scale=spans,
        ftol=config.tolerance,
        xtol=config.tolerance,
        gtol=config.tolerance,
        max_nfev=config.max_nfev,
    )
    total, spectral, prior = problem.objective_parts(result.x)
    return OptimizeOutcome(
        vector=np.asarray(result.x, dtype=np.float64),
        objective=total,
        spectral=spectral,
        prior=prior,
        nfev=int(result.nfev),
        success=bool(result.success),
        status=str(result.status),
        message=str(result.message),
        method="local",
        extra={
            "optimality": float(result.optimality),
            "history": downsample_history(history),
        },
    )


def run_lut(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from biospectra.inversion.lut import build_lut_candidates

    raw_history: list[dict[str, Any]] = []
    candidates, n_eval = build_lut_candidates(
        problem, config.lut_samples, config.seed, config.top_k, history=raw_history
    )
    best = candidates[0]
    return OptimizeOutcome(
        vector=best.vector,
        objective=best.objective,
        spectral=best.spectral,
        prior=best.prior,
        nfev=n_eval,
        success=True,
        status="lut",
        message=f"best of {n_eval} LUT samples",
        method="lut",
        extra={
            "candidates": [float(item.objective) for item in candidates],
            "history": downsample_history(raw_history),
        },
    )


def run_de(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from scipy.optimize import differential_evolution

    free = problem.free
    if free.size == 0:
        return run_local(problem, free.initial, config)
    bounds = list(zip(free.lower.tolist(), free.upper.tolist()))
    raw_history: list[dict[str, Any]] = []
    state = {"n": 0, "best": float("inf")}

    def scalar(vector: NDArray[np.float64]) -> float:
        state["n"] += 1
        total, spectral, prior = problem.objective_parts(vector)
        state["best"] = _record_point(
            raw_history, state["n"], total, spectral, prior, "de", state["best"]
        )
        return total

    result = differential_evolution(
        scalar,
        bounds,
        seed=config.seed,
        maxiter=config.de_maxiter,
        popsize=config.de_popsize,
        tol=1e-8,
        polish=False,
        updating="immediate",
        workers=1,
    )
    polished = run_local(problem, np.asarray(result.x, dtype=np.float64), config)
    offset = state["n"]
    best_so_far = state["best"]
    for item in polished.extra.get("history", []):
        best_so_far = _record_point(
            raw_history,
            offset + int(item["eval"]),
            float(item["objective"]),
            float(item["spectral"]),
            float(item["prior"]),
            "local",
            best_so_far,
        )
    return OptimizeOutcome(
        vector=polished.vector,
        objective=min(polished.objective, float(result.fun)),
        spectral=polished.spectral,
        prior=polished.prior,
        nfev=int(result.nfev) + polished.nfev,
        success=bool(result.success) or polished.success,
        status="de" if result.success else "de-maxiter",
        message=str(result.message),
        method="de",
        extra={
            "global_objective": float(result.fun),
            "polished": polished.success,
            "history": downsample_history(raw_history),
        },
    )


def run_anneal(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from scipy.optimize import dual_annealing

    free = problem.free
    if free.size == 0:
        return run_local(problem, free.initial, config)
    bounds = list(zip(free.lower.tolist(), free.upper.tolist()))
    raw_history: list[dict[str, Any]] = []
    state = {"n": 0, "best": float("inf")}

    def scalar(vector: NDArray[np.float64]) -> float:
        state["n"] += 1
        total, spectral, prior = problem.objective_parts(vector)
        state["best"] = _record_point(
            raw_history, state["n"], total, spectral, prior, "anneal", state["best"]
        )
        return total

    result = dual_annealing(
        scalar,
        bounds,
        seed=config.seed,
        maxiter=config.anneal_maxiter,
        x0=np.clip(free.initial, free.lower, free.upper),
    )
    polished = run_local(problem, np.asarray(result.x, dtype=np.float64), config)
    offset = state["n"]
    best_so_far = state["best"]
    for item in polished.extra.get("history", []):
        best_so_far = _record_point(
            raw_history,
            offset + int(item["eval"]),
            float(item["objective"]),
            float(item["spectral"]),
            float(item["prior"]),
            "local",
            best_so_far,
        )
    return OptimizeOutcome(
        vector=polished.vector,
        objective=min(polished.objective, float(result.fun)),
        spectral=polished.spectral,
        prior=polished.prior,
        nfev=int(result.nfev) + polished.nfev,
        success=bool(result.success) or polished.success,
        status="anneal" if result.success else "anneal-maxiter",
        message=str(result.message),
        method="anneal",
        extra={
            "global_objective": float(result.fun),
            "polished": polished.success,
            "history": downsample_history(raw_history),
        },
    )


def run_algorithm(
    problem: RetrievalProblem, config: OptimizerConfig, *, x0: NDArray[np.float64] | None = None
) -> OptimizeOutcome:
    start = problem.free.initial if x0 is None else np.asarray(x0, dtype=np.float64)
    algorithm = config.algorithm
    if algorithm == "local":
        return run_local(problem, start, config)
    if algorithm == "lut":
        return run_lut(problem, config)
    if algorithm == "de":
        return run_de(problem, config)
    if algorithm == "anneal":
        return run_anneal(problem, config)
    raise ValidationError(f"Unknown algorithm: {algorithm}")
