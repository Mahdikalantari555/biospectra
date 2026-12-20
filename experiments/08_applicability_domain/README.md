# Experiment 08 — Applicability domain

Builds independent synthetic in-domain, near-boundary, single-parameter and joint extrapolation, Cw–LAI distribution-shift, spectral-noise, band-bias and invalid-input challenges.

Two spectral detectors are compared: standardized 10-neighbour distance and IsolationForest anomaly score. Both thresholds are fixed at the 99th percentile of an independent in-domain validation set. The deployable bundle uses kNN; IsolationForest is a comparator. A separate latent-parameter oracle reports normalized support violation and per-parameter flags but is not deployable to satellite imagery.

Pilot:
```bash
micromamba run -n geo python experiments/08_applicability_domain/src/experiment.py \
  --n 64 --out experiments/08_applicability_domain/outputs/pilot_<unique>
```
Outputs include per-sample detector/oracle scores, reason codes, detector and per-challenge false-accept/reject diagnostics, latent parameter support violations, coverage-risk curve, challenge manifest, a versioned frozen kNN bundle, detector_score_distributions.png and coverage_risk.png. The bundle records feature schema, training-domain, SRF, candidate and NDMI-baseline hashes, plus validation threshold provenance.

Hard-invalid input is rejected; no target CWC is used at inference. Domain scores are not prediction intervals. All thresholds and challenge ranges are synthetic-domain diagnostics, not field or real-scene validity claims.

## Full synthetic challenge run

After reviewing the pilot and selecting a unique output directory, run the pre-registered default design (512 training and 512 validation samples per design):

```bash
micromamba run -n geo python experiments/08_applicability_domain/src/experiment.py \
  --n 512 --out experiments/08_applicability_domain/outputs/main_<unique>
```

Use the resulting `detector_bundle.npz` for Experiment 09; do not refit or recalibrate the detector on satellite imagery.
