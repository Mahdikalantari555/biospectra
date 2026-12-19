# Experiment 03 — Robustness benchmark

Synthetic benchmark for hierarchical PROSPECT-D + 4SAIL inversion of Sentinel-2 Cw.
It tests matched-model recovery, geometry mismatch, soil mismatch, PROSPECT-5 vs
PROSPECT-D structural mismatch, and a combined perturbation. Optional per-detector
ISRF sensitivity uses the shared ESA V1 detector NPZ files.

## Stages

1. Cw only.
2. Cw + Cab + Car + Cm + N.
3. Add LAI + LIDFa + hotspot.
4. Add soil brightness/mixture. Geometry remains known/fixed.

A MAP-like weak Gaussian stabilizer is applied to released nuisance parameters.
Multi-start dispersion and a local Jacobian covariance approximation are reported
separately. The covariance approximation is diagnostic, not a calibrated posterior.
Synthetic retrieval error is not field validation.

## Run

```bash
python -m pip install -e ".[test]"
python src/experiment.py --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --samples 24 --starts 3 --out outputs/pilot
```

Add detector spread (S2A shown):
```bash
python src/experiment.py --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --detector-npz ../../experiments/shared/sentinel2_srf_v5/isrf_per_detector_s2a_v1.npz --detector-cases 4 --samples 24 --starts 3 --out outputs/detector_pilot
```

Outputs: per-case CSV, summary JSON, Cw recovery/error figures, and optional
per-detector sensitivity CSV/figure. CPU cost scales approximately with
samples × scenarios × starts × released parameter stages.
