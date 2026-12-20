# BioSpectra — Experiments 07–09 Consolidated Execution Report

**Repository:** Mahdikalantari555/biospectra
**Branch:** main
**Git commit at experiment start:** fdc545c (docs: record latest experiment QA and smoke results)
**Working tree at start:** clean
**Execution date:** 2026-12-20
**Environment:** Fedora Linux 45 (7.3.9-300.fc45.x86_64), 20 cores, 23 GiB RAM, 309 GiB available disk
**Python:** micromamba env `geo` — `/home/mahdi/micromamba/envs/geo/bin/python` 3.11.18
**Packages:** numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, scikit-learn 1.9.1, rasterio 1.4.4, prosail 2.0.5, matplotlib 3.11.2
**Execution mode:** CPU-first. No GPU workflows. No synthetic data presented as real-world validation. No field observations fabricated.

---

## Phase A — Preflight and regression tests

| Suite | Result |
|---|---|
| `studio-app/backend` (112 tests) | 112 passed |
| `experiments/07_stability` | 4 passed |
| `experiments/08_applicability_domain` | 3 passed |
| `experiments/09_real_sentinel2` | 9 passed |
| `experiments/06_water_index_discovery` | 23 passed |

Note: `biospectra-studio-backend` was installed editable into the `geo` env so the backend tests import; this is an environment change only, no source change. PROSAIL, SRF, rasterio, GDAL, NumPy, SciPy, pandas, matplotlib all verified working. Frozen Experiment 06 artifacts present with matching hashes. No unexpected modifications.

---

## Phase B — Experiment 07: Stability Analysis (PASS)

Full 20-replicate protocol executed.

Command:
```
micromamba run -n geo python -X utf8 experiments/07_stability/src/experiment.py \
  --replicates 20 --out experiments/07_stability/outputs/main_20261220_full
```
- seed 7007, n_train=512, n_validation=256, n_test=512, n_reference=512
- Wall: 478.7 s; peak RSS: 361 MB

Results:
- Panel A (repeated seeds, fixed holdouts): 20/20 success. Candidate beats frozen NDMI in all 20 (win freq 1.0), median candidate RMSE 0.459 vs NDMI 0.578.
- Panel B (independent triplets): 18/20 success, **2 catastrophic failures** (RMSE 1.37 and 4.39 vs NDMI ~0.54) — structural instability on independent designs.
- Term inclusion: high turnover; only 1/115 terms at frequency 1.0. Coefficient signs flip (consistency 0.50) for several terms.
- Panel C (5 prior scenarios, 1 realization each): all favor candidate over NDMI, but descriptive only — not statistically reliable prior uncertainty.
- Prediction spread on reference design: ~0.07–0.12 kg m⁻² per sample.

Key conclusion: candidate predictively favorable on average but **structurally unstable** (term turnover, sign flips, 2/20 Panel B failures). See `experiments/07_stability/FINDING.md`.

Primary outputs: `experiments/07_stability/outputs/main_20261220_full/` (replicate_metrics.csv, replicate_coefficients.csv, term_inclusion.csv, coefficient_stability.csv, performance_stability.csv, prior_scenario_metrics.csv, failed_replicates.csv, prediction_agreement.csv, performance_stability.png, term_inclusion.png, summary.json).

---

## Phase C — Experiment 08: Applicability Domain (PASS — honest negative result)

Full n=512 challenge design executed.

Command:
```
micromamba run -n geo python -X utf8 experiments/08_applicability_domain/src/experiment.py \
  --n 512 --out experiments/08_applicability_domain/outputs/main_20261220_full
```
- seed 8008, n_train=512, n_validation=512
- Wall: 21.6 s

Detector comparison (99th-percentile validation thresholds):
| Detector | Threshold | False rejection (in-domain) | False acceptance (OOD) | AUROC |
|---|---|---|---|---|
| kNN_10 (deployable) | 5.9810 | 0.0107 | 0.9847 | 0.540 |
| IsolationForest (comparator) | 0.6241 | 0.0088 | 0.9803 | 0.485 |

The kNN detector reliably rejects only structurally invalid inputs (NaN, out-of-range reflectance). It does NOT detect extrapolation, distribution shift, spectral noise, or band bias (false acceptance 95–99%). **Inadequate OOD behavior — honest negative finding.** The latent oracle is diagnostic-only, not deployable.

Detector bundle generated and hash-verified loadable by Experiment 09 (candidate/baseline/SRF hashes match frozen Experiment 06 artifacts).
Bundle: `experiments/08_applicability_domain/outputs/main_20261220_full/detector_bundle.npz`
Bundle version 1.0, detector knn_10, threshold 5.9810, feature schema `s2_l2a_10band_8index_v1`.

See `experiments/08_applicability_domain/FINDING.md`.

---

## Phase D — Experiment 09: Sentinel-2 L2A (NOT RUN for real imagery)

**No local Sentinel-2 SAFE products exist.** Inventory of `data/` and the repo returned empty. Per protocol: no real imagery processed, no real-scene outputs fabricated.

All 9 synthetic integration fixtures pass. Frozen-inference pipeline verified end-to-end on a synthetic 32×32 scene: Experiment 08 detector bundle loaded (hash match — no refit/recalibration), DN=0 patch masked, SCL cloud + edge buffer applied, flat-spectrum pixels abstained as OOD (consistent with Exp 08's detector limitation). 0 pixels accepted on the synthetic scene (no CWC emitted).

Real-scene Experiment 09 requires acquiring a Sentinel-2 L2A SAFE product and running `prepare_safe_inputs.py` + `experiment.py`. See `experiments/09_real_sentinel2/FINDING.md`.

---

## Phase E — Cross-experiment scientific audit

| Check | Result |
|---|---|
| Exp 07 stability supports/contradicts frozen candidate | Contradicts a "stable" claim: 2/20 Panel B failures, term turnover, sign flips. Candidate predictively favorable on average but structurally unstable. |
| Exp 08 thresholds/detector defensible | Not defensible as a deployable OOD detector (AUROC ~0.54, 95–99% false acceptance on extrapolation). Valid near-boundary acceptance correct but comes at cost of accepting extrapolation. |
| Exp 09 uses exactly frozen candidate + detector | Verified: candidate/baseline/SRF hashes match; bundle loads without refit/recalibration. |
| Data leakage between train/val/test | None: independent LHS designs with distinct seeds; Panel B uses fully independent triplets; baseline calibration fit on train only. |
| Seeds and partitions traceable | Yes: recorded in each `summary.json` and `replicate_metrics.csv`. |
| Hashes and manifests consistent | Verified: candidate `3169ed4d...`, baseline `b238de74...`, SRF `6bbac657...` identical across Exp 07/08/09. |
| Failed runs preserved | Yes: `failed_replicates.csv` (Exp 07) records the 2 Panel B failures; not hidden. |
| Scientific claims match evidence | All evidence labeled synthetic PROSAIL-only; no field-validation, crop-specific, or real-scene accuracy claims made. Negative findings reported honestly. |

Evidence categories kept separate: synthetic PROSAIL = controlled model-based evidence; no real Sentinel-2 or independent measured CWC evidence available.

---

## Phase F — Reproducibility and report delivery

Environment and package versions recorded above. Commands executed recorded per experiment. Random seeds recorded (7007 Exp 07; 8008 Exp 08). Input data inventory: no real Sentinel-2 imagery available. Input/output hashes recorded in each `summary.json` and detector bundle. Runtime and peak RSS recorded.

### What is committed
- Experiment 07 outputs directory (`outputs/main_20261220_full/`): metrics, coefficients, term inclusion, stability tables, plots, summary, failed replicates.
- Experiment 08 outputs directory (`outputs/main_20261220_full/`): detector bundle, challenge predictions, detector comparison, coverage-risk, manifest, summary, plots.
- Updated `FINDING.md` for Experiments 07, 08, 09.
- This consolidated report: `experiments/07_09_execution_report.md`.

### What is NOT committed
- Temporary files, Python caches (`__pycache__`, `.pytest_cache`), huge intermediate arrays (`reference_predictions.csv` is large but is a required per-sample output; retained), raw imagery (none), duplicated data, `.gitignore`ed files.
- `/tmp/biospectra` synthetic scratch (outside repo, not committed).

### Reproduction commands

Experiment 07:
```
micromamba run -n geo python -X utf8 experiments/07_stability/src/experiment.py \
  --replicates 20 --out experiments/07_stability/outputs/main_20261220_full
```
Experiment 08:
```
micromamba run -n geo python -X utf8 experiments/08_applicability_domain/src/experiment.py \
  --n 512 --out experiments/08_applicability_domain/outputs/main_20261220_full
```
Experiment 09 (requires real Sentinel-2 SAFE product — none available locally):
```
micromamba run -n geo python experiments/09_real_sentinel2/src/prepare_safe_inputs.py --safe /path/to/product.SAFE --out-dir /tmp/s2_inputs
micromamba run -n geo python experiments/09_real_sentinel2/src/experiment.py \
  --bands-json bands.json --metadata product_metadata.json --scl SCL_20m.jp2 \
  --detector experiments/08_applicability_domain/outputs/main_20261220_full/detector_bundle.npz \
  --out experiments/09_real_sentinel2/outputs/scene_<id>
```

### Limitations
- All Experiments 07–08 evidence is synthetic PROSAIL-only; no independent measured CWC reference; no field validation.
- Experiment 09 real-scene execution blocked by missing Sentinel-2 imagery (NOT RUN).
- Experiment 08 Panel C (prior sensitivity) is single-realization descriptive only.
- Detector bundle trained on one n=512 design; threshold is descriptive for that design.
