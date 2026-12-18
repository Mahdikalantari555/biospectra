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
        return OptimizeOutcome(x0, total, spectral, prior, 1, True, "trivial",
                              "no free parameters", "local")
    spans = np.where(free.spans > 0, free.spans, 1.0)

    def fun(vector: NDArray[np.float64]) -> NDArray[np.float64]:
        return problem.residuals(vector)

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
        extra={"optimality": float(result.optimality)},
    )


def run_lut(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from biospectra.inversion.lut import build_lut_candidates

    candidates, n_eval = build_lut_candidates(
        problem, config.lut_samples, config.seed, config.top_k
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
        extra={"candidates": [float(item.objective) for item in candidates]},
    )


def run_de(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from scipy.optimize import differential_evolution

    free = problem.free
    if free.size == 0:
        return run_local(problem, free.initial, config)
    bounds = list(zip(free.lower.tolist(), free.upper.tolist()))
    counter = {"n": 0}

    def scalar(vector: NDArray[np.float64]) -> float:
        counter["n"] += 1
        return problem.objective(vector)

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
        extra={"global_objective": float(result.fun), "polished": polished.success},
    )


def run_anneal(problem: RetrievalProblem, config: OptimizerConfig) -> OptimizeOutcome:
    from scipy.optimize import dual_annealing

    free = problem.free
    if free.size == 0:
        return run_local(problem, free.initial, config)
    bounds = list(zip(free.lower.tolist(), free.upper.tolist()))
    counter = {"n": 0}

    def scalar(vector: NDArray[np.float64]) -> float:
        counter["n"] += 1
        return problem.objective(vector)

    result = dual_annealing(
        scalar,
        bounds,
        seed=config.seed,
        maxiter=config.anneal_maxiter,
        x0=np.clip(free.initial, free.lower, free.upper),
    )
    polished = run_local(problem, np.asarray(result.x, dtype=np.float64), config)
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
        extra={"global_objective": float(result.fun), "polished": polished.success},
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
