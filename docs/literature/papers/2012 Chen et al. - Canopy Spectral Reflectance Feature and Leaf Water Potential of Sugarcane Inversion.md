# Note — Chen, Wang, Li, Zhang & Zhong 2012 (full-text read)

## Citation

Chen, H., Wang, P., Li, J., Zhang, J., & Zhong, L. (2012). Canopy spectral
reflectance feature and leaf water potential of sugarcane inversion.
*Physics Procedia*, 25, 595–600.
https://doi.org/10.1016/j.phpro.2012.03.131

## Type and evidence level

Conference proceedings paper (*Physics Procedia* 25, 595–600, 6 pp., 10
references; 2012 International Conference on Solid State Devices and Materials
Science). © 2012 Elsevier B.V.; article footer states open access under the
CC BY-NC-ND licence. Full-text read 2026-12-23 from the locally supplied PDF
(`/home/mahdi/RS/Research/Papers/Thesis/2012 Chen et al. - Canopy-Spectral-Reflectance-Feature-Leaf-Water-Potential-Sugarcane-Inversion.pdf`).

Single-season pot experiment (Guangzhou, 2009) with four irrigation levels,
hyperspectral canopy reflectance (350–2500 nm, FieldSpec 3) and leaf water
potential (PSYPRO); five simple linear regressions of leaf water potential on
an RVI/NDVI ratio from five band pairs; calibration n = 32 and prediction
n = 20. Evidence level: controlled pot experiment with a measured physiological
reference; a small-sample correlation study, not satellite data, not a field
study, and not an independent validation of any thesis model. No stress or
anomaly labels, no CWC/EWT retrieval, no Khuzestan data.

## Method in brief

- **Site and plant material.** South China Agricultural University, Guangzhou
  (113.3475°E, 23.1574°N), 30 March–15 August 2009. Cultivar “new sugarcane 22
  (T22)” grown in 28 opaque gray plastic containers (0.60 m × 0.60 m × 0.4 m),
  red loam soil from Xingfu farm, Leizhou City, Zhanjiang, Guangdong; 28
  containers divided into 7 plots and randomly arranged in the canopy to
  minimize shading; planting spacing 0.6 × 0.3 m; dense cover intended to
  minimize soil influence.
- **Irrigation treatments.** At the tillering and elongation stages, four
  levels: normal (CK, 70–80% of field water-holding capacity), light drought (L,
  60–70%), middle drought (M, 50–60%) and serious drought (S, 40–50%); each
  treatment repeated four times; all other management identical. Soil moisture
  measured every 3 days with a TRIME-P3 at 10, 20 and 30 cm (three
  measurements per layer; mean of the three layers per container); irrigation
  adjusted to the target.
- **Canopy spectra.** ASD FieldSpec 3 with Pro Lamp Assembly (350–2500 nm;
  resolution 3 nm at 350–1000 nm, 7 nm at 1000–2500 nm; sampling interval
  1.4 nm and 2 nm). Measured 11:00–14:00 on sunny, cloudless days; bare fibre
  25° field of view, about 50 cm above the canopy (≈22.5 cm diameter spot); at
  least five consistent measurements per canopy, each the mean of three
  consecutive full-range scans.
- **Leaf water potential.** PSYPRO water-potential system (Wescor, USA),
  8:00–18:00 on the middle of the first unfolded leaf at the top; at least
  three consistent measurements per treatment; treatment value is the mean of
  three. Diurnal curves were recorded for tillering (Fig. 1) and elongation
  (Fig. 2); leaf water potential at about 14:00 was chosen for the spectral
  regression.
- **Inversion models.** Visible (460 or 560 nm) and infrared (860, 960 or
  1200 nm) reflectances are combined into RVI and NDVI; the ratio RVI/NDVI
  (`RRVI/RNDVI` in Table I) is the single independent variable X; five linear
  models Y = aX + b are fitted; calibration n = 32 and prediction n = 20;
  correlation coefficient r and F are reported.

## Key results

- **Leaf water potential pattern.** Strong diurnal variation, with a maximum
  around 8:00 and a minimum around 14:00 (tillering) or 14:00–16:00
  (elongation); the tillering curve was steeper than the elongation curve.
  Leaf water potential decreased with soil water content: CK > L > M > S.
  Figures 1–2 are image-only; the extracted axis text is garbled, so exact
  potentials cannot be verified from the text.
- **Reflectance pattern.** Visible reflectance was low with a green peak at
  550–560 nm (about 10–20%); the 760–1200 nm plateau depended on leaf internal
  structure; 1300–2500 nm was unstable due to atmospheric water-vapour
  absorption near 1400 and 1900 nm. Across most bands, canopy reflectance
  increased with drought: CK < L < M < S.
- **Regression results (Table I; X = RRVI/RNDVI, Y = leaf water potential).**

| Band pair (nm) | Equation | Calibration r (n=32) | Prediction r (n=20) | F |
|---|---|---|---|---|
| 460, 860 | Y = −0.125X − 0.455 | 0.692 | 0.772 | 13.8 |
| 460, 960 | Y = −0.247X + 0.135 | 0.683 | 0.723 | 13.1 |
| 460, 1200 | Y = −0.141X − 0.084 | 0.718 | 0.927 | 15.9 |
| 560, 960 | Y = −0.186X + 0.204 | 0.754 | 0.927 | 19.8 |
| 560, 1200 | Y = −0.823X + 3.732 | 0.744 | 0.887 | 18.6 |

- All five models are reported significant at α = 0.01; prediction r ranged
  0.772–0.927 (mean 0.847). The abstract and Conclusion 3 identify 460+1200 nm
  and 560+960 nm as optimal (prediction r = 0.927); Conclusion 2 separately
  identifies 560+960 nm as optimal with r = 0.754 (the calibration value).
  Both statements are reported as printed.

## Limits / warnings

- **Design and sample-size documentation is incomplete.** 28 containers are
  said to be divided into 7 plots; four irrigation levels each repeated four
  times implies 16 treatment units, not 28, and the mapping among containers,
  plots and replicates is not explained. The provenance of the calibration
  (n=32) and prediction (n=20) samples is not described (whether they are
  2 stages × 4 treatments × 4 replicates, repeated measurements over dates, or
  a random split), nor whether the calibration and prediction samples are
  independent. Pooling stages or dates and reusing the same pots would make
  the correlation/split optimistic.
- **Reporting inconsistencies.** Prediction r is higher than calibration r for
  the two “optimal” models (0.927 vs 0.718 and 0.927 vs 0.754), which is
  unusual and unexplained. Conclusion 2 says 560+960 nm is optimal with
  r = 0.754 while the abstract and Conclusion 3 give r = 0.927 for the two
  optimal models. F values are printed without degrees of freedom or an
  explained hypothesis. Only r is reported: no RMSE/MAE/bias, no confidence
  intervals and no adjustment for testing five band pairs.
- **Timing and scale mismatch.** Spectra were collected across 11:00–14:00 but
  only leaf water potential measured at about 14:00 is regressed, chosen post
  hoc from the diurnal curves. Leaf water potential was measured on a top
  unfolded leaf (leaf level) while reflectance was measured over the canopy
  (≈22.5 cm spot). The trial used potted plants under an artificial lamp in a
  canopy shelter, not field conditions; the authors themselves conclude that
  field studies are needed.
- **Bands are not Sentinel-2 bands.** 460, 560, 860, 960 and 1200 nm come from
  a 350–2500 nm spectroradiometer. Sentinel-2 has no 960 nm or 1200 nm band
  (closest are B8/B8A ≈ 842/865 nm and B11 ≈ 1610 nm; B3 ≈ 560 nm; the 460 nm
  band is near B2 ≈ 490 nm but not identical). No SRF convolution, satellite
  data, atmospheric correction or cross-sensor transfer is attempted; 960 nm
  and 1200 nm also lie near atmospheric water-vapour absorption regions, which
  the paper acknowledges only for 1300–2500 nm.
- **Statistical and scope limits.** Single cultivar (T22), one pot season
  (2009), one site, 6-page conference paper with 10 references. No independent
  spatial/temporal validation, no repeated-season test, no CWC/EWT or LAI
  retrieval, no PROSAIL/RTM modelling, no stress or anomaly classification and
  no Khuzestan/field data. The exact RVI/NDVI definitions and band ordering are
  not stated explicitly in the extracted text; the models are reproduced from
  Table I as printed. Generalisation to field sugarcane or satellite sensors is
  not demonstrated.

## Relevance to CropStress / biospectra

- **BioSpectra (water retrieval / Experiment 06 and the leaf-water-potential
  link).** Background only. It is sugarcane-specific and shows that canopy
  reflectance responds to irrigation-driven leaf-water-potential changes in a
  controlled pot trial (reflectance CK < L < M < S; leaf water potential
  CK > L > M > S). It does not retrieve CWC/EWT, does not use PROSAIL or
  Sentinel-2, and its 960/1200 nm band pairs are unavailable on Sentinel-2. The
  RVI/NDVI ratio is an empirical candidate form, not a validated index; do not
  add it as a baseline or adopt its regressions without field and satellite
  validation. It can be cited only as context for the physiological meaning of
  water status in sugarcane and for the distinction between leaf water
  potential and canopy water content.
- **CropStress framing.** Leaf water potential is a direct physiological
  water-status indicator; the study supports the premise that water deficit
  affects sugarcane canopy reflectance and that reflectance orders with
  irrigation treatment. It is not an anomaly-detection, stress-labelling or
  remote-sensing study; there are no satellite observations, no temporal model,
  no Khuzestan data and no L3 field validation for the thesis. It is not
  evidence for or against the anomaly-detection method.
- **Relation to Ma (2025), Zérah (2024), Chrysostomou (2026), Rodenbäck
  (2027).** This is an earlier, much smaller empirical link between canopy
  reflectance and a leaf-level physiological water variable; unlike Ma it does
  not define CWC, unlike Zérah it has no forward model or uncertainty
  propagation, unlike Chrysostomou/Rodenbäck it has no symbolic-regression
  search workflow and no satellite-scale validation. Use only as sugarcane
  water-physiology background.
- **Verification before citation.** The 28-container/7-plot/4-treatment
  mapping, the n=32/n=20 sample provenance, the calibration-vs-prediction r
  discrepancy (0.718/0.754 vs 0.927), the F degrees of freedom and the exact
  RVI/NDVI formula need checking against the published PDF; the diurnal
  figures are image-only and cannot be read from the extracted text.

## Uptake / next candidate actions

No experiment or candidate change follows from this paper. Keep it as
background for sugarcane leaf-water-potential physiology and the water-status
gap (leaf water potential vs canopy water content). If a water-status index is
ever sought from Sentinel-2, use the paper only to motivate the physiological
target; it does not supply S2 bands, a validated equation, CWC references or a
field validation protocol. Record it in the literature notes and do not promote
its r = 0.927 to a headline accuracy claim.
