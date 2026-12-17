"""Adapter for the optional upstream ``prosail`` Python package.

No third-party implementation is vendored in this repository. The upstream package
currently declares GPLv3; see docs/prosail_engine_decision.md before redistribution.
"""

from __future__ import annotations

from importlib import import_module
from typing import Mapping

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ModelUnavailableError, ValidationError
from biospectra.models.base import Spectrum
from biospectra.parameters.registry import ParameterRegistry, ParameterSetting, REGISTRY


class ProsailForwardModel:
    model_id = "prospect-d-4sail"
    model_version = "prosail-upstream-2.0.5"

    def __init__(self, registry: ParameterRegistry = REGISTRY) -> None:
        self.registry = registry

    @staticmethod
    def installed_version() -> str | None:
        try:
            module = import_module("prosail")
        except ImportError:
            return None
        return str(getattr(module, "__version__", "unknown"))

    @classmethod
    def is_available(cls) -> bool:
        return cls.installed_version() == "2.0.5"

    def run(self, settings: Mapping[str, ParameterSetting]) -> Spectrum:
        validated_settings = self.registry.validate(settings)
        try:
            prosail = import_module("prosail")
        except ImportError as exc:
            raise ModelUnavailableError(
                "مدل PROSAIL نصب نیست. وابستگی اختیاری prosail==2.0.5 را نصب کنید؛ "
                "پیش از توزیع برنامه، وضعیت مجوز GPLv3 را بررسی کنید."
            ) from exc
        installed_version = str(getattr(prosail, "__version__", "unknown"))
        if installed_version != "2.0.5":
            raise ModelUnavailableError(
                f"نسخه نصب‌شده PROSAIL برابر {installed_version} است؛ نسخه پشتیبانی‌شده 2.0.5 است."
            )

        kwargs = self.registry.to_model_kwargs(validated_settings)
        # The selected upstream API accepts PROSPECT-D via prospect_version='D'.
        kwargs.update({"prospect_version": "D", "typelidf": 2, "lidfb": 0.0, "factor": "SDR"})
        try:
            reflectance = np.asarray(prosail.run_prosail(**kwargs), dtype=np.float64)
        except TypeError as exc:
            raise ValidationError(
                "Installed prosail API does not match the pinned 2.0.5 adapter contract"
            ) from exc
        except (ValueError, FloatingPointError) as exc:
            raise ValidationError(f"PROSAIL rejected the parameter set: {exc}") from exc
        wavelengths: NDArray[np.float64] = np.arange(400.0, 2501.0, 1.0)
        if reflectance.shape != wavelengths.shape:
            raise ValidationError(
                f"PROSAIL returned {reflectance.shape}; expected {wavelengths.shape}"
            )
        if not np.all(np.isfinite(reflectance)):
            raise ValidationError("PROSAIL returned non-finite reflectance")
        # Small numerical excursions are not silently clipped: they indicate an
        # unexpected model result and must remain visible to the caller.
        if np.any((reflectance < 0.0) | (reflectance > 1.0)):
            raise ValidationError("PROSAIL reflectance outside physical interval [0, 1]")
        return Spectrum(wavelength_nm=wavelengths, reflectance=reflectance)
