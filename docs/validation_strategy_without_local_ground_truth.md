# Validation strategy without local field measurements

**Decision:** BioSpectra development must not depend on collecting new field measurements at this stage. No local ground observations are currently available for sugarcane, wheat, rice or rapeseed in Khuzestan.

This does not prevent physical-model development or leaf-level validation. It changes which claims are scientifically supportable.

## 1. Separate the validation levels

| Level | Evidence | What it can support | What it cannot support |
|---|---|---|---|
| Leaf optical model | Measured leaf reflectance/transmittance paired with leaf traits (e.g. LOPEX93) | Tests of PROSPECT-D spectral behaviour and leaf EWT inversion on external leaf samples | Validation of 4SAIL canopy retrievals or local sugarcane maps |
| Synthetic retrieval | Known parameters used to generate spectra with a forward model | Identifiability, inversion stability, parameter confounding, noise/model-mismatch sensitivity and uncertainty calibration under declared assumptions | Real-world retrieval accuracy |
| Sensor information loss | Measured hyperspectral leaf spectra convolved with official Sentinel-2 SRFs | Quantifies how much leaf-level EWT information remains in MSI bands | Independent validation of real Sentinel-2 retrievals |
| Regional satellite application | Sentinel-2 L2A, weather and crop/field boundaries | Produces exploratory spatial/temporal retrievals and tests of plausibility/robustness | Absolute EWT/CWC accuracy without independent reference observations |
| Canopy reference | Independent canopy-scale water-content observations with compatible spatial/temporal support | Canopy-level evaluation, subject to target-definition and footprint compatibility | Leaf EWT validation |

Do not merge these levels into one accuracy score.

## 2. LOPEX93: primary external leaf-level reference

LOPEX93 (Leaf Optical Properties Experiment 1993; JRC Ispra) contains measurements from approximately 70 leaf samples representing more than 50 species, including trees, crops and other plants. The report describes leaf reflectance and transmittance measurements, fresh and dried material, and auxiliary/biochemical measurements.

The archive's `SPEC_AUX.DAT` links spectrum numbers to sample state and type, and includes average leaf thickness, fresh weight, dry weight and leaf area where measured. The report documents spectrum types (reflectance/transmittance), fresh/dry state and sample types. For records with valid fresh weight, dry weight and area, leaf EWT can be calculated as:

`EWT (g cm-2) = (fresh_weight_g - dry_weight_g) / leaf_area_cm2`

The corresponding reflectance/transmittance spectrum must be joined using the documented spectrum/sample identifiers. Missing or inapplicable values (reported as -1 in the auxiliary schema) must not be treated as measurements.

The PROSPECT package also distributes four LOPEX-derived subsets: `LOPEX_FRESH_CAL`, `LOPEX_FRESH_VAL`, `LOPEX_DRY_CAL` and `LOPEX_DRY_VAL`. These include directional-hemispherical reflectance/transmittance and measured constituents such as EWT and LMA. Preserve the published calibration/validation grouping initially; inspect sample identity and overlap before using either split. Do not tune preprocessing, parameter bounds or model choices against the final validation subset.

**Permitted claims:** leaf-level external evaluation of PROSPECT-D forward spectral behaviour and leaf EWT inversion on the selected LOPEX samples.

**Not permitted:** claiming LOPEX validates Khuzestan sugarcane, 4SAIL canopy inversion, Sentinel-2 canopy products or local field accuracy. LOPEX is multi-species and was collected near JRC Ispra, not in Khuzestan.

## 3. Other crops in Khuzestan

Wheat, rice and rapeseed can broaden the regional application and transferability question, but crop names or Sentinel-2 observations alone do not provide EWT reference labels.

Use a public crop dataset for quantitative leaf-level evaluation only if it contains all of:
- measured leaf reflectance (and preferably transmittance);
- independently measured leaf EWT, with explicit definition and units;
- a defensible sample-level key linking each spectrum to its EWT;
- species/cultivar, site and measurement metadata;
- clear measurement protocol and reuse terms.

If a dataset has only LAI, chlorophyll, LSM, RWC, water potential, yield, crop class or satellite reflectance, do not relabel those variables as leaf EWT. Such data may support a separate contextual or plausibility analysis, not EWT accuracy validation.

## 4. Sentinel-2 and Khuzestan: application, not ground validation

Run the physically based inversion on the available Sentinel-2 L2A observations after radiometric, SRF, geometry, masking and spatial-grid checks. Report retrieved EWT/Cw, LAI (if jointly retrieved), spectral-fit residuals, uncertainty/conditioning diagnostics and failure masks.

Keep these distinctions explicit:
- Spectral fit error measures agreement between observed and modelled reflectance; it is not EWT retrieval error.
- Synthetic recovery is conditional on the forward-model assumptions.
- Spatial/temporal consistency and agreement with weather or phenology are plausibility checks, not independent ground truth.
- A crop calendar or crop label does not measure EWT.
- Leaf EWT and canopy water content (CWC) are different targets. Derive CWC only with a documented, compatible LAI convention and units; do not imply it includes stem/sheath water unless those components are modelled.

Until compatible independent field/canopy references become available, label regional maps and time series **exploratory / not locally validated**. Do not report real-scene EWT RMSE, bias or accuracy as if reference observations existed.

## 5. Updated experiment sequence

1. **LOPEX intake and audit:** obtain the official data; inspect files, licence, identifiers, wavelength grids, sample states, missing values and trait units. Recompute EWT from FW/DW/area where possible and cross-check against distributed EWT values.
2. **Leaf-level PROSPECT-D evaluation:** compare measured and simulated R/T; quantify EWT inversion bias, MAE/RMSE, R², boundary hits and convergence on held-out samples. Keep sample/species groups intact across splits.
3. **Sentinel-2 spectral degradation:** convolve measured hyperspectral spectra with the official platform-specific MSI SRFs, then repeat inversion. Compare with hyperspectral retrieval to quantify sensor-band information loss. This remains a leaf-level experiment.
4. **Synthetic PROSAIL/4SAIL experiments:** test canopy confounding, LAI dependence, soil/geometry mismatch, prior sensitivity and uncertainty calibration with known synthetic truth.
5. **Khuzestan application:** process available Sentinel-2 and weather data; report exploratory maps, temporal patterns, spectral fit and uncertainty without claiming local accuracy.
6. **Optional public crop transfer:** add wheat/rice/rapeseed or other species only when a dataset passes the measured-spectrum + paired-EWT acceptance criteria.

## 6. Reproducibility and reporting gates

- Keep raw datasets out of Git; store source URL/DOI, licence, version, checksum and acquisition date in the manifest.
- Preserve original units and values; document every conversion.
- Split by biological sample and, where possible, species/campaign/site. Repeated scans of one leaf must never cross train/validation/test splits.
- Keep all final test samples untouched until the analysis protocol is frozen.
- Report sample counts after every exclusion and the reasons for exclusion.
- Distinguish measured, simulated and satellite-derived values in filenames, tables and figures.
- If no independent EWT reference is available for a crop, describe its results as application or transfer exploration, not validation.

## References and access points

- [LOPEX93 JRC report (EcoSIS copy)](https://data.ecosis.org/dataset/13aef0ce-dd6f-4b35-91d9-28932e506c41/resource/4029b5d3-2b84-46e3-8fd8-c801d86cf6f1/download/leaf-optical-properties-experiment-93-lopex93.pdf)
- [LOPEX / ANGERS data portal](http://opticleaf.ipgp.fr/index.php?page=database)
- [PROSPECT package LOPEX inversion vignette and CAL/VAL subsets](https://jbferet.gitlab.io/prospect/articles/prospect4.html)
- [Experiment 05 data intake protocol](../experiments/05_independent_ewt_validation/DATA_ACQUISITION.md)
- [Dataset catalogue](datasets_water_retrieval.md)
