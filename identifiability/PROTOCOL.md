# Protocol — Identifiability-aware CWC retrieval

## 1. Objective

Quantify the conditions under which green leaf-canopy CWC of sugarcane is spectrally identifiable and retrievable from Sentinel-2 MSI, with particular attention to confounding by canopy structure, soil background and weed contamination.

The experiment is designed to falsify the assumption that a model can always produce a defensible CWC estimate from Sentinel-2 reflectance.

## 2. Hypotheses

- **H1 — Physical sensitivity:** one or more Sentinel-2 bands have non-negligible local sensitivity to PROSAIL-D Cw and to canopy CWC.
- **H2 — Joint identifiability:** Cw/LAI-derived CWC is less identifiable when LAI and optical nuisance parameters are allowed to vary than when they are fixed.
- **H3 — Soil confounding:** varying soil brightness and soil mixing parameters changes the spectral response and degrades CWC recovery, particularly for sparse canopies.
- **H4 — Weed confounding:** adding a spectrally distinct vegetation endmember produces systematic CWC error or lower reliability as weed fraction increases.
- **H5 — Combined stress:** combined soil and weed perturbations cause larger or more variable errors than the clean reference scenario.
- **H6 — Abstention value:** local ill-conditioning and out-of-scenario error diagnostics can identify subsets where synthetic retrieval error is elevated. This hypothesis is exploratory until independently calibrated.

## 3. Forward model and observation operator

### 3.1 PROSAIL-D

Use `prosail.run_prosail(..., prospect_version="D")` on 400–2500 nm at 1 nm sampling. Parameters are explicitly recorded per sample.

Initial broad design ranges:

| Parameter | Symbol | Initial range | Unit / note |
|---|---|---:|---|
| Leaf water | Cw | 0.005–0.030 | cm; verify installed PROSAIL convention |
| LAI | LAI | 0.2–6.0 | m² m⁻² |
| Chlorophyll | Cab | 10–80 | µg cm⁻² |
| Carotenoids | Car | 3–20 | µg cm⁻² |
| Brown pigment | Cbrown | 0–0.5 | PROSPECT-D package convention |
| Dry matter | Cm | 0.002–0.020 | g cm⁻² (package convention) |
| Structure | N | 1.0–2.5 | dimensionless |
| Leaf angle | lidfa | 30–70 | degrees / PROSAIL parameter |
| Hotspot | hspot | 0.01–0.5 | dimensionless |
| Soil mixture | psoil | 0–1 | PROSAIL soil mixing parameter |
| Soil brightness | rsoil | 0.5–1.5 | multiplicative factor |

These ranges are starting design bounds, not field-derived sugarcane distributions. They must be reviewed before a final scientific run. Geometry is held at a documented nominal near-nadir configuration (solar zenith 30°, view zenith 0°, relative azimuth 0°) in this first controlled experiment. Geometry variation is deferred to avoid conflating the initial soil/weed question.

### 3.2 Sentinel-2 MSI

The script reads the committed S2A MSI v5 average SRF file:
`experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv`.

Bands: B2, B3, B4, B5, B6, B7, B8, B8A, B11 and B12. Reflectance is calculated by response-weighted integration over wavelength, not by sampling at band centres. The SRF CSV is the exact repository artifact; provenance limitations recorded in Experiment 01 still apply. S2B/S2C platform comparisons are outside this first implementation.

### 3.3 Weed mixture

The sugarcane and generic-weed PROSAIL spectra are each convolved to S2 bands. A first-order areal mixture is then calculated:

`R_pixel = (1 - f_weed) R_cane + f_weed R_weed`.

`f_weed` ranges from 0 to 0.5 in weed scenarios. This is a deliberately simplified stress test. It ignores vertical layering, mutual shadowing, multiple scattering between species and sub-pixel spatial arrangement. The weed endmember parameters are fixed, generic PROSAIL-D settings, not measured local weed spectra.

### 3.4 Soil background

Soil effects are represented by varying PROSAIL `psoil` and `rsoil` for the sugarcane and weed forward runs. This controls soil reflectance within the radiative-transfer model. No local soil spectral library is assumed.

## 4. Sampling design

Use a seeded Latin Hypercube within the stated bounds. Each scenario receives an independent, reproducible design with the same sample count. A fixed scenario label and weed fraction are saved with each row.

- `clean_reference`: fixed nominal `psoil=0.5`, `rsoil=1.0`, `f_weed=0`; other canopy/leaf parameters sampled.
- `soil_variation`: sample `psoil` and `rsoil`; `f_weed=0`.
- `weed_mixture`: nominal soil; sample `f_weedin[0,0.5]`.
- `combined_stress`: sample soil controls and `f_weedin[0,0.5]`.

The same broad Cw, LAI and leaf/canopy nuisance ranges apply to all scenarios. The synthetic training/test split is stratified by scenario and random seed; this tests interpolation within the generator, not domain transfer.

## 5. Physical identifiability analysis

At the nominal point, calculate central finite-difference derivatives of each S2 band with respect to scaled parameters `[Cw, LAI, Cab, psoil, rsoil]`.

- Scale each parameter perturbation by its declared range.
- Calculate SVD rank and condition number of the scaled Jacobian.
- Calculate the Fisher information matrix under an explicitly declared independent reflectance noise scale (default `sigma=0.003` reflectance).
- Calculate a local delta-method standard error for `CWC=10*Cw*LAI` from the pseudoinverse of the FIM.
- Repeat the diagnostic under clean, soil, weed and combined scenarios at representative scenario medians.

These are local diagnostics conditional on the selected forward model and noise assumption. They are not global identifiability proofs or calibrated uncertainty intervals.

## 6. Retrieval benchmark

Use ExtraTreesRegressor as a modest CPU baseline (not a proposed final scientific model). Input features are the 10 S2 band reflectances; target is green leaf-canopy CWC in kg m⁻². Hold out a stratified 25% test split. Report:
- sample count;
- RMSE and MAE (kg m⁻²);
- R² and Spearman correlation;
- bias (mean prediction minus truth);
- per-scenario metrics and sample counts.

A scenario-specific degradation is evidence of sensitivity to the synthetic stressor, not evidence of field error. Do not select thresholds on the test set and then report the same test metrics as unbiased final performance.

## 7. Reliability and abstention

This release exports physical diagnostics and per-scenario error summaries. It does not train a calibrated abstention rule. A candidate reliability rule may be developed later using training/validation-only data and then frozen before a separate test. The final gate must be based on risk-versus-coverage curves and calibration on independent, relevant observations; the local FIM-derived uncertainty alone is insufficient.

## 8. Metrics

| Metric | Definition / interpretation |
|---|---|
| Per-band sensitivity | finite difference in reflectance per unit parameter |
| Scaled Jacobian rank | local independent parameter directions |
| Condition number | local numerical ill-conditioning; depends on scaling |
| FIM | local information under assumed noise covariance |
| Delta-method CWC SE | local model-based uncertainty diagnostic |
| RMSE / MAE | synthetic held-out error, kg m⁻² |
| Bias | mean(prediction − truth), kg m⁻² |
| R² | coefficient of determination; can be negative |
| Spearman rho | rank association |
| Weed fraction | imposed synthetic mixing fraction, not mapped abundance |

## 9. Acceptance / decision gates

The experiment is considered software-complete when:
1. tests pass without PROSAIL installed (core math and contracts);
2. a PROSAIL-enabled smoke run completes using official repository SRFs;
3. output schemas, seed and provenance are recorded;
4. every scenario is represented in the outputs;
5. no synthetic result is described as field validation.

Scientific hypotheses are not pre-declared as passed. Review must compare scenario-wise metrics, rank/condition diagnostics and uncertainty behavior. If clean-reference retrieval itself is poor, do not interpret soil/weed degradation as the main finding. If identifiability fails even in clean conditions, report the limitation rather than increasing model complexity to force a result.

## 10. Deferred work

- empirical sugarcane parameter ranges and local weed endmembers;
- measured soil spectral library and explicit bare-soil endmember;
- nonlinear multi-layer crop/weed radiative transfer;
- geometry, atmosphere, adjacency, BRDF and sensor-noise model;
- cross-platform S2A/S2B/S2C SRF comparison;
- real S2 stack processing and GIS-ready CWC/reliability GeoTIFFs;
- independent measured CWC validation and calibrated abstention.
