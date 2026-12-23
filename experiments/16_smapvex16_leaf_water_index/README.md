# Experiment 16 — SMAPVEX16 Sentinel-2 leaf-water index discovery

**Purpose.** Discover and test compact Sentinel-2 spectral indices for the water content of sampled green leaves, using only the SMAPVEX16 Manitoba reference campaign and Sentinel-2 L2A observations within ±2 days of field sampling.

**This is a new, independent experiment module in BioSpectra.** It does not modify Experiments 06 or 11–15.

## Target and evidence boundary

Primary target: NSIDC `PLANT_WATER_CONTENT_AREA` from `PLANT_TYPE=Leaves`, in kg m⁻². This is the campaign's leaf-sample water mass normalized by sampled ground area. It is not leaf EWT (water per leaf area), physiological RWC, total above-ground VWC, or automatically interchangeable with PROSAIL green-canopy CWC.

Important: the same 55 Sentinel-2/SMAPVEX16 matchups were previously used in Experiment 11 model/feature selection. Experiment 16 therefore labels all results **selection-exposed exploratory evidence**. Grouped/nested validation reduces leakage within this run but cannot erase prior exposure or create a truly independent test. A future untouched external campaign is required for independent validation.

## Data

Default local source:
`experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv`

If the local file is absent, acquire point chips directly from Microsoft Planetary Computer using the original SMAPVEX16 leaf CSV + field-site KMZ-derived coordinates. The acquisition script queries only sample locations and ±2-day dates, reads small COG windows, applies pixel-level SCL QA, and writes compact chips. It does not download full SAFE products.

Raw data, chips and run outputs stay under the experiment's gitignored `data/` and `outputs/` directories.

## Environment

Use the existing CPU environment:

```bash
micromamba run -n geo python -m pip install -e "experiments/16_smapvex16_leaf_water_index[test]"
```

For COG clipping:
```bash
micromamba run -n geo python -m pip install -e "experiments/16_smapvex16_leaf_water_index[raster]"
```

## Run from the existing F0 spectra

```bash
micromamba run -n geo python experiments/16_smapvex16_leaf_water_index/src/run_experiment.py \
  --input experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv \
  --out experiments/16_smapvex16_leaf_water_index/outputs/smapvex16_v1
```

## Acquire clipped Sentinel-2 point chips

The acquisition input must contain sample date, sample/site identifier, latitude, longitude and target PWC_AREA. The script accepts explicit column overrides because NSIDC source versions use different headers.

```bash
micromamba run -n geo python experiments/16_smapvex16_leaf_water_index/src/acquire_s2.py \
  --input /path/to/smapvex16_clean_leaves_joined_coordinates.csv \
  --out experiments/16_smapvex16_leaf_water_index/data/smapvex16_pc_chips \
  --date-col DATE --id-col SITE --lat-col LATITUDE --lon-col LONGITUDE \
  --target-col PLANT_WATER_CONTENT_AREA
```

Use the cleaned SMAPVEX16 Leaves table joined to FieldSites coordinates. Do not pass GROUNDED EO: it is not the direct PWC reference for this experiment. The acquisition script filters non-leaf organs, known corrupted replicates and Canola BBCH 60–69 before querying the catalogue.

## Analysis stages

1. **Audit:** target units, clean-leaf filters, scene/date offsets, SCL, duplicate rows, missing bands, crop/date balance and source provenance.
2. **Baselines:** NDMI/NDII, SWIR2 ND, MSI, GVMI, NMDI, NDVI and red-edge controls; each one-dimensional calibration is fitted on training folds only.
3. **Feature relevance:** marginal index association and selection frequency across grouped folds.
4. **Index discovery:** constrained symbolic feature grammar (band reflectance, established indices, squares, pairwise interactions and protected ratios); sparse Lasso with inner group CV and an explicit complexity penalty.
5. **Model comparison:** sparse index, PLS, Random Forest, Extra Trees, SVR and HistGradientBoosting, all evaluated on identical outer grouped folds.
6. **Generalization:** outer field-grouped CV, leave-one-crop-out for crops with enough samples, and leave-one-date-out where date sample count permits.
7. **Falsification:** bootstrap by field, residual diagnostics, crop/date-stratified error, and candidate stability across outer folds.
8. **Visual QA:** reflectance/target distributions, index-target plots, observed-vs-predicted, residuals, fold/crop/date performance, feature stability and sample location plot when coordinates exist.

## Decision rule

A new index is retained only if it improves grouped out-of-fold performance over every established index baseline, with paired field-cluster bootstrap intervals supporting the improvement, its formula is compact (≤6 active terms), and it does not collapse for a major crop/date subset. If it does not pass, retain the simplest baseline and report a negative result. Do not select by in-sample fit.

## Outputs

`summary.json`, `data_audit.json`, `metrics.csv`, `fold_metrics.csv`, `oof_predictions.csv`, `feature_stability.csv`, `candidate_formula.json`, `FINDING.md`, `figures/*.png`, plus an HTML index for visual review.

## Current status

Executed 2026-12-23 against the local F0 spectra (`n=57`, `50` fields, `7` dates; `7/7` tests passing). Best grouped-OOF model is the `GVMI_B8A_B11` baseline (RMSE `0.2438 kg m⁻²`, R² `0.5705`); the sparse-Lasso candidate failed the promotion gate, so no new index was promoted. Outputs are in the gitignored `outputs/smapvex16_v1/` directory; see `FINDING.md` for details and limitations.
