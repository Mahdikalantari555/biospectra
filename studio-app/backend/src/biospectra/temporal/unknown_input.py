"""Synthetic unknown-irrigation pulse injection for observability studies."""
from __future__ import annotations
import numpy as np
from numpy.typing import ArrayLike
from .state_space import CanopyWaterProcess, FloatArray

def simulate_irrigation_pulse(
    process: CanopyWaterProcess,
    initial_state: ArrayLike,
    base_forcings: ArrayLike,
    magnitude_mm: float,
    pulse_day: float,
) -> FloatArray:
    """Simulate one pulse; fractional day distributes water over adjacent steps."""
    base = np.asarray(base_forcings, dtype=np.float64)
    if base.ndim != 2 or base.shape[0] < 2 or base.shape[1] not in (3, 4):
        raise ValueError("base_forcings must have at least two rows and 3 or 4 columns")
    if not np.all(np.isfinite(base)):
        raise ValueError("base_forcings must be finite")
    if not np.isfinite(magnitude_mm) or magnitude_mm < 0:
        raise ValueError("magnitude_mm must be finite and >= 0")
    if not np.isfinite(pulse_day) or not 0 <= pulse_day <= base.shape[0] - 1:
        raise ValueError("pulse_day must lie within the forcing interval")
    forcing = np.zeros((base.shape[0], 4), dtype=np.float64)
    forcing[:, :base.shape[1]] = base
    if base.shape[1] == 3:
        forcing[:, 3] = 0.0
    lower = int(np.floor(pulse_day))
    fraction = float(pulse_day - lower)
    if lower == base.shape[0] - 1 and fraction > 0:
        raise ValueError("fractional pulse cannot extend beyond the final forcing step")
    forcing[lower, 3] += magnitude_mm * (1.0 - fraction)
    if fraction:
        forcing[lower + 1, 3] += magnitude_mm * fraction
    return process.simulate(initial_state, forcing)
