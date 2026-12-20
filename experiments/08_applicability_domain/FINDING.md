# Experiment 08 — Finding

**Status: implementation and focused tests pass in GitHub Actions; full challenge execution pending.**

Research question: can a frozen CWC candidate abstain on spectra outside its synthetic training domain?

Two spectral-domain detectors are compared: standardized 10-neighbour distance and IsolationForest anomaly score. Each threshold is the 99th percentile of an independent in-domain validation set. The kNN detector is the deployable default; IsolationForest is a comparator. A separate latent-parameter oracle reports normalized support violation and per-parameter flags but is unavailable for real satellite pixels.

Challenges include in-domain, near-boundary, single-parameter and joint extrapolation, Cw–LAI rank-dependence shift, spectral noise, B11 bias, missing bands and invalid reflectance. Per-sample predictions and reason codes, false acceptance/rejection, detector comparison and coverage-risk curves are retained.

The candidate and NDMI calibration are frozen from Experiment 06. No target CWC is used by a detector at inference. The bundle records feature schema and frozen candidate/baseline hashes.

Target: green-leaf canopy CWC (kg m⁻² ground), not EWT, RWC or total plant water. Synthetic OOD stress ranges are not empirical crop priors. Domain scores are not prediction intervals.

**No full challenge result or real-scene validity claim is available yet.**
