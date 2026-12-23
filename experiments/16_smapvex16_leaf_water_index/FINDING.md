# Experiment 16 — SMAPVEX16 empirical leaf-water index discovery

**Status:** Protocol and implementation added; empirical execution pending local F0 data.
**Evidence class:** Not yet run. No accuracy or candidate-superiority claim is made.
**Target:** NSIDC SMAPVEX16 leaf-sample `PLANT_WATER_CONTENT_AREA` (kg m⁻²).
**Sensor:** Sentinel-2 MSI L2A, observations within ±2 days of the field sample.
**Study population:** SMAPVEX16 Manitoba only; no Khuzestan transfer is included.

## Scientific target

The measured variable is the area-normalized water content of the sampled leaf material. It is not leaf EWT, physiological RWC, total above-ground VWC, or automatically identical to PROSAIL-derived green-canopy CWC. The source F0 audit verified the units and identified upstream data errors/exclusions.

## Prior-exposure disclosure

The same 55 SMAPVEX16 matchups were previously used in Experiment 11 model/feature selection. Therefore this experiment's grouped cross-validation is exploratory and selection-exposed; it cannot be described as independent validation. The code records this constraint in every run report.

## Implemented stages

1. Clean target, date, crop, field, reflectance and pixel-QA audit.
2. Established-index baselines and train-fold-only 1-D calibration.
3. Constrained symbolic-basis search with nested field-grouped alpha selection and a complexity penalty.
4. Comparison with PLS, Random Forest, Extra Trees, RBF-SVR and histogram gradient boosting.
5. Outer field-grouped OOF evaluation, crop/date holdouts and paired field-cluster bootstrap against every established index baseline.
6. Formula-stability gate and visual QA plots.
7. Optional Microsoft Planetary Computer COG point-chip acquisition, restricted to sample coordinates and ±2-day dates; no full SAFE download.

## Current limitations

- No run has been executed in this PR because raw F0 data are local and gitignored.
- The 2016 sample distribution is early-season/date-clustered and crop groups are small.
- B11/B12 are native 20 m; resampling does not increase their spatial resolution.
- The strongest scientific outcome may be that no new index passes the conservative promotion gate. In that case the existing baseline is retained.

## Run

See `README.md` and `PROTOCOL.md`. The first execution should use the existing F0 extracted spectra:
`experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv`.
