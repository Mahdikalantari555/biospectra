# BioSpectra — Experiments 07–09: Results, Methodology, and MSc Thesis Guidance

**Repository:** Mahdikalantari555/biospectra  —  **Branch:** main  —  **Commit:** 61aff01 (+ this commit)
**Execution date:** 2026-12-20  —  **Environment:** micromamba `geo`, Python 3.11.18, Fedora 45, CPU-first, 20 cores, 23 GiB RAM
**Packages:** numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, scikit-learn 1.9.1, rasterio 1.4.4, prosail 2.0.5, matplotlib 3.11.2

---

## 1. Executive summary

Experiments 07 (stability), 08 (applicability domain) and 09 (Sentinel-2 L2A transfer) were executed on a Fedora workstation using the micromamba `geo` environment. All three experiments ran to completion.

Key scientific findings:
- **Exp 07:** The frozen sparse symbolic candidate beats the frozen NDMI baseline on average (38/40 successful replicates) but is **structurally unstable**: term selection turns over across seeds, coefficients flip sign, and 2/20 independent Panel B triplets suffer catastrophic overfit (RMSE up to 4.39 vs NDMI ≈ 0.54).
- **Exp 08:** The deployable kNN detector (threshold at the 99th validation percentile) has AUROC ≈ 0.54 and ~95–99% false acceptance on extrapolation challenges — it reliably rejects only structurally invalid inputs (NaN, out-of-range reflectance), not out-of-distribution spectra. An honest negative result.
- **Exp 09:** Three real Sentinel-2 L2A S2B scenes processed with frozen inference (no refit/tune); hash verification passed; QA rasters generated. Candidate tracks NDMI (r≈0.88). No ground truth → no accuracy claim. S2B transfer is exploratory (candidate discovered with S2A SRF).

All evidence is synthetic (Exp 07–08) or real-sensor-but-ungrounded (Exp 09). No field-measured CWC reference exists. These findings are presented honestly, including negative results, per scientific integrity.

---

## 2. Methodology

### 2.1 Shared foundations

- **Forward model:** PROSAIL (PROSPECT-D + 4SAIL), version 2.0.5, factor "SDR", fixed geometry (tts=30°, tto=0°, psi=0°), typelidf=2. Reflectance clipped to [0,1] (physical bound).
- **Target:** green-leaf canopy water content `CWC [kg m⁻²] = 10 × Cw[cm] × one-sided green LAI`. Excludes stem/sheath water. Cw ≠ EWT ≠ RWC ≠ total vegetation water.
- **Sentinel-2 band order (locked):** B2 B3 B4 B5 B6 B7 B8 B8A B11 B12.
- **SRF:** ESA Sentinel-2 MSI SRF v5 (per-platform CSV: S2A/S2B/S2C). Trapezoidal integration weights precomputed once per SRF.
- **Sampling:** independent Latin Hypercube (LHS) over declared PROSAIL bounds (`retrieval_core.BOUNDS`); distinct seeds per design; no noisy-replica leakage.

Retrieval bounds (shared): cw [1e-4, 0.05], cab [0,100], car [0,30], cm [1e-3,0.03], n [1,3], lai [0.05,8], lidfa [0,90], hspot [0,1], rsoil [0,2], psoil [0,1].

### 2.2 Experiment 07 — Stability analysis

**Design:** three panels, seed 7007, n_train=512, n_validation=256, n_test=512, n_reference=512.

- **Panel A (repeated seeds):** 20 independent training seeds (`seed = 7007 + 1009·i`), shared independent validation and locked test partitions held fixed across replicates.
- **Panel B (independent triplets):** 20 independent train/validation/test triplets, each with its own seed; no overlap between splits.
- **Panel C (prior sensitivity):** 5 declared synthetic scenarios (reference_uniform; alternative Cw–LAI support; weak/moderate positive Cw–LAI rank dependence ρ=0.3/0.6; dense-canopy stress), one realization each — descriptive only, not statistical prior uncertainty.

**Procedure per fit:** training-only StandardScaler; Lasso over a symbolic grammar (base bands + 8 indices + squares + pairwise products + selected protected ratios); validation-only alpha sweep (1e-4 … 1e-1); non-converged fits excluded from selection; best model by (validation RMSE, active-term count). Candidate = frozen Experiment 06 sparse symbolic-basis model. Baseline = frozen NDMI affine calibration (intercept −0.1178, slope 3.3346) from Experiment 06, never recalibrated.

**Metrics:** per-replicate candidate vs NDMI RMSE/MAE/bias on locked test; paired bootstrap (1000) delta-RMSE/MAE CIs; term inclusion frequency; coefficient sign/magnitude stability; prediction agreement on a common reference design; term-collinearity; alpha sweeps; runtime/RSS.

**Execution:** 478.7 s wall, peak RSS ≈ 361 MB, 0 failed replicates.

### 2.3 Experiment 08 — Applicability domain

**Design:** seed 8008, n_train=512, n_validation=512, full n=512 challenge design.

**Detectors compared:**
- Deployable: standardized 10-neighbour distance (kNN), threshold = 99th percentile of independent in-domain validation.
- Comparator: IsolationForest, threshold = 99th percentile of same validation set.
- Latent oracle (diagnostic only, NOT deployable): normalized support violation vs declared PROSAIL bounds (not empirical sample extrema).

**Challenges (512 samples each):** in_domain; near_boundary; 7 single-parameter extrapolations (cw, lai, cab, cm, n, rsoil, psoil); joint cw–lai–rsoil extrapolation; Cw–LAI positive rank shift (ρ=0.7); spectral noise (σ=0.005); B11 band bias (+0.015); missing B2 (NaN); invalid reflectance (1.3).

**Rules:** training-only feature scaling; validation-only threshold calibration; no target CWC at detector inference; invalid inputs rejected (not clamped); latent oracle diagnostic-only.

**Bundle:** versioned kNN detector bundle (`detector_bundle.npz`, version 1.0) recording feature schema (`s2_l2a_10band_8index_v1`), feature names/order, training/validation seeds, threshold, quantile, and SHA-256 of candidate, baseline, SRF, and training domain.

**Execution:** 21.6 s wall.

### 2.4 Experiment 09 — Sentinel-2 L2A transfer

**Inventory:** three real Sentinel-2 L2A products located under `/home/mahdi/RS/Thesis/Data/s2_l2a/` (GeoTIFF bands + MTL.json, not standard SAFE), all S2B, tile 39RTQ, EPSG:32639:

| Product | Date | Platform | Baseline | Cloud cover | B11 grid | SCL |
|---|---|---|---|---|---|---|
| sentinel_20200106_39RTQ_2T234503 | 2020-01-06 | S2B | 02.12 | 15.7% | 20 m | yes |
| sentinel_20200724_39RTQ_7T094453 | 2020-07-24 | S2B | 02.12 | 6.8% | 20 m | yes |
| sentinel_20211226_39RTQ_8T121313 | 2021-12-26 | S2B | 04.00 | 1.9% | 20 m | yes |

**Protocol deviations documented:**
- Scene 3 (baseline 04.00) lacks BOA_ADD_OFFSET metadata; Experiment 09 refuses zero-offset assumption for baseline ≥04.00. Scene 3 run with **zero BOA offsets assumed**, explicitly flagged. Scenes 1–2 (baseline 02.12 < 04.00) use zero offsets legitimately.
- All scenes S2B; candidate/detector discovered with S2A SRF → exploratory transfer; S2A SRF-hash match not enforced for S2B.

**Frozen inference per scene:** BOA reflectance = (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE applied once; DN=0 treated as NO_DATA before bilinear resampling to the B11 20 m grid (single resampling); SCL nearest-neighbour; cloud/shadow/snow masking with 2-px cloud-edge buffer; frozen candidate + frozen detector bundle (hash-verified; no refit/tune).

**Outputs per scene:** CWC raster, NDMI raster, domain-score raster, acceptance mask, reason-code raster, run_metadata.json (full provenance incl. hashes). Negative CWC values not clipped.

---

## 3. Results

### 3.1 Experiment 07 — Stability

| Panel | Result | Outcome |
|---|---|---|
| A (repeated seeds) | 20/20 success | Candidate beats NDMI in all 20 (win freq 1.0); median candidate RMSE 0.459 vs NDMI 0.578; delta_RMSE median −0.119; paired-bootstrap CI excludes 0 in 100% |
| B (independent triplets) | 18/20 success, **2 catastrophic failures** | Candidate beats NDMI in 18/20 (win freq 0.90); median delta_RMSE −0.147; but replicate 19 (seed 226178) RMSE 1.37 and replicate 3 (seed 210034) RMSE 4.39 vs NDMI ≈ 0.54 |
| C (prior sensitivity) | 5 scenarios, 1 realization each | All favor candidate over NDMI (delta_RMSE −0.153 to −0.282); descriptive only |

**Stability diagnostics:**
- Term inclusion: 115 distinct terms tracked; only 1 term at inclusion frequency 1.0 (Panel B); high term turnover — selection is seed-dependent.
- Coefficient signs: several terms flip sign (sign consistency 0.50), e.g. `(NDMI_B8A_B11)/(NDVI_B8A_B4)` in both panels.
- Prediction agreement (common reference design): pairwise correlation ≈ 0.95–0.999, pairwise RMSE up to 0.28; per-sample prediction SD ≈ 0.07–0.12 kg m⁻².

**Conclusion:** Candidate predictively favorable on average but **structurally unstable** (term turnover, sign flips, 2/20 Panel B failures). Predictive stability holds conditional on a successful fit; structural stability does not.

### 3.2 Experiment 08 — Applicability domain

Detector comparison (99th-percentile validation thresholds):

| Detector | Threshold | False rejection (in-domain) | False acceptance (OOD) | AUROC | Balanced accuracy |
|---|---|---|---|---|---|
| kNN_10 (deployable) | 5.9810 | 0.0107 | 0.9847 | 0.540 | 0.502 |
| IsolationForest (comparator) | 0.6241 | 0.0088 | 0.9803 | 0.485 | 0.505 |

Challenge performance (kNN): in-domain acceptance 0.992; near-boundary 0.986 (correctly accepted); single-parameter extrapolations accepted 0.947–0.996 (false acceptance 95–99%); spectral noise / B11 bias / rank shift accepted ≈0.98–0.99. Only invalid inputs (missing B2, reflectance 1.3) correctly rejected (acceptance 0.0).

**Conclusion:** The kNN detector does **not** reliably distinguish OOD spectra from in-domain spectra (AUROC ≈ 0.54 ≈ chance). It rejects only structurally invalid inputs. Honest negative result: detector demonstrates inadequate OOD behavior for deployment.

Bundle generated and hash-verified loadable by Experiment 09 (candidate/baseline/SRF hashes match Experiment 06).

### 3.3 Experiment 09 — Sentinel-2 L2A

All three scenes processed with frozen inference; hash verification passed.

| Scene | Pixels | Accepted | Accepted frac | SCL masked | Cloud edge | OOD abstained | CWC range (kg m⁻²) | Wall |
|---|---|---|---|---|---|---|---|---|
| 20200106 | 538,755 | 515,917 | 0.9576 | 3,121 | 3,035 | 16,678 | −0.811 … 4.928 | 5.8 s |
| 20200724 | 538,755 | 515,591 | 0.9570 | 2,299 | 9,361 | 11,504 | −0.158 … 3.116 | 5.3 s |
| 20211226 | 538,755 | 513,981 | 0.9540 | 0 | 0 | 24,774 | −0.462 … 2.560 | 5.6 s |

**Comparative diagnostics (exploratory S2B transfer):** Pearson r of candidate CWC vs standard indices on accepted pixels:

| Index | 20200106 | 20200724 | 20211226 |
|---|---|---|---|
| NDMI (frozen) | 0.881 | 0.882 | 0.876 |
| NDWI | 0.845 | 0.832 | 0.818 |
| MSI (|r|) | 0.848 | 0.872 | 0.852 |
| GVMI (|r|) | 0.848 | 0.872 | 0.852 |
| NDVI | 0.757 | 0.711 | 0.758 |
| NDRE | 0.745 | 0.661 | 0.757 |
| NMDI (|r|) | 0.331 | 0.439 | 0.301 |

Candidate tracks frozen NDMI closely (r≈0.88) — largely an NDMI-like sparse model. Negative CWC minima on accepted pixels (not clipped) indicate the frozen linear model extrapolating below zero on dark/low-water pixels; output is a green-leaf canopy water proxy, not absolute CWC.

**No ground truth → no accuracy claim.** S2B transfer exploratory (candidate discovered with S2A SRF).

---

## 4. Cross-experiment scientific audit

| Audit check | Result |
|---|---|
| Exp 07 stability vs frozen candidate | Contradicts a "stable" claim: 2/20 Panel B failures, term turnover, sign flips. Predictively favorable on average, structurally unstable. |
| Exp 08 detector defensibility | Not defensible as a deployable OOD detector (AUROC ≈ 0.54, 95–99% false acceptance on extrapolation). Valid near-boundary acceptance but accepts nearly all extrapolation. |
| Exp 09 uses exactly frozen artifacts | Verified on all 3 scenes: candidate/baseline/SRF hashes match; bundle loads without refit/recalibration. S2A SRF-hash match not enforced for S2B (documented). |
| Data leakage train/val/test | None: independent LHS designs, distinct seeds; Panel B fully independent triplets; baseline calibration fit on train only. |
| Seeds/partitions traceable | Recorded in each summary.json and replicate_metrics.csv. |
| Hashes/manifests consistent | Verified: candidate `3169ed4d...`, baseline `b238de74...`, SRF `6bbac657...` (S2A) / `e9a73c4f...` (S2B) identical across Exp 07/08/09. |
| Failed runs preserved | Exp 07 `failed_replicates.csv` records 2 Panel B failures; not hidden. |
| Claims match evidence | All evidence labeled synthetic (07–08) or real-sensor-ungrounded (09); negative results reported honestly. |

Evidence categories kept separate: synthetic PROSAIL = controlled model-based; real Sentinel-2 = sensor transfer (no accuracy claim); no independent measured CWC.

---

## 5. Reproducibility

| Item | Detail |
|---|---|
| Git commit at start | fdc545c |
| Git commit at completion | 61aff01 (+ this commit) |
| Environment | micromamba `geo`, Python 3.11.18, CPU-first |
| Exp 07 command | `micromamba run -n geo python -X utf8 experiments/07_stability/src/experiment.py --replicates 20 --out ...` (478.7 s, 361 MB RSS) |
| Exp 08 command | `micromamba run -n geo python -X utf8 experiments/08_applicability_domain/src/experiment.py --n 512 --out ...` (21.6 s) |
| Exp 09 command | `micromamba run -n geo python -X utf8 experiments/09_real_sentinel2/src/experiment.py --bands-json ... --metadata ... --scl ... --detector ... --srf ... --out ...` (~5–6 s per scene) |
| Seeds | Exp 07: 7007; Exp 08: 8008; Exp 09: deterministic per scene |
| Test suites | Backend 112 passed; Exp 07: 4; Exp 08: 3; Exp 09: 9; Exp 06: 23 — all pass |
| CI | GitHub Actions `experiments07-09-tests`: success on commit 61aff01 |

Large per-sample intermediate arrays (`reference_predictions.csv`, `challenge_predictions.csv`) and raster/PNG outputs are retained locally but not committed (size policy). Reproduction commands documented above.

---

## 6. Limitations

- All Exp 07–08 evidence is synthetic PROSAIL; no independent measured CWC reference; no field validation.
- Exp 08 Panel C: one realization per scenario — descriptive, not statistical prior uncertainty.
- Exp 09: no ground truth; S2B exploratory transfer (candidate discovered with S2A SRF); scene 3 used a documented zero-BOA-offset deviation; viewing geometry recorded but not corrected; no absolute CWC accuracy claim.
- Detector bundle trained on one n=512 design — threshold descriptive for that design.
- Negative CWC values not clipped; interpreted as model proxy only.

---

## 7. Suggestions to make this an acceptable MSc Thesis in Remote Sensing

To elevate this work to an acceptable MSc thesis in Remote Sensing, the following gaps should be addressed:

### 7.1 Secure independent ground-truth CWC data (critical)
The thesis currently has **no validation against measured CWC**. This is the single largest weakness.
- Collect or acquire field-measured leaf equivalent water thickness (EWT/Cw) and canopy LAI for the Sentinel-2 overpass dates, then compute reference CWC = 10 × Cw × LAI.
- If field campaigns are not feasible, use published plot-level CWC/LAI/EWT datasets (e.g., from fluxnet, agricultural experiment stations, or published spectral libraries) with clearly cited DOIs and spatial/temporal support matching the Sentinel-2 pixels.
- Report pixel-level vs plot-level support mismatch explicitly; do not claim point-to-pixel equivalence without addressing the scale gap.

### 7.2 Address Experiment 08 detector inadequacy
The kNN detector fails to detect OOD spectra (AUROC ≈ 0.54). For a thesis, either:
- Replace/augment the detector with a physically-grounded OOD test (e.g., PROSAIL forward-model inversion residual, retrieval RMSE threshold, or biophysical plausibility bounds on CWC), OR
- Re-frame the thesis contribution: the detector is a *diagnostic* distance-to-training-domain, not an operational OOD filter — clearly state this limitation and do not claim operational applicability-domain gating.

### 7.3 Stabilize Experiment 07 candidate selection
2/20 Panel B catastrophic failures indicate unstable sparse selection. For a thesis:
- Increase training sample size or use stability selection (resampling-based term inclusion) to report only terms stable across ≥ e.g. 70% of resamples.
- Report coefficient stability intervals and sign-consistency; exclude sign-flipping terms from the final model.
- Consider a smaller, more interpretable grammar with stronger physical priors (e.g., prioritize NDMI-like terms).

### 7.4 Expand Experiment 09 beyond three S2B scenes
- Acquire multiple Sentinel-2 scenes across seasons and crop types (S2A and S2B/S2C) to assess temporal transfer and platform effects.
- Enforce the S2A SRF-hash match for S2A scenes; treat S2B/S2C as a clearly-labeled exploratory transfer experiment with a sensitivity analysis (S2A-trained vs S2B-trained SRF).
- Add cloud/shadow/snow QA validation (e.g., compare SCL masks against Fmask or QA60 where available).

### 7.5 Rigorous accuracy assessment
Once ground truth exists:
- Report RMSE, MAE, bias, R², and Pearson/Spearman correlation between estimated and reference CWC.
- Stratify by CWC range, LAI, crop type, and land-cover class.
- Report uncertainty (bootstrap or retrieval covariance) and coverage of prediction intervals.
- Compare candidate vs NDMI vs other indices (NDWI, GVMI, MSI) on the *same* ground-truth pixels with paired statistical tests.

### 7.6 Thesis structure recommendations
1. **Introduction:** remote-sensing water retrieval, PROSAIL, Sentinel-2, CWC definition and units (Cw vs CWC vs RWC vs total water).
2. **Materials & methods:** study area, Sentinel-2 data (products, dates, preprocessing), PROSAIL setup, band order, SRF, target definition.
3. **Candidate model:** Experiment 06 symbolic regression, grammar, Lasso, validation-only alpha selection, frozen artifacts.
4. **Stability (Exp 07):** panels, results, structural vs predictive instability, comparison to NDMI.
5. **Applicability domain (Exp 08):** detectors, thresholds, challenges, honest negative result, bundle.
6. **Sentinel-2 transfer (Exp 09):** inventory, radiometry, QA, frozen inference, comparative indices, limitations.
7. **Validation against ground truth:** (new chapter, once data acquired).
8. **Discussion:** evidence categories, limitations, negative results, scaling, uncertainty.
9. **Conclusion & recommendations:** what is supported vs not supported; future work.

### 7.7 Data & code management
- Commit code and small result tables (CSV/JSON summary) — already done.
- Do **not** commit large rasters (GeoTIFF) or PNGs to Git; archive them locally (e.g., `outputs/`) and record paths, sizes, and SHA-256 in the thesis appendix.
- Preserve raw Sentinel-2 products outside Git; record acquisition source, date, processing baseline, and checksums.
- Record exact environment (micromamba `geo`, package versions) and random seeds for full reproducibility.

---

## 8. Files committed (this session)

- `experiments/07_09_execution_report.md` — comprehensive execution report (this document's core)
- `experiments/09_real_sentinel2/FINDING.md` — Experiment 09 finding (real-scene execution)
- `experiments/09_real_sentinel2/outputs/scene_*/run_metadata.json` — per-scene provenance (hashes, counts, QA)
- `experiments/09_real_sentinel2/outputs/comparison_pngs/*_comparison_stats.json`, `all_comparison_stats.json` — index-vs-CWC statistics

**Not committed (per policy):** GeoTIFF rasters (`.tif`), PNG images (`.png`), large intermediate arrays, raw Sentinel-2 imagery. These remain locally under `experiments/09_real_sentinel2/outputs/` with paths and hashes recorded in `run_metadata.json`.
