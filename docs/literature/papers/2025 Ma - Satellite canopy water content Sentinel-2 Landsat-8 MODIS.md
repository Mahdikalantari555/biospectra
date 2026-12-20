# Note — Ma et al. 2025 (full-text read)

## Citation

Ma, H., Weiss, M., Malik, D., Berthelot, B., Yebra, M., Nolan, R. H., Mialon,
A., Zeng, J., Quan, X., Tagesson, H. T., Olioso, A., & Baret, F. (2025).
Satellite canopy water content from Sentinel-2, Landsat-8 and MODIS: Principle,
algorithm and assessment. *Remote Sensing of Environment*, 326, 114801.
https://doi.org/10.1016/j.rse.2025.114801

## Type and evidence level

Peer-reviewed article, 24 pp., open access (CC BY-NC-ND). Full-text read
2026-12-20 from
`/home/mahdi/RS/Research/Papers/Thesis/2025 Ma - Satellite-Canopy-Water-Content-S2-Landsat8-MODIS.pdf`.

Methodological retrieval study: machine learning trained on PROSAIL simulations,
validated against destructive ground measurements at five campaigns (two
grasslands, one cropland, two forests) and inter-compared with MODIS and five
microwave VOD products over 301 globally distributed LANDVAL sites in 2019.
Evidence level: L1/L2 (simulation-trained retrieval plus ground/relative
validation). No L3; no sugarcane or Khuzestan data; no stress or anomaly claims.

## Method in brief

- **Target definition.** CWC (g cm⁻²) is canopy water content, the product of
  equivalent water thickness (EWT, g cm⁻²) and plant area index (PAI). The paper
  discusses VCW / SCWC / EWT naming and keeps CWC because it is the community
  term. CWC includes all living vegetation elements in principle, but the PROSAIL
  implementation represents green leaves only; stems, trunks and reproductive
  organs are outside the model.
- **Algorithm.** A generic, sensor-agnostic retrieval: a neural network with one
  hidden layer of five neurons (the Weiss et al. 2016/2020 architecture), trained
  on PROSAIL simulations, with a 12-network ensemble whose median is the final
  estimate. Training/test split 2/3–1/3; the number 12 was optimized on the test
  set. The training database contains 80,460 PROSAIL simulations.
- **Training database.** PROSPECT inputs Cab, Cdm and LWC were sampled from the
  TRY database (data up to April 2023; 1st–99th percentile; kernel density
  estimates; no PFT-occurrence weighting), using LWC rather than relative water
  content to preserve realistic co-distribution with dry matter. Soil background
  combines an INRAE Avignon library of 11,955 spectra with the Open Soil Spectral
  Library (OSSL), resampled to 1 nm (35,835 spectra in total); brightness ×
  reference-soil spectra, with 47 reference soils selected by k-means
  (k = 1…n) and reconstructed-spectrum RMSE ≈ 0.01. Other PROSAIL variables follow
  Weiss et al. (2016, 2020).
- **Band strategies.** 14 strategies were designed (St-1…St-11 plus a MODIS-only
  St-13). St-1…St-4 use Sentinel-2 red-edge bands; St-5…St-10 use overlapping
  bands across sensors; St-11/13 add MODIS SWIR3 and the 1240 nm NDWI. Indices
  NDWI1240, NDII (1640 nm) and NDWI (2130 nm) were included as water proxies.
  Sun/view geometry (cosine view and sun zenith, relative azimuth) was an input
  for optical sensors; MODIS nadir-only. The selected St-5 uses
  B4 + B8a + B11 + NDII + geometry for Sentinel-2, the overlapping Landsat-8
  equivalent, and the corresponding MODIS combination.
- **Validation.** Ground sites: Dahra (Senegal grassland), SMAPVEX16 (Canada
  cropland), VALSE2 (France mixed forest), EucFACE (Australia evergreen
  broadleaf forest) and Qinghai (China grassland). Match tolerance ±2 days.
  VALSE2 had 28 plot measurements (1 m²); EucFACE used 25 m rings; Qinghai used
  30 × 30 m plots; SMAPVEX16 included multiple crop types; canola during flowering
  (DOY 180–203) was excluded. Metrics: RMSE, precision/ubRMSE, accuracy/bias and
  R (accepted only when p < 0.05).
- **Inter-comparison.** 308 LANDVALSUB sites were selected; 301 were used for the
  2019 comparison. Values were averaged over 3 × 3 km to avoid point-spread and
  scaling mismatches, with a 5-day matching tolerance, an NDVI difference threshold
  of 0.09 between sensors, and a MODIS snow mask. MODIS uses MCD43A4 NBAR at
  500 m; Sentinel-2 B3/B4 were resampled to 20 m; Landsat-8 is 30 m. Five VOD
  products were compared: ASCAT-IB (active C-band), LPRM-X and LPRM-C (passive
  X/C-band), SMOS-IC (passive L-band) and SMAP-MTDCA (passive L-band).

## Main results

- **Band strategies.** Across all combined ground data (N = 444), St-5 achieved
  R = 0.81 and RMSE = 0.046 g cm⁻². All strategies were similar: RMSE 0.046–0.054
  and R 0.77–0.81. Theoretical RMSE (0.045–0.046) was close to empirical
  performance. St-5 was selected for the reported products.
- **Against ground measurements.** Site R values: Dahra 0.82 (Landsat-8) / 0.88
  (Sentinel-2); Qinghai 0.76 / 0.67; SMAPVEX16 0.77 / 0.67; VALSE2 0.62 / 0.59;
  EucFACE 0.62 / 0.59. RMSE: SMAPVEX16 0.056 (Landsat-8) / 0.065 (Sentinel-2);
  VALSE2 Landsat-8 0.036; EucFACE about 0.005 for both; Dahra and Qinghai about
  0.01. Accuracy rank was grassland > cropland > forest, with the best performance
  in grasslands and the weakest in forests. Sentinel-2 showed slightly larger
  uncertainties than Landsat-8 overall, partly explained by its higher revisit
  and more matching dates (especially SMAPVEX16).
- **MODIS versus high-resolution products.** Over 301 sites, MODIS CWC correlated
  above 0.8 with Landsat-8/Sentinel-2 for most biomes, except bare soil and
  evergreen broadleaf forest. Environmental conditions matter: high precipitation
  (P-V) gave R = 0.20 (MODIS vs Landsat-8) and 0.51 (MODIS vs Sentinel-2); low
  soil moisture (SM-I) gave 0.29 / 0.81; low VOD (VOD-I) 0.67 / 0.87; very low
  VOD (VOD-V) 0.52 / 0.81. Precision/accuracy values are in Table 8 of the paper.
- **VOD comparison.** Global spatial patterns were reasonable, with a spatial
  correlation of about 0.77 with SMOS-IC; temporal trends over eight LANDVAL
  sites (2018–2020) generally matched, with lags in shrublands and evergreen
  broadleaf forest. Active ASCAT tracked temporal variation better than passive
  VOD, consistent with greater sensitivity to canopy structure/leaf water.
  Differences are attributed to VOD including biomass plus water, better microwave
  penetration in dense forests, and stem water that optical CWC does not see.
- **Global maps / time series.** Four-season 2019 MODIS maps showed the expected
  spatial patterns (tropics and boreal forests highest); time series at eight
  LANDVAL sites showed regular seasonal cycles and coincidence with precipitation
  peaks, with a few lags.
- **Improvement over the SNAP parent (V0).** Table 10 shows mixed, generally
  small changes: Qinghai Landsat-8 improved markedly (RMSE 0.013 → 0.008;
  precision 0.012 → 0.007; R 0.83 → 0.76), EucFACE Landsat-8 was similar in
  RMSE (0.005) with R 0.66 → 0.62, Dahra Landsat-8 accuracy was unchanged
  (−0.005 vs −0.005) with precision 0.008 → 0.007 and R 0.81 → 0.82, and
  Sentinel-2 changes were modest. The new algorithm is not a large leap over V0
  everywhere.

## Relevance to CropStress / biospectra

- Provides a concrete CWC definition and unit convention: CWC = EWT × PAI, with
  CWC in g cm⁻². This is directly relevant to Experiment 06's CWC target and to
  any conversion between leaf EWT and canopy water. The Experiment 06 physics
  audit already documents Cw[cm] ≡ EWT[g cm⁻²] and CWC = 10·Cw·LAI kg m⁻²; Ma's
  PAI-based formulation is consistent when PAI = LAI and units are aligned.
- St-5's band strategy (red/NIR/SWIR + NDII + geometry, with B8a for Sentinel-2)
  is a useful external baseline for retrieval experiments, but it is one
  strategy among many; the paper finds band strategy matters less than the
  training-data representativeness and validation design.
- The 12-network ensemble median and the TRY/OSSL parameterization are practical
  references for improving representativeness and stabilizing estimates, but the
  paper's own gains over its parent are mixed and the training database is not
  crop-calibrated for sugarcane.
- The validation protocol (±2-day tolerance, 3 × 3 km aggregation, NDVI-difference
  and snow filters, multiple biomes, precision/ubRMSE plus R) is a useful template
  for any future validation, but it cannot be transplanted without local data.
- The paper explicitly states that formal CEOS validation stage 2 (spatial and
  temporal consistency, inter-product consistency) and stage 3 were not achieved.
  It is therefore not an operational, field-validated product.

## Limits / warnings

- PROSAIL's turbid-medium assumption and green-leaf-only representation miss
  stems, woody tissue and canopy structure; saturation is severe in dense
  vegetation, so high-CWC values carry larger uncertainty.
- Snow is not masked/considered in the retrieval; boreal/winter snow scenes are
  out of domain.
- TRY underrepresents crop species relative to other vegetation types; the soil
  database is not fully representative of Earth-surface soil diversity; ground
  sampling and satellite/ground spatial mismatch remain major uncertainty sources.
- Sentinel-2 uncertainty is slightly larger than Landsat-8 in this study; the two
  sensors are not interchangeable, and inter-sensor differences are influenced by
  processing chains, compositing and cloud screening.
- The MODIS 500 m product cannot be ground-validated directly; comparisons are
  aggregated/inter-comparisons, not independent accuracy assessment.
- No formal CEOS stage-2/3 validation; no sugarcane or Khuzestan data; no stress
  or anomaly labels. CWC is not physiological water stress.
- The paper's reported strategy count and table contents contain minor internal
  inconsistencies (the text says 14 strategies while the extracted table shows
  St-1…St-11 plus St-13); verify against the published PDF before citing exact
  strategy counts.

## Uptake / next candidate actions

Use as the state-of-the-art reference for CWC definitions, band strategies,
ensemble medians and validation design — not as an implementation to copy. Any
local experiment that adopts St-5, the 12-network median or the TRY/OSSL
parameterization should be recorded as a scoped change with its own pre-registered
metrics, and must not be described as field validation. The open todo for
literature-informed parameter priors in Experiment 06 is consistent with this
paper's argument, but Ma did not weight by PFT occurrence and still underrepresents
crops.