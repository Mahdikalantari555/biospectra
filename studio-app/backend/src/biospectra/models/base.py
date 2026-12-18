"""Common forward-model result contract."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class Spectrum:
    wavelength_nm: NDArray[np.float64]
    reflectance: NDArray[np.float64]

    def __post_init__(self) -> None:
        if self.wavelength_nm.ndim != 1 or self.reflectance.ndim != 1:
            raise ValueError("Spectrum arrays must be one-dimensional")
        if self.wavelength_nm.shape != self.reflectance.shape:
            raise ValueError("Wavelength and reflectance arrays must have equal shape")
        if self.wavelength_nm.size < 2:
            raise ValueError("Spectrum must contain at least two samples")
        if not np.all(np.isfinite(self.wavelength_nm)) or not np.all(np.isfinite(self.reflectance)):
            raise ValueError("Spectrum values must be finite")
        if np.any(np.diff(self.wavelength_nm) <= 0):
            raise ValueError("Wavelengths must be strictly increasing")
        if np.any((self.reflectance < 0) | (self.reflectance > 1)):
            raise ValueError("Reflectance must lie in [0, 1]")
