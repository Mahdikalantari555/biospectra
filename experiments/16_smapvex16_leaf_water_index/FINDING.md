# Experiment 16 — SMAPVEX16 empirical leaf-water index discovery

**Status:** Executed 2026-12-23 (selection-exposed exploratory; no independent validation).
**Evidence class:** Selection-exposed exploratory grouped evaluation on local SMAPVEX16 F0 spectra.
**Target:** NSIDC SMAPVEX16 leaf-sample `PLANT_WATER_CONTENT_AREA` (kg m⁻²).
**Sensor:** Sentinel-2 MSI L2A (Planetary Computer PB 02.12/03.00 proxy chips), observations within ±2 days of the field sample.
**Study population:** SMAPVEX16 Manitoba only; no Khuzestan transfer is included.

## Scientific target

The measured variable is the area-normalized water content of the sampled leaf material. It is not leaf EWT, physiological RWC, total above-ground VWC, or automatically identical to PROSAIL-derived green-canopy CWC. The source F0 audit verified the units and identified upstream data errors/exclusions.

## Prior-exposure disclosure

The same SMAPVEX16 matchups were previously used in Experiment 11 model/feature selection. Therefore this experiment's grouped cross-validation is exploratory and selection-exposed; it cannot be described as independent validation. The code records this constraint in every run report.

## Executed run

- Command:
  `~/micromamba/envs/geo/bin/python experiments/16_smapvex16_leaf_water_index/src/run_experiment.py --input experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv --out experiments/16_smapvex16_leaf_water_index/outputs/smapvex16_v1`
- Environment: micromamba `geo`, Python `3.11.18`, numpy `2.4.6`, scipy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, matplotlib `3.11.2`, tabulate `0.10.0`.
- Seed `42`, 5 outer field-grouped folds; runtime `28.1 s`; exit status `0`.
- Pre-run code fixes: matplotlib 3.11 `boxplot(tick_labels=...)`; accept `ground_date` as date column; fix numpy 2.x test fixture indexing. Regression tests: `7 passed in 2.54 s`.
- Outputs (gitignored): `outputs/smapvex16_v1/` — `summary.json`, `data_audit.json`, `metrics.csv`, `fold_metrics.csv`, `oof_predictions.csv`, `crop_date_holdouts.csv`, `feature_stability.csv`, `candidate_formula.json`, `FINDING.md`, `index.html`, `figures/01..09_*.png`.

## Data audit

- Input rows `64` → clean rows `57` (7 removed by the pre-applied upstream clean/SCL/pixel rules and target/date filters; `plant_type` column is absent because the F0 table is already leaf-only).
- Fields: `50`; dates: `7`; crops: `Soybean 23`, `Canola 21`, `Corn 11`, `Black Bean 2`.
- Samples are early-season clustered (`48/57` on 2016-06-13..20); late dates have 6/2/1 rows.
- `data_audit.json` status `PASS`; discovery features `92`, baseline index/band features `11`.
- Bands are reflectance (not DN); B11/B12 native 20 m vs 10 m others.

## Results — grouped out-of-fold comparison (n=57, 50 fields, 5 folds)

| model | RMSE (kg m⁻²) | MAE | R² | Spearman |
|---|---:|---:|---:|---:|
| Baseline:GVMI_B8A_B11 | 0.2438 | 0.1582 | 0.5705 | 0.8394 |
| Baseline:NDWI_B8A_B12 | 0.2464 | 0.1627 | 0.5613 | 0.8216 |
| HistGradientBoosting | 0.2474 | 0.1755 | 0.5578 | 0.7027 |
| Baseline:NDMI_B8_B11 | 0.2475 | 0.1615 | 0.5574 | 0.8160 |
| Baseline:NDMI_B8A_B11 | 0.2483 | 0.1593 | 0.5544 | 0.8431 |
| PLS | 0.2543 | 0.1751 | 0.5327 | 0.8206 |
| Baseline:MSI_B11_B8A | 0.2584 | 0.1863 | 0.5175 | 0.8308 |
| DiscoveredIndex_Lasso | 0.2589 | 0.1731 | 0.5156 | 0.7948 |
| RBF_SVR | 0.2591 | 0.1835 | 0.5149 | 0.7401 |
| RandomForest | 0.2637 | 0.1687 | 0.4975 | 0.7856 |
| Baseline:NDRE_B8A_B7 | 0.2652 | 0.1949 | 0.4918 | 0.7779 |
| ExtraTrees | 0.2707 | 0.1737 | 0.4706 | 0.7575 |
| Baseline:NDVI_B8_B4 | 0.2810 | 0.2026 | 0.4295 | 0.7862 |
| Baseline:NDVI_B8A_B4 | 0.2850 | 0.2064 | 0.4130 | 0.7713 |
| Baseline:NDRE_B8A_B5 | 0.3047 | 0.2151 | 0.3289 | 0.7403 |
| Baseline:NDRE_B8A_B6 | 0.3832 | 0.2876 | -0.0609 | 0.4052 |
| Baseline:NMDI_B8A_B11_B12 | 0.3966 | 0.3121 | -0.1365 | -0.0010 |

Best model: **`Baseline:GVMI_B8A_B11`** (RMSE `0.2438 kg m⁻²`, R² `0.5705`, Spearman `0.8394`). The discovered sparse-Lasso index ranked 8th of 17.

## Candidate formula and promotion gate

- Full-data exploratory sparse Lasso (`alpha=0.0334`, `4` terms): `NDWI_B8A_B12`, `NDRE_B8A_B7`, `sq(NDWI_B8A_B12)`, `R_B2`; intercept `0.3168`; standardized equation in `candidate_formula.json`.
- Formula is compact (`4 ≤ 6` terms) and `5` term/fold selections exceed the 60% fold-stability threshold, but **the promotion gate FAILED**:
  - Paired field-cluster bootstrap (2,000 reps, 50 fields) candidate − baseline RMSE 95% CI included zero or positive against `8/11` baselines, including the top baselines `GVMI_B8A_B11` `[-0.0054, +0.0336]`, `NDWI_B8A_B12` `[-0.0093, +0.0313]`, `NDMI_B8_B11` `[-0.0073, +0.0297]`, `NDMI_B8A_B11` `[-0.0112, +0.0319]`.
  - It beat only `NDRE_B8A_B5` `[-0.0767, -0.0111]`, `NDRE_B8A_B6` `[-0.2062, -0.0439]`, and `NMDI_B8A_B11_B12` `[-0.1839, -0.0844]`.
- Per the pre-registered decision rule, **no new index is promoted; retain the simplest established baseline** (GVMI / NDWI / NDMI family are statistically indistinguishable at this sample size).

## Crop/date holdouts

- Leaving out **Canola** gives the Lasso negative R² (`-1.34`, bias `-0.46 kg m⁻²`, RMSE `0.564`) vs GVMI `R²=-0.35` (RMSE `0.429`); CV trained on the other crops systematically under-predicts Canola water.
- Leaving out **Corn**: Lasso R² `+0.35` (RMSE `0.201`) vs GVMI `R²=+0.60` (RMSE `0.158`).
- Leaving out **Soybean**: all linear calibrations fail (negative R²) though Spearman remains `0.64–0.93`; Lasso R² `-2.70` vs GVMI `-1.45`.
- Leave-one-date-out (where ≥5 samples remain) shows little separation; the candidate is not consistently better.

## Support and non-support

- **Supports:** a simple SWIR/NIR water index (GVMI/NDWI/NDMI, ~`0.24 kg m⁻²` RMSE, Spearman ~`0.82–0.84`) predicts SMAPVEX16 clean leaf PWC_AREA in grouped CV **within this selection-exposed dataset**.
- **Does not support:** (a) independent validation — Experiment 11 already selected on these matchups; (b) promotion of the discovered 4-term formula; (c) leaf EWT, RWC, total VWC or PROSAIL CWC equivalence; (d) transfer to Khuzestan sugarcane or field accuracy; (e) cross-crop transfer for Canola (the largest bias) or reliable calibrated predictions when a whole crop is held out.

## Limitations

- Selection-exposed exploratory only; no untouched external campaign has been acquired.
- Small `n=57` (50 fields, 7 dates), heavily early-season; crop groups small (`Black Bean n=2` not in holdouts).
- B11/B12 are native 20 m; pixel and sample spatial supports differ.
- Single seed (`42`); no repeated grouped CV or hyperparameter sensitivity sweep.
- The upstream pixel/SCL filters were already applied to the F0 CSV; this run re-applied only target/date/SCL/offset checks available in the table.

## Run

See `README.md` and `PROTOCOL.md`. Outputs are in the gitignored `outputs/smapvex16_v1/` directory.
