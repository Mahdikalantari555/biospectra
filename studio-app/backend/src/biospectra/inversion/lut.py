"""Deterministic Latin-hypercube sampling and LUT initialization."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from biospectra.parameters.registry import FreeVector


def latin_hypercube(
    lower: NDArray[np.float64],
    upper: NDArray[np.float64],
    n_samples: int,
    seed: int,
) -> NDArray[np.float64]:
    """Seeded, reproducible Latin-hypercube design inside [lower, upper]."""
    lower = np.asarray(lower, dtype=np.float64)
    upper = np.asarray(upper, dtype=np.float64)
    if lower.shape != upper.shape or lower.ndim != 1:
        raise ValueError("lower/upper must be 1-D arrays of equal shape")
    if n_samples < 1:
        raise ValueError("n_samples must be >= 1")
    if np.any(upper <= lower):
        raise ValueError("upper must exceed lower on every dimension")
    rng = np.random.default_rng(seed)
    dimensions = lower.size
    # One stratified sample per dimension cell, independently permuted.
    strata = (np.arange(n_samples)[:, None] + rng.random((n_samples, dimensions))) / n_samples
    for dim in range(dimensions):
        rng.shuffle(strata[:, dim])
    return lower + strata * (upper - lower)


@dataclass(frozen=True, slots=True)
class LUTCandidate:
    vector: NDArray[np.float64]
    objective: float
    spectral: float
    prior: float


def build_lut_candidates(
    problem: "object",
    n_samples: int,
    seed: int,
    top_k: int,
    *,
    history: list[dict[str, float | int | str]] | None = None,
) -> tuple[list[LUTCandidate], int]:
    """Evaluate a seeded LUT design and return the best ``top_k`` candidates.

    Returns (candidates, total_evaluations). Deterministic for a fixed seed.
    """
    free: FreeVector = problem.free
    if free.size == 0:
        vector = np.zeros(0, dtype=np.float64)
        total, spectral, prior = problem.objective_parts(vector)
        if history is not None:
            history.append(
                {
                    "eval": 1,
                    "objective": float(total),
                    "spectral": float(spectral),
                    "prior": float(prior),
                    "stage": "lut",
                    "best": float(total),
                }
            )
        return [LUTCandidate(vector, total, spectral, prior)], 1
    samples = latin_hypercube(free.lower, free.upper, n_samples, seed)
    scored: list[LUTCandidate] = []
    best_so_far = float("inf")
    for idx, row in enumerate(samples, start=1):
        total, spectral, prior = problem.objective_parts(row)
        total_f = float(total)
        if total_f < best_so_far:
            best_so_far = total_f
        if history is not None:
            history.append(
                {
                    "eval": idx,
                    "objective": total_f,
                    "spectral": float(spectral),
                    "prior": float(prior),
                    "stage": "lut",
                    "best": best_so_far,
                }
            )
        scored.append(LUTCandidate(row.copy(), total, spectral, prior))
    scored.sort(key=lambda item: item.objective)
    return scored[: max(1, top_k)], len(scored)
