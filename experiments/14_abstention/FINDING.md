# Experiment 14 — Validation-only abstention (F4)

**Status:** Executed locally in `micromamba geo` on 2026-12-22. **Synthetic controlled score-error evidence only** — empirical validation thresholding, NOT conformal prediction and NOT a finite-sample risk guarantee.

## Question
Can a novelty threshold selected strictly on validation data cap empirical retrieval error, and how does the held-out empirical risk behave when applied without retuning to a synthetic test set?

## Environment & Execution
- **Command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/14_abstention/run_synthetic.py`
- **Exit status:** `0`
- **Date:** `2026-12-22`
- **Git commit:** `6c044235bd20ba7abd71a37b3845ae205d51c1d2`
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`)
- **Seed:** `42`
- **Runtime / peak RSS (separate in-memory timing probe of identical code without overwriting `summary.json`):** `0.0686 s`, `33.10 MB` peak RSS
- **Warnings:** none emitted
- **Artifact:** `experiments/14_abstention/outputs/synthetic/summary.json` (freshly created; directory did not previously exist)

## Measured Synthetic Result
- **Evidence tag:** `synthetic_score_error_relation`
- **Data-generating process:** `n = 1,000` validation and `n = 1,000` independent test draws; `score ~ U(0, 1)`, `error = max(0, 0.02 + 0.55 * score^2 + N(0, 0.015^2))`.
- **Target cap / min accepted:** `maximum_empirical_risk = 0.08`, `minimum_accepted = 50`.
- **Calibration status:** `calibrated_on_validation_only`
- **Selected threshold:** `0.5871239405369806`
- **Validation coverage:** `0.584` (`584 / 1,000`)
- **Validation empirical risk:** `0.07973907046645264`
- **Held-out test coverage:** `0.600` (`600 / 1,000`)
- **Held-out test empirical risk:** **`0.0837191418059784`** (`+0.003719` above the `0.08` validation cap)
- **Test coverage-risk curve points:** `1,000`

## Interpretation & Limitations
- The observed test risk (`0.0837`) slightly exceeds the `0.08` cap purely due to finite-sample variability, illustrating directly why empirical validation thresholding provides **no finite-sample risk guarantee** and **is not conformal prediction** (or distribution-free risk control).
- The score–error relationship is synthetic, stationary, monotonic, and i.i.d.; real remote-sensing errors exhibit spatial/temporal autocorrelation, covariate shift, and non-monotonic tails.
- `calibrate_risk.py` (CLI wrapper for real validation NPZs) and `reason_codes.py` were not exercised on real retrieval outputs and remain blocked on accepted F1/F2/F3 outputs.
- This run does **NOT** establish F4 scientific acceptance or field readiness.
