"""Typed PROSPECT-D + 4SAIL parameter definitions and run-time settings.

Ranges are conservative software guardrails, not crop-specific empirical priors.
They must be refined for a scientific experiment and recorded with its metadata.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from math import isfinite
from typing import Any, Mapping

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError

REGISTRY_VERSION = "prospect-d-4sail-registry-1.1"


class ParameterMode(StrEnum):
    FREE = "free"
    FIXED = "fixed"
    BOUNDED = "bounded"
    PRIOR = "prior"


@dataclass(frozen=True, slots=True)
class ParameterDefinition:
    id: str
    symbol: str
    label_fa: str
    description_fa: str
    unit: str
    minimum: float
    maximum: float
    default: float
    model_group: str
    model_argument: str

    def __post_init__(self) -> None:
        if not self.id or not self.model_argument:
            raise ValidationError("Parameter id and model argument must be non-empty")
        if not all(isfinite(v) for v in (self.minimum, self.maximum, self.default)):
            raise ValidationError(f"{self.id}: bounds and default must be finite")
        if self.minimum >= self.maximum:
            raise ValidationError(f"{self.id}: minimum must be lower than maximum")
        if not self.minimum <= self.default <= self.maximum:
            raise ValidationError(f"{self.id}: default must lie inside its bounds")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ParameterSetting:
    value: float
    mode: ParameterMode = ParameterMode.FIXED
    lower: float | None = None
    upper: float | None = None
    prior_mean: float | None = None
    prior_std: float | None = None


@dataclass(frozen=True, slots=True)
class PriorTerm:
    """Explicit Gaussian prior contribution for a prior-constrained parameter."""

    id: str
    mean: float
    std: float

    def penalty(self, value: float) -> float:
        """Squared standardized deviation (added to the objective)."""
        return ((value - self.mean) / self.std) ** 2


@dataclass(frozen=True, slots=True)
class FreeVector:
    """Optimizer view of the registry: fixed values excluded, bounds explicit.

    * ``free`` and ``bounded`` and ``prior`` parameters form the optimizer
      vector (priors additionally contribute an explicit objective term).
    * ``fixed`` parameters stay at their constant values.
    """

    ids: tuple[str, ...]
    lower: NDArray[np.float64]
    upper: NDArray[np.float64]
    initial: NDArray[np.float64]
    priors: tuple[PriorTerm, ...]
    fixed: dict[str, float]

    @property
    def size(self) -> int:
        return len(self.ids)

    @property
    def spans(self) -> NDArray[np.float64]:
        return self.upper - self.lower

    def pack(self, values: Mapping[str, float]) -> NDArray[np.float64]:
        try:
            return np.asarray([values[key] for key in self.ids], dtype=np.float64)
        except KeyError as exc:
            raise ValidationError(f"Missing value for free parameter: {exc.args[0]}") from exc

    def unpack(self, vector: NDArray[np.float64] | list[float]) -> dict[str, float]:
        array = np.asarray(vector, dtype=np.float64)
        if array.shape != (self.size,):
            raise ValidationError(
                f"Free vector has shape {array.shape}; expected ({self.size},)"
            )
        full = dict(self.fixed)
        full.update({key: float(value) for key, value in zip(self.ids, array)})
        return full

    def bounds_violated(self, vector: NDArray[np.float64] | list[float], tol: float = 1e-9) -> list[str]:
        array = np.asarray(vector, dtype=np.float64)
        return [
            key
            for key, value, lo, hi in zip(self.ids, array, self.lower, self.upper)
            if value < lo - tol or value > hi + tol
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "free": list(self.ids),
            "fixed": dict(self.fixed),
            "bounds": {
                key: [float(lo), float(hi)] for key, lo, hi in zip(self.ids, self.lower, self.upper)
            },
            "initial": {key: float(value) for key, value in zip(self.ids, self.initial)},
            "priors": [
                {"id": term.id, "mean": term.mean, "std": term.std} for term in self.priors
            ],
        }


# These defaults are a useful UI starting point only. They are not a validated
# Khuzestan sugarcane prior distribution.
_DEFINITIONS = (
    ParameterDefinition("n", "N", "ساختار برگ", "پارامتر ساختار داخلی برگ", "-", 1.0, 3.0, 1.5, "leaf", "n"),
    ParameterDefinition("cab", "Cab", "کلروفیل", "کلروفیل a+b در واحد سطح برگ", "µg cm⁻²", 0.0, 100.0, 40.0, "leaf", "cab"),
    ParameterDefinition("car", "Car", "کاروتنوئید", "محتوای کاروتنوئید در واحد سطح برگ", "µg cm⁻²", 0.0, 30.0, 8.0, "leaf", "car"),
    ParameterDefinition("cbrown", "Cbrown", "رنگیزه قهوه‌ای", "شاخص رنگیزه‌های قهوه‌ای/پیری", "-", 0.0, 1.0, 0.0, "leaf", "cbrown"),
    ParameterDefinition("cw", "Cw", "ضخامت معادل آب برگ", "Leaf equivalent water thickness", "cm", 0.0001, 0.05, 0.015, "leaf", "cw"),
    ParameterDefinition("cm", "Cm", "ماده خشک برگ", "جرم ماده خشک در واحد سطح برگ", "g cm⁻²", 0.001, 0.03, 0.009, "leaf", "cm"),
    ParameterDefinition("ant", "Ant", "آنتوسیانین", "محتوای آنتوسیانین در واحد سطح برگ", "µg cm⁻²", 0.0, 40.0, 0.0, "leaf", "ant"),
    ParameterDefinition("lai", "LAI", "شاخص سطح برگ", "سطح یک‌طرفه برگ نسبت به سطح زمین", "m² m⁻²", 0.0, 8.0, 3.0, "canopy", "lai"),
    ParameterDefinition("lidfa", "LIDFa", "زاویه متوسط برگ", "پارامتر توزیع زاویه برگ در حالت typelidf=2", "degree", 0.0, 90.0, 50.0, "canopy", "lidfa"),
    ParameterDefinition("hspot", "hspot", "پارامتر Hotspot", "پارامتر اثر hotspot در SAIL", "-", 0.0, 1.0, 0.1, "canopy", "hspot"),
    ParameterDefinition("tts", "tts", "زاویه زنیت خورشید", "Solar zenith angle", "degree", 0.0, 80.0, 30.0, "geometry", "tts"),
    ParameterDefinition("tto", "tto", "زاویه زنیت دید", "View zenith angle", "degree", 0.0, 80.0, 0.0, "geometry", "tto"),
    ParameterDefinition("psi", "psi", "آزیموت نسبی", "اختلاف آزیموت خورشید و حسگر طبق قرارداد مدل", "degree", 0.0, 180.0, 0.0, "geometry", "psi"),
    ParameterDefinition("rsoil", "rsoil", "روشنایی خاک", "ضریب مقیاس طیف خاک در مدل خاک پیش‌فرض", "-", 0.0, 2.0, 1.0, "soil", "rsoil"),
    ParameterDefinition("psoil", "psoil", "ترکیب خاک", "وزن ترکیب دو طیف خاک پیش‌فرض کتابخانه", "-", 0.0, 1.0, 1.0, "soil", "psoil"),
)


class ParameterRegistry:
    """Immutable registry for the current PROSPECT-D + 4SAIL contract."""

    def __init__(self, definitions: tuple[ParameterDefinition, ...] = _DEFINITIONS) -> None:
        self._definitions = definitions
        self._by_id = {item.id: item for item in definitions}
        if len(self._by_id) != len(definitions):
            raise ValidationError("Duplicate parameter identifiers in registry")

    def list(self) -> list[ParameterDefinition]:
        return list(self._definitions)

    def get(self, parameter_id: str) -> ParameterDefinition:
        try:
            return self._by_id[parameter_id]
        except KeyError as exc:
            raise ValidationError(f"Unknown parameter: {parameter_id}") from exc

    def defaults(self) -> dict[str, ParameterSetting]:
        return {
            item.id: ParameterSetting(value=item.default, mode=ParameterMode.FIXED)
            for item in self._definitions
        }

    def validate(self, settings: Mapping[str, ParameterSetting]) -> dict[str, ParameterSetting]:
        unknown = set(settings) - set(self._by_id)
        if unknown:
            raise ValidationError(f"Unknown parameters: {', '.join(sorted(unknown))}")
        validated: dict[str, ParameterSetting] = {}
        for definition in self._definitions:
            setting = settings.get(definition.id, ParameterSetting(definition.default))
            self._validate_setting(definition, setting)
            validated[definition.id] = setting
        return validated

    @staticmethod
    def _validate_setting(definition: ParameterDefinition, setting: ParameterSetting) -> None:
        if not isfinite(setting.value):
            raise ValidationError(f"{definition.id}: value must be finite")
        if not definition.minimum <= setting.value <= definition.maximum:
            raise ValidationError(
                f"{definition.id}: value {setting.value} outside "
                f"[{definition.minimum}, {definition.maximum}] {definition.unit}"
            )
        if setting.mode == ParameterMode.BOUNDED:
            if setting.lower is None or setting.upper is None:
                raise ValidationError(f"{definition.id}: bounded mode requires lower and upper")
            if not (isfinite(setting.lower) and isfinite(setting.upper)):
                raise ValidationError(f"{definition.id}: bounds must be finite")
            if not definition.minimum <= setting.lower <= setting.value <= setting.upper <= definition.maximum:
                raise ValidationError(f"{definition.id}: invalid bounded interval")
        elif setting.lower is not None or setting.upper is not None:
            raise ValidationError(f"{definition.id}: lower/upper are only valid in bounded mode")
        if setting.mode == ParameterMode.PRIOR:
            if setting.prior_mean is None or setting.prior_std is None:
                raise ValidationError(f"{definition.id}: prior mode requires mean and std")
            if not isfinite(setting.prior_mean) or not isfinite(setting.prior_std) or setting.prior_std <= 0:
                raise ValidationError(f"{definition.id}: prior mean/std are invalid")
        elif setting.prior_mean is not None or setting.prior_std is not None:
            raise ValidationError(f"{definition.id}: prior fields require prior mode")

    def to_model_kwargs(self, settings: Mapping[str, ParameterSetting]) -> dict[str, float]:
        validated = self.validate(settings)
        return {
            self._by_id[key].model_argument: setting.value
            for key, setting in validated.items()
        }

    def build_free_vector(self, settings: Mapping[str, ParameterSetting]) -> FreeVector:
        """Build the optimizer vector: fixed parameters are excluded.

        ``free``, ``bounded`` and ``prior`` parameters are optimized; prior
        parameters additionally carry an explicit :class:`PriorTerm`.
        """
        validated = self.validate(settings)
        ids: list[str] = []
        lower: list[float] = []
        upper: list[float] = []
        initial: list[float] = []
        priors: list[PriorTerm] = []
        fixed: dict[str, float] = {}
        for definition in self._definitions:
            setting = validated[definition.id]
            if setting.mode == ParameterMode.FIXED:
                fixed[definition.id] = setting.value
                continue
            lo = setting.lower if setting.mode == ParameterMode.BOUNDED else definition.minimum
            hi = setting.upper if setting.mode == ParameterMode.BOUNDED else definition.maximum
            ids.append(definition.id)
            lower.append(float(lo))
            upper.append(float(hi))
            initial.append(float(setting.value))
            if setting.mode == ParameterMode.PRIOR:
                assert setting.prior_mean is not None and setting.prior_std is not None
                priors.append(PriorTerm(definition.id, setting.prior_mean, setting.prior_std))
        return FreeVector(
            ids=tuple(ids),
            lower=np.asarray(lower, dtype=np.float64),
            upper=np.asarray(upper, dtype=np.float64),
            initial=np.asarray(initial, dtype=np.float64),
            priors=tuple(priors),
            fixed=fixed,
        )

    @staticmethod
    def settings_from_values(
        base: Mapping[str, ParameterSetting],
        values: Mapping[str, float],
    ) -> dict[str, ParameterSetting]:
        """Return a copy of ``base`` with ``values`` overlaid (modes preserved)."""
        merged: dict[str, ParameterSetting] = {}
        for key, setting in base.items():
            value = float(values.get(key, setting.value))
            merged[key] = ParameterSetting(
                value=value,
                mode=setting.mode,
                lower=setting.lower,
                upper=setting.upper,
                prior_mean=setting.prior_mean,
                prior_std=setting.prior_std,
            )
        return merged

    def to_dict(self) -> dict[str, Any]:
        return {
            "registry_version": REGISTRY_VERSION,
            "model_id": "prospect-d-4sail",
            "parameters": [item.to_dict() for item in self._definitions],
        }


REGISTRY = ParameterRegistry()
