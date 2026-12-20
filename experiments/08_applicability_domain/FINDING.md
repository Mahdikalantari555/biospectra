# Experiment 08 — Finding

**Status: implemented; pending local tests and execution.**

Research question: can a frozen CWC candidate abstain on spectra outside its synthetic training domain?

Deployable detector: standardized k-nearest-neighbour distance on the ten reflectance bands plus nine named spectral indices. Training-only scaler; threshold fixed at validation 99th percentile. Synthetic latent-parameter extrapolation is separately labelled oracle challenge evidence. Invalid/non-finite/out-of-range reflectance is a hard rejection.

Target: green-leaf canopy CWC (kg m⁻² ground), not EWT, RWC or total plant water. The candidate and NDMI calibration are frozen from Experiment 06. No target CWC is used by the detector at inference.

Outputs: per-sample scores/predictions/reason codes, coverage-risk curve, false acceptance/rejection and deployable detector bundle.

Limitations: synthetic-only; OOD numerical stress ranges are not empirical crop priors; distance is not calibrated uncertainty. Pending independent local execution and threshold review.
