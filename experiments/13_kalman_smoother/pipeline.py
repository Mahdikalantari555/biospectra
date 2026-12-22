"""F3 daily three-state process, batched EKF/RTS, parameter fitting and evaluation.

Scientific scope
----------------
State ``x = [LAI, Cw, S]`` with

* ``LAI`` in m2 m-2 (green leaf area index),
* ``Cw`` in cm (equivalent water thickness of leaves, approximately EWT at
  1 g cm-3 water density),
* ``S`` a dimensionless fraction of soil water capacity in [0, 1].

The green canopy water content is ``CWC_green = 10 * Cw[cm] * LAI`` in
kg m-2 of ground (equivalently g cm-2).  It excludes stems, sheaths and
non-green tissue.  This module never relabels canopy-scale water, total
vegetation water or leaf EWT.

The process is the daily ``biospectra.temporal.state_space.CanopyWaterProcess``.
Its shipped coefficients are illustrative and uncalibrated.  They may be
frozen as a prior here and may be fitted only on train/validation data;
when the fit is rank-deficient the documented prior is used instead.  All
covariances are Gaussian model covariances.  Retrieval ensemble spread is
an uncalibrated diagnostic, not a calibrated observation error.

The batched filter loops over time and vectorizes over pixels (in chunks).
It is numerically equivalent to the per-pixel ``ekf_rts_smoother`` for
interior states when chunking is disabled; the equivalence is tested.
A UKF is not added: the daily transition is smooth and EKF linearization is
stable in the synthetic twin.  A UKF would require its own benchmark and is
outside this increment.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
import sys
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from biospectra.temporal import (
    CanopyWaterProcess,
    ProcessParameters,
    ekf_rts_smoother,
    identifiability_report,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]

__all__ = [
    "F3Config",
    "build_f3_config",
    "config_hash",
    "join_observations",
    "JoinedObservations",
    "vectorized_process_step",
    "HarvestResetRule",
    "harvest_reset_mask",
    "assimilate_batch",
    "BatchSmootherResult",
    "fit_process_parameters",
    "ParameterFitResult",
    "two_way_block_bootstrap_delta_rmse",
    "h2_evaluation",
    "benchmark_chunk_sizes",
    "create_fresh_run_directory",
    "write_json",
    "write_run_metadata",
    "git_commit",
    "EVIDENCE_SYNTHETIC_PROCESS",
    "EVIDENCE_SYNTHETIC_TWIN",
]

EVIDENCE_SYNTHETIC_PROCESS = "synthetic_process_model_only"
EVIDENCE_SYNTHETIC_TWIN = "synthetic_twin_process_model_only"
UNCALIBRATED_COVARIANCE = (
    "retrieval ensemble spread is an UNCALIBRATED diagnostic, not a calibrated "
    "observation error; Gaussian EKF covariance is model covariance, not empirical uncertainty"
)


# ---------------------------------------------------------------------------
# Small validation / serialization helpers
# ---------------------------------------------------------------------------

def _float_array(value: ArrayLike, name: str) -> FloatArray:
    out = np.asarray(value, dtype=np.float64)
    if not np.all(np.isfinite(out)):
        raise ValueError(f"{name} must contain only finite values")
    return out


def _bool_array(value: ArrayLike, name: str) -> BoolArray:
    return np.asarray(value, dtype=bool)


def _jsonable(value: Any) -> Any:
    """Recursively convert numpy containers to strict JSON values.

    Non-finite floats become None so summaries never contain NaN/Infinity
    (which are not strict JSON).  None marks an explicitly undefined quantity
    such as a condition number of a rank-deficient fit.
    """
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_jsonable(v) for v in value.tolist()]
    if isinstance(value, (np.floating, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if value is None or isinstance(value, str):
        return value
    return str(value)


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_jsonable(payload), indent=2, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8")


def _sha256_array(array: NDArray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array, dtype=np.float64).tobytes()).hexdigest()


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _peak_rss_kb() -> int:
    import resource

    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def create_fresh_run_directory(base: Path, prefix: str = "f3") -> Path:
    """Create a new output directory and never overwrite an existing one.

    A UTC timestamp makes collisions unlikely; a numeric suffix is added if
    the exact name exists.  The existing directory is never modified.
    """
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = base / f"{prefix}_{stamp}"
    suffix = 0
    while candidate.exists():
        suffix += 1
        candidate = base / f"{prefix}_{stamp}_{suffix}"
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


# ---------------------------------------------------------------------------
# Configuration: frozen equations, parameters, units and provenance flags
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class AssimilationSettings:
    """Assimilation settings frozen before a run."""

    observation_covariance_source: str = "retrieval_ensemble_spread_uncalibrated_diagnostic"
    process_covariance_scale: float = 1.0
    observation_covariance_scale: float = 1.0
    initial_covariance_scale: float = 1.0
    reset_persistence_days: int = 2
    reset_negative_innovation_min: float = 1.0  # LAI, m2 m-2
    reset_lai_variance: float = 1e-4  # (m2 m-2)^2, diagnostic reset prior
    state_bounds: tuple[tuple[float, float], ...] | None = (
        (0.0, 20.0),  # LAI
        (0.0, 1.0),  # Cw, cm (well above the illustrative 0.03 cm prior)
        (0.0, 1.0),  # relative storage
    )
    chunk_pixels: int | None = None

    def __post_init__(self) -> None:
        if self.reset_persistence_days < 1:
            raise ValueError("reset_persistence_days must be >= 1")
        if not np.isfinite(self.reset_negative_innovation_min) or self.reset_negative_innovation_min <= 0:
            raise ValueError("reset_negative_innovation_min must be finite and > 0")
        if not np.isfinite(self.reset_lai_variance) or self.reset_lai_variance < 0:
            raise ValueError("reset_lai_variance must be finite and >= 0")
        for name in ("process_covariance_scale", "observation_covariance_scale", "initial_covariance_scale"):
            value = getattr(self, name)
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and > 0")
        if self.state_bounds is not None:
            bounds = np.asarray(self.state_bounds, dtype=np.float64)
            if bounds.shape != (3, 2) or np.any(bounds[:, 0] > bounds[:, 1]):
                raise ValueError("state_bounds must be a (3, 2) array with lower <= upper")


@dataclass(frozen=True, slots=True)
class F3Config:
    """Frozen F3 process/assimilation contract, units and equations."""

    process_parameters: ProcessParameters
    assimilation: AssimilationSettings
    fittable_parameters: tuple[str, ...]
    parameter_bounds: dict[str, tuple[float, float]]
    parameter_initial_values: dict[str, float]
    forcing_columns: tuple[str, ...]
    evidence_level: str
    notes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "process_parameters": {
                "lai_max": self.process_parameters.lai_max,
                "lai_growth_per_gdd": self.process_parameters.lai_growth_per_gdd,
                "lai_senescence_per_day": self.process_parameters.lai_senescence_per_day,
                "water_stress_threshold": self.process_parameters.water_stress_threshold,
                "cw_max_cm": self.process_parameters.cw_max_cm,
                "cw_relaxation_days": self.process_parameters.cw_relaxation_days,
                "soil_capacity_mm": self.process_parameters.soil_capacity_mm,
                "kc_min": self.process_parameters.kc_min,
                "kc_max": self.process_parameters.kc_max,
            },
            "assimilation": {
                "observation_covariance_source": self.assimilation.observation_covariance_source,
                "process_covariance_scale": self.assimilation.process_covariance_scale,
                "observation_covariance_scale": self.assimilation.observation_covariance_scale,
                "initial_covariance_scale": self.assimilation.initial_covariance_scale,
                "reset_persistence_days": self.assimilation.reset_persistence_days,
                "reset_negative_innovation_min": self.assimilation.reset_negative_innovation_min,
                "reset_lai_variance": self.assimilation.reset_lai_variance,
                "state_bounds": None if self.assimilation.state_bounds is None else [list(b) for b in self.assimilation.state_bounds],
                "chunk_pixels": self.assimilation.chunk_pixels,
            },
            "fittable_parameters": list(self.fittable_parameters),
            "parameter_bounds": {k: list(v) for k, v in sorted(self.parameter_bounds.items())},
            "parameter_initial_values": {k: float(v) for k, v in sorted(self.parameter_initial_values.items())},
            "forcing_columns": list(self.forcing_columns),
            "evidence_level": self.evidence_level,
            "notes": list(self.notes),
            "equations": _EQUATIONS,
            "units": _UNITS,
        }

    def hash(self) -> str:
        return hashlib.sha256(
            json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()


_EQUATIONS: dict[str, str] = {
    "state": "x = [LAI (m2 m-2), Cw (cm), S (fraction of soil capacity, dimensionless)]",
    "water_response": (
        "f_W(S) = clip((S - water_stress_threshold)/(1 - water_stress_threshold), 0, 1) "
        "for threshold < 1; f_W(S) = 1{S >= 1} for threshold >= 1"
    ),
    "lai_growth": (
        "LAI_next = max(0, LAI + lai_growth_per_gdd * GDD * (1 - min(LAI/lai_max, 1)) * f_W(S) "
        "- lai_senescence_per_day * LAI * dt)"
    ),
    "cw_relaxation": (
        "Cw_target = cw_max_cm * (0.65 + 0.35 * f_W(S)); "
        "Cw_next = max(0, Cw + (1 - exp(-dt/cw_relaxation_days)) * (Cw_target - Cw))"
    ),
    "kc": "Kc(LAI) = kc_min + (kc_max - kc_min) * min(LAI/lai_max, 1)",
    "soil_water_balance": (
        "S_next = clip(S + (rain_mm + irrigation_mm - ET0_mm * Kc(LAI) * (0.35 + 0.65 * f_W(S))) "
        "/ soil_capacity_mm, 0, 1)"
    ),
    "observation": "y = [LAI, Cw] from a single-date retrieval; S is unobserved",
    "cwc_green": "CWC_green [kg m-2] = 10 * Cw[cm] * LAI [m2 m-2]",
}

_UNITS: dict[str, str] = {
    "LAI": "m2 m-2",
    "Cw": "cm (approx. leaf EWT at 1 g cm-3 water density)",
    "S": "fraction of soil water capacity (dimensionless)",
    "GDD": "degree-days per day (C d-1) above the documented base temperature",
    "rain_mm": "mm day-1",
    "ET0_mm": "mm day-1 (FAO-56)",
    "irrigation_mm": "mm day-1",
    "soil_capacity_mm": "mm",
    "cw_max_cm": "cm",
    "cw_relaxation_days": "days",
    "lai_growth_per_gdd": "m2 m-2 per C d-1",
    "lai_senescence_per_day": "m2 m-2 per day",
    "kc_min/kc_max": "dimensionless",
    "CWC_green": "kg m-2 ground (= 10 * Cw[cm] * LAI)",
    "observation_covariance": "(m2 m-2)^2 for LAI, cm^2 for Cw; uncalibrated diagnostic",
}


def build_f3_config(seed: int = 42, *, illustrative: bool = True) -> F3Config:
    """Build the frozen F3 configuration.

    ``illustrative=True`` records that the shipped process coefficients are the
    backend defaults and are not calibrated.  Fitting may replace them on
    train/validation data only; the config remains the frozen prior/contract.
    """
    params = ProcessParameters()
    assimilation = AssimilationSettings()
    fittable = (
        "lai_growth_per_gdd",
        "lai_senescence_per_day",
        "cw_relaxation_days",
        "cw_max_cm",
        "soil_capacity_mm",
        "water_stress_threshold",
        "kc_min",
        "kc_max",
    )
    # Deliberately broad but finite bounds.  lai_max and the structural Kc
    # endpoints are not fitted here; they are documented as structural.
    bounds = {
        "lai_growth_per_gdd": (1e-5, 0.2),
        "lai_senescence_per_day": (0.0, 0.05),
        "cw_relaxation_days": (0.5, 120.0),
        "cw_max_cm": (0.001, 0.2),
        "soil_capacity_mm": (20.0, 2000.0),
        "water_stress_threshold": (0.0, 0.999),
        "kc_min": (0.05, 0.6),
        "kc_max": (0.6, 2.0),
    }
    initial = {name: float(getattr(params, name)) for name in fittable}
    for name in fittable:
        lo, hi = bounds[name]
        if not (lo <= initial[name] <= hi):
            raise ValueError(f"prior for {name}={initial[name]} outside bounds [{lo}, {hi}]")
    notes = [
        "Shipped CanopyWaterProcess coefficients are illustrative and uncalibrated unless fitted.",
        "Fitting uses train/validation innovations only; a locked test slice is never passed to the filter.",
        "Retrieval ensemble spread is an uncalibrated diagnostic, not calibrated observation error.",
        "EKF covariance is Gaussian model covariance; no empirical coverage is claimed.",
        "A UKF is not implemented; the daily transition is smooth and EKF linearization is stable in the twin.",
        "The harvest reset is a pre-defined rule (explicit manager cut or sustained negative LAI innovation), never cloud/anomaly alone.",
    ]
    if illustrative:
        notes.insert(0, "Configuration uses illustrative backend-default process coefficients.")
    return F3Config(
        process_parameters=params,
        assimilation=assimilation,
        fittable_parameters=fittable,
        parameter_bounds=bounds,
        parameter_initial_values=initial,
        forcing_columns=("gdd_degday", "rain_mm", "et0_mm", "irrigation_mm"),
        evidence_level=EVIDENCE_SYNTHETIC_PROCESS,
        notes=tuple(notes),
    )


def config_hash(config: F3Config) -> str:
    return config.hash()


# ---------------------------------------------------------------------------
# 1. Forcing/observation join (no reflectance interpolation)
# ---------------------------------------------------------------------------

def _as_dates(values: ArrayLike, name: str) -> NDArray[np.datetime64]:
    arr = np.asarray(values)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    if arr.dtype.kind == "M":
        out = arr.astype("datetime64[D]")
    else:
        try:
            out = np.asarray([np.datetime64(v, "D") for v in arr], dtype="datetime64[D]")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be date-like") from exc
    if out.size == 0 or np.any(np.isnat(out)):
        raise ValueError(f"{name} must be non-empty and NaT-free")
    if out.size > 1 and np.any(np.diff(out.astype(np.int64)) <= 0):
        raise ValueError(f"{name} must be strictly increasing and unique")
    return out


def _get_spread(retrievals: Mapping[str, Any], channel: str) -> NDArray[np.float64] | None:
    for key in (f"{channel}_std", f"{channel}_ensemble_std"):
        if key in retrievals:
            return np.asarray(retrievals[key], dtype=np.float64)
    return None


@dataclass(frozen=True, slots=True)
class JoinedObservations:
    """Daily-axis observations produced by mapping irregular retrievals.

    ``observations`` is (T, 2) in [LAI, Cw] with NaN on missing days/channels.
    ``observation_covariance`` is (T, 2, 2); diagonal entries are the ensemble
    spread squared for valid channels.  Zero entries for invalid channels are
    placeholders paired with ``observed``; they are not zero-variance claims.
    """

    dates: NDArray[np.datetime64]
    observations: FloatArray
    observation_covariance: FloatArray
    observed: BoolArray
    scene_index: IntArray
    scene_date: NDArray[np.datetime64]
    offset_days: IntArray
    n_scenes: int
    n_days: int
    n_unmatched_scenes: int
    n_duplicate_assignments: int
    covariance_status: str
    reflectance_interpolated: bool
    units: dict[str, str]

    def summary(self) -> dict[str, Any]:
        return {
            "n_days": int(self.n_days),
            "n_scenes": int(self.n_scenes),
            "n_unmatched_scenes": int(self.n_unmatched_scenes),
            "n_duplicate_assignments": int(self.n_duplicate_assignments),
            "days_with_any_observation": int(np.count_nonzero(self.observed.any(axis=1))),
            "days_with_full_observation": int(np.count_nonzero(self.observed.all(axis=1))),
            "days_with_partial_observation": int(
                np.count_nonzero(np.any(self.observed, axis=1) & ~np.all(self.observed, axis=1))
            ),
            "days_without_observation": int(np.count_nonzero(~self.observed.any(axis=1))),
            "covariance_status": self.covariance_status,
            "reflectance_interpolated": self.reflectance_interpolated,
            "units": self.units,
        }


def join_observations(
    scene_dates: ArrayLike,
    weather_dates: ArrayLike,
    retrievals: Mapping[str, ArrayLike],
    *,
    tolerance_days: float = 0.0,
    duplicate_policy: str = "first",
    require_contiguous_weather: bool = True,
) -> JoinedObservations:
    """Map irregular S2 retrieval dates onto a daily forcing axis.

    Reflectance is never interpolated: each retrieval is assigned to the
    nearest weather day within ``tolerance_days`` (default 0 = exact calendar
    day only).  The signed offset is recorded.  A channel is valid only when
    its value is finite; per-channel spreads must then be finite.  Missing
    dates become NaN rows with ``observed=False``.

    Parameters
    ----------
    scene_dates, weather_dates:
        Date-like 1-D arrays.  Weather dates must be strictly increasing and,
        by default, contiguous calendar days.
    retrievals:
        Mapping with ``"lai"`` and ``"cw"`` arrays (one value per scene, NaN
        allowed for missing channels) and optional ``"lai_std"``/
        ``"cw_std"`` (or ``"lai_ensemble_std"``/``"cw_ensemble_std"``) arrays
        giving the retrieval ensemble spread in the same units.
    tolerance_days:
        Maximum absolute date offset for assigning a retrieval to a weather day.
    duplicate_policy:
        ``"first"`` (default), ``"last"`` or ``"raise"`` when several scenes
        map to the same weather day.  Channels are not fused across scenes.
    require_contiguous_weather:
        Raise if the weather axis has calendar gaps (the process is daily).

    Returns
    -------
    JoinedObservations
    """
    scenes = _as_dates(scene_dates, "scene_dates")
    weather = _as_dates(weather_dates, "weather_dates")
    if tolerance_days < 0 or not np.isfinite(tolerance_days):
        raise ValueError("tolerance_days must be finite and >= 0")
    if duplicate_policy not in {"first", "last", "raise"}:
        raise ValueError("duplicate_policy must be 'first', 'last' or 'raise'")
    if require_contiguous_weather and weather.size > 1:
        if np.any(np.diff(weather.astype(np.int64)) != 1):
            raise ValueError("weather_dates must be contiguous calendar days; reindex to a daily axis first")

    lai = np.asarray(retrievals["lai"], dtype=np.float64)
    cw = np.asarray(retrievals["cw"], dtype=np.float64)
    n_scenes = scenes.size
    if lai.shape != (n_scenes,) or cw.shape != (n_scenes,):
        raise ValueError("retrievals['lai'] and retrievals['cw'] must have shape (n_scenes,)")
    if np.any(np.isinf(lai)) or np.any(np.isinf(cw)):
        raise ValueError("retrievals must be finite or NaN, not infinite")

    std_lai = _get_spread(retrievals, "lai")
    std_cw = _get_spread(retrievals, "cw")
    if std_lai is not None and std_lai.shape != (n_scenes,):
        raise ValueError("lai spread must have shape (n_scenes,)")
    if std_cw is not None and std_cw.shape != (n_scenes,):
        raise ValueError("cw spread must have shape (n_scenes,)")

    weather_i = weather.astype(np.int64)
    scene_i = scenes.astype(np.int64)
    assigned = np.full(n_scenes, -1, dtype=np.int64)
    for scene_index, scene_day in enumerate(scene_i):
        distances = np.abs(weather_i - scene_day)
        nearest = int(np.argmin(distances))
        if distances[nearest] <= tolerance_days:
            assigned[scene_index] = nearest

    by_day: dict[int, list[int]] = {}
    for scene_index, day_index in enumerate(assigned):
        if day_index >= 0:
            by_day.setdefault(int(day_index), []).append(int(scene_index))

    keep: dict[int, int] = {}
    n_duplicates = 0
    for day_index, scene_indices in by_day.items():
        if len(scene_indices) > 1:
            n_duplicates += len(scene_indices) - 1
            if duplicate_policy == "raise":
                raise ValueError(f"{len(scene_indices)} scenes map to weather day {weather[day_index]}")
            chosen = scene_indices[0] if duplicate_policy == "first" else scene_indices[-1]
        else:
            chosen = scene_indices[0]
        keep[day_index] = chosen

    n_days = weather.size
    observations = np.full((n_days, 2), np.nan, dtype=np.float64)
    covariance = np.zeros((n_days, 2, 2), dtype=np.float64)
    observed = np.zeros((n_days, 2), dtype=bool)
    scene_index_out = np.full(n_days, -1, dtype=np.int64)
    scene_date_out = np.full(n_days, np.datetime64("NaT"), dtype="datetime64[D]")
    offset_out = np.zeros(n_days, dtype=np.int64)

    for day_index, scene_index in keep.items():
        values = (lai[scene_index], cw[scene_index])
        spreads = (std_lai, std_cw)
        for channel in (0, 1):
            value = values[channel]
            valid = bool(np.isfinite(value))
            observed[day_index, channel] = valid
            if not valid:
                # Zero is a placeholder for a missing channel, paired with observed=False.
                continue
            spread = spreads[channel]
            if spread is None:
                raise ValueError(
                    f"valid {'LAI' if channel == 0 else 'Cw'} retrieval on "
                    f"{weather[day_index]} has no ensemble spread; provide "
                    f"{'lai_std' if channel == 0 else 'cw_std'} or mark the channel missing"
                )
            spread_value = float(spread[scene_index])
            if not np.isfinite(spread_value):
                raise ValueError(
                    f"valid {'LAI' if channel == 0 else 'Cw'} retrieval on "
                    f"{weather[day_index]} has a non-finite ensemble spread"
                )
            covariance[day_index, channel, channel] = spread_value * spread_value
        observations[day_index] = (values[0], values[1])
        scene_index_out[day_index] = scene_index
        scene_date_out[day_index] = scenes[scene_index]
        offset_out[day_index] = int(scene_i[scene_index] - weather_i[day_index])

    unmatched = int(np.count_nonzero(assigned < 0))
    units = {
        "LAI": "m2 m-2",
        "Cw": "cm",
        "observation_covariance": "(m2 m-2)^2 for LAI, cm^2 for Cw; uncalibrated ensemble-spread diagnostic",
        "offset_days": "signed calendar days (scene date minus weather day)",
    }
    return JoinedObservations(
        dates=weather,
        observations=observations,
        observation_covariance=covariance,
        observed=observed,
        scene_index=scene_index_out,
        scene_date=scene_date_out,
        offset_days=offset_out,
        n_scenes=int(n_scenes),
        n_days=int(n_days),
        n_unmatched_scenes=unmatched,
        n_duplicate_assignments=int(n_duplicates),
        covariance_status=UNCALIBRATED_COVARIANCE,
        reflectance_interpolated=False,
        units=units,
    )


# ---------------------------------------------------------------------------
# 2. Vectorized daily process (numerically the same equations as CanopyWaterProcess)
# ---------------------------------------------------------------------------

def water_response_vector(storage: FloatArray, threshold: float) -> FloatArray:
    storage = np.asarray(storage, dtype=np.float64)
    if threshold >= 1.0:
        return (storage >= 1.0).astype(np.float64)
    return np.clip((storage - threshold) / (1.0 - threshold), 0.0, 1.0)


def vectorized_process_step(
    parameters: ProcessParameters,
    states: ArrayLike,
    forcing: ArrayLike,
    dt_days: float = 1.0,
    *,
    validate: bool = True,
) -> FloatArray:
    """Vectorized daily step equivalent to ``CanopyWaterProcess.step``.

    ``states`` has shape (..., 3); ``forcing`` has shape (4,) or (..., 4)
    (or (3,) / (..., 3) without irrigation).  The last axis of ``states`` is
    [LAI, Cw, S].  With ``validate=False`` domain checks are skipped, which is
    used for finite-difference perturbations at state bounds.
    """
    state_array = np.asarray(states, dtype=np.float64)
    if state_array.ndim < 1 or state_array.shape[-1] != 3:
        raise ValueError("states must have shape (..., 3)")
    forcing_array = np.asarray(forcing, dtype=np.float64)
    if forcing_array.ndim not in (1, 2):
        raise ValueError("forcing must be 1-D (4,) or 2-D (..., 4)")
    if forcing_array.shape[-1] not in (3, 4):
        raise ValueError("forcing last axis must be 3 or 4")
    if dt_days <= 0 or not np.isfinite(dt_days):
        raise ValueError("dt_days must be finite and > 0")

    if validate:
        if not np.all(np.isfinite(state_array)):
            raise ValueError("states must be finite")
        if not np.all(np.isfinite(forcing_array)):
            raise ValueError("forcing must be finite")
        if np.any(state_array[..., 0] < 0) or np.any(state_array[..., 1] < 0):
            raise ValueError("state must satisfy LAI>=0 and Cw>=0")
        if np.any(state_array[..., 2] < 0) or np.any(state_array[..., 2] > 1):
            raise ValueError("state must satisfy S in [0, 1]")
        if np.any(forcing_array[..., :3] < 0) or (
            forcing_array.shape[-1] == 4 and np.any(forcing_array[..., 3] < 0)
        ):
            raise ValueError("forcing values must be non-negative")

    lai = state_array[..., 0]
    cw = state_array[..., 1]
    storage = state_array[..., 2]
    p = parameters
    if forcing_array.ndim == 1:
        gdd, precipitation, et0 = forcing_array[0], forcing_array[1], forcing_array[2]
        irrigation = forcing_array[3] if forcing_array.shape[0] == 4 else 0.0
    else:
        gdd = forcing_array[..., 0]
        precipitation = forcing_array[..., 1]
        et0 = forcing_array[..., 2]
        irrigation = forcing_array[..., 3] if forcing_array.shape[-1] == 4 else 0.0

    stress = water_response_vector(storage, p.water_stress_threshold)
    growth = p.lai_growth_per_gdd * gdd * (1.0 - np.minimum(lai / p.lai_max, 1.0)) * stress
    senescence = p.lai_senescence_per_day * lai * dt_days
    lai_next = np.maximum(0.0, lai + growth - senescence)

    cw_target = p.cw_max_cm * (0.65 + 0.35 * stress)
    relaxation = 1.0 - np.exp(-dt_days / p.cw_relaxation_days)
    cw_next = np.maximum(0.0, cw + relaxation * (cw_target - cw))

    kc = p.kc_min + (p.kc_max - p.kc_min) * np.minimum(lai / p.lai_max, 1.0)
    storage_next = np.clip(
        storage
        + (precipitation + irrigation - et0 * kc * (0.35 + 0.65 * stress))
        / p.soil_capacity_mm,
        0.0,
        1.0,
    )
    return np.stack([lai_next, cw_next, storage_next], axis=-1)


# ---------------------------------------------------------------------------
# 3. Batched EKF + RTS smoother
# ---------------------------------------------------------------------------

def _as_state_matrix(value: ArrayLike, n_pixels: int, name: str) -> FloatArray:
    arr = np.asarray(value, dtype=np.float64)
    if arr.ndim == 1:
        if arr.size != 3:
            raise ValueError(f"{name} must have length 3")
        arr = np.broadcast_to(arr, (n_pixels, 3)).copy()
    elif arr.ndim == 2:
        if arr.shape != (n_pixels, 3):
            raise ValueError(f"{name} must have shape ({n_pixels}, 3)")
    else:
        raise ValueError(f"{name} must be 1-D or 2-D")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be finite")
    return arr


def _broadcast_covariance(
    value: ArrayLike,
    *,
    n_pixels: int,
    n_times: int,
    n_dim: int,
    name: str,
    time_dependent: bool,
) -> FloatArray:
    """Broadcast a covariance to (P, n_dim, n_dim) or (P, T, n_dim, n_dim)."""
    arr = np.asarray(value, dtype=np.float64)
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be finite")
    if arr.shape[-2:] != (n_dim, n_dim):
        raise ValueError(f"{name} must have trailing shape ({n_dim}, {n_dim})")
    if not np.allclose(arr, np.swapaxes(arr, -1, -2), atol=1e-12, rtol=0.0):
        raise ValueError(f"{name} must be symmetric")
    eigenvalues = np.linalg.eigvalsh(arr)
    if float(eigenvalues.min()) < -1e-10:
        raise ValueError(f"{name} must be positive semidefinite")
    if time_dependent:
        if arr.ndim == 2:
            out = np.broadcast_to(arr, (n_pixels, n_times, n_dim, n_dim)).copy()
        elif arr.ndim == 3:
            if arr.shape[0] == n_pixels and arr.shape[0] != n_times:
                out = np.broadcast_to(arr[:, None, :, :], (n_pixels, n_times, n_dim, n_dim)).copy()
            elif arr.shape[0] == n_times and arr.shape[0] != n_pixels:
                out = np.broadcast_to(arr[None, :, :, :], (n_pixels, n_times, n_dim, n_dim)).copy()
            elif n_pixels == n_times:
                raise ValueError(
                    f"{name} is ambiguous between per-pixel and per-time when P == T; "
                    "pass shape (P, T, n, n) explicitly"
                )
            else:
                raise ValueError(f"{name} has unsupported 3-D shape {arr.shape}")
        elif arr.ndim == 4:
            if arr.shape != (n_pixels, n_times, n_dim, n_dim):
                raise ValueError(f"{name} must have shape ({n_pixels}, {n_times}, {n_dim}, {n_dim})")
            out = arr.copy()
        else:
            raise ValueError(f"{name} must be 2-D, 3-D or 4-D")
    else:
        if arr.ndim == 2:
            out = np.broadcast_to(arr, (n_pixels, n_dim, n_dim)).copy()
        elif arr.ndim == 3:
            if arr.shape != (n_pixels, n_dim, n_dim):
                raise ValueError(f"{name} must have shape ({n_pixels}, {n_dim}, {n_dim})")
            out = arr.copy()
        else:
            raise ValueError(f"{name} must be 2-D or 3-D")
    return out


def _stabilize(matrix: FloatArray) -> FloatArray:
    out = 0.5 * (matrix + np.swapaxes(matrix, -1, -2))
    values, vectors = np.linalg.eigh(out)
    values = np.maximum(values, 0.0)
    out = (vectors * values[..., None, :]) @ np.swapaxes(vectors, -1, -2)
    return 0.5 * (out + np.swapaxes(out, -1, -2))


def _solve_psd(matrix: FloatArray, rhs: FloatArray) -> FloatArray:
    """Solve a symmetric PSD system, using pinv for singular matrices."""
    eigenvalues = np.linalg.eigvalsh(matrix)
    scale = np.maximum(np.max(np.abs(eigenvalues), axis=-1), 1.0)
    tol = np.finfo(np.float64).eps * scale * matrix.shape[-1]
    well = eigenvalues.min(axis=-1) > tol
    out = np.empty_like(rhs)
    if np.any(well):
        out[well] = np.linalg.solve(matrix[well], rhs[well])
    if np.any(~well):
        # rhs may be (n_rhs, m) per matrix, not square, so solve per matrix.
        solved = np.stack(
            [np.linalg.pinv(m, hermitian=True) @ r for m, r in zip(matrix[~well], rhs[~well])]
        )
        out[~well] = solved
    return out


def _batched_transition_jacobian(
    parameters: ProcessParameters,
    states: FloatArray,
    forcing: ArrayLike,
    dt_days: float,
    step: float,
) -> FloatArray:
    """Central-difference transition Jacobian for a batch of states."""
    n_pixels = states.shape[0]
    jacobian = np.empty((n_pixels, 3, 3), dtype=np.float64)
    for column in range(3):
        delta = step * np.maximum(1.0, np.abs(states[:, column]))
        plus = states.copy()
        minus = states.copy()
        plus[:, column] += delta
        minus[:, column] -= delta
        high = vectorized_process_step(parameters, plus, forcing, dt_days, validate=False)
        low = vectorized_process_step(parameters, minus, forcing, dt_days, validate=False)
        # Rows are output-state components; columns are perturbed input states.
        jacobian[:, :, column] = (high - low) / (2.0 * delta[:, None])
    return jacobian


@dataclass(frozen=True, slots=True)
class HarvestResetRule:
    """Pre-defined harvest/cut reset rule.

    A reset occurs at an explicit manager cut date OR after ``persistence_days``
    consecutive days with a valid LAI innovation at or below
    ``-negative_innovation_min``.  Cloud/anomaly alone is never sufficient:
    a single negative outlier fails the persistence requirement.
    """

    negative_innovation_min: float = 1.0
    persistence_days: int = 2
    manager_cut: BoolArray | None = None
    reset_lai_variance: float = 1e-4

    def __post_init__(self) -> None:
        if not np.isfinite(self.negative_innovation_min) or self.negative_innovation_min <= 0:
            raise ValueError("negative_innovation_min must be finite and > 0")
        if self.persistence_days < 1:
            raise ValueError("persistence_days must be >= 1")
        if not np.isfinite(self.reset_lai_variance) or self.reset_lai_variance < 0:
            raise ValueError("reset_lai_variance must be finite and >= 0")
        if self.manager_cut is not None:
            cut = _bool_array(self.manager_cut, "manager_cut")
            if cut.ndim not in (1, 2):
                raise ValueError("manager_cut must be 1-D (T,) or 2-D (P, T)")


def harvest_reset_mask(
    innovations_lai: ArrayLike,
    *,
    manager_cut: ArrayLike | None = None,
    negative_innovation_min: float = 1.0,
    persistence_days: int = 2,
) -> BoolArray:
    """Return the pre-defined harvest reset mask from LAI innovations.

    ``innovations_lai`` is (..., T) with NaN where LAI is not observed.  A
    NaN breaks the persistence run.  ``manager_cut`` is (T,) or (..., T) and
    forces a reset at those times.  The function is the single source of truth
    used by :func:`assimilate_batch`; it is deliberately independent of cloud
    or anomaly flags.
    """
    values = np.asarray(innovations_lai, dtype=np.float64)
    if values.ndim == 0 or values.shape[-1] == 0:
        raise ValueError("innovations_lai must have a non-empty time axis")
    if not np.all(np.isfinite(values) | np.isnan(values)):
        raise ValueError("innovations_lai must be finite or NaN")
    squeeze = values.ndim == 1
    if squeeze:
        values = values[None, :]
    valid = np.isfinite(values)
    negative = valid & (values <= -float(negative_innovation_min))
    counts = np.zeros(values.shape, dtype=np.int64)
    running = np.zeros(values.shape[:-1], dtype=np.int64)
    for time_index in range(values.shape[-1]):
        running = np.where(negative[..., time_index], running + 1, 0)
        counts[..., time_index] = running
    mask = counts >= int(persistence_days)
    if manager_cut is not None:
        cut = _bool_array(manager_cut, "manager_cut")
        if cut.ndim == 1:
            cut = np.broadcast_to(cut, values.shape)
        elif cut.ndim == 2:
            if cut.shape != values.shape:
                raise ValueError("manager_cut must have the same shape as innovations_lai (or be 1-D)")
        else:
            raise ValueError("manager_cut must be 1-D or 2-D")
        mask = mask | cut
    return mask[0] if squeeze else mask


@dataclass(frozen=True, slots=True)
class BatchSmootherResult:
    filtered_state: FloatArray  # (P, T+1, 3)
    filtered_covariance: FloatArray  # (P, T+1, 3, 3)
    predicted_state: FloatArray  # (P, T+1, 3)
    predicted_covariance: FloatArray  # (P, T+1, 3, 3)
    smoothed_state: FloatArray  # (P, T+1, 3); last entry is the final filtered state
    smoothed_covariance: FloatArray  # (P, T+1, 3, 3)
    innovations: FloatArray  # (P, T, 2), NaN where invalid
    innovation_covariance: FloatArray  # (P, T, 2, 2), NaNs outside the valid block
    innovation_log_det: FloatArray  # (P, T), NaN where undefined/singular
    observed: BoolArray  # (P, T, 2)
    reset_mask: BoolArray  # (P, T)
    diagnostics: dict[str, Any]


def _run_assimilation_batch(
    observations: FloatArray,
    forcings: FloatArray,
    initial_states: FloatArray,
    initial_covariances: FloatArray,
    process_covariance: FloatArray,
    observation_covariance: FloatArray,
    parameters: ProcessParameters,
    *,
    dt_days: float,
    chunk_pixels: int | None,
    reset_mask: BoolArray | None,
    reset_lai_variance: float,
    state_bounds: FloatArray | None,
    finite_difference_step: float,
) -> BatchSmootherResult:
    n_pixels, n_times, n_obs = observations.shape
    if n_obs != 2:
        raise ValueError("this implementation assumes two observation channels [LAI, Cw]")
    if forcings.shape[0] != n_times:
        raise ValueError("forcings must have the same time length as observations")

    q = _broadcast_covariance(
        process_covariance, n_pixels=n_pixels, n_times=1, n_dim=3, name="process_covariance", time_dependent=False
    )
    p0 = _broadcast_covariance(
        initial_covariances, n_pixels=n_pixels, n_times=1, n_dim=3, name="initial_covariances", time_dependent=False
    )
    r = _broadcast_covariance(
        observation_covariance,
        n_pixels=n_pixels,
        n_times=n_times,
        n_dim=2,
        name="observation_covariance",
        time_dependent=True,
    )

    xf = np.empty((n_pixels, n_times + 1, 3), dtype=np.float64)
    pf = np.empty((n_pixels, n_times + 1, 3, 3), dtype=np.float64)
    xp = np.empty((n_pixels, n_times + 1, 3), dtype=np.float64)
    pp = np.empty((n_pixels, n_times + 1, 3, 3), dtype=np.float64)
    innovations = np.full((n_pixels, n_times, 2), np.nan, dtype=np.float64)
    innovation_cov = np.full((n_pixels, n_times, 2, 2), np.nan, dtype=np.float64)
    log_det = np.full((n_pixels, n_times), np.nan, dtype=np.float64)
    observed = np.zeros((n_pixels, n_times, 2), dtype=bool)
    reset_mask_out = np.zeros((n_pixels, n_times), dtype=bool) if reset_mask is None else reset_mask.copy()
    n_updates = 0
    n_no_observation_days = 0
    n_partial_days = 0
    n_clipped = 0
    n_zero_variance = 0

    xf[:, 0] = initial_states
    pf[:, 0] = p0
    xp[:, 0] = initial_states
    pp[:, 0] = p0

    chunk = n_pixels if chunk_pixels is None else max(1, int(chunk_pixels))
    pixel_ranges = [(start, min(n_pixels, start + chunk)) for start in range(0, n_pixels, chunk)]

    for start, stop in pixel_ranges:
        sl = slice(start, stop)
        p_count = stop - start
        xf_c = xf[sl]
        pf_c = pf[sl]
        xp_c = xp[sl]
        pp_c = pp[sl]
        innov_c = innovations[sl]
        cov_c = innovation_cov[sl]
        logdet_c = log_det[sl]
        observed_c = observed[sl]
        reset_c = reset_mask_out[sl]

        for time_index in range(n_times):
            u = forcings[time_index]
            # Predict every pixel in the chunk with the vectorized process.
            xp_c[:, time_index + 1] = vectorized_process_step(
                parameters, xf_c[:, time_index], u, dt_days, validate=True
            )
            f_jac = _batched_transition_jacobian(
                parameters, xf_c[:, time_index], u, dt_days, finite_difference_step
            )
            pp_c[:, time_index + 1] = _stabilize(
                np.matmul(np.matmul(f_jac, pf_c[:, time_index]), np.swapaxes(f_jac, -1, -2))
                + q[sl]
            )
            xf_c[:, time_index + 1] = xp_c[:, time_index + 1]
            pf_c[:, time_index + 1] = pp_c[:, time_index + 1]

            valid = np.isfinite(observations[sl, time_index, :])
            observed_c[:, time_index, :] = valid
            any_valid = np.any(valid, axis=1)
            if not np.any(any_valid):
                n_no_observation_days += 1
                continue
            partial_pixels = np.any(valid, axis=1) & ~np.all(valid, axis=1)
            n_partial_days += int(np.count_nonzero(partial_pixels))

            # Apply a pre-defined reset to the predicted prior before the update.
            if np.any(reset_c[:, time_index]):
                reset_pixels = np.flatnonzero(reset_c[:, time_index])
                valid_lai = valid[reset_pixels, 0]
                new_lai = np.where(valid_lai, observations[sl, time_index, 0][reset_pixels], 0.0)
                xp_c[reset_pixels, time_index + 1, 0] = new_lai
                pf_c[reset_pixels, time_index + 1, 0, 0] = reset_lai_variance

            # Group pixels by their valid-channel pattern so each update is batched.
            for pattern in ((True, False), (False, True), (True, True)):
                pattern_array = np.asarray(pattern, dtype=bool)
                members = np.flatnonzero(np.all(valid == pattern_array, axis=1))
                if members.size == 0:
                    continue
                # m = number of VALID channels (1 for partial observations),
                # not len(pattern) (always 2). h_sub selects only valid rows
                # via the boolean mask, so its trailing axis is m.
                m = int(pattern_array.sum())
                h_sub = np.broadcast_to(
                    np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])[pattern_array, :], (members.size, m, 3)
                ).copy()
                # Use the boolean mask (pattern_array), not the tuple (pattern):
                # numpy treats a tuple index as multi-axis indexing, collapsing
                # both channel axes and producing the wrong (N, 2, 2) -> scalar shape.
                # r_sub must come from the OBSERVATION covariance r, not cov_c
                # (the innovation-covariance output, which is NaN before this update).
                r_sub = r[members, time_index][:, pattern_array][:, :, pattern_array]
                y_sub = observations[sl, time_index, :][members][:, pattern_array]
                predicted = np.einsum("pmi,pi->pm", h_sub, xp_c[members, time_index + 1])
                d = y_sub - predicted
                s_cov = _stabilize(
                    np.matmul(np.matmul(h_sub, pp_c[members, time_index + 1]), np.swapaxes(h_sub, -1, -2))
                    + r_sub
                )
                # Gain K = P H^T S^{-1}.  _solve_psd is a left solver (S X = rhs),
                # so pass (P H^T)^T = H P and transpose the result; the transposed
                # RHS would otherwise yield S^{-1} P H^T with invalid (m,3) shapes.
                gain = _solve_psd(
                    s_cov,
                    np.matmul(h_sub, pp_c[members, time_index + 1]),
                ).transpose(0, 2, 1)
                xf_c[members, time_index + 1] = xp_c[members, time_index + 1] + np.einsum(
                    "pim,pm->pi", gain, d
                )
                identity_gh = np.eye(3)[None, :, :] - np.matmul(gain, h_sub)
                pf_c[members, time_index + 1] = _stabilize(
                    np.matmul(
                        np.matmul(identity_gh, pp_c[members, time_index + 1]),
                        np.swapaxes(identity_gh, -1, -2),
                    )
                    + np.matmul(np.matmul(gain, r_sub), np.swapaxes(gain, -1, -2))
                )
                channel_indices = np.flatnonzero(pattern_array)
                # Use paired advanced indices with explicit broadcast shapes;
                # chained boolean indexing would update a temporary copy.
                innov_c[members[:, None], time_index, channel_indices[None, :]] = d
                block = cov_c[members, time_index]
                block[:, channel_indices[:, None], channel_indices[None, :]] = s_cov
                cov_c[members, time_index] = block
                signs, logabsdet = np.linalg.slogdet(s_cov)
                logdet_c[members, time_index] = np.where(signs > 0, logabsdet, np.nan)
                n_updates += int(members.size)
                n_zero_variance += int(np.count_nonzero(np.diagonal(r_sub, axis1=1, axis2=2) <= 0))

            # Clip the updated means to the physical domain after each update so
            # the next predict step's strict validation (S in [0,1]) passes.
            # The Kalman update can push S slightly outside [0,1] via the
            # LAI-Cw cross-covariance; clipping the mean is approximate (the
            # covariance is not transformed), documented as such.
            bounds_lower = np.array([0.0, 0.0, 0.0])
            bounds_upper = np.array([np.inf, np.inf, 1.0])
            if state_bounds is not None:
                bounds_lower = np.maximum(bounds_lower, state_bounds[:, 0])
                bounds_upper = np.minimum(bounds_upper, state_bounds[:, 1])
            xf_c[:, time_index + 1] = np.clip(
                xf_c[:, time_index + 1], bounds_lower[None, :], bounds_upper[None, :]
            )

    # RTS backward recursion (vectorized over pixels and chunk-local).
    xs = xf.copy()
    ps = pf.copy()
    for time_index in range(n_times - 1, -1, -1):
        u = forcings[time_index]
        f_jac = _batched_transition_jacobian(
            parameters, xf[:, time_index], u, dt_days, finite_difference_step
        )
        # RTS gain C = P_f F^T (P_p)^{-1}.  _solve_psd left-solves (P_p X = rhs),
        # so pass F P_f and transpose the result; the transposed RHS would
        # otherwise yield F P_f (P_p)^{-1} (wrong, F is not symmetric).
        gain = _solve_psd(
            pp[:, time_index + 1],
            np.matmul(f_jac, pf[:, time_index]),
        ).transpose(0, 2, 1)
        xs[:, time_index] = xf[:, time_index] + np.einsum(
            "pij,pj->pi", gain, xs[:, time_index + 1] - xp[:, time_index + 1]
        )
        ps[:, time_index] = _stabilize(
            pf[:, time_index]
            + np.matmul(
                np.matmul(gain, ps[:, time_index + 1] - pp[:, time_index + 1]),
                np.swapaxes(gain, -1, -2),
            )
        )

    if state_bounds is not None:
        lower = state_bounds[:, 0][None, :]
        upper = state_bounds[:, 1][None, :]
        xs = np.clip(xs, lower, upper)

    min_smoothed_eigenvalue = min(float(np.linalg.eigvalsh(ps[:, k]).min()) for k in range(n_times + 1))
    min_innovation_eigenvalue = 0.0
    for time_index in range(n_times):
        for pattern in ((True, False), (False, True), (True, True)):
            pattern_array = np.asarray(pattern, dtype=bool)
            members = np.flatnonzero(np.all(observed[:, time_index, :] == pattern_array, axis=1))
            if members.size == 0:
                continue
            block = innovation_cov[members, time_index][:, pattern][:, :, pattern]
            if block.size:
                min_innovation_eigenvalue = min(min_innovation_eigenvalue, float(np.linalg.eigvalsh(block).min()))

    diagnostics = {
        "n_pixels": int(n_pixels),
        "n_times": int(n_times),
        "n_observations": int(np.count_nonzero(observed)),
        "n_updates": int(n_updates),
        "n_no_observation_days": int(n_no_observation_days),
        "n_partial_observation_days": int(n_partial_days),
        "n_reset_days": int(np.count_nonzero(reset_mask_out)),
        "n_state_clips": int(n_clipped),
        "n_zero_variance_observations": int(n_zero_variance),
        "minimum_smoothed_covariance_eigenvalue": float(min_smoothed_eigenvalue),
        "minimum_innovation_covariance_eigenvalue": float(min_innovation_eigenvalue),
        "all_outputs_finite": bool(
            np.all(np.isfinite(xf))
            and np.all(np.isfinite(pf))
            and np.all(np.isfinite(xs))
            and np.all(np.isfinite(ps))
        ),
        "covariance_note": "Gaussian model covariance; PSD-stabilized, not empirically calibrated",
        "reset_note": "pre-defined manager cut or sustained negative LAI innovation; cloud/anomaly alone never resets",
    }
    return BatchSmootherResult(
        filtered_state=xf,
        filtered_covariance=pf,
        predicted_state=xp,
        predicted_covariance=pp,
        smoothed_state=xs,
        smoothed_covariance=ps,
        innovations=innovations,
        innovation_covariance=innovation_cov,
        innovation_log_det=log_det,
        observed=observed,
        reset_mask=reset_mask_out,
        diagnostics=diagnostics,
    )


def assimilate_batch(
    observations: ArrayLike,
    forcings: ArrayLike,
    initial_states: ArrayLike,
    initial_covariances: ArrayLike,
    process_covariance: ArrayLike,
    observation_covariance: ArrayLike,
    parameters: ProcessParameters,
    *,
    dt_days: float = 1.0,
    chunk_pixels: int | None = None,
    reset_rule: HarvestResetRule | None = None,
    state_bounds: ArrayLike | None = None,
    finite_difference_step: float = 1e-5,
) -> BatchSmootherResult:
    """Batched EKF + RTS smoother over a pixel dimension (loop over time).

    Inputs are broadcast as follows: observations (P, T, 2) or (T, 2);
    forcings (T, 4) or (T, 3); initial_states (P, 3) or (3,);
    initial_covariances (P, 3, 3) or (3, 3); process_covariance (3, 3) or
    (P, 3, 3); observation_covariance (2, 2), (P, 2, 2), (T, 2, 2) or
    (P, T, 2, 2).  NaN observation entries are missing channels/times.

    ``reset_rule`` applies the pre-defined harvest/cut rule.  The rule is
    detected in a first unreset pass from LAI innovations and explicit manager
    cuts, then the final pass applies ``reset_mask`` before the update.  A
    single negative outlier (e.g. cloud/anomaly) does not reset unless the
    persistence condition is met.

    ``state_bounds`` is a (3, 2) array.  Means are box-clipped after updates
    and after RTS; covariances are PSD-stabilized but not transformed, so the
    Gaussian approximation after clipping is approximate.
    """
    reset_mask: BoolArray | None = None
    reset_variance = 0.0
    observations_array = np.asarray(observations, dtype=np.float64)
    forcings_array = np.asarray(forcings, dtype=np.float64)
    if observations_array.ndim == 2:
        if observations_array.shape[1] != 2:
            raise ValueError("observations must have shape (P, T, 2) or (T, 2)")
        observations_array = observations_array[None, :, :]
    if observations_array.ndim != 3 or observations_array.shape[2] != 2:
        raise ValueError("observations must have shape (P, T, 2) or (T, 2)")
    if forcings_array.ndim == 1:
        forcings_array = forcings_array[None, :]
    if forcings_array.ndim != 2 or forcings_array.shape[1] not in (3, 4):
        raise ValueError("forcings must have shape (T, 3) or (T, 4)")
    n_pixels, n_times, _ = observations_array.shape
    if forcings_array.shape[0] != n_times:
        raise ValueError("observations and forcings must have equal time length")
    if np.isinf(observations_array).any():
        raise ValueError("observations may contain NaN for missing values, not infinity")
    if not np.all(np.isfinite(forcings_array)):
        raise ValueError("forcings must be finite")
    if n_times == 0 or n_pixels == 0:
        raise ValueError("at least one time step and one pixel are required")
    if not np.isfinite(dt_days) or dt_days <= 0:
        raise ValueError("dt_days must be finite and > 0")
    if not np.isfinite(finite_difference_step) or finite_difference_step <= 0:
        raise ValueError("finite_difference_step must be finite and > 0")
    if chunk_pixels is not None and (isinstance(chunk_pixels, (bool, np.bool_)) or int(chunk_pixels) != chunk_pixels or int(chunk_pixels) < 1):
        raise ValueError("chunk_pixels must be a positive integer or None")

    initial_states_array = _as_state_matrix(initial_states, n_pixels, "initial_states")
    p0 = _broadcast_covariance(
        initial_covariances, n_pixels=n_pixels, n_times=1, n_dim=3, name="initial_covariances", time_dependent=False
    )
    q = _broadcast_covariance(
        process_covariance, n_pixels=n_pixels, n_times=1, n_dim=3, name="process_covariance", time_dependent=False
    )
    r = _broadcast_covariance(
        observation_covariance,
        n_pixels=n_pixels,
        n_times=n_times,
        n_dim=2,
        name="observation_covariance",
        time_dependent=True,
    )
    if np.any(initial_states_array[:, 0] < 0) or np.any(initial_states_array[:, 1] < 0):
        raise ValueError("initial state must satisfy LAI>=0 and Cw>=0")
    if np.any(initial_states_array[:, 2] < 0) or np.any(initial_states_array[:, 2] > 1):
        raise ValueError("initial state must satisfy S in [0, 1]")

    bounds_array = None
    if state_bounds is not None:
        bounds_array = np.asarray(state_bounds, dtype=np.float64)
        if (bounds_array.shape != (3, 2) or not np.all(np.isfinite(bounds_array))
                or np.any(bounds_array[:, 0] > bounds_array[:, 1])):
            raise ValueError("state_bounds must be a finite (3, 2) array with lower <= upper")
        if np.any(initial_states_array < bounds_array[:, 0]) or np.any(initial_states_array > bounds_array[:, 1]):
            raise ValueError("initial_states must lie within state_bounds")

    reset_mask: BoolArray | None = None
    reset_variance = 0.0
    if reset_rule is not None:
        manager = reset_rule.manager_cut
        if manager is None:
            manager_array = np.zeros((n_pixels, n_times), dtype=bool)
        else:
            manager_array = _bool_array(manager, "manager_cut")
            if manager_array.ndim == 1:
                manager_array = np.broadcast_to(manager_array, (n_pixels, n_times)).copy()
            elif manager_array.shape != (n_pixels, n_times):
                raise ValueError("manager_cut must be (T,) or (P, T)")
        reset_variance = float(reset_rule.reset_lai_variance)
        # Pass 1: unreset innovations, to apply the single documented rule.
        pass1 = _run_assimilation_batch(
            observations_array,
            forcings_array,
            initial_states_array,
            p0,
            q,
            r,
            parameters,
            dt_days=dt_days,
            chunk_pixels=chunk_pixels,
            reset_mask=None,
            reset_lai_variance=reset_variance,
            state_bounds=bounds_array,
            finite_difference_step=finite_difference_step,
        )
        reset_mask = harvest_reset_mask(
            pass1.innovations[:, :, 0],
            manager_cut=manager_array,
            negative_innovation_min=reset_rule.negative_innovation_min,
            persistence_days=reset_rule.persistence_days,
        )

    final = _run_assimilation_batch(
            observations_array,
            forcings_array,
            initial_states_array,
            p0,
            q,
            r,
            parameters,
            dt_days=dt_days,
            chunk_pixels=chunk_pixels,
            reset_mask=reset_mask,
            reset_lai_variance=reset_variance,
            state_bounds=bounds_array,
            finite_difference_step=finite_difference_step,
        )

    if reset_mask is not None:
        final = BatchSmootherResult(
            filtered_state=final.filtered_state,
            filtered_covariance=final.filtered_covariance,
            predicted_state=final.predicted_state,
            predicted_covariance=final.predicted_covariance,
            smoothed_state=final.smoothed_state,
            smoothed_covariance=final.smoothed_covariance,
            innovations=final.innovations,
            innovation_covariance=final.innovation_covariance,
            innovation_log_det=final.innovation_log_det,
            observed=final.observed,
            reset_mask=reset_mask,
            diagnostics={**final.diagnostics, "n_reset_days": int(np.count_nonzero(reset_mask))},
        )
    return final


# ---------------------------------------------------------------------------
# 4. Parameter fitting on train/validation only
# ---------------------------------------------------------------------------

def _parameter_vector(
    base: ProcessParameters, names: Sequence[str], values: Sequence[float]
) -> ProcessParameters:
    overrides = {name: float(value) for name, value in zip(names, values)}
    unknown = set(overrides) - set(base.__dataclass_fields__)  # type: ignore[attr-defined]
    if unknown:
        raise ValueError(f"unknown ProcessParameters fields: {sorted(unknown)}")
    return replace(base, **overrides)


def _innovation_nll(
    observations: FloatArray,
    forcings: FloatArray,
    initial_states: FloatArray,
    initial_covariances: FloatArray,
    process_covariance: FloatArray,
    observation_covariance: FloatArray,
    parameters: ProcessParameters,
    *,
    dt_days: float,
    chunk_pixels: int | None,
    finite_difference_step: float,
    jitter: float = 1e-12,
) -> tuple[float, int, int]:
    """Negative log-likelihood of filtered innovations on the supplied window."""
    result = assimilate_batch(
        observations,
        forcings,
        initial_states,
        initial_covariances,
        process_covariance,
        observation_covariance,
        parameters,
        dt_days=dt_days,
        chunk_pixels=chunk_pixels,
        reset_rule=None,
        finite_difference_step=finite_difference_step,
    )
    total = 0.0
    count = 0
    n_jittered = 0
    for time_index in range(result.innovations.shape[1]):
        for pattern in ((True, False), (False, True), (True, True)):
            pattern_array = np.asarray(pattern, dtype=bool)
            members = np.flatnonzero(np.all(result.observed[:, time_index, :] == pattern_array, axis=1))
            if members.size == 0:
                continue
            m = int(pattern_array.sum())
            d = result.innovations[members, time_index, :][:, pattern]
            s_cov = result.innovation_covariance[members, time_index][:, pattern][:, :, pattern]
            scale = np.maximum(
                np.max(np.abs(np.diagonal(s_cov, axis1=1, axis2=2)), axis=1), 1.0
            )
            s_jittered = s_cov + jitter * scale[:, None, None] * np.eye(m)[None, :, :]
            try:
                solved = np.linalg.solve(s_jittered, d[..., None])[..., 0]
            except np.linalg.LinAlgError:
                solved = np.linalg.pinv(s_jittered, hermitian=True) @ d[..., None]
                n_jittered += int(members.size)
            quad = np.einsum("ij,ij->i", d, solved)
            signs, logabsdet = np.linalg.slogdet(s_jittered)
            total += float(
                0.5 * np.sum(quad + np.where(signs > 0, logabsdet, 0.0) + m * np.log(2.0 * np.pi))
            )
            count += int(members.size)
    return float(total), int(count), int(n_jittered)


def fit_process_parameters(
    observations: ArrayLike,
    forcings: ArrayLike,
    observation_covariance: ArrayLike,
    *,
    initial_state: ArrayLike,
    initial_covariance: ArrayLike,
    process_covariance: ArrayLike,
    base_parameters: ProcessParameters,
    parameter_names: Sequence[str],
    bounds: Mapping[str, tuple[float, float]] | Sequence[tuple[float, float]],
    fit_slice: slice = slice(None),
    locked_test_slice: slice | None = None,
    splits: ArrayLike | None = None,
    pixel_indices: Sequence[int] | None = None,
    maxiter: int = 60,
    finite_difference_step: float = 1e-5,
    max_condition_number: float = 1e8,
    jitter: float = 1e-12,
    chunk_pixels: int | None = None,
    sensitivity_step: float = 1e-4,
) -> "ParameterFitResult":
    """Fit static process parameters by filtered innovation likelihood.

    Only the time window ``fit_slice`` is passed to the filter, so a locked
    test slice is never assimilated.  If ``splits`` is supplied, every entry in
    the fit window must be ``"train"`` or ``"validation"``; any test label in
    that window raises.  The optimizer uses L-BFGS-B with numerical gradients.
    Rank/conditioning are assessed from the sensitivity of the smoothed
    [LAI, Cw] trajectory to the parameters.  If the fit is rank-deficient or
    ill-conditioned, the documented prior (``base_parameters``) is returned as
    the used parameters and the status says so.
    """
    from scipy.optimize import minimize

    names = tuple(parameter_names)
    if not names:
        raise ValueError("parameter_names must contain at least one parameter")
    unknown = set(names) - set(base_parameters.__dataclass_fields__)  # type: ignore[attr-defined]
    if unknown:
        raise ValueError(f"unknown ProcessParameters fields: {sorted(unknown)}")
    if isinstance(bounds, Mapping):
        bounds_map = {name: tuple(float(v) for v in bounds[name]) for name in names}
    else:
        if len(bounds) != len(names):
            raise ValueError("bounds sequence must match parameter_names")
        bounds_map = {name: (float(lo), float(hi)) for name, (lo, hi) in zip(names, bounds)}
    for name in names:
        lo, hi = bounds_map[name]
        if not (np.isfinite(lo) and np.isfinite(hi) and lo < hi):
            raise ValueError(f"bounds for {name} must be finite with lo < hi")

    obs = np.asarray(observations, dtype=np.float64)
    forc = np.asarray(forcings, dtype=np.float64)
    obs_cov = np.asarray(observation_covariance, dtype=np.float64)
    if obs.ndim == 2:
        obs = obs[None, :, :]
    if obs.ndim != 3 or obs.shape[2] != 2:
        raise ValueError("observations must have shape (P, T, 2) or (T, 2)")
    if forc.ndim == 1:
        forc = forc[None, :]
    if forc.ndim != 2 or forc.shape[1] not in (3, 4):
        raise ValueError("forcings must have shape (T, 3) or (T, 4)")
    n_pixels, n_times, _ = obs.shape
    if forc.shape[0] != n_times:
        raise ValueError("observations and forcings must have equal time length")
    if pixel_indices is None:
        pixel_indices = np.arange(n_pixels)
    pixel_indices = np.asarray(pixel_indices, dtype=np.int64)
    if np.any(pixel_indices < 0) or np.any(pixel_indices >= n_pixels):
        raise ValueError("pixel_indices out of range")
    fit_obs = obs[pixel_indices][:, fit_slice, :]
    fit_forc = forc[fit_slice, :]
    if fit_obs.shape[1] == 0:
        raise ValueError("fit_slice selects no time steps")
    fit_forc = np.broadcast_to(fit_forc, (fit_obs.shape[1], forc.shape[1])).copy()

    locked_steps = 0
    if locked_test_slice is not None:
        fit_start, fit_stop = fit_slice.start or 0, fit_slice.stop if fit_slice.stop is not None else n_times
        test_start, test_stop = (
            locked_test_slice.start or 0,
            locked_test_slice.stop if locked_test_slice.stop is not None else n_times,
        )
        if fit_start < test_stop and test_start < fit_stop:
            raise ValueError("fit_slice and locked_test_slice must not overlap")
        locked_steps = int(max(0, test_stop - test_start))
    if splits is not None:
        split_array = np.asarray(splits)
        if split_array.ndim == 1:
            split_array = np.broadcast_to(split_array, (n_pixels, n_times))
        elif split_array.shape != (n_pixels, n_times):
            raise ValueError("splits must be (T,) or (P, T)")
        fit_splits = split_array[np.ix_(pixel_indices, np.arange(*fit_slice.indices(n_times)))]
        labels = np.unique(fit_splits)
        bad = sorted(set(labels.tolist()) - {"train", "validation"})
        if bad:
            raise ValueError(f"fit window contains non-train/validation splits: {bad}")
        locked_steps += int(np.count_nonzero(np.isin(split_array, ["test", "locked_test"])))

    # Broadcast the observation covariance to the full array, then slice.
    if obs_cov.ndim == 2:
        r_full = np.broadcast_to(obs_cov, (n_pixels, n_times, 2, 2)).copy()
    elif obs_cov.ndim == 3:
        if obs_cov.shape[0] == n_times and obs_cov.shape[0] != n_pixels:
            r_full = np.broadcast_to(obs_cov[None, :, :, :], (n_pixels, n_times, 2, 2)).copy()
        elif obs_cov.shape[0] == n_pixels and obs_cov.shape[0] != n_times:
            r_full = np.broadcast_to(obs_cov[:, None, :, :], (n_pixels, n_times, 2, 2)).copy()
        else:
            raise ValueError("observation_covariance 3-D shape is ambiguous; pass (P, T, 2, 2)")
    elif obs_cov.ndim == 4:
        if obs_cov.shape != (n_pixels, n_times, 2, 2):
            raise ValueError("observation_covariance must have shape (P, T, 2, 2)")
        r_full = obs_cov.copy()
    else:
        raise ValueError("observation_covariance must be 2-D, 3-D or 4-D")
    r_fit = r_full[pixel_indices][:, fit_slice, :, :]

    initial_states = np.asarray(initial_state, dtype=np.float64)
    if initial_states.ndim == 1:
        initial_states = np.broadcast_to(initial_states, (n_pixels, 3)).copy()
    elif initial_states.shape != (n_pixels, 3):
        raise ValueError("initial_state must have shape (P, 3) or (3,)")
    fit_initial_states = initial_states[pixel_indices]
    p0_full = _broadcast_covariance(
        initial_covariance, n_pixels=n_pixels, n_times=1, n_dim=3, name="initial_covariances", time_dependent=False
    )
    q_full = _broadcast_covariance(
        process_covariance, n_pixels=n_pixels, n_times=1, n_dim=3, name="process_covariance", time_dependent=False
    )
    p0 = p0_full[pixel_indices]
    q = q_full[pixel_indices]
    lower = np.array([bounds_map[name][0] for name in names], dtype=np.float64)
    upper = np.array([bounds_map[name][1] for name in names], dtype=np.float64)
    initial = np.clip(
        np.array([float(getattr(base_parameters, name)) for name in names], dtype=np.float64),
        lower,
        upper,
    )

    def objective(vector: np.ndarray) -> float:
        params = _parameter_vector(base_parameters, names, vector)
        value, _, _ = _innovation_nll(
            fit_obs,
            fit_forc,
            fit_initial_states,
            p0,
            q,
            r_fit,
            params,
            dt_days=1.0,
            chunk_pixels=chunk_pixels,
            finite_difference_step=finite_difference_step,
            jitter=jitter,
        )
        return value if np.isfinite(value) else 1e300

    result = minimize(
        objective,
        initial,
        method="L-BFGS-B",
        bounds=list(zip(lower, upper)),
        options={"maxiter": int(maxiter), "ftol": 1e-10, "gtol": 1e-8, "maxls": 50},
    )
    fitted_vector = np.asarray(result.x, dtype=np.float64)
    fitted_params = _parameter_vector(base_parameters, names, fitted_vector)
    fitted_nll, count, n_jittered = _innovation_nll(
        fit_obs,
        fit_forc,
        fit_initial_states,
        p0,
        q,
        r_fit,
        fitted_params,
        dt_days=1.0,
        chunk_pixels=chunk_pixels,
        finite_difference_step=finite_difference_step,
        jitter=jitter,
    )

    def trajectory(parameters: ProcessParameters) -> FloatArray:
        run = assimilate_batch(
            fit_obs,
            fit_forc,
            fit_initial_states,
            p0,
            q,
            r_fit,
            parameters,
            dt_days=1.0,
            chunk_pixels=chunk_pixels,
            reset_rule=None,
            finite_difference_step=finite_difference_step,
        )
        return run.smoothed_state[:, : fit_obs.shape[1], :2].reshape(-1)

    sensitivity = np.empty((trajectory(fitted_params).size, len(names)), dtype=np.float64)
    for index in range(len(names)):
        step = sensitivity_step * max(1.0, abs(fitted_vector[index]))
        plus = fitted_vector.copy()
        minus = fitted_vector.copy()
        plus[index] = min(upper[index], plus[index] + step)
        minus[index] = max(lower[index], minus[index] - step)
        actual = plus[index] - minus[index]
        if actual <= 0:
            sensitivity[:, index] = 0.0
            continue
        sensitivity[:, index] = (
            trajectory(_parameter_vector(base_parameters, names, plus))
            - trajectory(_parameter_vector(base_parameters, names, minus))
        ) / actual
    scales = np.array([bounds_map[name][1] - bounds_map[name][0] for name in names], dtype=np.float64)
    report = identifiability_report(sensitivity, parameter_scales=scales, relative_tolerance=1e-8)
    singular = np.asarray(report["singular_values"], dtype=np.float64)
    rank = int(report["rank"])
    condition = (
        float(singular[0] / singular[-1])
        if singular.size and singular[-1] > 0 and np.isfinite(singular[-1])
        else None
    )
    if condition is not None and not np.isfinite(condition):
        condition = None
    full_rank = rank == len(names)
    conditioned = condition is not None and condition <= max_condition_number

    identifiable_combinations: list[dict[str, Any]] = []
    if singular.size:
        _, s, vt = np.linalg.svd(sensitivity * scales[None, :], full_matrices=False)
        for combination_index in range(min(rank, vt.shape[0])):
            weights = vt[combination_index]
            norm = float(np.linalg.norm(weights))
            if norm > 0:
                weights = weights / norm
            identifiable_combinations.append({
                "combination": int(combination_index + 1),
                "singular_value": float(s[combination_index]),
                "weights": {name: float(weight) for name, weight in zip(names, weights)},
            })
    unidentifiable = len(names) - rank

    if not np.isfinite(fitted_nll) or not bool(result.success):
        status = "optimization_failed_prior_fallback"
        used_params = base_parameters
        fallback_reason = f"optimizer did not converge successfully: {result.message}"
    elif not full_rank or not conditioned:
        status = "rank_deficient_prior_fallback" if not full_rank else "ill_conditioned_prior_fallback"
        used_params = base_parameters
        fallback_reason = (
            f"rank {rank}/{len(names)} and condition number "
            f"{'undefined' if condition is None else f'{condition:.3g}'}; documented prior used instead"
        )
    else:
        status = "fitted"
        used_params = fitted_params
        fallback_reason = None

    used_values = np.array([float(getattr(used_params, name)) for name in names], dtype=np.float64)
    return ParameterFitResult(
        status=status,
        used_parameters=used_values,
        fitted_parameters=fitted_vector,
        prior_parameters=initial,
        parameter_names=names,
        nll=fitted_nll,
        n_observations=count,
        n_function_evals=int(result.nfev),
        n_iterations=int(result.nit),
        optimizer_success=bool(result.success),
        optimizer_message=str(result.message),
        rank=rank,
        n_parameters=len(names),
        condition_number=condition,
        singular_values=singular,
        identifiable_combinations=identifiable_combinations,
        n_unidentifiable_directions=int(unidentifiable),
        fallback_reason=fallback_reason,
        locked_test_steps_excluded=int(locked_steps),
        fit_slice=(fit_slice.start, fit_slice.stop),
        locked_test_slice=None if locked_test_slice is None else (locked_test_slice.start, locked_test_slice.stop),
        n_fit_pixels=int(len(pixel_indices)),
        n_fit_time_steps=int(fit_obs.shape[1]),
        n_jittered_innovations=int(n_jittered),
        fit_window_splits=("train", "validation"),
        evidence_level=EVIDENCE_SYNTHETIC_PROCESS,
        used_prior_fallback=status != "fitted",
    )


@dataclass(frozen=True, slots=True)
class ParameterFitResult:
    status: str
    used_parameters: FloatArray
    fitted_parameters: FloatArray
    prior_parameters: FloatArray
    parameter_names: tuple[str, ...]
    nll: float
    n_observations: int
    n_function_evals: int
    n_iterations: int
    optimizer_success: bool
    optimizer_message: str
    rank: int
    n_parameters: int
    condition_number: float | None
    singular_values: FloatArray
    identifiable_combinations: list[dict[str, Any]]
    n_unidentifiable_directions: int
    fallback_reason: str | None
    locked_test_steps_excluded: int
    fit_slice: tuple[int | None, int | None]
    locked_test_slice: tuple[int | None, int | None] | None
    n_fit_pixels: int
    n_fit_time_steps: int
    n_jittered_innovations: int
    fit_window_splits: tuple[str, ...]
    evidence_level: str
    used_prior_fallback: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "used_prior_fallback": self.used_prior_fallback,
            "fallback_reason": self.fallback_reason,
            "parameter_names": list(self.parameter_names),
            "prior_parameters": {
                name: float(value) for name, value in zip(self.parameter_names, self.prior_parameters)
            },
            "fitted_parameters": {
                name: float(value) for name, value in zip(self.parameter_names, self.fitted_parameters)
            },
            "used_parameters": {
                name: float(value) for name, value in zip(self.parameter_names, self.used_parameters)
            },
            "nll": float(self.nll),
            "n_observations": int(self.n_observations),
            "n_function_evals": int(self.n_function_evals),
            "n_iterations": int(self.n_iterations),
            "optimizer_success": bool(self.optimizer_success),
            "optimizer_message": self.optimizer_message,
            "rank": int(self.rank),
            "n_parameters": int(self.n_parameters),
            "condition_number": self.condition_number,
            "singular_values": [float(v) for v in self.singular_values],
            "identifiable_combinations": self.identifiable_combinations,
            "n_unidentifiable_directions": int(self.n_unidentifiable_directions),
            "locked_test_steps_excluded": int(self.locked_test_steps_excluded),
            "fit_slice": list(self.fit_slice),
            "locked_test_slice": None if self.locked_test_slice is None else list(self.locked_test_slice),
            "n_fit_pixels": int(self.n_fit_pixels),
            "n_fit_time_steps": int(self.n_fit_time_steps),
            "n_jittered_innovations": int(self.n_jittered_innovations),
            "fit_window_splits": list(self.fit_window_splits),
            "evidence_level": self.evidence_level,
        }


# ---------------------------------------------------------------------------
# 5. Site/date-aware bootstrap and H2 evaluation
# ---------------------------------------------------------------------------

def two_way_block_bootstrap_delta_rmse(
    squared_errors_single: ArrayLike,
    squared_errors_smoothed: ArrayLike,
    *,
    valid: ArrayLike,
    site_ids: ArrayLike,
    n_boot: int = 1000,
    block_length: int = 7,
    seed: int = 42,
) -> dict[str, Any]:
    """Bootstrap the delta RMSE (single-date minus smoothed) by site and date block.

    Site clusters are resampled with replacement; within each selected site a
    contiguous block of up to ``block_length`` valid dates is sampled.  The
    reported interval is a descriptive percentile interval, not a finite-sample
    guarantee for a broader population.
    """
    single = np.asarray(squared_errors_single, dtype=np.float64)
    smoothed = np.asarray(squared_errors_smoothed, dtype=np.float64)
    mask = np.asarray(valid, dtype=bool)
    sites = np.asarray(site_ids)
    if single.shape != smoothed.shape or single.shape != mask.shape or single.shape != sites.shape:
        raise ValueError("inputs must have the same shape")
    if single.ndim != 1:
        raise ValueError("inputs must be one-dimensional")
    if not np.all(np.isfinite(single[mask])) or not np.all(np.isfinite(smoothed[mask])):
        raise ValueError("squared errors must be finite on valid samples")
    if n_boot < 1 or block_length < 1:
        raise ValueError("n_boot and block_length must be >= 1")
    per_site = {
        site: np.flatnonzero(mask & (sites == site)) for site in np.unique(sites)
    }
    per_site = {site: idx for site, idx in per_site.items() if idx.size}
    if not per_site:
        raise ValueError("no valid samples")
    rng = np.random.default_rng(seed)
    deltas = np.empty(n_boot, dtype=np.float64)
    site_list = list(per_site)
    for replicate in range(n_boot):
        chosen = rng.choice(len(site_list), size=len(site_list), replace=True)
        index_parts = []
        for chosen_index in chosen:
            indices = per_site[site_list[int(chosen_index)]]
            take = min(int(block_length), int(indices.size))
            start = int(rng.integers(0, indices.size - take + 1))
            index_parts.append(indices[start:start + take])
        indices = np.concatenate(index_parts)
        rmse_single = float(np.sqrt(np.mean(single[indices])))
        rmse_smoothed = float(np.sqrt(np.mean(smoothed[indices])))
        deltas[replicate] = rmse_single - rmse_smoothed
    return {
        "n_boot": int(n_boot),
        "block_length": int(block_length),
        "seed": int(seed),
        "n_valid_samples": int(np.count_nonzero(mask)),
        "n_sites": int(len(site_list)),
        "delta_rmse_mean": float(np.mean(deltas)),
        "delta_rmse_sd": float(np.std(deltas, ddof=1)) if n_boot > 1 else 0.0,
        "ci95_lower": float(np.percentile(deltas, 2.5)),
        "ci95_upper": float(np.percentile(deltas, 97.5)),
        "fraction_delta_negative": float(np.mean(deltas < 0)),
        "replicate_deltas": deltas.tolist(),
    }


def h2_evaluation(
    observations: ArrayLike,
    truth_lai: ArrayLike,
    filtered_lai: ArrayLike,
    smoothed_lai: ArrayLike,
    *,
    eval_slice: slice = slice(None),
    site_ids: ArrayLike | None = None,
    n_boot: int = 1000,
    block_length: int = 7,
    seed: int = 42,
) -> dict[str, Any]:
    """H2: smoothed vs single-date retrieval on identical valid samples.

    The single-date baseline is the observation itself.  The comparison uses
    only time steps in ``eval_slice`` and only samples with a valid LAI
    observation, so all three series share identical samples/splits.  A
    separate gap-only summary reports smoothed reconstruction where no LAI
    observation exists; it is not part of the delta RMSE.
    """
    obs = np.asarray(observations, dtype=np.float64)
    truth = np.asarray(truth_lai, dtype=np.float64)
    filtered = np.asarray(filtered_lai, dtype=np.float64)
    smoothed = np.asarray(smoothed_lai, dtype=np.float64)
    if obs.ndim == 2:
        obs = obs[None, :, :]
    if truth.ndim == 1:
        truth = truth[None, :]
    if filtered.ndim == 1:
        filtered = filtered[None, :]
    if smoothed.ndim == 1:
        smoothed = smoothed[None, :]
    if not (obs.shape == truth.shape == filtered.shape == smoothed.shape):
        raise ValueError("observations, truth, filtered and smoothed must have the same shape")
    if obs.ndim != 3 or obs.shape[2] != 2:
        raise ValueError("arrays must have shape (P, T, 2) or be broadcast to it")
    n_pixels, n_times, _ = obs.shape
    start, stop = eval_slice.start or 0, eval_slice.stop if eval_slice.stop is not None else n_times
    if start < 0 or stop > n_times or start >= stop:
        raise ValueError("eval_slice is invalid")
    if site_ids is None:
        site_ids = np.repeat(np.arange(n_pixels)[:, None], n_times, axis=1)
    site_array = np.asarray(site_ids)
    if site_array.ndim == 1:
        site_array = np.broadcast_to(site_array, (n_pixels, n_times))
    elif site_array.shape != (n_pixels, n_times):
        raise ValueError("site_ids must be (T,) or (P, T)")

    valid_lai = np.isfinite(obs[:, :, 0])
    common = valid_lai.copy()
    common[:, :start] = False
    common[:, stop:] = False
    if not np.any(common):
        raise ValueError("no valid LAI observations in the evaluation slice")

    truth_eval = truth[:, start:stop, 0]
    single = obs[:, start:stop, 0]
    filt = filtered[:, start:stop, 0]
    smooth = smoothed[:, start:stop, 0]
    valid_eval = common[:, start:stop]
    se_single = np.where(valid_eval, (single - truth_eval) ** 2, np.nan)
    se_filtered = np.where(valid_eval, (filt - truth_eval) ** 2, np.nan)
    se_smoothed = np.where(valid_eval, (smooth - truth_eval) ** 2, np.nan)
    flat_valid = valid_eval.reshape(-1)
    flat_single = se_single.reshape(-1)
    flat_filtered = se_filtered.reshape(-1)
    flat_smoothed = se_smoothed.reshape(-1)
    flat_sites = site_array[:, start:stop].reshape(-1)

    def rmse(values: FloatArray) -> float:
        return float(np.sqrt(np.mean(values[flat_valid])))

    delta = rmse(flat_single) - rmse(flat_smoothed)
    bootstrap = two_way_block_bootstrap_delta_rmse(
        flat_single,
        flat_smoothed,
        valid=flat_valid,
        site_ids=flat_sites,
        n_boot=n_boot,
        block_length=block_length,
        seed=seed,
    )
    ci_lower, ci_upper = bootstrap["ci95_lower"], bootstrap["ci95_upper"]
    # delta = RMSE(single) - RMSE(smoothed), so positive values favour the smoother.
    if ci_lower > 0:
        status = "supported_synthetic_twin"
    elif ci_upper < 0:
        status = "rejected_synthetic_twin"
    else:
        status = "inconclusive_synthetic_twin"

    gap_mask = np.zeros((n_pixels, n_times), dtype=bool)
    gap_mask[:, start:stop] = True
    gap_mask &= ~valid_lai
    gap_rmse = None
    if np.any(gap_mask[:, start:stop]):
        gap_values = gap_mask[:, start:stop]
        gap_truth = truth_eval[gap_values]
        gap_smooth = smooth[gap_values]
        gap_rmse = float(np.sqrt(np.mean((gap_smooth - gap_truth) ** 2)))

    return {
        "hypothesis": "H2",
        "comparison": "RTS smoothed LAI vs single-date retrieval on identical valid LAI samples",
        "evidence_level": EVIDENCE_SYNTHETIC_TWIN,
        "eval_slice": [start, stop],
        "n_pixels": int(n_pixels),
        "n_time_steps": int(stop - start),
        "n_valid_samples": int(np.count_nonzero(valid_eval)),
        "rmse_single_date_retrieval": rmse(flat_single),
        "rmse_filtered": rmse(flat_filtered),
        "rmse_smoothed": rmse(flat_smoothed),
        "delta_rmse_single_minus_smoothed": float(delta),
        "bootstrap": {key: value for key, value in bootstrap.items() if key != "replicate_deltas"},
        "status": status,
        "gap_only_smoothed_lai_rmse": gap_rmse,
        "gap_only_note": "days without a valid LAI observation; excluded from the delta RMSE",
        "interpretation": (
            "Positive delta (single minus smoothed) with a 95% interval above zero supports smoother benefit on this synthetic twin. "
            "A negative delta or an interval spanning zero is a negative/inconclusive result and must be reported as such."
        ),
    }


# ---------------------------------------------------------------------------
# 6. Chunk benchmark (wall time and peak RSS)
# ---------------------------------------------------------------------------

def _bench_worker(payload: dict[str, Any]) -> dict[str, Any]:
    import resource

    started = time.perf_counter()
    result = assimilate_batch(
        payload["observations"],
        payload["forcings"],
        payload["initial_states"],
        payload["initial_covariances"],
        payload["process_covariance"],
        payload["observation_covariance"],
        payload["parameters"],
        chunk_pixels=payload["chunk_pixels"],
        state_bounds=payload.get("state_bounds"),
    )
    elapsed = time.perf_counter() - started
    peak_rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return {
        "chunk_pixels": payload["chunk_pixels"],
        "elapsed_seconds": float(elapsed),
        "peak_rss_kb": peak_rss,
        "smoothed_sha256": _sha256_array(result.smoothed_state),
        "n_pixels": int(payload["observations"].shape[0]),
        "n_times": int(payload["observations"].shape[1]),
    }


def benchmark_chunk_sizes(
    observations: ArrayLike,
    forcings: ArrayLike,
    initial_states: ArrayLike,
    initial_covariances: ArrayLike,
    process_covariance: ArrayLike,
    observation_covariance: ArrayLike,
    parameters: ProcessParameters,
    chunk_sizes: Sequence[int | None],
    *,
    repeats: int = 1,
    isolated: bool = True,
    state_bounds: ArrayLike | None = None,
) -> list[dict[str, Any]]:
    """Benchmark chunk sizes on a synthetic grid.

    Each configuration is run in a fresh subprocess when ``isolated=True`` so
    ``ru_maxrss`` is a per-configuration high-water mark rather than a
    monotonic process maximum.  The smoothed-state checksum verifies that
    chunking does not change the result.
    """
    obs = np.asarray(observations, dtype=np.float64)
    forc = np.asarray(forcings, dtype=np.float64)
    if obs.ndim == 2:
        obs = obs[None, :, :]
    if obs.ndim != 3 or obs.shape[2] != 2:
        raise ValueError("observations must have shape (P, T, 2)")
    if forc.ndim == 1:
        forc = forc[None, :]
    n_pixels, n_times, _ = obs.shape
    if forc.shape[0] != n_times:
        raise ValueError("forcings and observations must have equal time length")
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    bounds_array = None if state_bounds is None else np.asarray(state_bounds, dtype=np.float64)

    payloads = []
    for chunk in chunk_sizes:
        chunk_value = None if chunk is None else int(chunk)
        if chunk_value is not None and chunk_value < 1:
            raise ValueError("chunk sizes must be positive or None")
        payloads.append({
            "observations": obs,
            "forcings": forc,
            "initial_states": np.broadcast_to(np.asarray(initial_states, dtype=np.float64), (n_pixels, 3)).copy(),
            "initial_covariances": np.broadcast_to(
                np.asarray(initial_covariances, dtype=np.float64), (n_pixels, 3, 3)
            ).copy(),
            "process_covariance": np.asarray(process_covariance, dtype=np.float64),
            "observation_covariance": np.asarray(observation_covariance, dtype=np.float64),
            "parameters": parameters,
            "chunk_pixels": chunk_value,
            "state_bounds": bounds_array,
        })

    rows: list[dict[str, Any]] = []
    if isolated:
        import multiprocessing as mp

        context = mp.get_context("spawn")
        with context.Pool(processes=len(payloads)) as pool:
            results = pool.map(_bench_worker, payloads)
        for result in results:
            row = dict(result)
            row["repeats"] = int(repeats)
            rows.append(row)
    else:
        for payload in payloads:
            best = None
            peak = 0
            checksum = None
            for _ in range(int(repeats)):
                started = time.perf_counter()
                result = assimilate_batch(
                    payload["observations"],
                    payload["forcings"],
                    payload["initial_states"],
                    payload["initial_covariances"],
                    payload["process_covariance"],
                    payload["observation_covariance"],
                    payload["parameters"],
                    chunk_pixels=payload["chunk_pixels"],
                    state_bounds=payload["state_bounds"],
                )
                elapsed = time.perf_counter() - started
                if best is None or elapsed < best:
                    best = elapsed
                peak = max(peak, _peak_rss_kb())
                checksum = _sha256_array(result.smoothed_state)
            rows.append({
                "chunk_pixels": payload["chunk_pixels"],
                "elapsed_seconds": float(best),
                "peak_rss_kb": int(peak),
                "smoothed_sha256": str(checksum),
                "n_pixels": int(n_pixels),
                "n_times": int(n_times),
                "repeats": int(repeats),
            })

    baseline = next((row["elapsed_seconds"] for row in rows if row["chunk_pixels"] is None), None)
    if baseline is None:
        baseline = min(row["elapsed_seconds"] for row in rows)
    for row in rows:
        row["relative_to_all_pixels"] = float(baseline / row["elapsed_seconds"]) if row["elapsed_seconds"] > 0 else None
    return rows


# ---------------------------------------------------------------------------
# 7. Run metadata
# ---------------------------------------------------------------------------

def write_run_metadata(
    path: Path,
    *,
    run_id: str,
    command: Sequence[str],
    config: F3Config,
    seed: int,
    runtime_seconds: float,
    peak_rss_kb: int,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        import prosail

        prosail_version = getattr(prosail, "__version__", "unknown")
    except Exception:
        prosail_version = "unavailable"
    import scipy

    metadata = {
        "experiment": "13_kalman_smoother",
        "run_id": run_id,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "command": list(command),
        "git_commit": git_commit(),
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "prosail": prosail_version,
        "environment": "micromamba geo",
        "seed": int(seed),
        "config_hash": config.hash(),
        "config": config.to_dict(),
        "runtime_seconds": float(runtime_seconds),
        "peak_rss_kb": int(peak_rss_kb),
        "evidence_level": config.evidence_level,
        "covariance_status": UNCALIBRATED_COVARIANCE,
        "extra": dict(extra or {}),
    }
    write_json(path, metadata)
    return metadata