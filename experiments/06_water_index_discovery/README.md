# Experiment 06 — Sentinel-2 water-content index discovery

**Status:** core synthetic pipeline implemented; local tests and execution pending.  
**Primary target:** green-leaf canopy water content (CWC, kg m-2 ground).  
**Method:** PROSAIL forward simulation + constrained sparse symbolic-basis regression.  
**Sensor:** Sentinel-2 MSI S2A/B/C; Landsat 8/9 remains a separate extension.  
**Full protocol:** [Research program](../../docs/water_content_index_research_program.md).

## Implemented pipeline

The entry point is `src/experiment.py`. It reuses `experiments/shared/retrieval_core.py`, the pinned `prosail==2.0.5` forward model, the shared CWC conversion and official ESA MSI SRF v5 CSVs.

1. **06A — audit:** checks all 10 SRF curves (support, monotonic wavelength grid, finite nonnegative response, positive integral) and records SHA-256. It verifies software-side target conversion against the Experiment 04 shared contract; this is not an independent physical validation of PROSAIL.
2. **06B — baselines:** computes NDMI (B8A/B11), SWIR2 normalized difference (B8A/B12), MSI, GVMI, NMDI, NDVI and three red-edge controls. Each baseline gets a one-dimensional affine calibration fitted on training data only; the same calibration is reused for validation and locked test.
3. **06C — sensitivity:** reports Spearman and nuisance-conditioned partial correlations; optional one-at-a-time finite-difference reflectance derivatives for Cw, LAI, Cab, Cm, soil brightness and leaf-angle parameter.
4. **06D — discovery:** sparse Lasso regression over a documented finite grammar (raw reflectance, standard indices, squares, pairwise products and selected protected ratios). Alpha is selected on validation; the locked test is evaluated once.
5. **06E — falsification:** frozen candidate is tested under multiple reflectance-noise levels, geometry shift, soil/background shift, leaf-structure/biochemistry shift, Cw–LAI rank-correlation shift and available official S2A/B/C SRF variants.
6. **06F — target comparison:** independent sparse models compare EWT, CWC and normalized relative CWC. The relative target uses the training-set CWC median on all splits; it is not physiological RWC.
7. **06H — real raster application:** a frozen candidate can be applied window-by-window to a 10-band co-registered Sentinel-2 BOA GeoTIFF. Output is an exploratory synthetic-model estimate, not field-validated CWC.

**Methodological precision:** this is constrained sparse symbolic-basis regression, not unrestricted genetic programming. The exact feature grammar and active equation terms are written to the output JSON. No new index is presumed superior.

## Target definitions

- PROSAIL Cw / leaf EWT: Cw in cm, represented as g cm-2 under the equivalent-water-thickness convention.
- Green-leaf CWC: `Cw_cm * one-sided green LAI * 10`, kg m-2 ground. This excludes stalk and sheath water.
- Relative CWC: CWC divided by the training-design median; dimensionless and synthetic.
- Physiological RWC is not generated because it requires fresh, dry and turgid mass information.

## Environment and dependencies

Use only the mandatory `micromamba geo` environment. Do not create another environment or install dependencies globally. Install the experiment's declared dependencies into that environment when needed:

```bash
micromamba run -n geo python -m pip install -e "experiments/06_water_index_discovery[test]"
```

Dependencies are declared in `pyproject.toml`; the test extra includes rasterio for the map-application integration test.

## Pilot

From repository root:

```bash
micromamba run -n geo python -m pytest experiments/06_water_index_discovery/tests -q
micromamba run -n geo python experiments/06_water_index_discovery/src/experiment.py \
  --samples 48 --validation-samples 32 --test-samples 48 \
  --robustness-samples 32 --sensitivity-samples 4 --seed 42 \
  --out experiments/06_water_index_discovery/outputs/pilot_20261219
```

## Main run

Only after reviewing pilot runtime, fit diagnostics and output integrity:

```bash
micromamba run -n geo python experiments/06_water_index_discovery/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 512 --validation-samples 256 --test-samples 512 \
  --robustness-samples 256 --sensitivity-samples 32 --seed 42 \
  --out experiments/06_water_index_discovery/outputs/main_s2a_20261219
```

The runner discovers sibling S2B/S2C SRF v5 CSVs automatically when present. For S2B or S2C as the primary sensor, pass the matching SRF CSV and set `--srf-platform` accordingly.

## Apply a frozen candidate to a real scene

Input must be a co-registered 10-band unitless BOA reflectance GeoTIFF, in exact order B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12. No implicit scale-factor or BOA offset correction is performed; preprocess exactly once. B11/B12 retain their native 20 m information.

```bash
micromamba run -n geo python experiments/06_water_index_discovery/src/experiment.py \
  --apply-reflectance /path/to/boa_10band_20m.tif \
  --candidate-json experiments/06_water_index_discovery/outputs/main_s2a_20261219/symbolic_candidate.json \
  --apply-out /path/to/new_cwc_candidate.tif
```

## Outputs

- `srf_audit.json`
- `baseline_benchmark.csv`
- `symbolic_candidate.json` (alpha sweep and accuracy-complexity Pareto frontier)
- `model_comparison.json` (validation-selected baseline vs candidate on locked test, paired bootstrap CIs)
- `feature_sensitivity.csv`
- `local_parameter_sensitivity.csv` (when enabled)
- `robustness.csv`
- `target_comparison.csv` and `target_candidates.json` (separate EWT, CWC and relative-CWC equations/metrics)
- `run_metadata.json`

Output directories must be new and are ignored by Git. Never overwrite an earlier run.

## Scope not yet implemented

- Landsat 8/9 OLI SRF ingestion and sensor-held-out transfer (06G) are deferred until official OLI SRF data are added with traceable provenance.
- Full real-image time-series analysis, farm/year holdouts, event association and negative-control reporting (beyond single-scene candidate application) remain a follow-up (06H).
- No local field validation is possible without compatible independent EWT/CWC measurements.

## Interpretation

Synthetic results quantify recovery and robustness within the selected PROSAIL domain. A real-scene map tests software transfer and plausibility only. Neither synthetic metrics nor spectral-fit quality prove absolute CWC accuracy or physiological water stress.
