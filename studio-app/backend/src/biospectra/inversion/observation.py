"""Observation containers shared by inversion, experiments and diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError
from biospectra.core.provenance import stable_hash

ObservationKind = Literal["spectrum", "bands"]


@dataclass(frozen=True, slots=True)
class Observation:
    """A validated observation in spectrum space or sensor-band space."""

    kind: ObservationKind
    values: NDArray[np.float64]
    weights: NDArray[np.float64]
    wavelengths_nm: NDArray[np.float64] | None = None
    bands: tuple[str, ...] = ()
    label: str = ""
    source: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        values = np.asarray(self.values, dtype=np.float64)
        weights = np.asarray(self.weights, dtype=np.float64)
        if values.ndim != 1 or values.size < 1:
            raise ValidationError("Observation must be a non-empty 1-D array")
        if weights.shape != values.shape:
            raise ValidationError("Observation weights must match the value shape")
        if not np.all(np.isfinite(values)):
            raise ValidationError("Observation values must be finite")
        if np.any((values < 0.0) | (values > 1.0)):
            raise ValidationError("Observation values must lie in [0, 1]")
        if not np.all(np.isfinite(weights)) or np.any(weights <= 0.0):
            raise ValidationError("Observation weights must be finite and strictly positive")
        if self.kind == "spectrum":
            if self.wavelengths_nm is None:
                raise ValidationError("Spectrum observations require wavelengths")
            wl = np.asarray(self.wavelengths_nm, dtype=np.float64)
            if wl.shape != values.shape:
                raise ValidationError("Wavelengths must match observation values")
            if wl.size < 2 or np.any(np.diff(wl) <= 0):
                raise ValidationError("Wavelengths must be strictly increasing")
            object.__setattr__(self, "wavelengths_nm", wl)
        else:
            if not self.bands:
                raise ValidationError("Band observations require band names")
            if len(self.bands) != values.size:
                raise ValidationError("Band names must match observation values")
            if len(set(self.bands)) != len(self.bands):
                raise ValidationError("Duplicate band names in observation")
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "weights", weights)

    @property
    def size(self) -> int:
        return int(self.values.size)

    def fingerprint(self) -> str:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "values": np.round(self.values, 12).tolist(),
            "weights": np.round(self.weights, 12).tolist(),
            "bands": list(self.bands),
            "wavelengths": None
            if self.wavelengths_nm is None
            else np.round(self.wavelengths_nm, 6).tolist(),
        }
        return stable_hash(payload)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "label": self.label,
            "n_points": self.size,
            "bands": list(self.bands),
            "fingerprint": self.fingerprint(),
            "source": self.source,
        }


def observation_from_mapping(payload: Mapping[str, Any]) -> Observation:
    """Build an observation from a plain mapping (API layer convenience)."""
    kind = payload.get("kind", "spectrum")
    weights_raw = payload.get("weights")
    if kind == "spectrum":
        values = np.asarray(payload.get("reflectance", []), dtype=np.float64)
        wavelengths = np.asarray(payload.get("wavelength_nm", []), dtype=np.float64)
        weights = (
            np.ones(values.shape, dtype=np.float64)
            if weights_raw is None
            else np.asarray(weights_raw, dtype=np.float64)
        )
        return Observation(
            kind="spectrum",
            values=values,
            weights=weights,
            wavelengths_nm=wavelengths,
            label=str(payload.get("label", "")),
            source=dict(payload.get("source", {})),
        )
    if kind == "bands":
        bands_raw = payload.get("bands", {})
        bands = tuple(str(key) for key in bands_raw)
        values = np.asarray([float(bands_raw[key]) for key in bands], dtype=np.float64)
        if weights_raw:
            weights = np.asarray(
                [float(weights_raw.get(key, 1.0)) for key in bands], dtype=np.float64
            )
        else:
            weights = np.ones(values.shape, dtype=np.float64)
        return Observation(
            kind="bands",
            values=values,
            weights=weights,
            bands=bands,
            label=str(payload.get("label", "")),
            source=dict(payload.get("source", {})),
        )
    raise ValidationError(f"Unknown observation kind: {kind}")
