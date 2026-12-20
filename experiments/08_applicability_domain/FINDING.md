# Experiment 08 — Finding

**Status: implementation and GitHub Actions CPU smoke pilot pass; full challenge execution pending.**

Research question: can a frozen CWC candidate abstain on spectra outside its synthetic training domain?

Two spectral-domain detectors are compared: standardized 10-neighbour distance and IsolationForest anomaly score. Each threshold is the 99th percentile of an independent in-domain validation set. The kNN detector is the deployable default; IsolationForest is a comparator. A separate latent-parameter oracle reports normalized support violation and per-parameter flags but is unavailable for real satellite pixels.

Challenges include in-domain, near-boundary, single-parameter and joint extrapolation, Cw–LAI rank-dependence shift, spectral noise, B11 bias, missing bands and invalid reflectance. Per-sample predictions and reason codes, false acceptance/rejection by detector and challenge, latent parameter diagnostics and coverage-risk curves are retained.

The bundle is versioned and records the feature schema, training-domain hash, SRF hash, candidate hash, NDMI-baseline hash, and validation-only threshold provenance. The candidate and NDMI calibration are frozen from Experiment 06. No target CWC is used by a detector at inference.

**Software smoke evidence only:** GitHub Actions (Ubuntu 26.04, Python 3.11.18), n=16 train and n=16 validation, seed 8008; wall 2.13 s. Validation-derived thresholds were kNN=9.9268 and IsolationForest=0.5956 for this tiny smoke sample only; these values are not deployable research thresholds. This is not the user's Fedora micromamba geo environment.

Target: green-leaf canopy CWC (kg m⁻² ground), not EWT, RWC or total plant water. Synthetic OOD stress ranges are not empirical crop priors. Domain scores are not prediction intervals.

**No full challenge result or real-scene validity claim is available yet.**


## Latent-oracle support definition correction

The latent oracle now compares challenge parameters with the declared PROSAIL training-domain bounds (`retrieval_core.BOUNDS`), not the finite training sample's observed minima/maxima. Empirical extrema would incorrectly label valid near-boundary interpolation points as OOD simply because a finite LHS design did not sample the exact endpoints. The regression test now verifies that values near declared bounds remain in-domain while values outside those bounds are flagged. This is a synthetic oracle correction; it does not affect the deployable spectral detector or its validation-only threshold.
