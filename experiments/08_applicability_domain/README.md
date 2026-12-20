# Experiment 08 — Applicability domain

Builds independent synthetic in-domain, near-boundary, single-parameter and joint extrapolation, Cw–LAI distribution-shift, spectral-noise, band-bias and invalid-input challenges.

Two spectral detectors are compared: standardized 10-neighbour distance and IsolationForest anomaly score. Both thresholds are fixed at the 99th percentile of an independent in-domain validation set. The deployable bundle uses kNN; IsolationForest is a comparator. A separate latent-parameter oracle reports per-parameter support violations but is not deployable to satellite imagery.

Pilot:
```bash
micromamba run -n geo python experiments/08_applicability_domain/src/experiment.py \
  --n 64 --out experiments/08_applicability_domain/outputs/pilot_<unique>
```
Outputs include per-sample detector/oracle scores, reason codes, false acceptance/rejection, detector comparison, coverage-risk curve, challenge manifest and a versioned frozen kNN bundle. The bundle records candidate and baseline hashes and feature schema.

Hard-invalid input is rejected; no target CWC is used at inference. Domain scores are not prediction intervals. All thresholds are synthetic-domain thresholds, not field or real-scene validity claims.
