"""Weighted retrieval problem: observation space, priors and model binding."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ModelExecutionError, ValidationError
from biospectra.inversion.observation import Observation
from biospectra.models.base import Spectrum
from biospectra.observation.srf import SRFSet, require_authoritative
from biospectra.parameters.registry import (
    FreeVector,
    ParameterSetting,
    ParameterRegistry,
    REGISTRY,
)

# Penalty assigned to trial points where the physical model fails. Recorded and
# reported; never silently treated as a good fit.
FAILED_EVALUATION_PENALTY = 1.0e3


@dataclass(slots=True)
class ProblemStats:
    evaluations: int = 0
    failed_evaluations: int = 0
    model_seconds: float = 0.0


@dataclass
class RetrievalProblem:
    """Binds an observation to the forward model for optimization.

    Objective = weighted spectral sum of squares + explicit Gaussian prior
    terms. Both contributions are reported separately.
    """

    observation: Observation
    settings: dict[str, ParameterSetting]
    model: Any
    srf_set: SRFSet | None = None
    registry: ParameterRegistry = REGISTRY
    allow_exploratory_srf: bool = False
    warnings: list[str] = field(default_factory=list)
    stats: ProblemStats = field(default_factory=ProblemStats)

    def __post_init__(self) -> None:
        self.settings = self.registry.validate(self.settings)
        self.free: FreeVector = self.registry.build_free_vector(self.settings)
        if self.observation.kind == "bands":
            if self.srf_set is None:
                raise ValidationError("Band-space observations require an SRF set")
            missing = [band for band in self.observation.bands if band not in self.srf_set.bands]
            if missing:
                raise ValidationError(
                    f"Observation bands missing from SRF: {', '.join(missing)}"
                )
            self.warnings.extend(
                require_authoritative(self.srf_set, allow_exploratory=self.allow_exploratory_srf)
            )
        elif self.srf_set is not None:
            raise ValidationError("An SRF set is only valid for band-space observations")

    # --- prediction -------------------------------------------------------
    def _model_spectrum(self, values: Mapping[str, float]) -> Spectrum:
        settings = self.registry.settings_from_values(self.settings, values)
        return self.model.run(settings)

    def predict(self, vector: NDArray[np.float64] | list[float]) -> NDArray[np.float64]:
        values = self.free.unpack(vector)
        import time

        start = time.perf_counter()
        self.stats.evaluations += 1
        try:
            spectrum = self._model_spectrum(values)
        except (ValidationError, ModelExecutionError):
            self.stats.failed_evaluations += 1
            raise
        finally:
            self.stats.model_seconds += time.perf_counter() - start
        if self.observation.kind == "bands":
            assert self.srf_set is not None
            convolved = {item.band: item.reflectance for item in self.srf_set.convolve(spectrum)}
            return np.asarray([convolved[band] for band in self.observation.bands])
        assert self.observation.wavelengths_nm is not None
        return np.interp(
            self.observation.wavelengths_nm, spectrum.wavelength_nm, spectrum.reflectance
        )

    def spectrum(self, vector: NDArray[np.float64] | list[float]) -> Spectrum:
        """Full model spectrum for reporting/plotting."""
        return self._model_spectrum(self.free.unpack(vector))

    # --- objective --------------------------------------------------------
    def spectral_residuals(
        self, vector: NDArray[np.float64] | list[float]
    ) -> NDArray[np.float64]:
        prediction = self.predict(vector)
        return np.sqrt(self.observation.weights) * (prediction - self.observation.values)

    def prior_residuals(self, vector: NDArray[np.float64] | list[float]) -> NDArray[np.float64]:
        if not self.free.priors:
            return np.zeros(0, dtype=np.float64)
        values = self.free.unpack(vector)
        return np.asarray(
            [((values[term.id] - term.mean) / term.std) for term in self.free.priors],
            dtype=np.float64,
        )

    def residuals(self, vector: NDArray[np.float64] | list[float]) -> NDArray[np.float64]:
        spectral = self._safe_spectral_residuals(vector)
        return np.concatenate([spectral, self.prior_residuals(vector)])

    def _safe_spectral_residuals(
        self, vector: NDArray[np.float64] | list[float]
    ) -> NDArray[np.float64]:
        try:
            return self.spectral_residuals(vector)
        except (ValidationError, ModelExecutionError):
            return np.full(self.observation.size, FAILED_EVALUATION_PENALTY)

    def objective_parts(
        self, vector: NDArray[np.float64] | list[float]
    ) -> tuple[float, float, float]:
        """Return (total, spectral, prior) objective contributions."""
        spectral = float(np.sum(self._safe_spectral_residuals(vector) ** 2))
        prior = float(np.sum(self.prior_residuals(vector) ** 2))
        return spectral + prior, spectral, prior

    def objective(self, vector: NDArray[np.float64] | list[float]) -> float:
        return self.objective_parts(vector)[0]

    def failed_evaluation_warning(self) -> str | None:
        if self.stats.failed_evaluations:
            return (
                f"{self.stats.failed_evaluations} ارزیابی آزمایشی مدل نامعتبر بود و "
                "به‌صورت جریمه گزارش شد (بدون پنهان‌کاری)."
            )
        return None
