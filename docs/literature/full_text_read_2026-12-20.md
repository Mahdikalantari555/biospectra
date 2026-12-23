# Full-text read — five new papers (2026-12-20; addendum 2026-12-23)

**Purpose.** Record a complete read of five papers newly added to the
library and their implications for BioSpectra's water-retrieval work:
Zérah et al. (2024) on physics-constrained probabilistic PROSAIL inversion;
Ma et al. (2025) on a unified Sentinel-2/Landsat-8/MODIS canopy water content
(CWC) retrieval; Chrysostomou et al. (2026) on symbolic-regression
vegetation/water indices (SRVI/SRWI); Rodenbäck et al. (2027) on feature
relevance + symbolic regression for interpretable satellite index formulas
(§7 addendum); and Chen et al. (2012) on sugarcane canopy reflectance and leaf
water potential (§8 addendum; pot-trial physiological background only). This is
a literature result, not an experiment result: no BioSpectra code was changed
and no experiment was run.

**Sources.**

- PDFs/text: `/home/mahdi/RS/Research/Papers/Thesis/`
  - `2024 Zérah - Physics-Constrained-DL-Biophysical-Parameter-Retrieval-PROSAIL-Inversion-Sentinel-2.pdf/.txt`
  - `2025 Ma - Satellite-Canopy-Water-Content-S2-Landsat8-MODIS.pdf/.txt`
  - `2026 Chrysostomou et al. - Symbolic-Regression-Vegetation-Water-Indices-SRVI-SRWI.pdf/.txt`
  - `2027 Rodenbäck et al. - Interpretable-Satellite-Index-Formulas-Feature-Relevance-Symbolic-Regression.pdf/.txt`
  - `2012 Chen et al. - Canopy-Spectral-Reflectance-Feature-Leaf-Water-Potential-Sugarcane-Inversion.pdf/.txt`
- Related literature: `docs/literature/research_synthesis.md`,
  `docs/literature/full_text_catalog.md`.
- The per-paper notes and the cross-paper synthesis written for
  `thesis_research` are copied verbatim under `docs/literature/papers/`.

**Evidence standard.** L0 literature, with L1/L2-relative results only where the
papers themselves report them. No L3 field validation, no sugarcane/Khuzestan
data, no stress or anomaly labels. Numerical values are transcribed; internal
inconsistencies are flagged.

---

## 1. Zérah, Valero & Inglada (2024), RSEE 312:114309

### What it does

PROSAIL-VAE inverts all 11 PROSAIL inputs from Sentinel-2 reflectances and
angles using a variational autoencoder whose decoder is a differentiable PROSAIL
(PROSPECT-5 + 4SAIL). The encoder outputs parameters of marginal truncated-normal
distributions; latent samples are rendered through PROSAIL and convolved with S2
SRFs, and the reconstruction loss trains the encoder end-to-end. A KL term
regularizes toward uniform priors over definition ranges (βKL = 0/1/2; priors
none, LAI, LAI+Cab, or all variables). Pixel-wise MLP and spatial CNN encoders
were compared (32 neurons, three residual blocks, 10 seeds, two-phase training).
A supervised MPSR on 3 × 10⁵ simulations and the pre-trained SNAP processor are
comparators.

Data: 14 MGRS tiles, 1–3 ROIs, Jan 2016–Dec 2019, cloud < 3%; 512 × 512 patches
split into 16 × 128 × 128 patches (14/1/1): 23,984 training, 1,728 validation
and 108 testing patches (24.56M/1.77M/1.77M pixels). In-situ: 211 LAI and 121
CCC measurements from FRM4Veg Barrax/Wytham and BelSAR Gembloux (maize/wheat),
20 × 20 m ESUs, DHP/SPAD-502, CCC = LCC × LAI.

### Key results

Best model (Pix-B2-L: spatial encoder, βKL = 2, LAI prior) vs SNAP (Table 6):

| Variable | Site | SNAP RMSE | PROSAIL-VAE RMSE |
|---|---|---|---|
| LAI | BelSAR | 1.22 | 1.30 |
| LAI | Barrax 2018 | 1.43 | 1.42 |
| LAI | Barrax 2021 | 0.48 | 0.72 |
| LAI | Wytham | 1.77 | 1.21 |
| LAI | All | 1.24 | 1.16 |
| CCC | Barrax 2018 | 83.92 | 27.60 |
| CCC | Barrax 2021 | 84.53 | 20.51 |
| CCC | Wytham | 101.35 | 80.78 |
| CCC | All | 88.08 | 42.33 |

Overall LAI MPIW 4.04 and CCC MPIW 138.18 μg cm⁻²; overall PICP 0.95 (LAI) and
0.94 (CCC). The VAE beats SNAP on CCC at every site and on overall LAI, but is
worse on BelSAR LAI (1.30 vs 1.22) and Barrax 2021 LAI (0.72 vs 0.48). The
result is mixed, not a uniform win. Uncertainty diagnostics showed
PROSAIL-VAE-LC/AV at PICP ≈ 1 with overly wide intervals, no-prior underestimating
uncertainty, and Barrax 2018 LAI under-coverage (0.88). All-variable priors were
worst; LC was best on BelSAR and L best on Barrax 2018; βKL > 0 widened intervals
and generally lowered accuracy slightly. Spatial vs pixel encoder made no notable
difference: only the first conv layer spans > 1 pixel and the reconstruction loss
carries no spatial context.

Diagnostics: N poorly estimated (mass at lower bound 1.2); Cab low partly due to
CCC saturation at 250 μg cm⁻² (SNAP overpredicts CCC); Cm saturates at its upper
bound 0.011; Cw saturates at its lower bound 0.0075 but predictions stay below
0.03; hotspot h correlates with LAI (h ∝ 1/LAI), matching SAIL theory; Cc is
negatively correlated with Cab, contrary to expectation, with little S2 leverage
(B2/B3 only). Co-distributions inferred from S2 differ from simulation priors,
suggesting arbitrary co-distributions may not reflect reality. Simulation studies
showed BVNET degradation with train/test LAI distribution mismatch, sensitivity to
PROSPECT version/co-distribution choice, and a case-dependent best configuration.

### Relevance to BioSpectra

- **Experiment 01 (parameter identifiability).** Direct evidence that all-parameter
  PROSAIL inversion is ill-posed and that priors/parameter choice dominate
  results. Supports the current emphasis on scenario B/C (nuisance variation) and
  on reporting which parameters are identifiable. The paper's LAI+Cab prior being
  better than all-variable priors is a useful warning against adding generic
  priors to every parameter.
- **Experiment 02 (constrained inversion).** The paper's probabilistic formulation
  (truncated-normal outputs, MPIW/PICP) is a conceptual reference for uncertainty
  reporting. A deterministic LUT/constrained inversion does not currently provide
  calibrated intervals; a future extension could add an ensemble or Bayesian
  diagnostic. The paper also shows that model selection can use in-situ/test data
  and overfit, so any candidate selection rule must be pre-registered and must not
  tune on the locked test.
- **Experiment 03 (robustness benchmark).** The sensitivity of BVNET to training
  distribution mismatch is a strong argument for stress-testing the training
  distribution (LAI/CCA/Cw ranges, correlations, noise) rather than only testing
  retrieval noise. If a robustness scenario is added, include prior/distribution
  shift, not only observation noise.
- **Experiments 04/09 (real Sentinel-2).** The paper is Europe-only and uses
  unlabeled S2 patches for self-supervised training. It does not demonstrate
  real-scene sugarcane CWC or transfer to Khuzestan. Real-scene results remain
  technical plausibility only, without independent EWT/CWC references.
- **Implementation/compute.** Differentiable PROSAIL + VAE training used an
  NVIDIA Tesla V100-SXM2-32GB and 64 GB RAM. CPU-only feasibility was not
  demonstrated. The architecture (32-wide residual MLP/CNN, 10 seeds, two-phase
  training, 14 tiles) is not a small change and should not be ported without a
  scope record, smoke test and resource estimate. The code is available at
  `https://src.koda.cnrs.fr/smrxmlbw/prosailvae`.
- **What it does not change.** It does not validate CWC on sugarcane, does not
  provide a stress indicator, does not show that the spatial encoder helps, and
  does not establish that a VAE is preferable to the project's deterministic
  baseline. The paper itself recommends better soil spectral libraries, 4SAIL2/
  clumping, and more in-situ data for Cc/Cb/Cm.

### Candidate actions (not decisions)

1. Document Zérah's PROSAIL-VAE design, priors and PICP/MPIW diagnostics in
   `docs/literature/` and in the relevant experiment FINDINGs as conceptual
   background.
2. If an uncertainty/ensemble extension is wanted, create a separate openspec
   change with a synthetic design (frozen candidate, locked test untouched,
   pre-registered MPIW/PICP and RMSE metrics, CPU smoke test). Do not modify the
   current candidate or locked test as part of this literature review.
3. Do not port the VAE architecture without a resource/smoke assessment; the
   project's recommended path remains deterministic LUT/constrained inversion
   first.

---

## 2. Ma, Weiss et al. (2025), RSEE 326:114801

### What it does

A unified, sensor-agnostic CWC retrieval for Sentinel-2, Landsat-8 and MODIS.
A five-neuron one-hidden-layer NN (Weiss et al. 2016/2020 architecture) trained
on 80,460 PROSAIL simulations, with a 12-network ensemble median. PROSPECT
inputs (Cab, Cdm, LWC) come from TRY (1st–99th percentile, KDE, no PFT weighting);
soil background combines INRAE Avignon (11,955 spectra) with OSSL (35,835 total),
reduced to 47 reference soils by k-means/brightness. Fourteen band strategies
(St-1…St-11 plus MODIS-only St-13) include NDWI/NDII and geometry. St-5
(B4 + B8a + B11 + NDII + geometry for S2; overlapping Landsat-8 combination;
corresponding MODIS combination) was selected.

Validation: five ground campaigns (Dahra, SMAPVEX16, VALSE2, EucFACE, Qinghai)
with ±2-day matching; 301 of 308 LANDVALSUB sites aggregated to 3 × 3 km for
the 2019 MODIS/S2/L8 inter-comparison; five VOD products (ASCAT, LPRM-X/C,
SMOS-IC, SMAP-MTDCA). Metrics include RMSE, precision/ubRMSE, accuracy/bias and
R (p < 0.05).

### Key results

- St-5: R = 0.81, RMSE = 0.046 g cm⁻² on all combined ground data (N = 444).
  All strategies were close (RMSE 0.046–0.054; R 0.77–0.81); theoretical RMSE
  0.045–0.046.
- Site R: Dahra 0.82 (L8) / 0.88 (S2); Qinghai 0.76 / 0.67; SMAPVEX16 0.77 / 0.67;
  VALSE2 0.62 / 0.59; EucFACE 0.62 / 0.59. RMSE: SMAPVEX16 0.056 (L8) / 0.065
  (S2); VALSE2-L8 0.036; EucFACE ~0.005 both; Dahra/Qinghai ~0.01. Accuracy
  rank: grassland > cropland > forest.
- MODIS vs L8/S2 > 0.8 for most biomes, except bare soil and EBF; environmental
  degradation: high precipitation (P-V) R 0.20/0.51; low soil moisture (SM-I)
  0.29/0.81; low VOD (VOD-I) 0.67/0.87; very low VOD (VOD-V) 0.52/0.81
  (MODIS vs L8 / MODIS vs S2).
- Global spatial patterns reasonable (spatial correlation ~0.77 with SMOS-IC);
  temporal trends generally matched with lags in shrubland/EBF; active ASCAT
  tracked temporal change better than passive VOD.
- Gains over SNAP V0 were mixed and often small: Qinghai L8 RMSE 0.013 → 0.008
  and precision 0.012 → 0.007 but R 0.83 → 0.76; Dahra L8 accuracy unchanged
  (−0.005 vs −0.005), precision 0.008 → 0.007, R 0.81 → 0.82; EucFACE L8 R
  0.66 → 0.62 with similar RMSE. Sentinel-2 changes were modest.

### Relevance to BioSpectra

- **Target definitions/units.** Ma defines CWC = EWT × PAI in g cm⁻² and notes
  that PROSAIL represents green leaves only. This must be reconciled with
  Experiment 06's documented convention (Cw[cm] ≡ EWT[g cm⁻²];
  CWC = 10·Cw·LAI kg m⁻²) before any cross-paper comparison. Do not relabel
  EWT, CWC or canopy water interchangeably.
- **Band baselines.** St-5 (red/NIR/SWIR + NDII + geometry, B8a for S2) is a
  useful external baseline. It is one of many strategies; the paper finds band
  strategy matters less than training-data representativeness and validation
  design. Add it as a documented baseline, not as evidence that a new band set
  will improve accuracy.
- **Ensemble/robustness.** The 12-network median is a practical stabilization
  reference. A lightweight ensemble/seed-median diagnostic could be tested
  synthetically against the frozen candidate, but that is a scoped experiment,
  not a literature-derived change.
- **Parameter priors.** The TRY/OSSL parameterization supports the open
  Experiment 06 todo for literature/domain-informed priors and justified
  correlations. Ma did not PFT-weight and still underrepresents crops; the
  priors must be crop- and region-appropriate for Khuzestan sugarcane.
- **Validation design.** The ±2-day tolerance, 3 × 3 km aggregation, NDVI-
  difference and snow filters, multi-biome coverage, and precision/ubRMSE + R
  reporting are a useful protocol template. They cannot be transplanted without
  local data; no local CWC/EWT reference data are available here.
- **What it does not change.** The product is not available in the repository;
  the authors stop short of CEOS stage 2/3; there is no sugarcane/Khuzestan
  validation; CWC is not physiological stress; and the mixed V0 gains argue
  against assuming large improvements from a new algorithm.

### Candidate actions (not decisions)

1. Document Ma's CWC definition, St-5, ensemble median and validation protocol
   in `docs/literature/` and the Experiment 06/09 docs.
2. If a band-strategy or ensemble-median experiment is wanted, add it as a
   pre-registered synthetic comparison (candidate vs St-5 vs ensemble median),
   keeping the locked test untouched and reporting exclusions/boundary hits.
3. Do not claim field accuracy or operational readiness from Ma's results.

---

## 3. Chrysostomou, Neophytides, Mavrovouniotis & Hadjimitsis (2026), Sci Rep 16:4491

### What it does

Symbolic regression discovers SRVI =
(2NIR − 3Red)/(NIR + Red + 0.5(Green + SWIR1)) and SRWI =
(Green + Blue − NIR − SWIR1)/(Green + Blue + NIR + SWIR1) from Limassol,
Cyprus (406 km²; 12 least-clouded 2021 S2 L2A scenes; ESA WorldCover 2021
labels; 1 km stratified blocks; PySR depth ≤ 6, node cap 40, protected
operators; JM objective minus complexity/phenology regularizers; 800
generations/50 patience). Validation: eleven named regions, 12 scenes each
(144 images), 13,488 km²; benchmarks NDVI/EVI/SAVI/MSAVI2/NDRE and
NDWI/MNDWI/AWEI/WI2015/TCW; monthly JM averaged over months; paired t-test,
Wilcoxon, Cohen's d, TOST (±0.2).

### Key results

- Vegetation vs non-vegetation: SRVI 1.15 ± 0.51 vs NDVI 1.13, SAVI 1.10,
  MSAVI2 1.06, EVI 1.01, NDRE 0.98. All improvements significant; d = 0.62 vs
  EVI, 0.42 vs MSAVI2, 0.37 vs NDVI, 0.27 vs SAVI, 1.03 vs NDRE (TOST
  p = 0.057).
- Within-vegetation: SRVI 0.42 ± 0.34 vs 0.37–0.41. Gains small; only SAVI/
  NDRE significant in both tests, MSAVI2 t-test only, NDVI/EVI not significant;
  d = 0.18–0.34.
- Water: SRWI 1.53 ± 0.33 vs AWEI 1.48, MNDWI 1.47, NDWI 1.46, TCW 0.81,
  WI2015 0.78. Significantly better than NDWI/MNDWI (d = 0.60/0.39), comparable
  to AWEI (d = 0.18; not significant), far above WI2015/TCW (d = 1.36/1.94).
- The paper argues SRVI retains sensitivity in dense vegetation (wider dynamic
  range than NDVI) and SRWI gives a tighter water cluster and stronger
  built-up/shadow suppression, enabling a near-zero threshold. Thresholds were
  not globally optimized; shallow/turbid water or floating vegetation can move
  values toward zero.

### Relevance to BioSpectra

- **Experiment 06 (water-index discovery).** SRVI/SRWI are compact external
  index baselines. SRWI's four-band difference-over-sum form is simple,
  sign-consistent and easy to threshold; SRVI's wider dynamic range is a useful
  counter-example to NDVI saturation. They can be documented as baselines, or
  adopted under a scoped Experiment 06 baseline change with pre-registered
  metrics. They are thematic separability indices, not CWC retrievals; do not
  use them as water-content targets or stress labels.
- **Symbolic regression.** The paper's workflow (physically interpretable
  building blocks, complexity/phenology regularization, hold-out blocks,
  out-of-sample regions) is relevant to Experiment 06's sparse interpretable
  search. But Experiment 06 is a CWC retrieval study with PROSAIL/SRF, not a
  thematic classification; the two should not be conflated.
- **What it does not change.** No ground biophysical validation, no continuous
  global map, no cross-sensor transfer, no uncertainty quantification, no
  sugarcane/Khuzestan data. The text names eleven regions and 144 images
  (12 per 12 areas), but Table 1 lists ten regions and omits the Mekong Delta;
  verify counts before citation. The TOST column is counterintuitive for
  within-vegetation differences of ~0.04–0.05 against a ±0.2 margin; verify
  the implementation.

### Candidate actions (not decisions)

1. Add SRVI/SRWI formulas and the JM protocol to the literature baselines
   (documentation only).
2. If the Experiment 06 baseline set is extended, add SRWI/SRVI as scoped
   baselines with pre-registered metrics; do not alter the frozen candidate or
   locked test.
3. Do not present SRWI as CWC, stress or anomaly evidence.

---

## 4. Cross-paper summary

| | Zérah 2024 | Ma 2025 | Chrysostomou 2026 | Rodenbäck 2027 | Chen 2012 |
|---|---|---|---|---|---|
| Target | All 11 PROSAIL inputs | CWC (g cm⁻²) | Thematic vegetation/water classes | Index formulas from continuous pixel targets (NDVI; water-plant index; vegetation removal; UAV fractional cover) | Leaf water potential (MPa), physiological water status |
| Forward model | Differentiable PROSAIL | PROSAIL simulations | None (spectral indices) | None (supervised relevance/SR; NDVI and APA index targets) | None (empirical linear regressions) |
| Training | Unlabeled S2 patches (23,984 train patches) | 80,460 PROSAIL simulations | WorldCover-labeled Limassol pixels | Labeled pixels: 444 NDVI, 10,296 aquatic-plant, 976 harvester, 535 UAV | Pot trial: 28 containers, 4 irrigation levels, FieldSpec 3 350–2500 nm canopy spectra; PSYPRO LWP; calibration n=32, prediction n=20 |
| Method | Self-supervised VAE + physics decoder; MPSR/SNAP comparators | Supervised NN ensemble (12 nets, median) | Symbolic regression (PySR) | RF/NN + SHAP relevance → reduced bands → PySR; RF/NN/SR comparators | RVI/NDVI ratio from visible+IR band pairs → linear regression; r and F only |
| Validation | In-situ LAI/CCC, 4 campaigns/3 sites; vs SNAP | 5 ground campaigns; 301 LANDVAL sites; 5 VOD products | 11 named regions, 144 images, WorldCover labels; JM | Random pixel 64/16/20 splits; four datasets; no spatial/temporal validation | Calibration n=32 / prediction n=20 in the same pot experiment; no spatial/temporal split; no satellite data |
| Headline | LAI RMSE 1.16 vs 1.24; CCC 42.33 vs 88.08; mixed site wins | R 0.81, RMSE 0.046 g cm⁻²; site R 0.59–0.88 | SRVI 1.15 vs 0.98–1.13; SRWI 1.53 vs 0.78–1.48 | NDVI exact (1.000); aquatic-plant 0.992; harvester 0.160; UAV SR 0.468 | Prediction r 0.772–0.927 (mean 0.847); best 460+1200 and 560+960 nm, r=0.927 |
| Main weakness | Ill-posedness/weak identification; model selection on test; Europe | Green-leaf/turbid-medium limits; saturation; no stage-2/3; mixed V0 gains | Thematic labels only; no quantitative retrieval; reporting inconsistencies | Random pixel splits leak spatial/temporal correlation; small label-dependent data; no complexity/runtime gain from band selection | Small pot study; design/sample provenance unclear; prediction r > calibration r; 960/1200 nm not S2 bands; no CWC/EWT retrieval |

## 5. Candidate next actions (not decisions)

1. **Documentation only.** Add the formulas, band strategies and validation
   protocols above to `docs/literature/` and the relevant experiment FINDINGs.
2. **Synthetic baseline comparison (if approved).** Test Ma St-5, a 12-network
   median, and/or Chrysostomou's SRWI/SRVI as documented baselines against the
   frozen candidate on synthetic data, with the locked test untouched and
   pre-registered metrics. Record exclusions, boundary hits and runtime.
3. **Probabilistic/uncertainty extension (if approved).** Create a separate
   openspec change for a PICP/MPIW or ensemble diagnostic; do not port the
   PROSAIL-VAE architecture without a resource/smoke assessment. The current
   recommended path remains deterministic LUT/constrained inversion first.
4. **Verification before citation.** Check Ma's stated 14 strategies vs the
   St-1…St-11 + St-13 table, Chrysostomou's 11-vs-10 regions / 144 images and
   TOST column, Rodenbäck's Table 3 extraction (two-column layout garbled), and
   Chen's 28-container/7-plot/4-treatment mapping, n=32/n=20 sample provenance
   and calibration-vs-prediction r discrepancy (0.718/0.754 vs 0.927) against
   the published PDFs before using exact numbers in a thesis or method
   document.
5. **Staged relevance-then-SR workflow (candidate, not decision).** Use
   Rodenbäck's sequence (predictability check → SHAP/model-based band relevance
   → reduced band subset → PySR → complexity-aware candidate selection → test
   evaluation) as a reference for a scoped water-index discovery experiment,
   with spatial/temporal/scene-level splits, a locked test and pre-registered
   metrics. Include the RF/NN/SR comparison as the recoverability diagnostic;
   do not assume the reduced-band variant is cheaper or simpler, since the paper
   found no consistent complexity/runtime advantage. Record the label proxies
   and the target-definition limitations explicitly.
6. **Chen et al. (2012) — background only.** No experiment action follows: it
   is a small pot-trial canopy-reflectance / leaf-water-potential correlation
   study, not a CWC/EWT retrieval, does not use Sentinel-2 or PROSAIL, and its
   960/1200 nm band pairs are unavailable on S2. Use only as sugarcane
   water-physiology context; do not add its regressions as baselines or
   headline accuracy claims.

## 6. Status

Literature review only. No BioSpectra code, experiment configuration, frozen
candidate or locked test was modified. No decision was promoted; all items above
are candidates for future scoped work. No field, crop-specific or geographic
accuracy is claimed. A §7 addendum records a fourth paper (Rodenbäck et al.
2027), read on 2026-12-20, and a §8 addendum records a fifth paper (Chen et al.
2012), read on 2026-12-23; neither changes this status.

---

## 7. Addendum (2026-12-20): Rodenbäck, Manß, Schneider & Stahl (2027)

Rodenbäck, E., Manß, C., Schneider, J., & Stahl, F. (2027). Towards interpretable
satellite index formulas from multispectral data using feature relevance and
symbolic regression. In M. Bramer & F. Stahl (Eds.), *SGAI 2026* (Lecture Notes
in Artificial Intelligence, vol. 17245, pp. 146–159). Springer.
DOI: 10.1007/978-3-032-45236-8_11. Not open access (exclusive Springer
licence); full-text read from the locally supplied PDF. Per-paper note:
`docs/literature/papers/2027 Rodenbäck et al. - Interpretable Satellite Index
Formulas.md`.

**Method in brief.** Staged workflow: (1) pixel-level preparation — S2 bands and
targets aligned to a 10 m grid, optional invalid/unannotated-pixel mask, all
scenes concatenated and split 64/16/20 at the pixel level (seed 42), so pixels
from the same scene/date can appear in multiple subsets; (2) predictive models —
random forest (300 trees) and a feed-forward NN (two 64-unit hidden layers,
LeakyReLU, Adam, early stopping) — with SHAP relevance (TreeExplainer/
DeepExplainer; up to 5,000/1,000 test samples; 100 background samples) averaged
per model, normalized to sum to one, averaged across model types, and bands
selected at cumulative relevance τ = 0.95 with 2–6 bands (not optimized);
(3) symbolic regression (PySR 1.5.9, five seeds 42–46, 300 iterations, operators
+ − × ÷ and unary `clip01`, expression size ≤ 16, default complexity settings),
selecting the simplest expression within 1% of the best validation MSE and
reporting test R². Two controlled recovery benchmarks (NDVI; the water-plant
index `clip01(5.5·(B05 − B04)/(B05 + B04))` from the Sentinel-2 APA custom
script) and two small real-world aquatic-vegetation datasets: harvester-based
vegetation removal (976 valid pixels, 18 harvesting dates, July/August 2024–2025,
six S2 scenes, 0–53 d offset, mostly within about three weeks) and UAV-derived
fractional vegetation cover (535 valid pixels, Masch Lake, one 17 June 2025
acquisition).

**Key results (Table 2, mean test R² ± SD).**

| Experiment | RF | NN | SR selected bands | SR all bands | SR inputs (Sel/All) |
|---|---|---|---|---|---|
| NDVI recovery | 0.845 ± 0.036 | 0.972 ± 0.009 | 1.000 ± 0.001 | 0.996 ± 0.004 | 6 / 11 |
| Aquatic plant recovery | 0.983 ± 0.007 | 0.990 ± 0.008 | 0.992 ± 0.008 | 0.991 ± 0.009 | 3 / 11 |
| Vegetation removal | 0.285 ± 0.074 | 0.206 ± 0.101 | 0.160 ± 0.068 | 0.145 ± 0.073 | 6 / 11 |
| UAV-derived vegetation | 0.740 ± 0.111 | 0.612 ± 0.185 | 0.468 ± 0.094 | 0.493 ± 0.102 | 6 / 11 |

- NDVI was recovered exactly as `(B08 − B04)/(B04 + B08)`, with B04/B08
  recurrent in all runs; the aquatic-plant benchmark selected the expected
  B04/B05 bands (0.992 selected vs 0.991 all) but did not recover the original
  expression exactly.
- Real-world targets were substantially lower and more variable: harvester
  removal RF 0.285 / NN 0.206 / SR 0.160–0.145; UAV-derived vegetation
  RF 0.740 / NN 0.612 / SR 0.468–0.493. SR was below RF by 0.125 (removal)
  and 0.272 (UAV); SR-all was slightly above SR-selected for UAV (0.493 vs
  0.468).
- Band selection reduced inputs from 11 to 3–6 bands without a marked mean R²
  loss, but did **not** consistently reduce expression complexity (selected was
  sometimes higher: 8.6 vs 7.8; 14.8 vs 13.6; 13.8 vs 10.6; 13.2 vs 11.6) and
  showed no consistent runtime or run-to-run variability advantage. Recurrent
  bands were 2–3.
- Diagnostics only: low RF/NN/SR performance together suggested weak target
  recoverability (harvester); a large model-vs-SR gap suggested a more expressive
  search space or less restrictive band selection might help. This is a secondary
  diagnostic, not evidence that feature selection improves SR.
- Table 3's aquatic-plant, harvester and UAV expressions are printed in a
  two-column layout that pdftotext interleaved; the extraction is partially
  garbled and they are not restated here. The NDVI expression is unambiguous:
  `(B08 − B04)/(B04 + B08)`. The real-world expressions combined visible,
  red-edge and NIR bands (B03, B04, B05/B07, B08), which is spectrally plausible.

**Limits / warnings.** Random pixel-level splits leak spatial and temporal
correlation (the same scene/date can appear in train and test), so reported R²
may overestimate performance on unseen locations, scenes or dates; the authors
explicitly call for spatial/temporal/scene-level splits — this is the most
important limitation for any benchmark use. Small, label-dependent datasets:
976 harvester pixels with an indirect removal proxy and 0–53 d offsets; 535 UAV
pixels from one date/area. The harvester target is not a direct vegetation
measurement and carries coverage, harvesting-intensity, geolocation and detection
errors. SHAP relevance is model-based and not causal, and low model accuracy
degrades it; alternative rankings and the τ/min/max/seed/PySR settings were not
optimized. Expressions are compact empirical candidates, not physically unique
relationships; results depend on the operator set, expression-size limit,
preprocessing and target scaling (`clip01` and the 1% rule are workflow choices).
No complexity/runtime advantage from band selection was demonstrated, no
independent spatial/temporal validation, and no transferability or deployment
claim. Five runs per experiment are insufficient for general effects.

**Relevance to BioSpectra Experiments 01–09.**
- **Experiment 06 (water-index discovery).** Directly relevant as a
  staged-workflow reference: predictability check → SHAP/model-based band
  relevance → reduced band subset → PySR → complexity-aware candidate selection
  → test evaluation. Its diagnostic (compare RF/NN/SR) is useful for judging
  whether a target is recoverable and whether SR is losing accuracy relative to
  a flexible model. Any local adoption must use spatial/temporal/scene splits,
  larger labels and pre-registered metrics. The paper found no complexity or
  runtime advantage from band selection, so do not assume filtering bands makes
  SR simpler or faster.
- **Relation to Chrysostomou (2026).** Complementary, not competing:
  Chrysostomou applies SR directly to a predefined band set with WorldCover
  thematic labels and JM separability; Rodenbäck adds a relevance-model
  pre-filter, continuous pixel-level targets, controlled recovery benchmarks
  and real-world aquatic vegetation. Neither validates CWC or stress.
- **Experiments 01–05 and 07–09.** No direct bearing; useful only as an
  index-discovery/methodological reference. The paper is not evidence for
  stress/anomaly detection or any Khuzestan sugarcane claim.

**Uptake / next candidate actions (not decisions).**
- Use as a methodological reference for staged index discovery and the
  predictability/relevance/SR diagnostic, not as a validated pipeline.
- If a local experiment adopts the workflow, record it as a scoped change with
  spatial/temporal/scene-level splits, a locked test, pre-registered
  complexity/runtime metrics, and explicit label-proxy documentation.
- Do not promote the paper's R² values to field or crop-specific accuracy claims.
- Candidate (not decision): compare the staged relevance-then-SR workflow
  against direct SR baselines in a scoped synthetic experiment, with
  spatial/temporal or scene-level splits and a locked test; justify the
  reduced-band variant on interpretability, not assumed cost savings.
- Verify before citation: the Table 3 extraction (two-column layout garbled) and
  the region/pixel counts in the extracted text.

---

## 8. Addendum (2026-12-23): Chen, Wang, Li, Zhang & Zhong (2012)

Chen, H., Wang, P., Li, J., Zhang, J., & Zhong, L. (2012). Canopy spectral
reflectance feature and leaf water potential of sugarcane inversion.
*Physics Procedia*, 25, 595–600. DOI: 10.1016/j.phpro.2012.03.131. Open access
(CC BY-NC-ND per article footer); 6-page conference proceedings paper. Full-text
read 2026-12-23 from the locally supplied PDF. Per-paper note:
`docs/literature/papers/2012 Chen et al. - Canopy Spectral Reflectance Feature
and Leaf Water Potential of Sugarcane Inversion.md`.

**Method in brief.** Pot experiment at South China Agricultural University,
Guangzhou (30 March–15 August 2009): sugarcane cultivar “new sugarcane 22
(T22)” in 28 opaque gray containers (0.60 × 0.60 × 0.4 m) in 7 plots, four
irrigation treatments — CK (70–80%), L (60–70%), M (50–60%), S (40–50%) of
field water-holding capacity, each repeated four times — at tillering and
elongation. Canopy hyperspectral reflectance (350–2500 nm, ASD FieldSpec 3 with
Pro Lamp, 11:00–14:00, ≈22.5 cm spot) and leaf water potential (PSYPRO,
8:00–18:00, top first unfolded leaf; ~14:00 value used). Visible (460 or
560 nm) and infrared (860, 960 or 1200 nm) reflectances were combined into RVI
and NDVI; the ratio RVI/NDVI (`RRVI/RNDVI`) was regressed linearly on leaf
water potential for five band pairs; calibration n = 32, prediction n = 20.

**Key results (Table I; X = RRVI/RNDVI).**

| Band pair (nm) | Equation | Calibration r (n=32) | Prediction r (n=20) | F |
|---|---|---|---|---|
| 460, 860 | Y = −0.125X − 0.455 | 0.692 | 0.772 | 13.8 |
| 460, 960 | Y = −0.247X + 0.135 | 0.683 | 0.723 | 13.1 |
| 460, 1200 | Y = −0.141X − 0.084 | 0.718 | 0.927 | 15.9 |
| 560, 960 | Y = −0.186X + 0.204 | 0.754 | 0.927 | 19.8 |
| 560, 1200 | Y = −0.823X + 3.732 | 0.744 | 0.887 | 18.6 |

- Leaf water potential showed a diurnal cycle (max ~8:00, min ~14:00 at
  tillering and 14:00–16:00 at elongation) and decreased with soil water:
  CK > L > M > S; canopy reflectance across most bands increased with drought:
  CK < L < M < S.
- All five models were reported significant at α = 0.01; prediction r was
  0.772–0.927 (mean 0.847). Abstract and Conclusion 3 name 460+1200 and 560+960
  nm as optimal (prediction r = 0.927); Conclusion 2 separately names 560+960
  nm as optimal with r = 0.754 (the calibration value).

**Limits / warnings.** Small single-season pot trial (single cultivar T22,
one site, 2009); 28 containers vs 7 plots vs 4 treatments × 4 replicates
(16 units) cannot be reconciled from the text; n=32/n=20 sample provenance and
independence are not described; prediction r exceeds calibration r for the two
“optimal” models and Conclusion 2's r = 0.754 conflicts with the abstract's
r = 0.927; F degrees of freedom unexplained; only r reported (no RMSE/MAE/bias,
CI or multiple-comparison adjustment); ~14:00 leaf water potential chosen post
hoc and measured on a top leaf while spectra cover the canopy across 11:00–14:00;
potted plants under a lamp in a shelter, not field conditions (authors call for
field studies); bands are proximal hyperspectral, not Sentinel-2 — 960 and
1200 nm do not exist on S2 (closest B8/B8A ≈ 842/865 nm, B11 ≈ 1610 nm), no SRF
convolution, satellite data, atmospheric correction or cross-sensor transfer;
the exact RVI/NDVI definitions and band ordering are not stated explicitly.
Diurnal figures are image-only and unreadable from the extracted text.

**Relevance to BioSpectra Experiments 01–09.**
- **Background only.** Sugarcane-specific water-physiology context: water
  deficit alters canopy reflectance and reflectance orders with irrigation
  treatment (CK < L < M < S). It is not a CWC/EWT/LAI retrieval, does not use
  Sentinel-2 or PROSAIL, and its 960/1200 nm band pairs are unavailable on S2.
- **Experiment 06 (water-index discovery).** No candidate action: the RVI/NDVI
  ratio is an empirical pot-trial form, not a validated index, and cannot be
  transferred to S2 bands without new work and field validation. Do not add its
  regressions as baselines.
- **Other BioSpectra experiments.** No direct bearing; physiological background
  only for leaf water potential vs canopy water content. It is not evidence for
  stress/anomaly detection, CWC values or any Khuzestan sugarcane claim, and
  provides no L3 field validation.

**Uptake / next candidate actions (not decisions).**
- No experiment candidate follows from this paper. Keep as background for
  sugarcane leaf-water-potential physiology and the distinction between leaf
  water potential and canopy water content.
- Verify before citation: the 28-container/7-plot/4-treatment mapping, n=32/n=20
  provenance, calibration-vs-prediction r discrepancy, F degrees of freedom and
  exact RVI/NDVI formula; do not promote r = 0.927 to a headline accuracy claim.