"""Official spectral-response-function loading and band convolution."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError
from biospectra.models.base import Spectrum


def _integrate(values: NDArray[np.float64], wavelengths: NDArray[np.float64]) -> float:
    # np.trapezoid is available in NumPy 2.x; retain NumPy 1.26 compatibility.
    integrate = getattr(np, "trapezoid", np.trapz)
    return float(integrate(values, wavelengths))


@dataclass(frozen=True, slots=True)
class SpectralResponse:
    band: str
    wavelength_nm: NDArray[np.float64]
    response: NDArray[np.float64]

    def __post_init__(self) -> None:
        if not self.band.strip():
            raise ValidationError("SRF band name cannot be empty")
        if self.wavelength_nm.ndim != 1 or self.response.ndim != 1:
            raise ValidationError(f"{self.band}: SRF arrays must be one-dimensional")
        if self.wavelength_nm.size < 2 or self.wavelength_nm.shape != self.response.shape:
            raise ValidationError(f"{self.band}: SRF needs at least two wavelength/response pairs")
        if not np.all(np.isfinite(self.wavelength_nm)) or not np.all(np.isfinite(self.response)):
            raise ValidationError(f"{self.band}: SRF values must be finite")
        if np.any(np.diff(self.wavelength_nm) <= 0):
            raise ValidationError(f"{self.band}: SRF wavelengths must be strictly increasing")
        if np.any(self.response < 0) or not np.any(self.response > 0):
            raise ValidationError(f"{self.band}: response must be non-negative and non-zero")

    @property
    def integral(self) -> float:
        return _integrate(self.response, self.wavelength_nm)


@dataclass(frozen=True, slots=True)
class BandReflectance:
    band: str
    reflectance: float


class SRFSet:
    def __init__(self, curves: Iterable[SpectralResponse], *, source: str, version: str) -> None:
        self.curves = tuple(curves)
        if not self.curves:
            raise ValidationError("At least one SRF curve is required")
        names = [curve.band for curve in self.curves]
        if len(set(names)) != len(names):
            raise ValidationError("Duplicate SRF band identifiers")
        self.source = source
        self.version = version

    @classmethod
    def from_csv(cls, path: str | Path, *, source: str, version: str) -> "SRFSet":
        grouped: dict[str, list[tuple[float, float]]] = {}
        with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"band", "wavelength_nm", "response"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValidationError("SRF CSV requires band,wavelength_nm,response columns")
            for row_number, row in enumerate(reader, start=2):
                try:
                    band = row["band"].strip()
                    wavelength = float(row["wavelength_nm"])
                    response = float(row["response"])
                except (AttributeError, TypeError, ValueError) as exc:
                    raise ValidationError(f"Invalid SRF CSV row {row_number}") from exc
                grouped.setdefault(band, []).append((wavelength, response))
        curves = []
        for band, samples in grouped.items():
            samples.sort(key=lambda pair: pair[0])
            wavelengths = np.asarray([sample[0] for sample in samples], dtype=np.float64)
            responses = np.asarray([sample[1] for sample in samples], dtype=np.float64)
            curves.append(SpectralResponse(band, wavelengths, responses))
        return cls(curves, source=source, version=version)

    def convolve(self, spectrum: Spectrum) -> list[BandReflectance]:
        results: list[BandReflectance] = []
        for curve in self.curves:
            if curve.wavelength_nm[0] < spectrum.wavelength_nm[0] or curve.wavelength_nm[-1] > spectrum.wavelength_nm[-1]:
                raise ValidationError(
                    f"Spectrum does not cover the full SRF support for band {curve.band}"
                )
            sampled = np.interp(curve.wavelength_nm, spectrum.wavelength_nm, spectrum.reflectance)
            denominator = curve.integral
            if denominator <= 0 or not np.isfinite(denominator):
                raise ValidationError(f"SRF integral invalid for band {curve.band}")
            value = _integrate(sampled * curve.response, curve.wavelength_nm) / denominator
            if not np.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValidationError(f"Convolved reflectance invalid for band {curve.band}")
            results.append(BandReflectance(curve.band, value))
        return results
