# Note — Chrysostomou et al. 2026 (full-text read)

## Citation

Chrysostomou, C., Neophytides, S. P., Mavrovouniotis, M., & Hadjimitsis, D. G.
(2026). Optimized spectral indices for global vegetation and water mapping using
Sentinel-2. *Scientific Reports*, 16, 4491.
https://doi.org/10.1038/s41598-025-34720-x

## Type and evidence level

Peer-reviewed article, 13 pp., open access (CC BY-NC-ND). Full-text read
2026-12-20 from
`/home/mahdi/RS/Research/Papers/Thesis/2026 Chrysostomou et al. - Symbolic-Regression-Vegetation-Water-Indices-SRVI-SRWI.pdf`.

Symbolic-regression study deriving two thematic spectral indices on a single
Mediterranean training site and evaluating them on eleven globally distributed
validation regions using ESA WorldCover 2021 labels and Jeffries–Matusita
(JM) separability. Evidence level: L0/L2-relative (thematic classification
separability, not quantitative retrieval). No ground biophysical validation, no
CWC retrieval, no sugarcane or Khuzestan data, no stress or anomaly claims.

## Method in brief

- **Discovered indices.**
  - SRVI = (2.0·NIR − 3.0·Red) / (NIR + Red + 0.5·Green + 0.5·SWIR1)
    (Eq. 11; algebraically Eq. 12).
  - SRWI = (Green + Blue − NIR − SWIR1) / (Green + Blue + NIR + SWIR1)
    (Eq. 14; Eq. 13 is the unsimplified form with duplicated blue terms).
- **Training.** Sentinel-2 Level-2A surface reflectance, 12 least-clouded 2021
  acquisitions, Limassol district, Cyprus (406 km²; bbox [32.90, 33.09],
  [34.64, 34.85]), sampled on a 10 m grid with ESA WorldCover 2021 labels.
  Stratified 1 km block sampling; reflectances clipped to [0, 1] and robust
  per-band normalized. Candidate bands: B2–B8A, B11–B12; B1/B9 excluded and B10
  absent in L2A. PySR with population 1000, tournament 7, crossover 0.5,
  mutation 0.1, depth ≤ 6, node cap 40, protected operators {+, −, ×, ÷ε, min,
  max, abs, √}; no exp/log/trig/power operators. Up to 800 generations with
  early stopping after 50 without improvement; hold-out Limassol blocks disjoint
  from structural edits and constant tuning. The objective was JM separability
  minus complexity and phenology regularizers, with λC/λP grid-searched; the
  final expressions were the simplest near-maximal, physically plausible forms.
- **Validation.** Eleven named regions (Sydney, São Paulo, Nile Delta, Aquitaine,
  Po Valley, Atlas Mountains, Punjab, Constanța, Cape Town, Central Valley and
  the Mekong Delta), 12 single-date scenes each (144 images total), 13,488 km²
  mapped area, 2021, cloud/shadow masked, 20/60 m bands resampled to 10 m.
  Benchmark indices: NDVI, EVI, SAVI, MSAVI2, NDRE; NDWI, MNDWI, AWEI, WI2015,
  TCW. Metrics: monthly JM distances averaged over months; paired t-test,
  Wilcoxon signed-rank, Cohen's d and TOST equivalence (JM ± 0.2 margin).
- **Reported inconsistency to verify.** The text names eleven validation regions
  and 144 images (12 per each of 12 study areas), but Table 1 lists only ten
  regions and the total area; the Mekong Delta is named in the text but absent
  from Table 1. Check the published table before citing exact counts.

## Main results

JM distance (0 = indistinguishable, 2 = fully separable), averaged over months
and the eleven regions:

| Task | SRVI / SRWI | Best benchmarks | SRVI/SRWI vs benchmarks |
|---|---|---|---|
| Vegetation vs non-vegetation | 1.15 ± 0.51 | NDVI 1.13, SAVI 1.10, MSAVI2 1.06, EVI 1.01, NDRE 0.98 | All significantly higher (Wilcoxon/t p < 0.01); d = 0.62 vs EVI, 0.42 vs MSAVI2, 0.37 vs NDVI, 0.27 vs SAVI, 1.03 vs NDRE (TOST p = 0.057) |
| Vegetation-type separation | 0.42 ± 0.34 | NDVI 0.41, EVI/SAVI/NDRE/MSAVI2 0.37 | Gains small; only SAVI/NDRE significant in both tests (p ≈ 0.03–0.04); MSAVI2 t-test only; NDVI/EVI not significant; d = 0.18–0.34 |
| Water detection | 1.53 ± 0.33 | AWEI 1.48, MNDWI 1.47, NDWI 1.46, TCW 0.81, WI2015 0.78 | Higher than NDWI/MNDWI (d = 0.60/0.39) and far above WI2015/TCW (d = 1.36/1.94); comparable to AWEI in aggregate (d = 0.18; Wilcoxon p = 0.654, t p = 0.143) |

The paper argues that SRVI retains sensitivity in dense vegetation because its
dynamic range is wider than NDVI's, while pushing non-vegetation (water, built-up,
barren) negative; SRWI produces a tighter positive water cluster and pushes
built-up/shadow pixels more negative, enabling a near-zero global threshold.
It reports that thresholds were discussed operationally but not globally optimized,
and that shallow/turbid water or floating vegetation can move values toward zero.

## Caveats stated by the authors

- Optimization targeted WorldCover labels; label noise, class-boundary uncertainty
  and local misclassification propagate into the objective.
- L2A resampling, residual atmospheric effects, adjacency, BRDF and
  view/illumination geometry may affect index values, especially at sharp
  boundaries and high-relief terrain.
- Thresholds were not globally optimized; local adaptation (positive offsets for
  turbid water, ancillary masks for saline flats/reflective rooftops) is needed.
- The search space excluded logarithmic, exponential and trigonometric operators,
  which may preclude competitive compact forms.
- No ground biophysical validation, no continuous global map, no cross-sensor
  transfer evaluation (Landsat-8/9, Sentinel-3), no uncertainty quantification,
  and no per-region consistency statistics beyond aggregated monthly JM and paired
  tests.
- The TOST column is printed with p < 0.001 even for within-vegetation differences
  of only ~0.04–0.05 against a ±0.2 equivalence margin, which is counterintuitive
  for an equivalence test; verify the TOST implementation/interpretation before
  using these p-values.

## Relevance to CropStress / biospectra

- SRVI and SRWI are useful **external index baselines** for water/vegetation
  masking and thematic screening. SRWI's four-band difference-over-sum form is
  compact, sign-consistent (positive for water), and easier to threshold than
  NDWI/MNDWI/AWEI in the paper's evaluation; SRVI's wider dynamic range is a
  useful counter-example to NDVI saturation in high-biomass vegetation.
- The symbolic-regression workflow is a relevant interpretable baseline: it
  discovers expressions from physically interpretable building blocks, constrains
  complexity, and validates out of sample. This connects to Experiment 06's sparse,
  interpretable symbolic search over a finite grammar — but that experiment is a
  CWC retrieval study, not a thematic classification, and the two should not be
  conflated.
- The paper supports treating indices as **thematic/proxy** tools, not as
  quantitative water-content retrievals. SRWI must not be presented as CWC or as
  a stress indicator.
- No sugarcane, Khuzestan, field-label or anomaly-detection evidence.

## Limits / warnings

- Training and evaluation depend on WorldCover labels; no ground truth for
  vegetation/water condition.
- Single-site training (Limassol) with global validation; the paper does not
  demonstrate stability across training-site choices or multi-site training.
- The reported region/image counts are internally inconsistent (11 named vs 10
  table rows; 144 images vs 11 × 12); verify before using exact numbers.
- Aggregated monthly JM and paired tests do not establish spatial/temporal
  robustness, operational thresholding or sensor portability.
- Not a retrieval model; no CWC/EWT, no LAI/chlorophyll quantification, no stress
  detection.

## Uptake / next candidate actions

Add SRVI/SRWI as documented index baselines if the water-index baseline set is
extended (documentation only, or a scoped Experiment 06 baseline change with
pre-registered metrics). Do not use them as CWC, stress or anomaly labels. Any
adopted formula should be checked against the published expression and the
reporting inconsistencies noted above before citation.