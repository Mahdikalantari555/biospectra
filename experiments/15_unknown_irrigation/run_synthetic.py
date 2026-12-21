"""Assess local observability of one hidden irrigation pulse without field data."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from biospectra.temporal import (
    CanopyWaterProcess, finite_difference_jacobian, identifiability_report,
    observe_canopy_state, simulate_irrigation_pulse,
)

def main():
    process = CanopyWaterProcess()
    days = 30
    forcing = np.column_stack((np.full(days, 10.0), np.zeros(days), np.full(days, 5.0)))
    initial = np.array([1.0, 0.018, 0.20])
    truth = simulate_irrigation_pulse(process, initial, forcing, 80.0, 12.0)
    observed = np.asarray([observe_canopy_state(state) for state in truth[1:]])

    def trajectory(parameters):
        states = simulate_irrigation_pulse(process, initial, forcing, parameters[0], parameters[1])
        return np.asarray([observe_canopy_state(state) for state in states[1:]]).ravel()

    sensitivity = finite_difference_jacobian(trajectory, [80.0, 12.0])
    report = identifiability_report(sensitivity, parameter_scales=[80.0, 1.0])
    if not report["full_column_rank"]:
        raise RuntimeError("Pulse magnitude and timing are not locally distinguishable in this scenario")
    singular_values = np.asarray(report["singular_values"], dtype=float)
    payload = {
        "experiment": "15_unknown_irrigation",
        "evidence": "synthetic_process_model_only",
        "seed": 42,
        "true_pulse": {"magnitude_mm": 80.0, "day_index": 12.0},
        "observation_channels": ["LAI", "leaf_Cw_cm"],
        "observation_steps": days,
        "local_sensitivity": report,
        "minimum_singular_value_ratio": float(singular_values[-1] / singular_values[0]),
        "trajectory_shape": list(observed.shape),
        "limitations": [
            "The pulse is the only unknown input and all process coefficients are fixed.",
            "The same illustrative process model generates and differentiates the twin.",
            "Rainfall, irrigation, soil capacity and process parameters may be confounded in real conditions.",
            "Local rank is not global identifiability or evidence of irrigation detection accuracy.",
        ],
    }
    out = Path("experiments/15_unknown_irrigation/outputs/synthetic")
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
