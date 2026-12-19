# Water retrieval and relative plant-water status: methods review

**Status:** research design; proposed methods are not yet implemented or locally validated.  
**Scope:** Sentinel-2 MSI, PROSPECT-D/4SAIL, sugarcane canopy application, and operation without dense local ground truth.

## 1. Executive decision

Do not force every output into an absolute water-content estimate. Maintain two distinct products:

1. **Physical retrieval:** estimate green-canopy water content (CWC) in physical units from Sentinel-2 reflectance using a PROSAIL-informed model. Report uncertainty and model-domain flags.
2. **Relative water-status/anomaly index:** estimate whether a pixel or field is spectrally drier/wetter than its own expected condition after controlling for phenology, canopy amount, weather and observation geometry.

Symbolic regression is a good candidate for the second product. Call it a **relative water-status index** or **canopy water anomaly score**, not EWT, CWC, total plant water or calibrated stress probability unless independent measurements support those interpretations.

## 2. Target definitions — do not conflate them

| Quantity | Meaning | Typical unit | Interpretation |
|---|---|---|---|
| Leaf EWT (PROSPECT Cw) | Water mass per unit leaf area | g cm⁻² or equivalent cm | Leaf-level parameter |
| Leaf water content (LWC) | Water relative to fresh/dry leaf mass | dimensionless or % | Not interchangeable with EWT |
| Green-canopy CWC | Water in green foliage per unit ground area | kg m⁻² or g cm⁻² ground | Can be approximated from EWT × compatible LAI/PAI |
| Whole-plant water | Water in leaves, sheaths, stalks and other living organs | kg m⁻² or mass | Not represented by standard green-leaf PROSAIL assumptions |
| Relative water-status score | Stage-conditioned spectral anomaly | dimensionless | Suitable for exploratory monitoring without local water labels |

For compatible definitions:

\[
CWC_{green}=EWT_{leaf}\times LAI_{green}
\]

If EWT is in g cm⁻² and LAI is dimensionless, multiply by 10 to obtain kg m⁻². Verify the forward model's Cw unit and LAI convention before conversion. If Cw is stored as cm, Cw_cm × LAI × 10 gives kg m⁻² under the usual water-density conversion.

Ma et al. (2025) define CWC/VWC as EWT multiplied by PAI. However, their PROSAIL implementation represents the canopy using green components and a turbid-medium assumption. It must not be interpreted as total sugarcane plant water including stalks or sheaths.

## 3. Spectral indices and physical meaning

Use consistent atmospherically corrected surface reflectance, harmonized grids and explicit cloud/shadow masks. These indices are proxies, not direct water measurements.

| Index / feature | Formula | Interpretation | Main limitation |
|---|---|---|---|
| NDII / NDWI1640 | (NIR − SWIR1) / (NIR + SWIR1) | Sensitive to vegetation liquid water through SWIR absorption | Influenced by canopy amount, soil, structure and phenology |
| NDWI Gao / NDWI2130 | (NIR − SWIR2) / (NIR + SWIR2) | NIR–SWIR water-sensitive contrast | Sentinel-2 SWIR2 is natively coarser; resampling adds no detail |
| NDWI1240 | (NIR − SWIR3) / (NIR + SWIR3) | Uses absorption near 1.24 µm | Not directly available as a standard Sentinel-2 band |
| MSI | SWIR1 / NIR | Common moisture-stress proxy; higher values often indicate lower canopy water | Not an absolute water retrieval |
| SRWI | NIR / SWIR (band definition must be fixed) | Simple ratio water proxy | Sensitive to band choice and background |
| NDVI | (NIR − Red) / (NIR + Red) | Greenness / canopy and phenology context | Weak as direct water metric; saturates in dense canopies |
| Red-edge (B5/B6/B7/B8A) | Reflectance or combinations | Canopy amount/chlorophyll context, helps reduce ambiguity | Not water-specific |

**Compact Sentinel-2 feature shortlist from Ma et al. (2025):** B4, B8A, B11, NDII, and geometry features (cosine of view zenith, solar zenith and relative azimuth). Their selected St-5 combination had pooled R = 0.81 and RMSE = 0.046 g cm⁻². Most tested band combinations performed similarly; index additions helped in some sites/crop conditions but not consistently. Keep B12, NDWI, red-edge bands and NDVI as ablation candidates rather than assuming more features always help.

B11/B12 are 20 m bands. A 10 m resampled stack must not be described as providing 10 m SWIR water information.

**Formula note:** the standard normalized-difference form has the sum in the denominator. The extracted text of Ma et al. contains a text-extraction/typesetting anomaly in the NDII denominator; use the standard NDII formula above and verify the rendered equation before implementation.

## 4. Method A — PROSAIL-informed quantitative CWC retrieval

### Literature baseline: Ma et al. (2025)

Ma et al. developed a sensor-independent CWC algorithm using PROSAIL simulations parameterized with global plant-trait (TRY) and soil spectral (OSSL) databases. The neural network had one hidden layer with five neurons. They trained 12 networks and used the median estimate to reduce initialization sensitivity. Their database contained 80,460 PROSAIL simulations, split randomly into two-thirds training and one-third synthetic testing.

For Sentinel-2, the selected input was B4 + B8A + B11 + NDII + geometry. Across five ground campaigns, the pooled Sentinel-2/Landsat-8 retrieval had R = 0.81 and RMSE = 0.046 g cm⁻². Performance was generally better for grasslands than croplands and forests, and uncertainty increased at high CWC. This is a methodological precedent, not a guarantee of equivalent performance for Khuzestan sugarcane.

### Recommended implementation

1. Generate realistic PROSAIL-D simulations with distributions for Cw, Cab, Cm, LAI, leaf-angle distribution, soil spectra and geometry. Include realistic sensor noise and processing residuals where justified.
2. Convolve simulated spectra with official Sentinel-2A/B/C MSI SRFs matching the acquisition platform.
3. Compute the selected features from simulated reflectance.
4. Train a small ensemble surrogate to predict green CWC, or jointly predict Cw and LAI and derive CWC.
5. Apply block-wise to real Sentinel-2 scenes; export CWC, ensemble spread, input-domain flags and diagnostics.
6. Compare against NDII/MSI and feature ablations. Do not select the model solely on synthetic RMSE.

### Identifiability and uncertainty

Reflectance can be explained by multiple combinations of Cw, LAI, Cab, Cm, soil and geometry. Report parameter correlations/posterior spread or ensemble spread; flag predictions near simulation-domain boundaries; test sensitivity to soil, LAI, leaf-angle and geometry priors; quantify recovery under noise and deliberate model mismatch. Ensemble standard deviation is model disagreement, not automatically a calibrated confidence interval. A low spectral reconstruction error does not prove that retrieved Cw is correct.

## 5. Method B — physics-constrained self-supervised inversion

Zérah, Valero and Inglada (2024) propose a variational-autoencoder / Bayesian inversion architecture that embeds PROSAIL in the learning system and exploits unlabeled Sentinel-2 imagery. Their published evaluation focuses on in-situ LAI and canopy chlorophyll content (CCC) over four campaigns and three European sites, with performance equivalent to or better than SNAP SL2P.

This is important because it addresses dependence on parameter distributions used to generate simulation-trained datasets. It is not evidence that the same method has already been validated for Cw/EWT or sugarcane water retrieval.

**Possible follow-up:** after the current surrogate baseline is stable, train an encoder on real Sentinel-2 spectra and decode latent biophysical parameters through a differentiable or differentiably approximated PROSAIL observation operator. Optimize spectral likelihood plus defensible priors. Add a separate Cw identifiability study; do not assume LAI/CCC results transfer to Cw.

**Source-access limitation:** the ScienceDirect open-access record, abstract and highlights were accessible, but the complete article body/PDF could not be retrieved through the available source interface in this review. This section is deliberately limited to claims supported by the accessible record. Obtain and inspect the complete paper before reproducing architecture details or equations.

## 6. Method C — relative water-status index with symbolic regression

This is the recommended primary research path if paired local EWT/CWC measurements cannot be obtained.

### Define the question

For each pixel, estimate whether its water-sensitive spectral response is unusual relative to what is expected for the same field, phenological stage, canopy amount, weather/water-demand conditions and observation geometry.

This addresses a central confounder: low NDII can indicate low leaf water, but can also indicate sparse canopy, exposed soil, senescence or structural differences.

### Candidate inputs

- **Water-sensitive:** NDII, NDWI, MSI, B11/B8A, B12/B8A.
- **Canopy/phenology controls:** NDVI, EVI2, red-edge indices, LAI if available, days since cycle start, phenology phase.
- **Weather/demand:** recent precipitation, reference ET/ET0, temperature, VPD if available, cumulative climatic water deficit over several windows.
- **Observation controls:** solar/view geometry, cloud/shadow distance, valid-observation count, sensor/platform and date.

Do not feed all variables blindly into symbolic regression. First test redundancy, missingness and physical plausibility.

### Residual-based formulation

Fit an expected water-sensitive response conditioned on non-water context:

\[
\widehat{I}_{water}(p,t)=f(Phenology,Canopy,Weather,Geometry)
\]

Then calculate a standardized residual:

\[
S(p,t)=\frac{I_{water}(p,t)-\widehat{I}_{water}(p,t)}
{\sigma_{field,phase}}
\]

Choose and document the sign convention. A robust alternative uses median and MAD rather than mean and standard deviation. A multi-index score can combine residuals of NDII, MSI and NDWI, but its scale must remain dimensionless and empirically defined.

### Symbolic-regression safeguards

- Fit on training farms/years only; validate on held-out farms and a held-out year.
- Use grouped splits, not random pixel splits.
- Penalize expression complexity and unstable denominators.
- Restrict operators initially to +, −, ×, protected division, log1p, sqrt and low-order powers.
- Normalize inputs using training-only statistics.
- Test sign consistency, plausible monotonicity and sensitivity to missing inputs.
- Compare with NDII alone, MSI alone, linear/GAM residual models and tree-based residual models.
- Report the equation, complexity, grouped validation results and uncertainty.

A discovered expression is a compact empirical law within the tested domain, not a universal plant-water law.

## 7. Method D — microwave / radar context

Microwave vegetation optical depth (VOD) is a canopy-water proxy and can provide independent, coarse-scale contextual evidence. Ma et al. compare optical CWC against several VOD products and discuss combining optical and microwave observations. VOD is affected by biomass, canopy structure, frequency, incidence angle and environment; it is not a pure water measurement.

Sentinel-1 VV/VH backscatter can support temporal/contextual analysis, but should not be treated as direct CWC ground truth. Use it as an auxiliary feature or corroboration layer, with explicit structure/soil-moisture confounding. Coarse global VOD products cannot validate individual 20 m pixels; aggregate to compatible spatial/temporal support.

## 8. What the sugarcane 3-D ray-tracing paper contributes

Wang et al. (2017) developed a 3-D sugarcane canopy architecture + ray-tracing + steady-state C4 photosynthesis model. It requires seasonal measurements of stem arrangement, heights, leaf insertion points, leaf angles, lengths and curvature. The model was checked against previously published dry-mass data for three cultivars.

This is **not a vegetation-water retrieval or CWC validation method**. Its relevance is that sugarcane row architecture creates heterogeneous illumination and exposes a structural limitation of homogeneous turbid-medium models such as standard SAIL/PROSAIL. It motivates testing row/clumping/leaf-angle mismatch as a source of retrieval bias. Do not adopt the full 3-D model now: its structural inputs are unavailable and it addresses photosynthesis/light interception rather than water retrieval.

## 9. Validation without dense local ground truth

No single no-ground-truth test establishes absolute CWC accuracy. Use a validation ladder and report each level separately.

| Level | Test | What it establishes | What it does not establish |
|---|---|---|---|
| 1. Forward-model tests | Recover known simulated parameters; test PROSAIL consistency | Code correctness and inversion behaviour under model assumptions | Real-world accuracy |
| 2. Synthetic stress tests | Noise, soil mismatch, LAI/Cw correlation, geometry/SRF perturbation, out-of-range samples | Robustness, identifiability and uncertainty under tested perturbations | Local field validity |
| 3. External leaf validation | LOPEX93 paired leaf spectra and EWT; sample/species-grouped splits | PROSPECT-D leaf-level performance | Canopy CWC or local sugarcane performance |
| 4. Sensor information loss | Convolve measured hyperspectral leaf spectra with official MSI SRFs | How much leaf EWT information remains in MSI bands | Real canopy retrieval accuracy |
| 5. Cross-product consistency | Matched Sentinel-2/Landsat dates; aggregated optical CWC vs coarse VOD | Relative consistency and scale-aware plausibility | Independent absolute truth |
| 6. Temporal plausibility | Within-field trajectories, stage-conditioned residuals, predeclared rain/irrigation response windows, harvest/senescence discontinuities | Coherent temporal behaviour | Causal proof of water stress |
| 7. Negative controls | Bare soil, non-crop, shadow/cloud edges, post-harvest fields | Spurious anomaly/false-alarm behaviour | Sensitivity to every true stress case |
| 8. Event association | Independent irrigation interruption, heat/drought episode or field-operation records | Association with documented events | Physiological diagnosis without plant measurements |
| 9. Sparse targeted field checks | A small number of geolocated leaf or sheath samples with FW/DW/area | Local independent evidence or calibration, depending on design | Broad accuracy unless representative |

### Recommended no-GT protocol

1. Freeze the algorithm before final held-out farm/year analysis.
2. Use spatially separated farms and a temporal holdout. Never randomly split neighboring pixels from the same field/date across train and test.
3. Test invariance to geometry, soil background, platform, resampling, atmospheric residuals and cloud-edge contamination.
4. Test expected direction under independently documented events, with lag windows declared before examining results.
5. Run negative controls and report false-alarm rates on bare soil, non-crop and post-harvest areas.
6. Compare independent proxies at compatible scale and state where they disagree.
7. Report stability across farms, years and growth stages, plus bootstrap intervals over farms—not only pixel counts.
8. Keep synthetic metrics, external leaf metrics, cross-product agreement and event association in separate tables.

A score passing these tests may be described as a **validated relative anomaly indicator within the tested domain**. It still cannot be described as validated absolute CWC or proven physiological water stress without independent reference measurements.

## 10. Practical BioSpectra research sequence

| Priority | Experiment | Output | Decision |
|---|---|---|---|
| P0 | NDII, NDWI, MSI and NDVI time-series baselines | Index rasters and field trajectories | Establish simple baselines |
| P1 | Current PROSAIL-trained CWC surrogate | CWC, ensemble spread, domain flags | Exploratory quantitative retrieval until externally validated |
| P1 | Stage-conditioned residual index | Relative water-status anomaly map | Main no-local-GT candidate |
| P2 | Symbolic regression on training farms/years | Compact anomaly equation | Keep only if it beats simple baselines on grouped holdouts |
| P2 | Cross-sensor and VOD comparisons | Scale-aware consistency report | Corroboration, not truth |
| P3 | Physics-constrained self-supervised inversion | Probabilistic parameter retrieval | Consider after baseline and identifiability analysis |
| P3 | Sugarcane structural correction | Row/clumping-aware uncertainty or model | Only if architecture information becomes available |

### Suggested outputs

- **Layer 1:** CWC_green_kg_m2 — exploratory physical estimate, not locally validated.
- **Layer 2:** Relative_Water_Status_Anomaly — dimensionless stage- and field-conditioned anomaly score.
- **Layer 3:** Retrieval_Confidence_Flags — spectral-domain, geometry, cloud, uncertainty and canopy-density flags.
- **Report:** grouped validation, negative controls, event association, cross-product comparisons and limitations.

## 11. References

1. Ma, H., Weiss, M., Malik, D., Berthelot, B., Yebra, M., Nolan, R. H., Mialon, A., Zeng, J., Quan, X., Tagesson, H. T., Olioso, A., & Baret, F. (2025). Satellite canopy water content from Sentinel-2, Landsat-8 and MODIS: Principle, algorithm and assessment. *Remote Sensing of Environment, 326*, 114801. https://doi.org/10.1016/j.rse.2025.114801
2. Zérah, Y., Valero, S., & Inglada, J. (2024). Physics-constrained deep learning for biophysical parameter retrieval from Sentinel-2 images: Inversion of the PROSAIL model. *Remote Sensing of Environment, 312*, 114309. https://doi.org/10.1016/j.rse.2024.114309
3. Wang, Y., Song, Q., Jaiswal, D., de Souza, A. P., Long, S. P., & Zhu, X.-G. (2017). Development of a three-dimensional ray-tracing model of sugarcane canopy photosynthesis and its application in assessing impacts of varied row spacing. *BioEnergy Research, 10*, 626–634. https://doi.org/10.1007/s12155-017-9823-x

## 12. Source-reading notes

- **Ma et al. (2025):** full open-access PDF inspected, including target definitions, PROSAIL parameterization, network design, feature experiments, ground-site evaluation, cross-sensor/VOD comparisons, uncertainty discussion and limitations.
- **Wang et al. (2017):** full open-access article text inspected, including canopy architecture, ray-tracing/photosynthesis model, validation against published dry-mass observations and limitations.
- **Zérah et al. (2024):** ScienceDirect open-access record, abstract and highlights inspected. The complete article body/PDF was not retrievable through the available source interface. Do not treat details beyond the accessible record as verified; obtain and inspect the complete paper before reproducing its architecture or equations.
