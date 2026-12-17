"""Synthetic observation generation for recovery tests and experiments.

Everything produced here is explicitly labelled synthetic in its provenance.
Synthetic recovery validates the software implementation only — it is not
field validation of agronomic accuracy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

from biospectra.core.errors import ValidationError
from biospectra.core.provenance import stable_hash
from biospectra.inversion.observation import Observation
from biospectra.observation.srf import SRFSet
from biospectra.parameters.registry import ParameterSetting


@dataclass(frozen=True, slots=True)
class SyntheticMeta:
    noise_sigma: float
    seed: int
    clipped_samples: int
    truth_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": True,
            "noise_model": "gaussian_absolute_reflectance",
            "noise_sigma": self.noise_sigma,
            "seed": self.seed,
            "clipped_samples": self.clipped_samples,
            "truth_fingerprint": self.truth_fingerprint,
            "claim_level": "synthetic-recovery-software-test",
        }


def synthetic_observation(
    settings: Mapping[str, ParameterSetting],
    model: Any,
    *,
    kind: str = "spectrum",
    srf_set: SRFSet | None = None,
    noise_sigma: float = 0.0,
    seed: int = 0,
    label: str = "synthetic",
) -> tuple[Observation, SyntheticMeta]:
    """Forward-simulate ``settings`` and optionally add seeded Gaussian noise."""
    if noise_sigma < 0 or not np.isfinite(noise_sigma):
        raise ValidationError("noise_sigma must be a finite non-negative number")
    spectrum = model.run(settings)
    if kind == "spectrum":
        values = spectrum.reflectance.copy()
        wavelengths = spectrum.wavelength_nm.copy()
        bands: tuple[str, ...] = ()
    elif kind == "bands":
        if srf_set is None:
            raise ValidationError("Band-space synthesis requires an SRF set")
        convolved = srf_set.convolve(spectrum)
        values = np.asarray([item.reflectance for item in convolved], dtype=np.float64)
        wavelengths = None
        bands = tuple(item.band for item in convolved)
    else:
        raise ValidationError(f"Unknown observation kind: {kind}")

    clipped = 0
    if noise_sigma > 0:
        rng = np.random.default_rng(seed)
        values = values + rng.normal(0.0, noise_sigma, size=values.shape)
        outside = (values < 0.0) | (values > 1.0)
        clipped = int(np.count_nonzero(outside))
        # Physical range clipping of *synthetic noise* is recorded, not silent.
        values = np.clip(values, 0.0, 1.0)

    truth_payload = {
        key: round(float(setting.value), 12) for key, setting in sorted(settings.items())
    }
    meta = SyntheticMeta(
        noise_sigma=float(noise_sigma),
        seed=int(seed),
        clipped_samples=clipped,
        truth_fingerprint=stable_hash(truth_payload),
    )
    observation = Observation(
        kind=kind,  # type: ignore[arg-type]
        values=values,
        weights=np.ones_like(values),
        wavelengths_nm=wavelengths,
        bands=bands,
        label=label,
        source=meta.to_dict(),
    )
    return observation, meta
