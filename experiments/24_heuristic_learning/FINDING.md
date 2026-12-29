# FINDING — Exp24 Heuristic Learning prototype

Status: executed 2026-12-27 (overnight stream 6). Synthetic evidence only.

## Design
Data: Exp20 `lut_final_mix.npz` (40k domain-randomized PROSAIL spectra,
10 bands; targets CWC kg/m2, CCC g/m2). Split 28k/6k/6k, seed 20261227.
Iterations chosen on validation; test touched once.
- v1: closed-form ridge on physics indices (NDVI, NDII, GVMI, NDRE, CIrededge,
  CIgreen, EVI, SAVI, SWIR ratios, brightness, B11/B12/B8A). No gradient descent.
- v2: + NDVI-regime gates (<0.25 / 0.25-0.55 / >=0.55 piecewise ridge) and
  index interactions, after v1 validation residuals grew with NDVI regime
  (CWC RMSE 0.056 / 0.086 / 0.109).
- v3: v2 + feature clipping to train 0.5-99.5 percentiles, alpha 10, after
  v2 collapsed under spectral stress (feedback loop must include stress tests).
Baselines: LUT_top40 shape distance; MLP (128,64), max_iter 40, early stopping
(ConvergenceWarning: not converged; CPU contention with parallel streams).
Stress: gain log-sd 0.06/0.03, blue-decaying haze to 0.10, tilt +-0.05, noise 0.01.
Env: priors-env Python 3.12.3, numpy 2.5.5, scikit-learn 1.10.0 (geo unavailable).
Runtime 69.2 s for final run.

## Results (test RMSE; CWC kg/m2 / CCC g/m2)
| model | clean CWC | clean CCC | stress CWC | stress CCC |
|---|---|---|---|---|
| heuristic v1 index ridge | 0.099 | 0.339 | 0.185 | 0.553 |
| heuristic v2 gated | 0.088 | 0.323 | 0.287 | 0.618 |
| heuristic v3 gated+clipped | 0.092 | 0.335 | 0.228 | 0.514 |
| MLP (128,64) | 0.081 | 0.247 | 0.246 | 0.666 |
| LUT_top40 shape | 0.093 | 0.276 | 0.183 | 0.538 |

v2 90% interval (clean-validation residuals by regime): coverage clean
0.907 CWC / 0.894 CCC; stress 0.462 / 0.590 — clean-calibrated intervals
do not transfer under domain shift.

## Interpretation
Supports: an explicit index/rule program can match LUT on clean synthetic
CWC (v2 0.088 vs 0.093) at trivial CPU cost and full interpretability;
simple v1 is nearly as stress-robust as LUT for CWC.
Does not support: replacing LUT/MLP. MLP wins clean both targets; LUT wins
stress CWC and carries intrinsic neighbour uncertainty; gated rules
extrapolate badly under shift unless clipped/regularized, and even then
trail LUT on stress CWC. Best role: interpretable baseline, residual/
feature construction, selective-prediction and sanity-check layer inside
the hybrid — with stress tests in the iteration loop (the actual HL lesson).
No field accuracy, no real-data claim; SL2P not used here.
