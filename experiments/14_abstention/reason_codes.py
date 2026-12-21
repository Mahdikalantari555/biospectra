"""Independent, attributable abstention reason codes.

This module is deliberately pure: :func:`assess_reasons` maps one observation's
diagnostics plus an explicit threshold configuration to per-code booleans, a
final accept/reject decision, and a primary/secondary reason.  It does not fit
anything, read files, or use randomness.  Threshold provenance lives with the
calibrated configuration, never inside the decision logic.

Reason codes (each is independently attributable; multiple may be true)::

    scl_cloud_shadow_water   SCL class in a pre-registered cloud/shadow/water set
    fmask_cloud_shadow_water Fmask class in a pre-registered cloud/shadow/water set
    ood_knn                  kNN distance to the training/validation domain
    ood_mahalanobis          Mahalanobis distance to the training/validation domain
    innovation               innovation magnitude or normalized innovation
    bare_soil_low_lai        explicit bare-soil indicator or LAI at/below a ceiling
    ensemble_spread_high     UNCALIBRATED diagnostic, disabled by default
    missing_diagnostic       a required diagnostic for an enabled code is absent

Semantics
---------
* For ``ood_knn``, ``ood_mahalanobis`` and ``innovation``, larger is farther
  from the domain / more anomalous, so the reason is ``value > threshold``.
* For ``bare_soil_low_lai``, the rule is ``lai <= threshold`` (low LAI is the
  reason).  An explicit boolean ``bare_soil`` diagnostic overrides LAI when it
  is present.
* ``ensemble_spread`` is carried through as an uncalibrated diagnostic.  The
  optional ``ensemble_spread_high`` code is disabled by default
  (``spread_max=None``) and is never used by the calibrated synthetic rule.
  Enabling it requires an explicit, documented threshold and is not a
  calibrated uncertainty statement.
* Missing or non-finite diagnostics fail closed: any enabled code whose input
  is missing/invalid makes the observation rejected with
  ``missing_diagnostic``.  Disabled codes do not require their input.

The SCL/Fmask class sets are quality masks, not fitted thresholds.  They are
configurable because Sentinel-2 SCL and Fmask class semantics/version differ;
the calibration output records which sets were used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping
import math

import numpy as np
from numpy.typing import NDArray

# Sentinel-2 SCL: 0 no data, 1 saturated/defective, 2 dark area, 3 cloud
# shadow, 4 vegetation, 5 bare soil, 6 water, 7 unclassified, 8 medium cloud
# probability, 9 high cloud probability, 10 thin cirrus, 11 snow/ice.
# Everything except vegetation (4) and bare soil (5) is treated as a
# cloud/shadow/water/quality mask by default.  This is a configurable,
# pre-registered mask, not a fitted threshold.
DEFAULT_SCL_CLOUD_CLASSES: frozenset[int] = frozenset(
    {0, 1, 2, 3, 6, 7, 8, 9, 10, 11}
)

# Fmask class values are version-dependent.  The default set is cloud shadow
# (2), cloud (3) and cirrus (4) for Fmask 4.x-style outputs.  Snow/ice (5) is
# intentionally not a cloud/shadow/water class; users with another Fmask
# version must supply the corresponding set and provenance.
DEFAULT_FMASK_CLOUD_CLASSES: frozenset[int] = frozenset({2, 3, 4})

# Stable priority used only to choose a single primary label.  All true codes
# remain present in ``reasons`` / ``per_code``; nothing is collapsed.
REASON_ORDER: tuple[str, ...] = (
    "missing_diagnostic",
    "scl_cloud_shadow_water",
    "fmask_cloud_shadow_water",
    "ood_knn",
    "ood_mahalanobis",
    "innovation",
    "bare_soil_low_lai",
    "ensemble_spread_high",
)

REASON_CODES: tuple[str, ...] = REASON_ORDER

# Mapping from a reason code to the synthetic cause label it is intended to
# detect.  ``None`` means the code has no causal label (uncalibrated diagnostic
# or data-quality fail-closed).
REASON_TO_CAUSE: Mapping[str, str | None] = {
    "scl_cloud_shadow_water": "cloud",
    "fmask_cloud_shadow_water": "cloud",
    "ood_knn": "ood",
    "ood_mahalanobis": "ood",
    "innovation": "innovation",
    "bare_soil_low_lai": "bare_soil",
    "ensemble_spread_high": None,
    "missing_diagnostic": None,
}


@dataclass(frozen=True)
class ReasonThresholds:
    """Explicit, configurable thresholds for one abstention decision.

    Parameters
    ----------
    scl_cloud_classes, fmask_cloud_classes:
        Pre-registered class masks.  ``None`` disables the corresponding code
        (for example when a product has no Fmask layer).
    ood_knn_max, ood_mahalanobis_max:
        Maximum acceptable distance.  ``None`` disables the code.  Larger
        distances are reasons.
    innovation_norm_max, innovation_mag_max:
        Maximum acceptable normalized innovation or innovation magnitude.
        ``None`` disables that scale.  If both are set, normalized innovation
        is preferred per observation when finite, with magnitude as fallback.
    lai_bare_soil_max:
        LAI at or below which bare soil/low-LAI is flagged.  ``None`` disables
        the code.  An explicit boolean ``bare_soil`` diagnostic overrides LAI.
    spread_max:
        Optional uncalibrated ensemble-spread ceiling.  ``None`` (default)
        disables the uncalibrated spread code.
    provenance:
        Metadata only (for example ``{"split": "validation", "n": 3000}``).
        It is not read by the decision logic and never changes the outcome.
    """

    scl_cloud_classes: frozenset[int] | None = DEFAULT_SCL_CLOUD_CLASSES
    fmask_cloud_classes: frozenset[int] | None = DEFAULT_FMASK_CLOUD_CLASSES
    ood_knn_max: float | None = None
    ood_mahalanobis_max: float | None = None
    innovation_norm_max: float | None = None
    innovation_mag_max: float | None = None
    lai_bare_soil_max: float | None = None
    spread_max: float | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in (
            "ood_knn_max",
            "ood_mahalanobis_max",
            "innovation_norm_max",
            "innovation_mag_max",
            "lai_bare_soil_max",
            "spread_max",
        ):
            value = getattr(self, name)
            if value is None:
                continue
            value = float(value)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
        for name in ("scl_cloud_classes", "fmask_cloud_classes"):
            value = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, (frozenset, set, tuple, list)):
                raise TypeError(f"{name} must be a collection of ints or None")
            cleaned = frozenset(int(c) for c in value)
            if any(c < 0 or c > 11 for c in cleaned):
                raise ValueError(f"{name} contains an SCL class outside 0..11")
            object.__setattr__(self, name, cleaned)


def _missing_scalar(value: Any) -> bool:
    if value is None or isinstance(value, (str, bytes)):
        return True
    try:
        return not math.isfinite(float(value))
    except (TypeError, ValueError):
        return True


def _as_class_array(
    value: Any, n: int, name: str
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Return (class values as float, missing/invalid mask)."""
    if value is None:
        return np.full(n, np.nan), np.ones(n, dtype=bool)
    try:
        arr = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError):
        return np.full(n, np.nan), np.ones(n, dtype=bool)
    if arr.ndim == 0:
        arr = np.full(n, float(arr), dtype=np.float64)
    if arr.shape != (n,):
        raise ValueError(f"{name} must have shape ({n},), got {arr.shape}")
    finite = np.isfinite(arr)
    integral = finite & (arr == np.floor(arr))
    return arr, ~(finite & integral)


def _as_float_array(
    value: Any, n: int, name: str
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    if value is None:
        return np.full(n, np.nan), np.ones(n, dtype=bool)
    try:
        arr = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError):
        return np.full(n, np.nan), np.ones(n, dtype=bool)
    if arr.ndim == 0:
        arr = np.full(n, float(arr), dtype=np.float64)
    if arr.shape != (n,):
        raise ValueError(f"{name} must have shape ({n},), got {arr.shape}")
    return arr, ~np.isfinite(arr)


def _as_bool_array(
    value: Any, n: int, name: str
) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:
    if value is None:
        return np.zeros(n, dtype=bool), np.ones(n, dtype=bool)
    raw = np.asarray(value)
    if raw.dtype == bool:
        arr = raw.astype(bool, copy=False)
        if arr.ndim == 0:
            arr = np.full(n, bool(arr), dtype=bool)
        if arr.shape != (n,):
            raise ValueError(f"{name} must have shape ({n},), got {arr.shape}")
        return arr, np.zeros(n, dtype=bool)
    try:
        numeric = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError):
        return np.zeros(n, dtype=bool), np.ones(n, dtype=bool)
    if numeric.ndim == 0:
        numeric = np.full(n, float(numeric), dtype=np.float64)
    if numeric.shape != (n,):
        raise ValueError(f"{name} must have shape ({n},), got {numeric.shape}")
    finite = np.isfinite(numeric)
    return numeric != 0, ~finite


def assess_reasons_batch(
    diagnostics: Mapping[str, Any],
    thresholds: ReasonThresholds | None = None,
    n: int | None = None,
) -> "ReasonAssessmentBatch":
    """Vectorised equivalent of :func:`assess_reasons` for many observations.

    Every diagnostic value may be a scalar (broadcast to ``n``) or a 1-D array
    of length ``n``.  The function contains no per-observation Python loop and
    is the implementation used by calibration and evaluation.
    """
    cfg = thresholds or ReasonThresholds()
    if n is None:
        n = 0
        for value in diagnostics.values():
            if value is None:
                continue
            arr = np.asarray(value)
            if arr.ndim > 0:
                n = max(n, int(arr.shape[0]) if arr.shape else 1)
        if n == 0:
            n = 1
    if n < 1:
        raise ValueError("n must be >= 1")

    def float_col(key: str) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
        return _as_float_array(diagnostics.get(key), n, key)

    def class_col(key: str) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
        return _as_class_array(diagnostics.get(key), n, key)

    def bool_col(key: str) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:
        return _as_bool_array(diagnostics.get(key), n, key)

    per_code: dict[str, NDArray[np.bool_]] = {
        code: np.zeros(n, dtype=bool) for code in REASON_CODES
    }
    missing_inputs: dict[str, NDArray[np.bool_]] = {
        code: np.zeros(n, dtype=bool) for code in REASON_CODES
    }

    def mark(code: str, missing: NDArray[np.bool_], triggered: NDArray[np.bool_]) -> None:
        if missing.any():
            per_code["missing_diagnostic"] |= missing
            missing_inputs[code] |= missing
        per_code[code] |= (~missing) & triggered

    # SCL
    if cfg.scl_cloud_classes is not None:
        scl_arr, scl_miss = class_col("scl")
        triggered = np.zeros(n, dtype=bool)
        valid = ~scl_miss
        if valid.any():
            triggered[valid] = np.isin(
                scl_arr[valid].astype(np.int64), tuple(cfg.scl_cloud_classes)
            )
        mark("scl_cloud_shadow_water", scl_miss, triggered)
    # Fmask
    if cfg.fmask_cloud_classes is not None:
        fmask_arr, fmask_miss = class_col("fmask")
        triggered = np.zeros(n, dtype=bool)
        valid = ~fmask_miss
        if valid.any():
            triggered[valid] = np.isin(
                fmask_arr[valid].astype(np.int64), tuple(cfg.fmask_cloud_classes)
            )
        mark("fmask_cloud_shadow_water", fmask_miss, triggered)
    # OOD kNN
    if cfg.ood_knn_max is not None:
        knn_arr, knn_miss = float_col("ood_knn")
        mark("ood_knn", knn_miss, knn_arr > cfg.ood_knn_max)
    # OOD Mahalanobis
    if cfg.ood_mahalanobis_max is not None:
        mah_arr, mah_miss = float_col("ood_mahalanobis")
        mark("ood_mahalanobis", mah_miss, mah_arr > cfg.ood_mahalanobis_max)
    # Innovation: normalized preferred where finite/configured, magnitude fallback.
    if cfg.innovation_norm_max is not None or cfg.innovation_mag_max is not None:
        norm_arr, norm_miss = float_col("normalized_innovation")
        mag_arr, mag_miss = float_col("innovation")
        use_norm = (cfg.innovation_norm_max is not None) & (~norm_miss)
        use_mag = (cfg.innovation_mag_max is not None) & (~use_norm) & (~mag_miss)
        missing = ~(use_norm | use_mag)
        triggered = np.zeros(n, dtype=bool)
        if use_norm.any():
            triggered[use_norm] = norm_arr[use_norm] > cfg.innovation_norm_max
        if use_mag.any():
            triggered[use_mag] = mag_arr[use_mag] > cfg.innovation_mag_max
        mark("innovation", missing, triggered)
# Bare soil: explicit indicator overrides LAI per observation.
    if cfg.lai_bare_soil_max is not None:
        bare_arr, bare_miss = bool_col("bare_soil")
        lai_arr, lai_miss = float_col("lai")
        bare_present = ~bare_miss
        lai_present = ~lai_miss
        use_bare = bare_present
        use_lai = (~bare_present) & lai_present
        missing = ~(use_bare | use_lai)
        triggered = np.zeros(n, dtype=bool)
        if use_bare.any():
            triggered[use_bare] = bare_arr[use_bare]
        if use_lai.any():
            triggered[use_lai] = lai_arr[use_lai] <= cfg.lai_bare_soil_max
        mark("bare_soil_low_lai", missing, triggered)
    # Uncalibrated spread code (disabled by default).
    if cfg.spread_max is not None:
        spread_arr, spread_miss = float_col("ensemble_spread")
        mark("ensemble_spread_high", spread_miss, spread_arr > cfg.spread_max)

    reasons_matrix = np.column_stack([per_code[code] for code in REASON_CODES])
    n_reasons = reasons_matrix.sum(axis=1).astype(np.int64)
    any_reason = n_reasons > 0
    primary_idx = np.full(n, -1, dtype=np.int64)
    if any_reason.any():
        primary_idx[any_reason] = np.argmax(reasons_matrix[any_reason], axis=1)
    primary = np.empty(n, dtype=object)
    primary[:] = ""
    primary[any_reason] = np.array(REASON_CODES, dtype=object)[primary_idx[any_reason]]
    spread_values: NDArray[np.float64] | None = None
    if diagnostics.get("ensemble_spread") is not None:
        spread_values, _ = float_col("ensemble_spread")
    return ReasonAssessmentBatch(
        accept=~any_reason,
        per_code=per_code,
        primary=primary,
        n_reasons=n_reasons,
        failed_closed=per_code["missing_diagnostic"],
        missing_inputs={k: v for k, v in missing_inputs.items() if v.any()},
        ensemble_spread=spread_values,
    )


@dataclass(frozen=True)
class ReasonAssessment:
    """Result of :func:`assess_reasons` for one observation."""

    accept: bool
    reasons: tuple[str, ...]
    primary: str | None
    secondary: tuple[str, ...]
    per_code: Mapping[str, bool]
    failed_closed: bool
    missing_inputs: Mapping[str, bool]
    ensemble_spread: float | None
    threshold_provenance: Mapping[str, Any]


@dataclass(frozen=True)
class ReasonAssessmentBatch:
    """Vectorised result of :func:`assess_reasons_batch`."""

    accept: NDArray[np.bool_]
    per_code: Mapping[str, NDArray[np.bool_]]
    primary: NDArray[object]
    n_reasons: NDArray[np.int64]
    failed_closed: NDArray[np.bool_]
    missing_inputs: Mapping[str, NDArray[np.bool_]]
    ensemble_spread: NDArray[np.float64] | None


def assess_reasons(
    diagnostics: Mapping[str, Any],
    thresholds: ReasonThresholds | None = None,
) -> ReasonAssessment:
    """Assess one observation and return independent per-code booleans.

    Parameters
    ----------
    diagnostics:
        Mapping with optional keys ``scl``, ``fmask``, ``ood_knn``,
        ``ood_mahalanobis``, ``innovation``, ``normalized_innovation``, ``lai``,
        ``bare_soil``, ``ensemble_spread``.  Missing keys are treated as
        missing; disabled codes do not require their key.
    thresholds:
        Explicit :class:`ReasonThresholds`.  Defaults to SCL/Fmask masks only,
        with all continuous and spread codes disabled.

    Returns
    -------
    ReasonAssessment
        ``accept`` is False iff any reason is true.  ``reasons`` lists every
        true code in priority order.  ``primary`` is the first true code;
        ``secondary`` is the rest.  ``per_code`` contains every code including
        ``missing_diagnostic``.  ``missing_inputs`` records which enabled codes
        lacked a usable diagnostic.
    """
    cfg = thresholds or ReasonThresholds()
    batch = assess_reasons_batch(diagnostics, cfg, n=1)
    reasons = tuple(code for code in REASON_CODES if bool(batch.per_code[code][0]))
    spread: float | None = None
    if batch.ensemble_spread is not None:
        value = float(batch.ensemble_spread[0])
        if math.isfinite(value):
            spread = value
    return ReasonAssessment(
        accept=bool(batch.accept[0]),
        reasons=reasons,
        primary=str(batch.primary[0]) if batch.primary[0] else None,
        secondary=reasons[1:],
        per_code={code: bool(batch.per_code[code][0]) for code in REASON_CODES},
        failed_closed=bool(batch.failed_closed[0]),
        missing_inputs={
            code: bool(mask[0]) for code, mask in batch.missing_inputs.items()
        },
        ensemble_spread=spread,
        threshold_provenance=dict(cfg.provenance),
    )