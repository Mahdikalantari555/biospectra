# Experiment 16 — Preregistered protocol

## Research question

Can a compact, physically interpretable Sentinel-2 MSI index estimate SMAPVEX16 leaf-sample plant water content per ground area (`PLANT_WATER_CONTENT_AREA`, kg m⁻²) more reliably across sampled fields, crop types and acquisition dates than established water indices?

## Population and unit of analysis

- Campaign: SMAPVEX16 Manitoba, 2016.
- Unit: one clean `Leaves` field-sample record matched to one cloud-free Sentinel-2 L2A observation within ±2 calendar days.
- Expected evidence: up to 55 complete-geometry, clear matchups already extracted in F0; actual n is recalculated from local files.
- Spatial support: sample coordinate/pixel. B11/B12 are native 20 m; resampling does not create 10 m SWIR information.
- Target: `PLANT_WATER_CONTENT_AREA` (kg m⁻²), retained in source units. No conversion to EWT/CWC unless a separate defensible area conversion is documented.

## Exclusions

1. Non-leaf organ rows; use only `PLANT_TYPE=Leaves`.
2. Known corrupted NSIDC replicates: `105r-4`, `202r-3`, `202r-4`.
3. Canola flowering BBCH 60–69, matching F0's prespecified exclusion.
4. SCL classes other than 4 or 5, missing/outside-scene pixels, invalid reflectance and duplicate sample-scene records.
5. Any raw `Whole`-plant PWC_AREA values. If a separate whole-plant analysis is ever added, recompute from valid organ rows; it is not part of this experiment.

## Predictors and candidate families

### Established baselines
- NDMI/NDII: (NIR − SWIR1)/(NIR + SWIR1), evaluated with B8A/B11 and B8/B11 where available.
- NDWI/SWIR2 normalized difference: (B8A − B12)/(B8A + B12).
- MSI: SWIR1/NIR.
- GVMI with published additive constants.
- NMDI: (NIR − (SWIR1 − SWIR2))/(NIR + (SWIR1 − SWIR2)).
- NDVI and NDRE controls.

### Discovery grammar
- raw reflectances for the ten MSI bands;
- established indices;
- squares of selected water/structure features;
- pairwise products among selected features;
- protected ratios among water and structure features.
No unconstrained arbitrary expression trees. Every active term, coefficient, transform, scale and intercept is exported.

### Model comparators
- one-dimensional linear calibration of each established index;
- PLS regression;
- sparse Lasso symbolic-basis model;
- Random Forest, Extra Trees, RBF-SVR and histogram gradient boosting.

All scalers, feature screening, calibration and hyperparameter selection are fit within training folds only.

## Validation

1. Primary: 5-fold GroupKFold by field/sample site (reduce fold count if there are fewer than five independent groups).
2. Crop transfer: leave-one-crop-out for crop groups with at least 8 observations; tiny groups are descriptive only.
3. Date transfer: leave-one-date-out for dates with at least 5 observations.
4. Confidence intervals: paired bootstrap resampling whole fields, not individual pixels/rows.
5. Report RMSE, MAE, bias, R², Spearman, n, field count and crop/date coverage.

**Prior-exposure limitation:** the F1 St-5 model selection used the same SMAPVEX16 n=55 and GROUNDED EO records. Thus all Experiment 16 results are exploratory/selection-exposed, even with nested grouped CV. They must not be described as independent validation.

## Improvement gate

A discovered index may replace the current BioSpectra index only when:
- outer grouped CV improves RMSE and MAE versus every established index baseline;
- paired field-cluster bootstrap 95% CI for RMSE difference (candidate minus each baseline) is below zero;
- formula has ≤6 active terms and is stable across outer folds;
- performance is not driven solely by one crop or date;
- no severe failure is hidden by the aggregate score.

If the gate fails, no new index is promoted. Keep the candidate and negative finding for transparency.

## Figures

- sample counts by crop and date;
- target histogram and target-by-crop/date;
- baseline index vs target with crop colour;
- observed vs predicted for each model;
- residual vs fitted and residual distributions;
- fold RMSE/MAE comparison;
- crop-held-out and date-held-out metrics;
- selected-term frequency across folds;
- field-coordinate scatter (if coordinates are present).

## Reporting language

Allowed: “exploratory grouped cross-validation on SMAPVEX16”, “candidate index”, “selection-exposed public-data evaluation”.

Not allowed: “independent validation”, “validated for Khuzestan”, “accurate CWC retrieval” or transfer claims beyond the tested campaign.
