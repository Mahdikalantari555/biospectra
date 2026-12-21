# Experiment 13 — EKF / RTS synthetic smoother

**Status:** Synthetic runner and unit tests pass in GitHub Actions; workstation/geo rerun pending.

## Question
Can a three-state extended Kalman filter and Rauch–Tung–Striebel backward smoother reconstruct a synthetic LAI/Cw/storage trajectory across missing satellite observations?

## Design
- 120 daily steps, fixed seed 42.
- The same illustrative process model generates and filters the twin.
- 18 consecutive days without either retrieval channel; an additional 11 days with Cw missing.
- Process and observation covariance are explicit in the runner.

## Synthetic smoke result
- LAI RMSE: 0.0233 m² m⁻².
- Cw RMSE: 0.000351 cm.
- Relative storage RMSE: 0.0198.
- 18 days with both observation channels missing.
- Minimum smoothed covariance eigenvalue: 3.18e-7 (positive).

This is a matched-simulator implementation smoke test, not independent validation or calibrated uncertainty.

## Run
\`\`\`bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/13_kalman_smoother/run_synthetic.py
\`\`\`

## Limitations / next steps
Process coefficients are illustrative and uncalibrated. Experiment 15 tests local pulse magnitude/time sensitivity, but the EKF still does not estimate hidden irrigation inputs. Test with PROSAIL-derived observations, weather forcing and misspecified parameters before interpreting field trajectories.


## Implementation audit — 2026-12-21

A multi-pixel equivalence audit exposed defects in the batched implementation that were not visible in the original single-pixel synthetic smoke: (1) the transition Jacobian wrote derivatives along the wrong matrix axis and used `delta` rather than `2 * delta` for a central difference; (2) innovation/covariance writes used advanced indexing that either collapsed the channel dimension or modified a temporary copy. These have been corrected. New regression tests compare batched and single-pixel filtered/predicted covariances, innovations, smoothed states, partial-channel handling, chunk-size invariance, and the reference finite-difference Jacobian. The latest CI run is pending; do not treat this implementation audit as field validation.
