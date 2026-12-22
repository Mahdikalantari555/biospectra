# Experiment 15 (legacy) — Unknown irrigation pulse observability

**Status:** Executed locally in `micromamba geo` on 2026-12-22. **Synthetic process-model-only local sensitivity check** — NOT an irrigation detector, NOT field validation, and separate from `experiments/15_khuzestan_deploy/`.

## Question
Can noise-free daily `LAI` and `leaf_Cw_cm` trajectories locally distinguish the magnitude and timing of one unobserved irrigation pulse under the illustrative three-state `CanopyWaterProcess`?

## Environment & Execution
- **Command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/15_unknown_irrigation/run_synthetic.py`
- **Exit status:** `0`
- **Date:** `2026-12-22`
- **Git commit:** `6c044235bd20ba7abd71a37b3845ae205d51c1d2`
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`)
- **Seed:** `42`
- **Runtime / peak RSS (separate in-memory timing probe of identical code without overwriting `summary.json`):** `0.0225 s`, `26.42 MB` peak RSS
- **Warnings:** none emitted
- **Artifact:** `experiments/15_unknown_irrigation/outputs/synthetic/summary.json` (freshly created; directory did not previously exist)

## Design & Measured Local Sensitivity Result
- **Evidence tag:** `synthetic_process_model_only`
- **Scenario:** 30 daily steps, `initial = [1.0, 0.018, 0.20]`, constant forcing (`GDD=10.0`, `rain=0.0`, `ET0=5.0`), one hidden pulse (`magnitude_mm = 80.0`, `day_index = 12.0`).
- **Observables:** `60` (`[30, 2]` flattened `LAI`, `leaf_Cw_cm`).
- **Parameters / scales:** 2 (`[magnitude_mm, day_index]`), `parameter_scales = [80.0, 1.0]`, `relative_tolerance = 1e-06`.
- **Rank:** `2 / 2` (`full_column_rank = true`)
- **Singular values (scaled):** `[2.474625202372276, 0.06504139161486243]`
- **Condition number:** `38.04692890068493` (finite)
- **Minimum singular-value ratio (`σ_min / σ_max`):** `0.026283330321097156`

## Interpretation & Limitations
- With a large 80 mm pulse on a dry soil (`S0 = 0.20`), zero rain, noise-free daily observations, and all process coefficients fixed, pulse magnitude and day index are locally distinguishable on this illustrative model.
- This contrasts sharply with Experiment 12's PROSAIL-rendered `irrigation_pulse` scenario (25 & 15 mm pulses that fail to lift `S` above `water_stress_threshold = 0.35`, yielding rank `0/2`).
- This result does **NOT** establish global identifiability, irrigation detection accuracy, observability under realistic 5-day noisy satellite sampling, or separability when rainfall, soil capacity, ET0 bias, and process parameters are jointly unknown.
