"""Experiment designs: sweeps, Latin hypercubes, noise repetitions,
algorithm comparisons and multi-start studies.

Every design is a deterministic function of its seed and configuration so a
saved manifest can reconstruct it exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np

from biospectra.core.errors import ValidationError
from biospectra.inversion.lut import latin_hypercube

DESIGN_KINDS = ("sweep", "lhs", "noise", "algorithms", "multistart")


@dataclass(frozen=True, slots=True)
class ExperimentCase:
    index: int
    truth: dict[str, float]
    noise_sigma: float
    seed: int
    algorithm: str
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "truth": dict(self.truth),
            "noise_sigma": self.noise_sigma,
            "seed": self.seed,
            "algorithm": self.algorithm,
            "extra": dict(self.extra),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExperimentCase":
        return cls(
            index=int(payload["index"]),
            truth={str(k): float(v) for k, v in payload["truth"].items()},
            noise_sigma=float(payload["noise_sigma"]),
            seed=int(payload["seed"]),
            algorithm=str(payload["algorithm"]),
            extra=dict(payload.get("extra", {})),
        )


@dataclass(frozen=True, slots=True)
class ExperimentDesign:
    kind: str
    seed: int
    free_ids: tuple[str, ...]
    cases: tuple[ExperimentCase, ...]
    config: dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.cases)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "seed": self.seed,
            "free": list(self.free_ids),
            "n_cases": len(self.cases),
            "config": dict(self.config),
            "cases": [case.to_dict() for case in self.cases],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExperimentDesign":
        return cls(
            kind=str(payload["kind"]),
            seed=int(payload["seed"]),
            free_ids=tuple(str(item) for item in payload["free"]),
            cases=tuple(ExperimentCase.from_dict(item) for item in payload["cases"]),
            config=dict(payload.get("config", {})),
        )


def _as_float_list(payload: Any, name: str) -> list[float]:
    if payload is None:
        raise ValidationError(f"Missing required field: {name}")
    if not isinstance(payload, (list, tuple)) or not payload:
        raise ValidationError(f"{name} must be a non-empty list")
    try:
        values = [float(item) for item in payload]
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} must contain numbers") from exc
    return values


def build_design(
    payload: Mapping[str, Any],
    *,
    free_ids: tuple[str, ...],
    bounds: Mapping[str, tuple[float, float]],
    base_truth: Mapping[str, float],
) -> ExperimentDesign:
    """Build the case list for the requested design.

    ``base_truth`` supplies the default truth values for parameters not varied
    by the design. The design seed determines all per-case seeds.
    """
    kind = str(payload.get("kind", ""))
    if kind not in DESIGN_KINDS:
        raise ValidationError(
            f"Unknown experiment design: {kind}", details={"supported": list(DESIGN_KINDS)}
        )
    if not free_ids:
        raise ValidationError("Experiment requires at least one free parameter")
    seed = int(payload.get("seed", 0))
    default_algorithm = str(payload.get("algorithm", "hybrid"))
    if default_algorithm not in {"hybrid", "lut", "local", "de", "anneal"}:
        raise ValidationError(f"Unknown algorithm: {default_algorithm}")

    noise_levels = payload.get("noise_levels")
    if noise_levels is None:
        noise_levels = [float(payload.get("noise_sigma", 0.0))]
    noise_levels = [float(value) for value in _as_float_list(noise_levels, "noise_levels")]
    if any(value < 0 for value in noise_levels):
        raise ValidationError("noise levels must be non-negative")

    repetitions = int(payload.get("repetitions", 1))
    if repetitions < 1:
        raise ValidationError("repetitions must be >= 1")

    truth_overrides = {str(k): float(v) for k, v in (payload.get("truth") or {}).items()}
    truth = {**{key: float(value) for key, value in base_truth.items()}, **truth_overrides}
    for key, value in truth_overrides.items():
        if key not in bounds:
            raise ValidationError(f"Unknown truth parameter: {key}")
        lo, hi = bounds[key]
        if not lo <= value <= hi:
            raise ValidationError(f"Truth value for {key} outside bounds [{lo}, {hi}]")

    cases: list[ExperimentCase] = []
    index = 0

    def add_case(
        case_truth: dict[str, float],
        noise_sigma: float,
        algorithm: str,
        *,
        case_seed: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        nonlocal index
        cases.append(
            ExperimentCase(
                index=index,
                truth=dict(case_truth),
                noise_sigma=float(noise_sigma),
                seed=seed * 100000 + index if case_seed is None else case_seed,
                algorithm=algorithm,
                extra=dict(extra or {}),
            )
        )
        index += 1

    if kind == "sweep":
        sweep = payload.get("sweep")
        if not isinstance(sweep, Mapping) or not sweep:
            raise ValidationError("sweep design requires a 'sweep' mapping of parameter -> values")
        axes: list[tuple[str, list[float]]] = []
        for key, raw_values in sweep.items():
            if key not in bounds:
                raise ValidationError(f"Unknown sweep parameter: {key}")
            axes.append((str(key), _as_float_list(raw_values, f"sweep.{key}")))
        # Cartesian product of the sweep axes.
        combos: list[dict[str, float]] = [{}]
        for key, values in axes:
            combos = [{**combo, key: value} for combo in combos for value in values]
        for combo in combos:
            case_truth = {**truth, **combo}
            add_case(case_truth, noise_levels[0], default_algorithm)

    elif kind == "lhs":
        n_cases = int(payload.get("n_cases", 10))
        if n_cases < 1:
            raise ValidationError("n_cases must be >= 1")
        lower = [bounds[key][0] for key in free_ids]
        upper = [bounds[key][1] for key in free_ids]
        design_matrix = latin_hypercube(
            np.asarray(lower, dtype=np.float64),
            np.asarray(upper, dtype=np.float64),
            n_cases,
            seed,
        )
        for row in design_matrix:
            case_truth = {**truth, **{key: float(value) for key, value in zip(free_ids, row)}}
            add_case(case_truth, noise_levels[0], default_algorithm)

    elif kind == "noise":
        for sigma in noise_levels:
            for repetition in range(repetitions):
                add_case(
                    dict(truth),
                    sigma,
                    default_algorithm,
                    extra={"repetition": repetition},
                )

    elif kind == "algorithms":
        algorithms = payload.get("algorithms")
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValidationError("algorithms design requires a non-empty 'algorithms' list")
        for algorithm in algorithms:
            algorithm = str(algorithm)
            if algorithm not in {"hybrid", "lut", "local", "de", "anneal"}:
                raise ValidationError(f"Unknown algorithm: {algorithm}")
            for sigma in noise_levels:
                for repetition in range(repetitions):
                    add_case(
                        dict(truth),
                        sigma,
                        algorithm,
                        extra={"repetition": repetition},
                    )

    elif kind == "multistart":
        n_starts = int(payload.get("n_starts", 10))
        if n_starts < 2:
            raise ValidationError("n_starts must be >= 2")
        for sigma in noise_levels:
            for repetition in range(repetitions):
                add_case(
                    dict(truth),
                    sigma,
                    default_algorithm,
                    extra={"repetition": repetition, "n_starts": n_starts},
                )

    if not cases:
        raise ValidationError("Design produced no cases")

    return ExperimentDesign(
        kind=kind,
        seed=seed,
        free_ids=tuple(free_ids),
        cases=tuple(cases),
        config={
            "noise_levels": noise_levels,
            "repetitions": repetitions,
            "algorithm": default_algorithm,
            "truth": truth,
            **{k: v for k, v in payload.items() if k in {"n_cases", "n_starts", "algorithms", "sweep"}},
        },
    )
