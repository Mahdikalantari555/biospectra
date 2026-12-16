# Research plan: Sentinel-2 retrieval of leaf and canopy water

**Scope:** sugarcane / Khuzestan, Sentinel-2 MSI, PROSPECT/PROSAIL. The immediate objective is a defensible result, not a novelty claim.

## 1. Target definitions — do not conflate them

| Target | Definition | Typical unit | Validation data |
|---|---|---|---|
| Leaf sheath moisture (LSM) | Water fraction of sugarcane leaf sheath on wet-mass basis | % wet basis | Fresh and oven-dry sheath mass |
| Leaf EWT / PROSPECT Cw | Water mass per unit leaf area (or equivalent water depth, depending on implementation) | g cm⁻² or cm | Leaf water mass and leaf area |
| Canopy water content (CWC/CCWC) | Water amount per unit ground area in canopy | kg m⁻² or g cm⁻² ground area | Canopy/leaf water plus canopy structure |

Published LSM definition:
\[
LSM(\%wb)=100\frac{FW-DW}{FW}
\]
FW is fresh sheath mass and DW is oven-dry sheath mass. **LSM is not EWT.** An LSM model is validated against LSM, not EWT. A conversion requires paired area/mass measurements and compatible sample support; no fixed conversion should be assumed.

PROSAIL Cw is a leaf-level PROSPECT parameter. CWC is a canopy/ground-area quantity and often involves Cw × LAI, but the exact conversion depends on units, leaf-area convention and represented canopy compartments.

## 2. Two viable tracks

### Track A — Local sugarcane LSM (lowest validation risk)

Hajeb et al. (2023) studied Amir Kabir Sugarcane Agro-Industrial zone, Khuzestan. They report 136 ESUs over eight dates (15 May–23 August 2020), concurrent with Sentinel-2A acquisitions, covering five varieties and seven ratoons. Leaf sheaths were weighed fresh, oven-dried at 80 °C for 24 hours, then weighed. Their simultaneous BRANN reported LSM RMSE = 2.36 percentage points (% wb). The article says data are available on request; it is not an open point-level download.

Request from the data owner/supervisor:
- ESU/sample ID, field/farm ID, coordinates or footprint;
- sampling date (and time if available);
- FW, DW or LSM, with units;
- variety, ratoon, replicates/sample count;
- protocol, drying conditions and quality flags.

If only LSM percentages survive, modelling LSM is still possible; raw FW/DW are preferable for quality control. Do not assume the supervisor's files are exactly the 136-ESU campaign.

### Track B — Leaf EWT with public hyperspectral data

Public leaf datasets can support PROSPECT calibration and cross-species tests. They do not independently validate Sentinel-2 sugarcane EWT in Khuzestan. The bridge requires spectral-response convolution, canopy modelling, domain adaptation and ideally local EWT field observations.

Sequence:
1. Reproduce leaf-level PROSPECT inversion on measured hyperspectral spectra and EWT.
2. Convolve hyperspectral/simulated spectra with official Sentinel-2 MSI SRFs.
3. Test whether Cw remains identifiable at multispectral resolution.
4. Couple PROSPECT to SAIL/PROSAIL and introduce LAI, leaf angle, soil and geometry.
5. Evaluate transfer to local sugarcane only with independent local validation; otherwise call it a transfer demonstration, not local validation.

## 3. What time series adds

A single spectrum can be compatible with several combinations of Cw, Cab, LAI, Cm, leaf angle and soil background. A time series adds trajectory constraints, not ground-truth labels.

Recommended experiments:
1. **Independent-date baseline:** retrieve each clear date independently and retain uncertainty.
2. **Post-retrieval smoothing:** apply Whittaker or another robust smoother to parameter trajectories; compare against held-out field dates.
3. **Temporal prior / joint inversion:** penalize implausible date-to-date jumps while allowing genuine rapid changes.
4. **Phenology/archetype constraint:** learn typical coordinated crop-trait trajectories and infer sparse/noisy dates.

A simple temporal objective is:
\[
J(\Theta)=\sum_t J_{spec}(\theta_t;y_t)+\lambda\sum_t\|\theta_t-\theta_{t-1}\|^2
\]
This is a starting point only. Irrigation, harvest, lodging and senescence can create real discontinuities; use robust or phenology-aware penalties rather than forcing smoothness.

**Literature precedent:** Yin et al. (2025) learn crop-trait archetypes from Sentinel-2 time series using a PROSAIL-based inversion operator and phenological synchronization. Their maize-to-cereal evaluation establishes temporal archetype retrieval and cross-crop transfer as existing research directions, not untouched novelty.

Compare independent dates, smoothing and temporal priors using identical spatial/temporal holdouts.

## 4. Generalization and transfer

Global-to-Khuzestan transfer is a domain-shift problem: crop/cultivar, canopy architecture, soil, climate, management, sensor response, geometry and measurement protocol differ.

- **Spectral harmonization:** standardize reflectance units, wavelength grids, band definitions, SRF convolution and preprocessing.
- **Leaf-domain pretraining:** use diverse leaf EWT spectra; retain species/site identifiers.
- **Sensor bridge:** convolve spectra with S2A/B/C SRFs and quantify information loss.
- **Canopy bridge:** use PROSAIL with explicit LAI, leaf-angle, soil and geometry distributions; leaf spectra are not canopy reflectance.
- **Local adaptation:** calibrate a small number of parameters with local observations if available; otherwise report zero-shot transfer honestly.
- **External evaluation:** hold out entire sites/species/campaigns, not random spectra from the same leaves.

Report source-domain performance, target-domain performance before/after adaptation and uncertainty coverage. Never split replicates or dates from one plant/ESU across train and test.

## 5. Evaluation and decision gate

For LSM, use farm/field- or date-grouped holdouts; avoid random ESU/pixel splits that leak neighboring or repeated observations. For EWT transfer, hold out sites/species/campaigns. Report MAE, RMSE, bias, R², normalized RMSE, units and sample counts; include uncertainty intervals where feasible.

- If local 2020 LSM data with coordinates/dates can be obtained: start with Track A and reproduce a Sentinel-2 baseline.
- If not: develop EWT inversion with public hyperspectral datasets, and clearly label Khuzestan use as unvalidated transfer until local EWT ground truth exists.
- Do not compare the published 2.36% LSM RMSE directly unless target definition, split, sample support and preprocessing match.
