"""Typed PROSPECT-D + 4SAIL parameter definitions and run-time settings.

Ranges are conservative software guardrails, not crop-specific empirical priors.
They must be refined for a scientific experiment and recorded with its metadata.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from math import isfinite
from typing import Any, Mapping

from biospectra.core.errors import ValidationError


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


REGISTRY = ParameterRegistry()
