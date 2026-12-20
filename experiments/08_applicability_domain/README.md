# Experiment 08 — Applicability domain

Builds independent synthetic interpolation, near-boundary, parameter-extrapolation and spectral-corruption challenges. A standardized k-nearest-neighbour distance detector is fitted on training spectra; the threshold is the 99th percentile of an independent in-domain validation set. Hard-invalid inputs are rejected independently of distance.

Run a pilot with `micromamba run -n geo python experiments/08_applicability_domain/src/experiment.py --n 64 --out experiments/08_applicability_domain/outputs/pilot_<unique>`. Outputs include challenge predictions, coverage-risk table, detector bundle and summary. Domain scores are not prediction intervals; no field or real-scene validity is claimed.
