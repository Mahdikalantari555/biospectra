"""PROSAIL-D rendered synthetic twins for Experiment 12 (F2) of Proposal CWC v0.3.

The twin has two separate layers, kept deliberately distinct:

1. A **truth layer** built with the shared daily process
   :class:`biospectra.temporal.state_space.CanopyWaterProcess`.  It produces
   daily ``[LAI, Cw, S]`` states plus the hidden irrigation forcing ``I``.
2. An **observation layer** that renders each acquisition's spectrum with the
   shared PROSAIL-D operator (:func:`experiments.shared.retrieval_core.forward`)
   and the official Sentinel-2A SRF, adds explicit synthetic sensor noise, and
   retrieves ``[LAI, Cw]`` with a frozen F1 ensemble.  Leaf-green CWC is
   ``10 * Cw[cm] * LAI`` in ``kg m-2`` and excludes stems/sheaths.

All reflectance, geometry, truth and retrieval results here are **synthetic**.
They are not field, canopy-level or satellite observations and do not validate
any real retrieval.  Local sensitivity rank is not global identifiability.

Units
-----
LAI: m2 m-2.  Cw: cm (equivalent water depth, ~1 g cm-3 water).  CWC:
kg m-2 ground = 10 * Cw[cm] * LAI.  Forcing: GDD (degree-days d-1),
rain/ET0/irrigation (mm d-1).  Storage S: fraction of soil capacity [0, 1].
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import platform
import subprocess
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

_ROOT = Path(__file__).resolve().parents[2]
_SHARED = _ROOT / "experiments" / "shared"
if str(_SHARED) not in sys.path:  # experiments/shared is not a package
    sys.path.insert(0, str(_SHARED))

from retrieval_core import BOUNDS, forward, load_srf  # noqa: E402
from biospectra.retrieval import MLPEnsemble, build_features  # noqa: E402
from biospectra.temporal import (  # noqa: E402
    CanopyWaterProcess,
    ProcessParameters,
    cwc_green_kg_m2,
    finite_difference_jacobian,
    identifiability_report,
)

DEFAULT_EVIDENCE = "synthetic PROSAIL-D twin; no field, satellite, or ground-truth data"
CWC_UNIT_NOTE = "CWC_kg_m2 = 10 * Cw_cm * LAI; leaf-green only, excludes stems/sheaths"
STATE_NAMES = ("LAI_m2_m2", "Cw_cm", "S_fraction")
STATE_SCALES = np.array([1.0, 0.01, 1.0], dtype=float)  # one physical unit per state

# Static process parameters exposed by CanopyWaterProcess.ProcessParameters.
STATIC_NAMES = (
    "lai_max",
    "lai_growth_per_gdd",
    "lai_senescence_per_day",
    "water_stress_threshold",
    "cw_max_cm",
    "cw_relaxation_days",
    "soil_capacity_mm",
    "kc_min",
    "kc_max",
)
STATIC_SCALES = {
    "lai_max": 6.0,
    "lai_growth_per_gdd": 0.012,
    "lai_senescence_per_day": 0.002,
    "water_stress_threshold": 0.35,
    "cw_max_cm": 0.03,
    "cw_relaxation_days": 5.0,
    "soil_capacity_mm": 180.0,
    "kc_min": 0.25,
    "kc_max": 1.15,
}

DEFAULT_STRUCTURAL = {
    "cab": 35.0,
    "car": 7.0,
    "cm": 0.008,
    "n": 1.5,
    "lidfa": 45.0,
    "hspot": 0.15,
    "rsoil": 1.0,
    "psoil": 1.0,
}

# Frozen F1 training box from experiments/shared/retrieval_core.py.  Truth Cw or
# LAI outside this box is outside the retrieval model's synthetic support.
RETRIEVAL_TRAINING_PRIOR_BOX = {
    "cw_cm": (float(BOUNDS["cw"][0]), float(BOUNDS["cw"][1])),
    "lai_m2_m2": (float(BOUNDS["lai"][0]), float(BOUNDS["lai"][1])),
}

DEFAULT_CONDITION_LIMIT = 1.0e6
DEFAULT_RELATIVE_TOLERANCE = 1.0e-6


# ---------------------------------------------------------------------------
# JSON / hashing helpers
# ---------------------------------------------------------------------------
def _jsonable(value: Any) -> Any:
    """Convert numpy/container values to strict JSON-compatible objects."""
    if isinstance(value, np.ndarray):
        return [_jsonable(v) for v in value.tolist()]
    if isinstance(value, (np.floating, float)):
        out = float(value)
        if not math.isfinite(out):
            raise ValueError("Non-finite float cannot be serialized with allow_nan=False")
        return out
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(v) for v in value]
    if isinstance(value, frozenset):
        return sorted(_jsonable(v) for v in value)
    if value is None or isinstance(value, str):
        return value
    raise TypeError(f"Cannot serialize {type(value)!r} to JSON")


def canonical_json(payload: Any) -> str:
    return json.dumps(_jsonable(payload), indent=2, sort_keys=True, allow_nan=False)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def process_parameter_vector(parameters: ProcessParameters) -> np.ndarray:
    """Static process parameters in the fixed :data:`STATIC_NAMES` order."""
    return np.array([float(getattr(parameters, name)) for name in STATIC_NAMES], dtype=float)


def vector_to_process_parameters(vector: Sequence[float], template: ProcessParameters) -> ProcessParameters:
    values = dict(zip(STATIC_NAMES, (float(v) for v in vector)))
    return replace(template, **values)


def static_parameter_scales() -> np.ndarray:
    return np.array([STATIC_SCALES[name] for name in STATIC_NAMES], dtype=float)


# ---------------------------------------------------------------------------
# Scenario definition
# ---------------------------------------------------------------------------
@dataclass
class TwinScenario:
    """One synthetic F2 twin.

    ``forcing`` is ``(days, 4)`` = [GDD, rain_mm, ET0_mm, irrigation_mm].
    ``candidate_days`` are end-of-day indices that may be acquired; days in
    ``missing_days`` are deliberately absent (retrievals are NaN, never
    interpolated).  ``geometry_degrees`` is one synthetic
    [solar_zenith, view_zenith, relative_azimuth] triple per candidate day.
    """

    name: str
    description: str
    seed: int
    days: int
    initial_state: tuple[float, float, float]
    process_parameters: ProcessParameters
    forcing: np.ndarray
    candidate_days: tuple[int, ...]
    missing_days: frozenset[int]
    reflectance_noise_sigma: float
    geometry_degrees: np.ndarray
    structural_parameters: dict[str, float]
    tags: tuple[str, ...] = ()
    evidence: str = DEFAULT_EVIDENCE

    def __post_init__(self) -> None:
        if self.days <= 0:
            raise ValueError("days must be positive")
        self.forcing = np.asarray(self.forcing, dtype=float)
        self.geometry_degrees = np.asarray(self.geometry_degrees, dtype=float)
        if self.forcing.shape != (self.days, 4):
            raise ValueError(f"forcing must have shape ({self.days}, 4)")
        if not np.all(np.isfinite(self.forcing)):
            raise ValueError("forcing must be finite")
        if np.any(self.forcing < 0):
            raise ValueError("forcing must be non-negative")
        if len(self.candidate_days) != len(self.geometry_degrees):
            raise ValueError("candidate_days and geometry_degrees lengths differ")
        if any(not (0 <= day < self.days) for day in self.candidate_days):
            raise ValueError("candidate day out of range")
        if len(set(self.candidate_days)) != len(self.candidate_days):
            raise ValueError("candidate_days must be unique")
        if self.missing_days - set(self.candidate_days):
            raise ValueError("missing_days must be a subset of candidate_days")
        if self.reflectance_noise_sigma < 0 or not np.isfinite(self.reflectance_noise_sigma):
            raise ValueError("reflectance_noise_sigma must be finite and >= 0")
        if np.any(self.geometry_degrees[:, :2] < 0) or np.any(self.geometry_degrees[:, :2] > 90):
            raise ValueError("zenith angles must be in [0, 90] degrees")
        if np.any(self.geometry_degrees[:, 2] < 0) or np.any(self.geometry_degrees[:, 2] > 180):
            raise ValueError("relative azimuth must be in [0, 180] degrees")
        lai0, cw0, s0 = (float(v) for v in self.initial_state)
        if not (np.isfinite(lai0) and lai0 > 0 and np.isfinite(cw0) and cw0 > 0):
            raise ValueError("initial LAI and Cw must be finite and > 0")
        if not (0.0 <= s0 <= 1.0):
            raise ValueError("initial storage S must be in [0, 1]")
        missing_structure = set(DEFAULT_STRUCTURAL) - set(self.structural_parameters)
        if missing_structure:
            raise ValueError(f"structural parameters missing: {sorted(missing_structure)}")
        for key, value in self.structural_parameters.items():
            if not np.isfinite(value) or value < 0:
                raise ValueError(f"structural parameter {key} must be finite and >= 0")

    @property
    def observed_days(self) -> tuple[int, ...]:
        return tuple(day for day in self.candidate_days if day not in self.missing_days)

    @property
    def irrigation_mm(self) -> np.ndarray:
        return self.forcing[:, 3].copy()

    @property
    def has_irrigation(self) -> bool:
        return bool(np.any(self.irrigation_mm > 0))

    def config(self) -> dict[str, Any]:
        return {
            "config_version": 1,
            "name": self.name,
            "description": self.description,
            "evidence": self.evidence,
            "seed": int(self.seed),
            "days": int(self.days),
            "initial_state": [float(v) for v in self.initial_state],
            "process_parameters": process_parameter_dict(self.process_parameters),
            "forcing_gdd": self.forcing[:, 0].tolist(),
            "forcing_rain_mm": self.forcing[:, 1].tolist(),
            "forcing_et0_mm": self.forcing[:, 2].tolist(),
            "forcing_irrigation_mm": self.irrigation_mm.tolist(),
            "candidate_days": list(self.candidate_days),
            "missing_days": sorted(self.missing_days),
            "reflectance_noise_sigma": float(self.reflectance_noise_sigma),
            "geometry_degrees": self.geometry_degrees.tolist(),
            "structural_parameters": {k: float(v) for k, v in sorted(self.structural_parameters.items())},
            "tags": list(self.tags),
            "cwc_definition": CWC_UNIT_NOTE,
            "retrieval_training_prior_box": RETRIEVAL_TRAINING_PRIOR_BOX,
        }


def process_parameter_dict(parameters: ProcessParameters) -> dict[str, float]:
    return {name: float(getattr(parameters, name)) for name in STATIC_NAMES}


def _make_forcing(
    days: int,
    seed: int,
    *,
    rain_mode: str,
    gdd_level: float,
    et0_level: float,
    pulse_days: Iterable[int] = (),
    pulse_mm: Iterable[float] = (),
) -> np.ndarray:
    """Deterministic daily forcing with a smooth seasonal cycle and pulses."""
    rng = np.random.default_rng(int(seed) + 17)
    t = np.arange(days, dtype=float) / max(days - 1, 1)
    seasonal = np.sin(np.pi * np.clip(t, 0.0, 1.0))
    gdd = np.clip(gdd_level + 7.0 * seasonal + rng.normal(0.0, 0.5, days), 0.0, None)
    et0 = np.clip(et0_level + 2.0 * seasonal + rng.normal(0.0, 0.2, days), 0.0, None)
    if rain_mode == "wet":
        rain = rng.gamma(2.0, 3.5, days) * (rng.random(days) < 0.60)
    elif rain_mode == "dry":
        rain = rng.gamma(1.0, 0.7, days) * (rng.random(days) < 0.15)
    elif rain_mode == "none":
        rain = np.zeros(days, dtype=float)
    else:
        raise ValueError(f"unknown rain_mode {rain_mode!r}")
    irrigation = np.zeros(days, dtype=float)
    for day, mm in zip(pulse_days, pulse_mm):
        day_i, mm_f = int(day), float(mm)
        if not (0 <= day_i < days):
            raise ValueError("pulse day out of range")
        if mm_f < 0 or not np.isfinite(mm_f):
            raise ValueError("pulse magnitude must be finite and >= 0")
        irrigation[day_i] += mm_f
    return np.column_stack((gdd, rain, et0, irrigation))


def make_scenario(
    name: str,
    *,
    seed: int,
    days: int,
    initial_state: Sequence[float],
    process_parameters: ProcessParameters | None = None,
    rain_mode: str = "dry",
    gdd_level: float = 8.0,
    et0_level: float = 3.5,
    pulse_days: Sequence[int] = (),
    pulse_mm: Sequence[float] = (),
    acquisition_spacing: int = 5,
    missing_days: Sequence[int] = (),
    reflectance_noise_sigma: float = 0.003,
    structural_parameters: Mapping[str, float] | None = None,
    tags: Sequence[str] = (),
    description: str = "",
) -> TwinScenario:
    """Build one deterministic scenario with explicit synthetic metadata."""
    if acquisition_spacing <= 0:
        raise ValueError("acquisition_spacing must be positive")
    if days < acquisition_spacing:
        raise ValueError("days must be at least acquisition_spacing")
    candidate = tuple(range(0, days, acquisition_spacing))
    missing = frozenset(int(d) for d in missing_days)
    if missing - set(candidate):
        raise ValueError("missing_days must be candidate days")
    rng = np.random.default_rng(int(seed) + 991)
    geometry = np.column_stack(
        (
            rng.uniform(20.0, 50.0, len(candidate)),   # solar zenith, synthetic
            rng.uniform(0.0, 10.0, len(candidate)),    # view zenith, synthetic
            rng.uniform(0.0, 180.0, len(candidate)),   # relative azimuth, synthetic
        )
    )
    forcing = _make_forcing(
        days,
        seed,
        rain_mode=rain_mode,
        gdd_level=gdd_level,
        et0_level=et0_level,
        pulse_days=pulse_days,
        pulse_mm=pulse_mm,
    )
    structural = dict(DEFAULT_STRUCTURAL)
    if structural_parameters:
        structural.update({k: float(v) for k, v in structural_parameters.items()})
    if not description:
        description = f"Synthetic {rain_mode} scenario with {len(candidate)} candidate acquisitions."
    return TwinScenario(
        name=name,
        description=description,
        seed=int(seed),
        days=int(days),
        initial_state=tuple(float(v) for v in initial_state),
        process_parameters=process_parameters or ProcessParameters(),
        forcing=forcing,
        candidate_days=candidate,
        missing_days=missing,
        reflectance_noise_sigma=float(reflectance_noise_sigma),
        geometry_degrees=geometry,
        structural_parameters=structural,
        tags=tuple(str(t) for t in tags),
    )


def _no_growth_parameters() -> ProcessParameters:
    """No-growth control: stress threshold 1.0 keeps growth at zero while S<1.

    ``ProcessParameters`` requires ``lai_growth_per_gdd > 0``, so the control
    uses the shared stress response rather than duplicating the process equations.
    With S<1 the stress factor is exactly zero and LAI is constant.
    """
    return ProcessParameters(water_stress_threshold=1.0, lai_senescence_per_day=0.0)


def build_scenarios(master_seed: int = 42, *, quick: bool = False) -> list[TwinScenario]:
    """Build the scenario set with fixed seeds and explicit metadata.

    Full set (10): two baselines, two irrigation-pulse amplitudes, a missing-data
    scenario, a high-noise scenario, two process-misspecification scenarios, a
    no-growth negative control, and a no-irrigation negative control.
    """
    if quick:
        return [
            make_scenario(
                "baseline_drydown_quick",
                seed=master_seed + 1000,
                days=60,
                initial_state=(3.0, 0.018, 0.55),
                rain_mode="dry",
                gdd_level=8.0,
                et0_level=4.0,
                acquisition_spacing=8,
                reflectance_noise_sigma=0.003,
                tags=("baseline", "quick"),
                description="Quick baseline dry-down for CLI/tests.",
            ),
            make_scenario(
                "irrigation_pulse_quick",
                seed=master_seed + 1001,
                days=60,
                initial_state=(2.5, 0.016, 0.35),
                rain_mode="dry",
                gdd_level=9.0,
                et0_level=4.0,
                pulse_days=(24, 48),
                pulse_mm=(25.0, 15.0),
                acquisition_spacing=8,
                missing_days=(32,),
                reflectance_noise_sigma=0.003,
                tags=("irrigation", "quick"),
                description="Quick twin with two irrigation pulses and one missing acquisition.",
            ),
            make_scenario(
                "missing_acquisitions_quick",
                seed=master_seed + 1002,
                days=60,
                initial_state=(3.0, 0.018, 0.55),
                rain_mode="dry",
                gdd_level=8.0,
                et0_level=4.0,
                acquisition_spacing=8,
                missing_days=(16, 40),
                reflectance_noise_sigma=0.003,
                tags=("missing", "quick"),
                description="Quick baseline with missing acquisitions (NaN, no interpolation).",
            ),
            make_scenario(
                "process_misspecification_cwmax_quick",
                seed=master_seed + 1003,
                days=60,
                initial_state=(2.5, 0.020, 0.45),
                process_parameters=ProcessParameters(cw_max_cm=0.06),
                rain_mode="dry",
                gdd_level=8.0,
                et0_level=4.0,
                acquisition_spacing=8,
                reflectance_noise_sigma=0.003,
                tags=("process_misspecification", "quick"),
                description="Quick truth with cw_max_cm=0.06, above the F1 Cw training prior max 0.05.",
            ),
            make_scenario(
                "no_growth_negative_control_quick",
                seed=master_seed + 1004,
                days=60,
                initial_state=(3.0, 0.018, 0.30),
                process_parameters=_no_growth_parameters(),
                rain_mode="dry",
                gdd_level=8.0,
                et0_level=4.0,
                acquisition_spacing=8,
                reflectance_noise_sigma=0.003,
                tags=("negative_control", "no_growth", "quick"),
                description="Quick no-growth negative control: LAI is constant while S<1.",
            ),
            make_scenario(
                "no_irrigation_negative_control_quick",
                seed=master_seed + 1005,
                days=60,
                initial_state=(2.5, 0.016, 0.50),
                rain_mode="dry",
                gdd_level=9.0,
                et0_level=4.0,
                acquisition_spacing=8,
                reflectance_noise_sigma=0.003,
                tags=("negative_control", "no_irrigation", "quick"),
                description="Quick negative control with no irrigation event.",
            ),
        ]

    return [
        make_scenario(
            "baseline_drydown",
            seed=master_seed + 1000,
            days=150,
            initial_state=(3.0, 0.018, 0.55),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("baseline", "drydown"),
            description="Moderate growth and ET0 with sparse rain; no irrigation.",
        ),
        make_scenario(
            "baseline_wet",
            seed=master_seed + 1001,
            days=150,
            initial_state=(2.0, 0.015, 0.75),
            rain_mode="wet",
            gdd_level=8.0,
            et0_level=3.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("baseline", "wet"),
            description="Frequent rain and lower ET0; storage often near saturation; no irrigation.",
        ),
        make_scenario(
            "irrigation_pulse",
            seed=master_seed + 1002,
            days=150,
            initial_state=(2.5, 0.016, 0.35),
            rain_mode="dry",
            gdd_level=9.0,
            et0_level=4.0,
            pulse_days=(45, 100),
            pulse_mm=(25.0, 15.0),
            acquisition_spacing=5,
            missing_days=(60, 95),
            reflectance_noise_sigma=0.003,
            tags=("irrigation", "pulse", "missing"),
            description="Two irrigation pulses (25 and 15 mm) plus two missing acquisitions.",
        ),
        make_scenario(
            "irrigation_pulse_small",
            seed=master_seed + 1003,
            days=150,
            initial_state=(2.5, 0.016, 0.35),
            rain_mode="dry",
            gdd_level=9.0,
            et0_level=4.0,
            pulse_days=(45, 100),
            pulse_mm=(6.0, 4.0),
            acquisition_spacing=5,
            missing_days=(60, 95),
            reflectance_noise_sigma=0.004,
            tags=("irrigation", "small_pulse", "missing"),
            description="Small pulses (6 and 4 mm) intended to test low-SNR irrigation detectability.",
        ),
        make_scenario(
            "missing_acquisitions",
            seed=master_seed + 1004,
            days=150,
            initial_state=(3.0, 0.018, 0.55),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            missing_days=(20, 35, 70, 110),
            reflectance_noise_sigma=0.003,
            tags=("missing", "baseline"),
            description="Baseline dry-down with four missing acquisitions; retrievals are NaN.",
        ),
        make_scenario(
            "observation_noise_high",
            seed=master_seed + 1005,
            days=120,
            initial_state=(2.8, 0.017, 0.50),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.012,
            tags=("noise", "high"),
            description="Baseline dry-down with 1.2% reflectance noise.",
        ),
        make_scenario(
            "process_misspecification_cwmax",
            seed=master_seed + 1006,
            days=120,
            initial_state=(2.5, 0.020, 0.45),
            process_parameters=ProcessParameters(cw_max_cm=0.06),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("process_misspecification", "cwmax"),
            description="Truth cw_max_cm=0.06; upper Cw exceeds the F1 training prior max 0.05.",
        ),
        make_scenario(
            "process_misspecification_relaxation",
            seed=master_seed + 1007,
            days=120,
            initial_state=(2.5, 0.020, 0.45),
            process_parameters=ProcessParameters(cw_relaxation_days=1.5),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("process_misspecification", "relaxation"),
            description="Truth cw_relaxation_days=1.5 (fast Cw relaxation relative to the 5 d default).",
        ),
        make_scenario(
            "no_growth_negative_control",
            seed=master_seed + 1008,
            days=120,
            initial_state=(3.0, 0.018, 0.30),
            process_parameters=_no_growth_parameters(),
            rain_mode="dry",
            gdd_level=8.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("negative_control", "no_growth"),
            description="No-growth control: water_stress_threshold=1.0 keeps growth at zero while S<1.",
        ),
        make_scenario(
            "no_irrigation_negative_control",
            seed=master_seed + 1009,
            days=120,
            initial_state=(2.5, 0.016, 0.50),
            rain_mode="dry",
            gdd_level=9.0,
            et0_level=4.0,
            acquisition_spacing=5,
            reflectance_noise_sigma=0.003,
            tags=("negative_control", "no_irrigation"),
            description="Negative control with no irrigation event; irrigation sensitivity must be rank 0.",
        ),
    ]


# ---------------------------------------------------------------------------
# Truth, rendering, retrieval
# ---------------------------------------------------------------------------
def simulate_truth(scenario: TwinScenario) -> np.ndarray:
    """Daily truth states including the initial state: shape (days+1, 3)."""
    return CanopyWaterProcess(parameters=scenario.process_parameters).simulate(
        scenario.initial_state, scenario.forcing
    )


def _prosail_parameters(scenario: TwinScenario, state: Sequence[float], geometry: Sequence[float]) -> dict[str, float]:
    params = dict(scenario.structural_parameters)
    params.update(
        lai=float(state[0]),
        cw=float(state[1]),
        tts=float(geometry[0]),
        tto=float(geometry[1]),
        psi=float(geometry[2]),
    )
    return params


def retrieve_acquisitions(
    scenario: TwinScenario,
    model: MLPEnsemble,
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
    *,
    initial_state: Sequence[float] | None = None,
    process_parameters: ProcessParameters | None = None,
    add_noise: bool = True,
    noise_seed: int | None = None,
) -> dict[str, np.ndarray]:
    """Render every candidate day and retrieve [LAI, Cw]; missing days stay NaN.

    Rendering uses the shared PROSAIL-D forward operator and the supplied SRF.
    Observation noise is additive Gaussian in reflectance units and is
    reproducible from ``noise_seed`` (default: scenario seed).
    """
    params = scenario.process_parameters if process_parameters is None else process_parameters
    init = scenario.initial_state if initial_state is None else initial_state
    states = CanopyWaterProcess(parameters=params).simulate(init, scenario.forcing)
    candidate = np.asarray(scenario.candidate_days, dtype=int)
    observed = np.array([day not in scenario.missing_days for day in candidate], dtype=bool)
    reflectance = np.full((len(candidate), 10), np.nan, dtype=float)
    geometry = scenario.geometry_degrees
    for index, day in enumerate(candidate):
        if not observed[index]:
            continue
        state = states[day + 1]
        reflectance[index] = forward(
            _prosail_parameters(scenario, state, geometry[index]),
            srf,
        )
    if add_noise:
        rng = np.random.default_rng(scenario.seed if noise_seed is None else int(noise_seed))
        reflectance[observed] += rng.normal(
            0.0,
            scenario.reflectance_noise_sigma,
            size=(int(observed.sum()), 10),
        )
    features = build_features(reflectance[observed], geometry[observed])
    prediction = model.predict(features)["mean"]
    retrieved = np.full((len(candidate), 2), np.nan, dtype=float)
    retrieved[observed] = prediction
    truth = np.full((len(candidate), 3), np.nan, dtype=float)
    for index, day in enumerate(candidate):
        truth[index] = states[day + 1]
    return {
        "candidate_days": candidate,
        "observed": observed,
        "reflectance": reflectance,
        "geometry_degrees": geometry,
        "retrieved_lai": retrieved[:, 0],
        "retrieved_cw": retrieved[:, 1],
        "retrieved_cwc_kg_m2": 10.0 * retrieved[:, 0] * retrieved[:, 1],
        "truth_lai": truth[:, 0],
        "truth_cw": truth[:, 1],
        "truth_cwc_kg_m2": 10.0 * truth[:, 1] * truth[:, 0],
        "noise_sigma": float(scenario.reflectance_noise_sigma),
        "noise_seed": None if noise_seed is None else int(noise_seed),
    }


def retrieval_metrics(result: Mapping[str, np.ndarray]) -> dict[str, Any]:
    """RMSE/MAE/bias/R2 for LAI, Cw and CWC over observed acquisitions only."""
    observed = np.asarray(result["observed"], dtype=bool)
    n = int(observed.sum())
    metrics: dict[str, Any] = {
        "n_candidate": int(len(observed)),
        "n_observed": n,
        "n_missing": int((~observed).sum()),
        "units": {"LAI_m2_m2": "m2 m-2", "Cw_cm": "cm", "CWC_kg_m2": "kg m-2"},
        "cwc_definition": CWC_UNIT_NOTE,
    }
    pairs = (
        ("truth_lai", "retrieved_lai", "LAI_m2_m2"),
        ("truth_cw", "retrieved_cw", "Cw_cm"),
        ("truth_cwc_kg_m2", "retrieved_cwc_kg_m2", "CWC_kg_m2"),
    )
    for truth_key, retrieved_key, label in pairs:
        truth = np.asarray(result[truth_key], dtype=float)[observed]
        retrieved = np.asarray(result[retrieved_key], dtype=float)[observed]
        error = retrieved - truth
        ss_res = float(np.sum(error**2))
        ss_tot = float(np.sum((truth - np.mean(truth)) ** 2)) if n else 0.0
        metrics[label] = {
            "n": n,
            "rmse": float(np.sqrt(np.mean(error**2))) if n else None,
            "mae": float(np.mean(np.abs(error))) if n else None,
            "bias": float(np.mean(error)) if n else None,
            "r2": float(1.0 - ss_res / ss_tot) if n and ss_tot > 0 else None,
        }
    if n:
        invalid = (np.asarray(result["retrieved_lai"])[observed] <= 0) | (
            np.asarray(result["retrieved_cw"])[observed] <= 0
        )
        metrics["retrieved_nonpositive_fraction"] = float(np.mean(invalid))
        metrics["retrieved_cw_negative_fraction"] = float(
            np.mean(np.asarray(result["retrieved_cw"])[observed] <= 0)
        )
    else:
        metrics["retrieved_nonpositive_fraction"] = None
        metrics["retrieved_cw_negative_fraction"] = None
    metrics["noise_sigma_reflectance"] = float(result["noise_sigma"])
    return metrics


def retrieval_operator(
    initial_state: Sequence[float],
    process_parameters: ProcessParameters,
    scenario: TwinScenario,
    model: MLPEnsemble,
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
) -> np.ndarray:
    """Noise-free retrieval output [LAI_hat, Cw_hat] over observed dates, raveled.

    This is the observation operator used for local sensitivity.  Missing days
    are excluded, never interpolated.  The retrieval is the frozen/stand-in F1
    ensemble; its accuracy is separate from the operator's local sensitivity.
    """
    result = retrieve_acquisitions(
        scenario,
        model,
        srf,
        initial_state=initial_state,
        process_parameters=process_parameters,
        add_noise=False,
    )
    observed = np.asarray(result["observed"], dtype=bool)
    return np.concatenate((result["retrieved_lai"][observed], result["retrieved_cw"][observed]))


# ---------------------------------------------------------------------------
# Scaled sensitivity reports
# ---------------------------------------------------------------------------
def _rank_scaled(matrix: np.ndarray, scales: np.ndarray, smax_reference: float, tolerance: float) -> int:
    if matrix.shape[1] == 0:
        return 0
    singular = np.linalg.svd(matrix * scales, compute_uv=False)
    if singular.size == 0:
        return 0
    return int(np.count_nonzero(singular > tolerance * smax_reference))


def scaled_sensitivity_report(
    jacobian: Sequence[Sequence[float]],
    parameter_scales: Sequence[float],
    parameter_names: Sequence[str],
    *,
    relative_tolerance: float = DEFAULT_RELATIVE_TOLERANCE,
    subblock_columns: Mapping[str, Sequence[int]] | None = None,
) -> dict[str, Any]:
    """Scale-aware local sensitivity report with rank, null space and LOO ranks.

    The Jacobian is the PROSAIL-rendered retrieval operator (or the retrieval
    output).  Scaling uses one physical unit per parameter.  This is a local
    sensitivity diagnostic: full column rank is not global identifiability,
    and no prior/regularization is used here.
    """
    jac = np.asarray(jacobian, dtype=float)
    if jac.ndim != 2 or not np.all(np.isfinite(jac)):
        raise ValueError("jacobian must be a finite 2-D matrix")
    scales = np.asarray(parameter_scales, dtype=float)
    names = list(parameter_names)
    if scales.shape != (jac.shape[1],) or len(names) != jac.shape[1]:
        raise ValueError("scales and names must match the Jacobian columns")
    if np.any(scales <= 0) or not np.all(np.isfinite(scales)):
        raise ValueError("parameter scales must be finite and positive")
    if not 0 < relative_tolerance < 1:
        raise ValueError("relative_tolerance must be in (0, 1)")

    report = identifiability_report(jac, parameter_scales=scales, relative_tolerance=relative_tolerance)
    scaled = jac * scales[None, :]
    _, singular, vt = np.linalg.svd(scaled, full_matrices=False)
    smax = float(singular[0]) if singular.size else 0.0
    smin = float(singular[-1]) if singular.size else 0.0
    rank = int(report["rank"])
    threshold = relative_tolerance * smax
    null_vectors_scaled = vt[rank:]
    null_vectors_original = null_vectors_scaled * scales[None, :]
    if null_vectors_original.size:
        norms = np.linalg.norm(null_vectors_original, axis=1, keepdims=True)
        null_vectors_original = null_vectors_original / np.where(norms > 0, norms, 1.0)

    if subblock_columns is None:
        subblocks = (
            {"LAI_Cw": (0, 1), "Cw": (1,), "S": (2,)} if jac.shape[1] == 3 else {}
        )
    else:
        subblocks = subblock_columns
    subblock_ranks: dict[str, int] = {}
    for label, columns in subblocks.items():
        cols = tuple(int(c) for c in columns)
        if not cols:
            subblock_ranks[label] = 0
            continue
        sub_scales = scales[list(cols)]
        sub_singular = np.linalg.svd(jac[:, cols] * sub_scales[None, :], compute_uv=False)
        subblock_ranks[label] = (
            int(np.count_nonzero(sub_singular > relative_tolerance * smax))
            if sub_singular.size
            else 0
        )

    leave_one_out: dict[str, int] = {}
    adds_rank: dict[str, bool] = {}
    for index, name in enumerate(names):
        keep = [i for i in range(jac.shape[1]) if i != index]
        loo_rank = _rank_scaled(jac[:, keep], scales[keep], smax, relative_tolerance) if keep else 0
        leave_one_out[name] = loo_rank
        adds_rank[name] = bool(rank - loo_rank > 0)

    return {
        "n_observables": int(jac.shape[0]),
        "n_parameters": int(jac.shape[1]),
        "parameter_names": names,
        "parameter_scales": scales.tolist(),
        "singular_values_scaled": [float(v) for v in singular],
        "rank": rank,
        "full_column_rank": bool(rank == jac.shape[1]),
        "relative_tolerance": float(relative_tolerance),
        "smallest_singular_value_scaled": smin,
        "condition_number": float(smax / max(smin, threshold)) if smax > 0 else None,
        "condition_number_raw": float(smax / smin) if smin > 0 else None,
        "condition_number_defined": bool(smin > 0),
        "null_space_dimension": int(jac.shape[1] - rank),
        "null_space_vectors_scaled": null_vectors_scaled.tolist(),
        "null_space_vectors_original_units": null_vectors_original.tolist(),
        "leave_one_out_rank": leave_one_out,
        "parameter_adds_rank": adds_rank,
        "subblock_ranks": subblock_ranks,
        "column_norms_scaled": {
            name: float(np.linalg.norm(scaled[:, i])) for i, name in enumerate(names)
        },
        "column_norms_unscaled": {
            name: float(np.linalg.norm(jac[:, i])) for i, name in enumerate(names)
        },
        "interpretation": (
            "Local scaled sensitivity rank only. Full column rank is not global "
            "identifiability; no prior/regularization or profile likelihood is used."
        ),
    }


def _central_jacobian(
    function: Any,
    point: Sequence[float],
    steps: Sequence[float],
) -> np.ndarray:
    """Central differences with explicit per-column absolute steps.

    Used for the irrigation timing parameter, which is a fractional-day shift;
    the shared finite_difference_jacobian uses a single scale-aware step and
    cannot resolve a sub-day shift of discrete daily forcing cleanly.
    """
    x = np.asarray(point, dtype=float)
    step = np.asarray(steps, dtype=float)
    if x.ndim != 1 or step.shape != x.shape or np.any(step <= 0) or not np.all(np.isfinite(step)):
        raise ValueError("point and steps must be finite positive vectors of equal length")
    base = np.asarray(function(x), dtype=float)
    if base.ndim != 1 or not np.all(np.isfinite(base)):
        raise ValueError("function must return a finite vector")
    jac = np.empty((base.size, x.size), dtype=float)
    for column in range(x.size):
        plus, minus = x.copy(), x.copy()
        plus[column] += step[column]
        minus[column] -= step[column]
        high = np.asarray(function(plus), dtype=float)
        low = np.asarray(function(minus), dtype=float)
        if high.shape != base.shape or low.shape != base.shape:
            raise ValueError("function output shape changed during finite differences")
        jac[:, column] = (high - low) / (2.0 * step[column])
    return jac


def _shifted_irrigation(irrigation: np.ndarray, shift_days: float) -> np.ndarray:
    """Fractional-day shift of the daily irrigation series (linear interpolation)."""
    irrigation = np.asarray(irrigation, dtype=float)
    index = np.arange(irrigation.size, dtype=float)
    return np.interp(
        index + float(shift_days),
        index,
        irrigation,
        left=0.0,
        right=0.0,
    )


def irrigation_sensitivity(
    scenario: TwinScenario,
    model: MLPEnsemble,
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
    *,
    relative_tolerance: float = DEFAULT_RELATIVE_TOLERANCE,
    pulse_scale_step: float = 1.0e-4,
    timing_step_days: float = 0.05,
) -> dict[str, Any]:
    """Sensitivity to total irrigation magnitude and to pulse timing.

    Parameters are [pulse_scale, timing_shift_days], with scales [1, 1].
    A scenario with no irrigation has a zero operator in both directions and
    therefore rank 0: that is the "no irrigation information" negative control.
    """
    if not np.all(np.isfinite(scenario.irrigation_mm)):
        raise ValueError("irrigation forcing must be finite")

    def operator(vector: Sequence[float]) -> np.ndarray:
        scale, shift = float(vector[0]), float(vector[1])
        forcing = scenario.forcing.copy()
        forcing[:, 3] = _shifted_irrigation(scenario.irrigation_mm, shift) * scale
        modified = replace(scenario, forcing=forcing)
        return retrieval_operator(
            scenario.initial_state,
            scenario.process_parameters,
            modified,
            model,
            srf,
        )

    jacobian = _central_jacobian(
        operator,
        np.array([1.0, 0.0]),
        np.array([pulse_scale_step, timing_step_days]),
    )
    report = scaled_sensitivity_report(
        jacobian,
        np.array([1.0, 1.0]),
        ("pulse_scale", "timing_shift_days"),
        relative_tolerance=relative_tolerance,
    )
    report["applicable"] = bool(scenario.has_irrigation)
    report["truth_irrigation_total_mm"] = float(np.sum(scenario.irrigation_mm))
    report["truth_pulse_days"] = [
        int(i) for i in np.flatnonzero(scenario.irrigation_mm > 0)
    ]
    return report


def with_injected_pulse(
    scenario: TwinScenario, *, day: int, magnitude_mm: float, spacing: int | None = None
) -> TwinScenario:
    """Return a copy with one synthetic pulse, used only for operator what-ifs.

    The acquisition grid is preserved so geometry rows stay aligned with the
    original acquisitions.  When ``spacing`` is given, it subsamples the
    existing candidate days by index (never invents new acquisition days).
    """
    if not (0 <= day < scenario.days):
        raise ValueError("pulse day out of range")
    forcing = scenario.forcing.copy()
    forcing[:, 3] = 0.0
    forcing[day, 3] = float(magnitude_mm)
    candidate = np.asarray(scenario.candidate_days, dtype=int)
    geometry = scenario.geometry_degrees.copy()
    if spacing is not None:
        spacing = int(spacing)
        if spacing <= 0:
            raise ValueError("spacing must be positive")
        keep = np.arange(0, candidate.size, spacing)
        candidate = candidate[keep]
        geometry = geometry[keep]
    candidate_set = set(int(d) for d in candidate)
    missing = frozenset(int(d) for d in scenario.missing_days if int(d) in candidate_set)
    return replace(
        scenario,
        forcing=forcing,
        candidate_days=candidate,
        missing_days=missing,
        geometry_degrees=geometry,
        description=(
            f"{scenario.description} [what-if: injected {magnitude_mm} mm pulse on day {day}]"
        ),
        tags=scenario.tags + ("what_if_pulse",),
    )


# ---------------------------------------------------------------------------
# K2 decision logic
# ---------------------------------------------------------------------------
def decide_identifiability(
    state_report: Mapping[str, Any],
    irrigation_report: Mapping[str, Any],
    *,
    irrigation_what_if: Mapping[str, Any] | None = None,
    condition_limit: float = DEFAULT_CONDITION_LIMIT,
) -> dict[str, Any]:
    """Explicit, testable K2 decision from local sensitivity reports.

    Codes
    -----
    CWS_SEPARABLE_LOCAL
        Rank 3 and the LAI/Cw sub-block has rank 2, so Cw and S each add rank.
        This is local only; it is not global identifiability.
    CWC_ONLY_S_NOT_IDENTIFIABLE
        LAI/Cw are locally separable (rank 2) but S does not add rank, so Cw and
        S are not separately identifiable.  K2 fallback: report CWC and irrigation
        events only where justified.
    STATISTICAL_SMOOTHER_ONLY
        The LAI/Cw sub-block is not rank 2, so even CWC is not locally
        identifiable.  K2 fallback: reduce to a statistical LAI/CWC smoother and
        remove water-balance/irrigation-event claims.
    """
    rank = int(state_report["rank"])
    rank_lai_cw = int(state_report["subblock_ranks"]["LAI_Cw"])
    rank_cw = int(state_report["subblock_ranks"]["Cw"])
    adds = state_report["parameter_adds_rank"]
    cws_separable = bool(rank == 3 and rank_lai_cw == 2 and adds.get("S_fraction", False))
    cw_identifiable = bool(rank_lai_cw == 2)
    s_identifiable = bool(cws_separable)
    cwc_identifiable = bool(rank_lai_cw == 2)

    if cws_separable:
        code = "CWS_SEPARABLE_LOCAL"
        k2_fallback = False
        action = (
            "Report Cw and S as locally identifiable; explicitly state that this is "
            "not global identifiability."
        )
    elif rank_lai_cw == 2:
        code = "CWC_ONLY_S_NOT_IDENTIFIABLE"
        k2_fallback = True
        action = (
            "Remove separate Cw/S claims; limit outputs to CWC plus irrigation events "
            "only where the irrigation operator justifies them."
        )
    else:
        code = "STATISTICAL_SMOOTHER_ONLY"
        k2_fallback = True
        action = (
            "Reduce to a statistical LAI/CWC smoother; remove water-balance and "
            "irrigation-event claims."
        )

    applicable = bool(irrigation_report.get("applicable", False))
    if not applicable:
        irrigation_identifiable = "not_applicable_no_event"
        irrigation_justified = False
        irrigation_rationale = (
            "The truth scenario contains no irrigation event, so no event is identified. "
            "A what-if operator check, when supplied, only shows detectability of an "
            "injected impulse; it is not evidence about the truth scenario."
        )
    else:
        irr_rank = int(irrigation_report["rank"])
        condition = irrigation_report.get("condition_number")
        condition_ok = condition is not None and float(condition) <= condition_limit
        if irr_rank == 2 and condition_ok:
            irrigation_identifiable = "identifiable"
            irrigation_justified = True
            irrigation_rationale = "Both pulse magnitude and timing add rank with acceptable conditioning."
        elif irr_rank == 2:
            irrigation_identifiable = "locally_identifiable_but_ill_conditioned"
            irrigation_justified = False
            irrigation_rationale = (
                "Both directions add rank but the scaled condition number exceeds the "
                "decision limit; the event is not practically resolvable at this tolerance."
            )
        elif irr_rank == 1:
            irrigation_identifiable = "partially_identifiable_magnitude_or_timing_only"
            irrigation_justified = False
            irrigation_rationale = "Only one of magnitude/timing adds rank; the pulse is not separable."
        else:
            irrigation_identifiable = "not_identifiable"
            irrigation_justified = False
            irrigation_rationale = "Neither pulse magnitude nor timing changes the retrieval operator."

    rationale = [
        f"State Jacobian rank {rank}/3; LAI+Cw sub-block rank {rank_lai_cw}/2.",
        f"Cw adds rank: {adds.get('Cw_cm', False)}; S adds rank: {adds.get('S_fraction', False)}.",
        f"Decision code: {code}; K2 fallback applies: {k2_fallback}.",
        irrigation_rationale,
        "Local sensitivity rank only; full column rank is not global identifiability "
        "and no prior/regularization or profile likelihood was used.",
    ]
    return {
        "code": code,
        "cws_separable_local": cws_separable,
        "cw_identifiable_local": cw_identifiable,
        "s_identifiable_local": s_identifiable,
        "cwc_identifiable_local": cwc_identifiable,
        "irrigation_identifiable": irrigation_identifiable,
        "irrigation_claim_justified": irrigation_justified,
        "k2_fallback_applies": k2_fallback,
        "fallback_action": action,
        "claim_scope": (
            "CWC and irrigation-event outputs only where justified; separate Cw/S "
            "claims removed."
            if k2_fallback
            else "Separate Cw and S may be reported as locally identifiable; not global."
        ),
        "rationale": rationale,
        "local_vs_global": (
            "Local scaled sensitivity rank at the truth; global identifiability, "
            "parameter estimability and calibrated uncertainty are not established."
        ),
        "evidence_scope": DEFAULT_EVIDENCE,
        "condition_limit": float(condition_limit),
    }


def aggregate_decisions(analyses: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Synthesize per-scenario decisions without hiding a failing scenario."""
    codes = [str(a["identifiability_decision"]["code"]) for a in analyses]
    fallback_scenarios = [
        str(a["scenario"]) for a in analyses if a["identifiability_decision"]["k2_fallback_applies"]
    ]
    if codes and all(code == "CWS_SEPARABLE_LOCAL" for code in codes):
        overall = "CWS_SEPARABLE_LOCAL_ALL_SCENARIOS"
        scope = (
            "Cw and S are separately locally identifiable in every scenario; this is "
            "still not global identifiability."
        )
    elif any(code == "STATISTICAL_SMOOTHER_ONLY" for code in codes):
        overall = "K2_STATISTICAL_SMOOTHER_FALLBACK"
        scope = (
            "The K2 statistical-smoother fallback applies in at least one scenario; "
            "process/balance claims are not supported globally."
        )
    else:
        overall = "K2_CWC_ONLY_FALLBACK_PARTIAL"
        scope = (
            "The K2 CWC-only fallback applies in at least one scenario; separate Cw/S "
            "claims are limited to scenarios where they hold, with outputs otherwise "
            "CWC plus irrigation events only where justified."
        )
    return {
        "overall_decision": overall,
        "k2_fallback_applies_any": bool(fallback_scenarios),
        "k2_fallback_scenarios": fallback_scenarios,
        "claim_scope": scope,
        "scenario_codes": dict(zip((str(a["scenario"]) for a in analyses), codes)),
        "local_vs_global": (
            "Aggregate of local sensitivity decisions; none of them establishes global "
            "identifiability."
        ),
        "evidence_scope": DEFAULT_EVIDENCE,
    }


# ---------------------------------------------------------------------------
# Per-scenario analysis
# ---------------------------------------------------------------------------
def analyse_scenario(
    scenario: TwinScenario,
    model: MLPEnsemble,
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
    *,
    relative_tolerance: float = DEFAULT_RELATIVE_TOLERANCE,
    compute_static: bool = True,
    condition_limit: float = DEFAULT_CONDITION_LIMIT,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Compute retrieval metrics, Jacobians and the explicit K2 decision."""
    result = retrieve_acquisitions(scenario, model, srf)
    metrics = retrieval_metrics(result)

    initial = np.asarray(scenario.initial_state, dtype=float)
    state_jacobian = finite_difference_jacobian(
        lambda vector: retrieval_operator(
            vector, scenario.process_parameters, scenario, model, srf
        ),
        initial,
    )
    state_report = scaled_sensitivity_report(
        state_jacobian,
        STATE_SCALES,
        STATE_NAMES,
        relative_tolerance=relative_tolerance,
    )

    static_report: dict[str, Any] | None = None
    if compute_static:
        truth_vector = process_parameter_vector(scenario.process_parameters)

        def static_operator(vector: Sequence[float]) -> np.ndarray:
            return retrieval_operator(
                scenario.initial_state,
                vector_to_process_parameters(vector, scenario.process_parameters),
                scenario,
                model,
                srf,
            )

        static_jacobian = finite_difference_jacobian(static_operator, truth_vector)
        static_report = scaled_sensitivity_report(
            static_jacobian,
            static_parameter_scales(),
            STATIC_NAMES,
            relative_tolerance=relative_tolerance,
            subblock_columns={},
        )
        static_report["truth_values"] = {
            name: float(value) for name, value in zip(STATIC_NAMES, truth_vector)
        }

    irrigation_report = irrigation_sensitivity(
        scenario, model, srf, relative_tolerance=relative_tolerance
    )
    what_if: dict[str, Any] | None = None
    if not scenario.has_irrigation:
        probe_day = min(max(scenario.days // 2, 1), scenario.days - 1)
        probe = with_injected_pulse(scenario, day=probe_day, magnitude_mm=25.0)
        what_if = irrigation_sensitivity(probe, model, srf, relative_tolerance=relative_tolerance)
        what_if["note"] = (
            "Operator what-if with an injected 25 mm pulse; the truth scenario has no "
            "irrigation event, so this is not evidence about the truth scenario."
        )

    decision = decide_identifiability(
        state_report,
        irrigation_report,
        irrigation_what_if=what_if,
        condition_limit=condition_limit,
    )

    analysis = {
        "scenario": scenario.name,
        "description": scenario.description,
        "evidence": scenario.evidence,
        "tags": list(scenario.tags),
        "seed": int(scenario.seed),
        "days": int(scenario.days),
        "initial_state": [float(v) for v in scenario.initial_state],
        "process_parameters": process_parameter_dict(scenario.process_parameters),
        "forcing_summary": {
            "gdd_total": float(np.sum(scenario.forcing[:, 0])),
            "rain_total_mm": float(np.sum(scenario.forcing[:, 1])),
            "et0_total_mm": float(np.sum(scenario.forcing[:, 2])),
            "irrigation_total_mm": float(np.sum(scenario.irrigation_mm)),
            "irrigation_pulse_days": [
                int(i) for i in np.flatnonzero(scenario.irrigation_mm > 0)
            ],
        },
        "n_candidate": int(len(scenario.candidate_days)),
        "n_observed": int(len(scenario.observed_days)),
        "n_missing": int(len(scenario.missing_days)),
        "missing_days": sorted(int(d) for d in scenario.missing_days),
        "reflectance_noise_sigma": float(scenario.reflectance_noise_sigma),
        "retrieval": metrics,
        "state_jacobian": state_report,
        "process_parameter_jacobian": static_report,
        "irrigation_jacobian": irrigation_report,
        "irrigation_what_if": what_if,
        "identifiability_decision": decision,
        "config_sha256": sha256_json(scenario.config()),
    }
    return analysis, result


def write_sensitivity_csv(path: Path, report: Mapping[str, Any] | None) -> None:
    """Write the per-parameter sensitivity table for one Jacobian block."""
    import pandas as pd

    if report is None:
        path.write_text("parameter,column_norm_scaled,column_norm_unscaled,rank_without,adds_rank\n",
                        encoding="utf-8")
        return
    rows = []
    for name in report["parameter_names"]:
        rows.append(
            {
                "parameter": name,
                "column_norm_scaled": report["column_norms_scaled"][name],
                "column_norm_unscaled": report["column_norms_unscaled"][name],
                "rank_without": report["leave_one_out_rank"][name],
                "adds_rank": report["parameter_adds_rank"][name],
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


def write_retrieval_csv(path: Path, result: Mapping[str, np.ndarray]) -> None:
    """Write per-acquisition truth/retrieval values; missing rows have NaN retrievals."""
    import pandas as pd

    candidate = np.asarray(result["candidate_days"], dtype=int)
    observed = np.asarray(result["observed"], dtype=bool)
    reflectance = np.asarray(result["reflectance"], dtype=float)
    geometry = np.asarray(result["geometry_degrees"], dtype=float)
    frame = pd.DataFrame(
        {
            "day": candidate,
            "observed": observed,
            "missing": ~observed,
            "truth_lai_m2_m2": result["truth_lai"],
            "truth_cw_cm": result["truth_cw"],
            "truth_cwc_kg_m2": result["truth_cwc_kg_m2"],
            "retrieved_lai_m2_m2": result["retrieved_lai"],
            "retrieved_cw_cm": result["retrieved_cw"],
            "retrieved_cwc_kg_m2": result["retrieved_cwc_kg_m2"],
            "error_lai": result["retrieved_lai"] - result["truth_lai"],
            "error_cw": result["retrieved_cw"] - result["truth_cw"],
            "error_cwc_kg_m2": result["retrieved_cwc_kg_m2"] - result["truth_cwc_kg_m2"],
            "reflectance_noise_sigma": float(result["noise_sigma"]),
        }
    )
    for index, band in enumerate(("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")):
        frame[f"reflectance_{band}"] = reflectance[:, index]
    for index, angle in enumerate(("solar_zenith_deg", "view_zenith_deg", "relative_azimuth_deg")):
        frame[angle] = geometry[:, index]
    frame.to_csv(path, index=False)


def write_observation_csv(path: Path, result: Mapping[str, np.ndarray]) -> None:
    """Write rendered reflectances and synthetic geometry; missing rows are NaN."""
    import pandas as pd

    candidate = np.asarray(result["candidate_days"], dtype=int)
    observed = np.asarray(result["observed"], dtype=bool)
    reflectance = np.asarray(result["reflectance"], dtype=float)
    geometry = np.asarray(result["geometry_degrees"], dtype=float)
    frame = pd.DataFrame({"day": candidate, "observed": observed, "missing": ~observed})
    for index, band in enumerate(("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")):
        frame[f"reflectance_{band}"] = reflectance[:, index]
    for index, angle in enumerate(("solar_zenith_deg", "view_zenith_deg", "relative_azimuth_deg")):
        frame[angle] = geometry[:, index]
    frame.to_csv(path, index=False)


# ---------------------------------------------------------------------------
# Legacy process-only smoke (old runner behaviour, preserved in a fresh directory)
# ---------------------------------------------------------------------------
def run_legacy_smoke(out_dir: Path, *, seed: int = 42) -> dict[str, Any]:
    """Reproduce the old process-only sensitivity smoke in a fresh directory.

    This is not the proposal's PROSAIL-rendered twin.  It is kept so the old
    smoke remains available and auditable.
    """
    from biospectra.temporal import identifiability_report, finite_difference_jacobian

    model = CanopyWaterProcess()
    dry = np.column_stack((np.full(30, 8.0), np.zeros(30), np.full(30, 5.0)))
    wet = np.column_stack((np.full(30, 8.0), np.full(30, 8.0), np.full(30, 3.0)))
    scenarios: dict[str, Any] = {}
    for name, forcing in (("drydown", dry), ("wet", wet)):
        def output(initial: np.ndarray) -> np.ndarray:
            return model.simulate(initial, forcing)[1:, :2].ravel()

        scenarios[name] = identifiability_report(
            finite_difference_jacobian(output, [1.0, 0.02, 0.75])
        )
    no_growth = np.zeros((30, 3))

    def lai_only(initial: np.ndarray) -> np.ndarray:
        return model.simulate(initial, no_growth)[1:, 0]

    scenarios["no_growth_lai_only_negative_control"] = identifiability_report(
        finite_difference_jacobian(lai_only, [1.0, 0.02, 0.75])
    )
    payload = {
        "experiment": "12_twin_identifiability",
        "mode": "legacy_process_only_smoke",
        "evidence": "synthetic_process_model_only",
        "seed": int(seed),
        "scenarios": scenarios,
        "limitations": [
            "No PROSAIL forward model or real observations are used.",
            "Local initial-state sensitivity is not global parameter identifiability.",
            "Process parameters are illustrative and uncalibrated.",
        ],
    }
    out_dir.mkdir(parents=True, exist_ok=False)
    (out_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return payload