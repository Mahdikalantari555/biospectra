# Experiment 08 — Finding

**Status: EXECUTED (full n=512 synthetic challenge). Synthetic PROSAIL evidence only. Honest negative result: the deployable kNN detector does NOT reliably distinguish OOD spectra from in-domain spectra.**

Research question: Can a frozen CWC candidate abstain on spectra outside its synthetic training domain, using a deployable spectral-domain detector?

## Experimental design

- Full documented challenge design with n=512 training and n=512 validation samples per design, seed 8008.
- Two spectral detectors compared: standardized 10-neighbour distance (kNN, deployable default) and IsolationForest (comparator). Both thresholds fixed at the 99th percentile of an independent in-domain validation set (validation-only calibration; no target CWC used at inference).
- A separate latent-parameter oracle reports normalized support violation against the DECLARED PROSAIL bounds (`retrieval_core.BOUNDS`), not empirical sample extrema. The oracle is diagnostic only and is NOT deployable on satellite imagery.
- Challenges (512 samples each): in_domain, near_boundary, 7 single-parameter extrapolations (cw, lai, cab, cm, n, rsoil, psoil), joint_cw_lai_soil_extrapolation, cw_lai_positive_rank_shift (rho=0.7), spectral_noise_0.005, b11_band_bias_0.015, missing_b2, invalid_reflectance.
- Invalid inputs (missing_b2 with NaN, invalid_reflectance with 1.3) are rejected via `hard_invalid`; no silent clamping.
- The kNN detector bundle is versioned (`bundle_version=1.0`) and records feature schema, training-domain hash, SRF hash, candidate hash, NDMI-baseline hash, validation threshold provenance.

## Actual execution configuration

Command:
```
micromamba run -n geo python -X utf8 experiments/08_applicability_domain/src/experiment.py \
  --n 512 --out experiments/08_applicability_domain/outputs/main_20261220_full
```
- seed 8008, n_train=512, n_validation=512
- SRF: S2A `srf_v5_s2a_msi.csv` (sha256 `6bbac657...faca0`)
- Candidate sha256: `3169ed4d...22f8626`; Baseline sha256: `b238de74...935c9e`
- Environment: micromamba `geo`, Python 3.11.18, Fedora 45, CPU-first
- Wall time: 21.6 s; peak RSS modest (sklearn in-process)
- Git commit at execution: fdc545c

## Required metrics

**Detector comparison (validation thresholds at 99th percentile):**

| Detector | Threshold | False rejection (in-domain) | False acceptance (OOD) | AUROC | Avg Precision | Balanced Accuracy |
|---|---|---|---|---|---|---|
| kNN_10 (deployable) | 5.9810 | 0.0107 | 0.9847 | 0.540 | 0.867 | 0.502 |
| IsolationForest (comparator) | 0.6241 | 0.0088 | 0.9803 | 0.485 | 0.851 | 0.505 |

**Challenge performance (kNN):**
- in_domain: acceptance 0.992, false rejection 0.008 (threshold calibrated to ~1%)
- near_boundary: acceptance 0.986 — valid near-boundary points accepted (declared-bounds oracle correctly keeps them in-domain)
- Single-parameter extrapolations: acceptance 0.947–0.996 — **false acceptance 95–99%**; the detector does NOT reject extrapolated spectra
- cw_lai_positive_rank_shift: acceptance 0.990 — not detected
- spectral_noise_0.005: acceptance 0.980 — not detected
- b11_band_bias_0.015: acceptance 0.982 — not detected
- missing_b2: hard_invalid=1.0, acceptance 0.0 — correctly rejected
- invalid_reflectance: hard_invalid=1.0, acceptance 0.0 — correctly rejected

**Interpretation:** The detector reliably rejects only structurally invalid inputs (NaN, reflectance outside [-0.1, 1.2]). It does NOT detect single-parameter or joint extrapolation, distribution shift, spectral noise, or band bias. AUROC ≈ 0.54 (kNN) and ≈ 0.48 (IsolationForest) indicates no meaningful separation between in-domain and OOD challenges.

**Coverage–risk:** Computed on the independent in-domain challenge using validation-only thresholds. Coverage decreases as the score quantile tightens; RMSE on accepted in-domain samples is the diagnostic.

## Detector bundle

- Path: `experiments/08_applicability_domain/outputs/main_20261220_full/detector_bundle.npz` (78,666 bytes)
- Bundle version: 1.0
- Detector: knn_10 (standardized 10-neighbour distance)
- Threshold: 5.9810 (99th percentile of independent validation)
- Feature names/order: `R_B2..R_B12` + 8 indices (NDMI_B8A_B11, NDWI_B8A_B12, MSI_B11_B8A, GVMI_B8A_B11, NMDI_B8A_B11_B12, NDVI_B8A_B4, NDRE_B8A_B5, NDRE_B8A_B6, NDRE_B8A_B7)
- Feature schema version: `s2_l2a_10band_8index_v1`
- Training seed: 8008; Validation seed: 8009
- candidate_sha256: `3169ed4d...22f8626`
- baseline_sha256: `b238de74...935c9e`
- srf_sha256: `6bbac657...faca0`
- training_domain_sha256: `37436e75...def03f38a5ea`
- Bundle sha256: `97a9c0ee254da8dfb998dfc156a873714665a50d175722c762edd0635abd5fc0` (the .npz file)

## Experiment 09 load check

Verified: Experiment 09 loads the exact bundle without refitting or recalibration — it checks `bundle_version==1.0`, `feature_schema_version==s2_l2a_10band_8index_v1`, `detector_name==knn_10`, candidate/baseline/SRF hash match, and feature-name/order contract. A synthetic-scene end-to-end run confirmed the bundle loads and frozen inference executes.

## Scientific interpretation

- The detector is a spectral-distance-to-training-domain measure, not an OOD detector with meaningful discrimination. AUROC ~0.54 means it performs no better than chance at separating in-domain from OOD spectra.
- Only hard-invalid inputs are reliably rejected. Extrapolated, shifted, noisy, and biased spectra are accepted with ~95–99% frequency.
- The latent oracle (declared-bounds support) is diagnostic-only and cannot be deployed on imagery (it requires latent PROSAIL parameters unavailable from satellite pixels).
- Domain scores are NOT prediction intervals.
- All evidence is synthetic PROSAIL-only; not field or real-scene validity claims. Synthetic stress ranges are not empirical crop priors.

## Limitations

- Synthetic challenges only; no real Sentinel-2 pixels.
- One training/validation design (n=512 each) — threshold estimates are descriptive for this design.
- kNN distance in raw band+index space does not capture the biophysical support of PROSAIL.
- The near-boundary acceptance (correct) comes at the cost of accepting nearly all extrapolation (incorrect) — the detector cannot separate them.

## Conclusion

PASS (executed). The full challenge ran and the detector bundle is generated and hash-verified loadable by Experiment 09. However, the deployable kNN detector demonstrates INADEQUATE OOD behavior: it cannot distinguish OOD spectra from in-domain spectra (AUROC ~0.54, false acceptance 95–99% on extrapolation challenges). It reliably rejects only invalid inputs. This is an honest negative finding; results are not manipulated to appear successful.

## Primary output paths

- `experiments/08_applicability_domain/outputs/main_20261220_full/detector_bundle.npz`
- `experiments/08_applicability_domain/outputs/main_20261220_full/challenge_predictions.csv`
- `experiments/08_applicability_domain/outputs/main_20261220_full/detector_comparison.csv`
- `experiments/08_applicability_domain/outputs/main_20261220_full/challenge_performance.csv`
- `experiments/08_applicability_domain/outputs/main_20261220_full/latent_parameter_diagnostics.csv`
- `experiments/08_applicability_domain/outputs/main_20261220_full/coverage_risk.csv`
- `experiments/08_applicability_domain/outputs/main_20261220_full/challenge_manifest.json`
- `experiments/08_applicability_domain/outputs/main_20261220_full/summary.json`
- `experiments/08_applicability_domain/outputs/main_20261220_full/detector_score_distributions.png`, `coverage_risk.png`
