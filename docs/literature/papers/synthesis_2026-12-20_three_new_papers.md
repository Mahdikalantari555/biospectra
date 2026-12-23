# Synthesis — five new papers (2026-12-20; addendum 2026-12-23)

**Scope.** Full-text read of five papers newly added to the research library:
(1) Zérah et al. 2024 on physics-constrained probabilistic PROSAIL inversion;
(2) Ma et al. 2025 on a unified Sentinel-2/Landsat-8/MODIS canopy water content
(CWC) retrieval; (3) Chrysostomou et al. 2026 on symbolic-regression
vegetation/water indices (SRVI/SRWI); (4) Rodenbäck et al. 2027 on
feature-relevance + symbolic regression for interpretable satellite index
formulas; and (5) Chen et al. 2012 on sugarcane canopy reflectance and leaf
water potential (added 2026-12-23; pot-trial water-physiology background only).
The first four are directly relevant to the biospectra water-retrieval line and
useful background for CropStress's water-stress framing; Chen is a small
physiological context study and is not a retrieval or satellite paper. None is
a Khuzestan sugarcane field study and none provides stress, anomaly or harvest
labels.

**Evidence standard.** These are literature results (L0), with internal L1
(implementation/in-model) or L2-relative comparisons where the papers themselves
report them. None supports an L3 field claim, and none should be cited as
validating the thesis's anomaly-detection method. Numerical values below are
transcribed from the papers; where the published text/tables are internally
inconsistent, this is flagged rather than silently resolved.

**Files.**

- PDFs/text: `/home/mahdi/RS/Research/Papers/Thesis/`
  - `2024 Zérah - Physics-Constrained-DL-Biophysical-Parameter-Retrieval-PROSAIL-Inversion-Sentinel-2.pdf/.txt`
  - `2025 Ma - Satellite-Canopy-Water-Content-S2-Landsat8-MODIS.pdf/.txt`
  - `2026 Chrysostomou et al. - Symbolic-Regression-Vegetation-Water-Indices-SRVI-SRWI.pdf/.txt`
  - `2027 Rodenbäck et al. - Interpretable-Satellite-Index-Formulas-Feature-Relevance-Symbolic-Regression.pdf/.txt`
  - `2012 Chen et al. - Canopy-Spectral-Reflectance-Feature-Leaf-Water-Potential-Sugarcane-Inversion.pdf/.txt`
- Per-paper notes: `CropStress/papers/notes/`
- This synthesis: `CropStress/papers/synthesis_2026-12-20_three_new_papers.md`
- Fourth-paper note: `CropStress/papers/notes/2027 Rodenbäck et al. - Interpretable Satellite Index Formulas.md`
- Fifth-paper note: `CropStress/papers/notes/2012 Chen et al. - Canopy Spectral Reflectance Feature and Leaf Water Potential of Sugarcane Inversion.md`

---

## 1. What each paper does

### 1.1 Zérah, Valero & Inglada (2024), RSEE 312:114309

**Question.** Can a neural network invert PROSAIL for all input biophysical
variables using unlabeled Sentinel-2 imagery, without training on RTM
simulations, and beat the SNAP Biophysical Processor?

**Method.** A variational autoencoder (PROSAIL-VAE) uses differentiable PROSAIL
(PROSPECT-5 + 4SAIL) as a physics-based decoder. The encoder maps Sentinel-2
reflectances and angles to parameters of marginal truncated-normal distributions
over the 11 PROSAIL inputs; the decoder renders those latent variables to S2
bands, and the reconstruction loss trains the encoder end-to-end. A KL term
regularizes the inferred distributions toward uniform priors over definition
ranges (βKL = 0/1/2; priors none, LAI, LAI+Cab, or all variables). Two encoder
architectures were tested (pixel-wise MLP and spatial CNN), 32 neurons, three
residual blocks, 10 seeds, two-phase training. A supervised MPSR model on
3 × 10⁵ simulations and the pre-trained SNAP processor are comparators.

**Data.** 14 MGRS tiles, 1–3 ROIs, Jan 2016–Dec 2019, cloud < 3%; 512 × 512
patches split into 16 × 128 × 128 patches (14/1/1): 23,984 training, 1,728
validation and 108 testing patches (24.56M/1.77M/1.77M pixels). In-situ:
211 LAI and 121 CCC measurements from FRM4Veg Barrax/Wytham and BelSAR
Gembloux (maize/wheat), 20 × 20 m ESUs, DHP/SPAD-502, CCC = LCC × LAI.

**Results.** The best model (Pix-B2-L: spatial encoder, βKL = 2, LAI prior)
achieved overall LAI RMSE 1.16 vs SNAP 1.24 and CCC RMSE 42.33 vs 88.08 μg cm⁻².
It beat SNAP on CCC at every site and on overall LAI, but was worse on BelSAR
LAI (1.30 vs 1.22) and Barrax 2021 LAI (0.72 vs 0.48). Overall PICP was 0.95
(LAI) and 0.94 (CCC); some prior configurations hit PICP ≈ 1 with overly wide
intervals, while no-prior underestimated uncertainty. All-variable priors were
worst; LC was best on BelSAR; L was best on Barrax 2018. Spatial vs pixel
encoder made no notable difference. Diagnostics showed N poorly estimated, Cm
saturated, Cw at its lower bound but predicted below 0.03, a theoretically
consistent hotspot–LAI relationship, and a counterintuitive negative Cc–Cab
correlation with little S2 leverage for Cc. Simulation studies showed that
train/test LAI distribution mismatch degrades BVNET, that PROSPECT version and
co-distribution choices matter, and that the best configuration is
case-dependent.

**Limits.** Ill-posedness leaves several parameters weakly identified; model
selection used in-situ/test data (acknowledged overfitting risk); only Europe;
V100/64 GB compute; no sugarcane/Khuzestan data; CWC not validated; the spatial
encoder did not help as configured; reconstruction loss did not predict
retrieval accuracy.

### 1.2 Ma, Weiss et al. (2025), RSEE 326:114801

**Question.** Can a unified, sensor-agnostic CWC algorithm be built for
Sentinel-2, Landsat-8 and MODIS from PROSAIL-trained machine learning, and how
does it compare with ground measurements, optical indices and microwave VOD?

**Method.** A five-neuron one-hidden-layer neural network (Weiss et al.
2016/2020 architecture) trained on 80,460 PROSAIL simulations, with a 12-network
ensemble median. PROSPECT inputs (Cab, Cdm, LWC) came from TRY (1st–99th
percentile, KDE, no PFT weighting); soil background combined an INRAE Avignon
library (11,955 spectra) with OSSL (35,835 spectra total), reduced to 47
reference soils by k-means/brightness. Fourteen band strategies were designed
(St-1…St-11 plus MODIS-only St-13), with and without NDWI/NDII and geometry.
St-5 (B4 + B8a + B11 + NDII + geometry for S2; the overlapping Landsat-8
combination; corresponding MODIS combination) was selected. Validation: five
ground campaigns (Dahra, SMAPVEX16, VALSE2, EucFACE, Qinghai) with ±2-day
matching; 301 of 308 LANDVALSUB sites aggregated to 3 × 3 km for the 2019
MODIS/S2/L8 inter-comparison; five VOD products (ASCAT, LPRM-X/C, SMOS-IC,
SMAP-MTDCA).

**Results.** St-5 gave R = 0.81 and RMSE = 0.046 g cm⁻² on all combined ground
data (N = 444); all strategies were close (RMSE 0.046–0.054, R 0.77–0.81).
Site R ranged from 0.59 (S2 forest) to 0.88 (S2 Dahra grassland); RMSE was
about 0.01 in Dahra/Qinghai, 0.056/0.065 in SMAPVEX16 (L8/S2), 0.036 in
VALSE2-L8, and about 0.005 in EucFACE. MODIS vs L8/S2 exceeded 0.8 for most
biomes but dropped under high precipitation (0.20/0.51), low soil moisture
(0.29/0.81) and very low VOD (0.52/0.81). Global spatial patterns were
reasonable (spatial correlation ~0.77 with SMOS-IC), temporal trends generally
matched with lags in shrubland/EBF, and active ASCAT tracked temporal change
better than passive VOD. Gains over the SNAP parent (V0) were mixed and often
small (e.g., Qinghai L8 RMSE 0.013 → 0.008; Dahra L8 accuracy unchanged at
−0.005; EucFACE L8 R 0.66 → 0.62).

**Limits.** PROSAIL's turbid-medium/green-leaf-only representation misses stems
and structure; saturation in dense canopy; snow not considered; TRY crop
underrepresentation; soil-database representativeness; ground/satellite spatial
mismatch; S2 uncertainty slightly larger than L8; no formal CEOS stage-2/3
validation; no sugarcane/Khuzestan data; CWC ≠ physiological stress. The paper
also states 14 strategies while the extracted table shows St-1…St-11 plus
St-13 — verify exact counts before citation.

### 1.3 Chrysostomou, Neophytides, Mavrovouniotis & Hadjimitsis (2026), Sci Rep 16:4491

**Question.** Can symbolic regression discover compact, generalizable vegetation
and water spectral indices from Sentinel-2, and how do they compare with
established indices across biomes?

**Method.** PySR on Limassol, Cyprus (406 km²; 12 least-clouded 2021 S2 L2A
scenes; ESA WorldCover 2021 labels; 1 km stratified blocks; depth ≤ 6, node cap
40, protected operators; JM objective minus complexity/phenology regularizers;
800 generations/50-patience early stopping). SRVI =
(2NIR − 3Red)/(NIR + Red + 0.5(Green + SWIR1)); SRWI =
(Green + Blue − NIR − SWIR1)/(Green + Blue + NIR + SWIR1). Validation: eleven
named regions (Sydney, São Paulo, Nile Delta, Aquitaine, Po Valley, Atlas,
Punjab, Constanța, Cape Town, Central Valley, Mekong Delta), 12 scenes each
(144 images), 13,488 km²; benchmarks NDVI/EVI/SAVI/MSAVI2/NDRE and
NDWI/MNDWI/AWEI/WI2015/TCW; monthly JM averaged over months; paired t-test,
Wilcoxon, Cohen's d, TOST (±0.2).

**Results.** Vegetation vs non-vegetation: SRVI 1.15 ± 0.51 vs NDVI 1.13,
SAVI 1.10, MSAVI2 1.06, EVI 1.01, NDRE 0.98; all improvements significant,
with d = 0.62 vs EVI and 0.42 vs MSAVI2 (NDRE d = 1.03 but TOST p = 0.057).
Within-vegetation: SRVI 0.42 ± 0.34 vs 0.37–0.41; gains small, only SAVI/NDRE
significant in both tests, MSAVI2 t-test only, NDVI/EVI not significant
(d = 0.18–0.34). Water: SRWI 1.53 ± 0.33 vs AWEI 1.48, MNDWI 1.47, NDWI 1.46,
TCW 0.81, WI2015 0.78; significantly better than NDWI/MNDWI (d = 0.60/0.39),
comparable to AWEI (d = 0.18; not significant), and far above WI2015/TCW
(d = 1.36/1.94).

**Limits / reporting.** WorldCover label noise; L2A/BRDF/resampling effects;
thresholds not globally optimized; restricted operator space; no ground
biophysical validation, no continuous global map, no cross-sensor transfer, no
uncertainty quantification. The text names eleven regions and 144 images (12 per
12 areas), but Table 1 lists ten regions and omits the Mekong Delta; verify
counts before citation. The TOST column is counterintuitive for within-vegetation
differences of ~0.04–0.05 against a ±0.2 margin; verify the implementation.

---

## 2. Cross-paper comparison

| | Zérah et al. 2024 | Ma et al. 2025 | Chrysostomou et al. 2026 |
|---|---|---|---|
| Target | All 11 PROSAIL inputs (LAI, CCC/Cab, Cw, etc.) | CWC (g cm⁻²), derived from EWT × PAI | Thematic vegetation/non-vegetation and water classes |
| Forward model | PROSAIL (PROSPECT-5 + 4SAIL), differentiable | PROSAIL (PROSPECT + SAIL), simulated | None; spectral indices |
| Training data | Unlabeled S2 patches (23,984 train patches) | 80,460 PROSAIL simulations (TRY/OSSL-parameterized) | WorldCover-labeled Limassol pixels |
| Learning | Self-supervised VAE + physics decoder; MPSR/SNAP comparators | Supervised NN ensemble (12 nets, median) | Symbolic regression (PySR), no NN |
| Validation | In-situ LAI/CCC, 4 campaigns/3 sites; relative to SNAP | 5 ground campaigns; 301 LANDVAL sites; 5 VOD products | 11 named regions, 144 images, WorldCover labels; JM separability |
| Headline | Overall LAI RMSE 1.16 vs 1.24; CCC 42.33 vs 88.08; mixed site wins | R 0.81, RMSE 0.046 g cm⁻² (combined); site R 0.59–0.88 | SRVI 1.15 vs 0.98–1.13; SRWI 1.53 vs 0.78–1.48 |
| Main weakness | Ill-posedness/weak identification; model selection on test; Europe only | Green-leaf/turbid-medium limits; saturation; no stage-2/3; mixed V0 gains | Thematic labels only; no quantitative retrieval; reporting inconsistencies |
| Relation to stress | Retrieval/uncertainty only | Water-content proxy only | Thematic mask/index only |

---

## 3. What the three agree on

1. **Ill-posedness and equifinality are real.** Zérah shows many PROSAIL
   parameters cannot be identified simultaneously; Ma shows Cw/Cab/LAI/soil and
   band strategy interact; Chrysostomou shows indices are fitted to thematic
   labels and may exploit correlations rather than physics.
2. **Simulation-to-field and training-representativeness gaps dominate.** Zérah
   demonstrates simulation distribution mismatch and the danger of arbitrary
   co-distributions; Ma shows TRY crop underrepresentation and soil-database
   limits; all three call for independent, representative data.
3. **Dense-canopy saturation is a shared ceiling.** Zérah's CCC saturates at
   250 μg cm⁻²; Ma reports saturation and larger high-CWC uncertainty;
   Chrysostomou shows NDVI compression in dense vegetation while SRVI retains
   range.
4. **Uncertainty and ensembles matter.** Zérah's PICP/MPIW diagnostics expose
   over-/under-confidence; Ma's 12-network median stabilizes estimates; neither
   supplies calibrated uncertainty for a new implementation.
5. **Indices are not retrievals.** Chrysostomou's SRVI/SRWI are thematic
   separability indices; Ma's CWC is a quantitative water-content target; the
   two must not be conflated.

## 4. What they do not support

- No Khuzestan sugarcane field data, no salinity labels, no stress/anomaly
  ground truth, no harvest/physiology validation.
- No claim that CWC/EWT equals plant water stress or that an index detects
  stress.
- No claim that Zérah's architecture is feasible on the project's CPU-only
  hardware, or that it transfers to sugarcane/Khuzestan.
- No claim that Ma's product is available operationally or that its accuracy
  transfers to a different sensor/crop/region; the authors explicitly stop
  short of CEOS stage 2/3.
- No claim that SRVI/SRWI retrieve CWC, LAI or chlorophyll, or that their
  JM gains imply quantitative accuracy.
- No claim that the three papers agree on a single CWC definition or unit
  convention; Ma's PAI-based CWC must be reconciled with leaf EWT conventions
  before any local calculation.

## 5. Implications for the thesis / biospectra (candidates, not decisions)

**For CropStress's framing.** These papers strengthen the domain background:
water content is a model-derived retrieval with known saturation, confounding
and validation limits; indices are thematic/proxy tools; stress requires
independent physiological/field evidence. They should be cited as retrieval/
index background, not as evidence for or against the anomaly-detection method.
Any future use of CWC/EWT as an auxiliary feature must label it as model-derived
(L1/L2 at best), state the forward model, bands, training data and uncertainty,
and keep it separate from the anomaly target and from any stress claim.

**For biospectra's water-retrieval work.**

- **Ma et al.** is the closest methodological benchmark: CWC = EWT × PAI,
  S2 B4/B8a/B11 + NDII + geometry (St-5), 12-network ensemble median, TRY/OSSL
  parameterization, multi-biome ground validation, MODIS/VOD inter-comparison.
  Use it to anchor definitions, band baselines and validation design. Its mixed
  gains over V0 argue against assuming that a new architecture or band set will
  deliver large improvements; test one change at a time. The open Experiment 06
  todo for literature-informed priors is consistent with this paper, but Ma did
  not PFT-weight and still underrepresents crops.
- **Zérah et al.** provides a conceptual reference for probabilistic,
  physics-guided inversion and for reporting PICP/MPIW; it also warns that
  all-variable priors can hurt and that bounds may be set loosely while the
  model still restricts predictions. A future uncertainty/ensemble diagnostic
  could borrow this logic, but the architecture (differentiable PROSAIL + VAE,
  V100/64 GB) is not a CPU-only mandate. Any such work needs a scope record,
  smoke test and pre-registered metrics; the current recommended path remains
  deterministic LUT/constrained inversion first.
- **Chrysostomou et al.** supplies compact, externally validated index
  baselines (SRVI/SRWI) and a symbolic-regression workflow. If the water-index
  baseline set is extended, these formulas and the JM protocol can be documented
  or adopted under a scoped change; they must remain thematic baselines, not
  CWC/stress labels. The paper's region-count and TOST inconsistencies should be
  checked before exact numbers are cited.
- **Cross-paper experiment ideas (all candidates).** (a) Add Ma St-5 and the
  Chrysostomou SRWI/SRVI formulas as documented baselines in Experiment 06/09
  docs; (b) test a 12-model ensemble median or a lightweight probabilistic
  diagnostic against the frozen candidate on synthetic data, with locked-test
  integrity preserved; (c) use Zérah's PICP/MPIW logic to define uncertainty
  reporting for any future probabilistic extension; (d) use Rodenbäck's staged
  workflow (predictability check → SHAP/model-based band relevance → reduced
  band subset → PySR → complexity-aware candidate selection → test evaluation)
  as a reference sequence for a scoped water-index discovery experiment, with
  spatial/temporal/scene-level splits and a locked test, and include the
  RF/NN/SR comparison as the recoverability diagnostic. The paper found no
  complexity or runtime advantage from band selection, so the reduced-band
  variant must be justified on interpretability rather than assumed to be
  cheaper. None of these is a decision,
  and none should be run without owner approval, an openspec/todo record, and
  pre-registered metrics.

## 6. Recommended reading/use order

1. Ma et al. for CWC definitions, band strategies and validation design.
2. Zérah et al. for probabilistic/physics-guided inversion and uncertainty
   diagnostics (conceptual, not a implementation template).
3. Chrysostomou et al. for index baselines and symbolic-regression practice
   (thematic only).

## 7. Status

Literature only. No experiment was run, no decision was promoted, and no
thesis/biospectra configuration was changed by this synthesis. The CropStress
OPEN register remains authoritative; these papers are candidates for future
literature-backed actions, not evidence for a current method. A fourth paper
(Rodenbäck et al. 2027) was read on 2026-12-20 and is summarised in the §9
addendum; a fifth paper (Chen et al. 2012) was read on 2026-12-23 and is
summarised in the §10 addendum; neither changes its status (literature only).

---

## 9. Addendum (2026-12-20): Rodenbäck, Manß, Schneider & Stahl (2027)

Rodenbäck, E., Manß, C., Schneider, J., & Stahl, F. (2027). Towards
interpretable satellite index formulas from multispectral data using feature
relevance and symbolic regression. In M. Bramer & F. Stahl (Eds.), *SGAI 2026*
(LNAI 17245, pp. 146–159). Springer. DOI: 10.1007/978-3-032-45236-8_11.
Not open access (exclusive Springer licence); full-text read from the locally
supplied PDF. Per-paper note:
`CropStress/papers/notes/2027 Rodenbäck et al. - Interpretable Satellite Index
Formulas.md`.

**Method in brief.** A staged workflow: (1) pixel-level preparation (S2 bands
aligned to a 10 m grid; optional invalid/unannotated-pixel mask; all scenes
concatenated and split 64/16/20 at the pixel level, seed 42, so the same
scene/date can appear in multiple subsets); (2) predictive models — random
forest (300 trees) and a feed-forward NN (two 64-unit hidden layers,
LeakyReLU, Adam, early stopping) — with SHAP relevance (TreeExplainer/DeepExplainer;
up to 5,000/1,000 test samples; 100 background samples) averaged per model,
normalized to sum to one, averaged across model types, and bands selected at
cumulative relevance τ = 0.95 with 2–6 bands (not optimized); (3) symbolic
regression (PySR 1.5.9, five seeds 42–46, 300 iterations, operators + − × ÷ and
unary `clip01`, expression size ≤ 16, default complexity settings), selecting
the simplest expression within 1% of the best validation MSE and reporting
test R². Two controlled recovery benchmarks (NDVI; the water-plant index
`clip01(5.5·(B05 − B04)/(B05 + B04))` from the Sentinel-2 APA script) and two
small real-world aquatic-vegetation datasets: harvester-based vegetation
removal (976 pixels, 18 dates, July/August 2024–2025, 6 S2 scenes, 0–53 d
offset) and UAV-derived fractional cover (535 pixels, one 17 June 2025
acquisition, Masch Lake).

**Key results (Table 2, mean test R² ± SD).** NDVI recovery: RF 0.845 ± 0.036,
NN 0.972 ± 0.009, SR-selected 1.000 ± 0.001 (6 bands), SR-all 0.996 ± 0.004
(11 bands). Aquatic-plant recovery: RF 0.983 ± 0.007, NN 0.990 ± 0.008,
SR-selected 0.992 ± 0.008 (3 bands), SR-all 0.991 ± 0.009. Vegetation
removal: RF 0.285 ± 0.074, NN 0.206 ± 0.101, SR-selected 0.160 ± 0.068,
SR-all 0.145 ± 0.073. UAV-derived vegetation: RF 0.740 ± 0.111, NN
0.612 ± 0.185, SR-selected 0.468 ± 0.094, SR-all 0.493 ± 0.102.

- **Controlled benchmarks recover near perfectly.** NDVI is recovered exactly
  as `(B08 − B04)/(B04 + B08)` with B04/B08 recurrent in all runs; the
  aquatic-plant benchmark selected the expected B04/B05 bands and reached
  0.992, but did not recover the exact original expression.
- **Real-world targets are much lower and label-dependent.** The harvester
  target was weakly related to S2 bands (RF 0.285, NN 0.206, SR 0.160/0.145);
  the UAV target was better (RF 0.740, NN 0.612, SR 0.468/0.493). SR was below
  RF by 0.125 (removal) and 0.272 (UAV); SR-all was slightly above SR-selected
  for UAV (0.493 vs 0.468).
- **Band selection reduced inputs from 11 to 3–6 bands without a marked mean
  R² loss**, but did **not** consistently reduce expression complexity (selected
  was sometimes higher: 8.6 vs 7.8; 14.8 vs 13.6; 13.8 vs 10.6; 13.2 vs 11.6)
  and showed no consistent runtime or run-to-run variability advantage.
  Recurrent bands were 2–3.
- **Diagnostics only.** Low RF/NN/SR performance together suggested weak target
  recoverability (harvester); a large model-vs-SR gap suggested a more
  expressive search space or less restrictive band selection might help. This
  is a secondary diagnostic, not evidence that feature selection improves SR.
- Table 3's aquatic-plant, harvester and UAV expressions are printed in a
  two-column layout that pdftotext interleaved; the extraction is partially
  garbled and they are not restated here. The NDVI expression is unambiguous:
  `I_SR,NDVI = (B08 − B04)/(B04 + B08)`. The real-world expressions combined
  visible, red-edge and NIR bands (B03, B04, B05/B07, B08), which is spectrally
  plausible. Read Table 3 of the published PDF for exact formulas.

**Limits / warnings.** (i) Random pixel-level splits leak spatial and temporal
correlation — the same scene/date can appear in train and test, so reported R²
may overestimate performance on unseen locations, scenes or dates; the authors
explicitly call for spatial/temporal/scene-level splits. (ii) Small,
label-dependent datasets (976 harvester pixels with an indirect removal proxy
and 0–53 d offsets; 535 UAV pixels from one date/area); the harvester target
is not a direct vegetation measurement and carries coverage, harvesting
intensity, geolocation and detection errors. (iii) SHAP relevance is model-based
and not causal, and low model accuracy degrades it; alternative rankings and
the τ/min/max/seed/PySR settings were not optimized. (iv) Expressions are
compact empirical candidates, not physically unique relationships; results
depend on the operator set, expression-size limit, preprocessing and target
scaling (`clip01` and the 1% rule are workflow choices). (v) No
complexity/runtime advantage from band selection was demonstrated, no
independent spatial/temporal validation, and no transferability or deployment
claim. Five runs per experiment are insufficient for general effects.

**Implication for CropStress / biospectra.** Directly relevant as a
staged-workflow reference for biospectra Experiment 06 (water-index discovery):
predictability check → SHAP/model-based relevance → reduced band subset → PySR
→ complexity-aware candidate selection → test evaluation. Its
predictability/relevance/SR diagnostic is useful for judging whether a target
is recoverable and whether SR is losing accuracy relative to a flexible model,
but any local adoption must use spatial/temporal/scene splits, larger labels
and pre-registered metrics. It complements Chrysostomou et al. (2026), which
applies SR directly to a predefined band set with WorldCover thematic labels
and JM separability; Rodenbäck adds a relevance-model pre-filter, continuous
pixel-level targets, controlled recovery benchmarks and real-world aquatic
vegetation. Neither validates CWC or stress, and the paper is not evidence for
stress/anomaly detection or any Khuzestan sugarcane claim. Its main transferable
lesson is methodological: a staged workflow with an explicit recoverability
diagnostic and honest limitations, not a validated pipeline.

**Status.** Literature only; no experiment run, no decision promoted, no
configuration changed. Candidate (not decision): a scoped experiment comparing
the staged relevance-then-SR workflow against direct SR baselines, with
spatial/temporal/scene-level splits, a locked test and pre-registered
complexity/runtime and R² metrics; the paper's no-complexity-advantage finding
means the reduced-band variant must be justified on interpretability. Verify
before citation: the Table 3 extraction (two-column layout garbled) and the
region/pixel counts in the extracted text.

---

## 10. Addendum (2026-12-23): Chen, Wang, Li, Zhang & Zhong (2012)

Chen, H., Wang, P., Li, J., Zhang, J., & Zhong, L. (2012). Canopy spectral
reflectance feature and leaf water potential of sugarcane inversion.
*Physics Procedia*, 25, 595–600. DOI: 10.1016/j.phpro.2012.03.131. Open access
(CC BY-NC-ND per article footer); full-text read 2026-12-23 from the locally
supplied PDF. Per-paper note:
`CropStress/papers/notes/2012 Chen et al. - Canopy Spectral Reflectance Feature
and Leaf Water Potential of Sugarcane Inversion.md`.

**Method in brief.** Pot experiment at South China Agricultural University,
Guangzhou (30 March–15 August 2009): cultivar “new sugarcane 22 (T22)” in 28
opaque gray containers (0.60 × 0.60 × 0.4 m) in 7 plots, four irrigation
treatments — CK 70–80%, L 60–70%, M 50–60%, S 40–50% of field water-holding
capacity, each repeated four times — at tillering and elongation. Canopy
hyperspectral reflectance (350–2500 nm, ASD FieldSpec 3 with Pro Lamp, 11:00–14:00,
≈22.5 cm spot) and leaf water potential (PSYPRO, 8:00–18:00, top first unfolded
leaf; ~14:00 value used). Visible (460 or 560 nm) and infrared (860, 960 or
1200 nm) reflectances were combined into RVI and NDVI; the ratio RVI/NDVI
(`RRVI/RNDVI`) was regressed linearly on leaf water potential for five band
pairs; calibration n = 32, prediction n = 20.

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
  CK > L > M > S. Canopy reflectance across most bands increased with drought:
  CK < L < M < S; visible reflectance was low with a 550–560 nm green peak
  (10–20%), the 760–1200 nm plateau was high, and 1300–2500 nm was unstable
  from atmospheric water-vapour absorption near 1400 and 1900 nm.
- All five models were reported significant at α = 0.01; prediction r was
  0.772–0.927 (mean 0.847). The abstract and Conclusion 3 name 460+1200 and
  560+960 nm as optimal (prediction r = 0.927); Conclusion 2 separately names
  560+960 nm as optimal with r = 0.754 (the calibration value). Both are
  reported as printed.

**Limits / warnings.** (i) Design documentation is incomplete: 28 containers,
7 plots and 4 treatments × 4 replicates (16 units) cannot be reconciled from
the text, and the provenance of the n=32/n=20 samples (stages/dates/pots;
independence of calibration and prediction sets) is not described. (ii)
Reporting is internally inconsistent: prediction r exceeds calibration r for
the two “optimal” models (0.927 vs 0.718 and 0.927 vs 0.754); Conclusion 2's
r = 0.754 conflicts with the abstract's r = 0.927; F degrees of freedom are
not given; only r is reported (no RMSE/MAE/bias, confidence intervals or
multiple-comparison adjustment for five band pairs). (iii) Timing/scale
mismatch: spectra span 11:00–14:00 while only ~14:00 leaf water potential is
regressed (chosen post hoc); leaf-level LWP vs canopy footprint; potted
plants under a lamp in a shelter, not field conditions (authors call for
field studies). (iv) Bands are proximal hyperspectral, not Sentinel-2:
960 nm and 1200 nm do not exist on S2 (closest B8/B8A ≈ 842/865 nm, B11 ≈
1610 nm); no SRF convolution, satellite data, atmospheric correction or
cross-sensor transfer. (v) Single cultivar (T22), one season, one site,
6-page conference paper; no CWC/EWT, LAI, PROSAIL or stress/anomaly analysis
and no Khuzestan data. The exact RVI/NDVI definitions and band ordering are
not explicit in the extracted text.

**Relevance to CropStress / biospectra.** Sugarcane-specific physiological
context only: it supports the premise that water deficit alters sugarcane
canopy reflectance and that reflectance orders with irrigation treatment. It is
not a retrieval study (no CWC/EWT/LAI), does not use Sentinel-2 or PROSAIL,
and its 960/1200 nm pairs are unavailable on S2. It does not validate any
index, CWC value, stress label or anomaly method, and provides no Khuzestan or
L3 field evidence. Relation to the other papers: smaller and earlier than
Ma (2025) and without a CWC definition, forward model (cf. Zérah 2024) or
symbolic-regression workflow (cf. Chrysostomou 2026, Rodenbäck 2027).

**Status.** Literature only; no experiment run, no decision promoted, no
configuration changed. No experiment candidate follows from this paper. Verify
before citation: the 28-container/7-plot/4-treatment mapping, the n=32/n=20
sample provenance, the calibration-vs-prediction r discrepancy, the F degrees
of freedom and the exact RVI/NDVI formula; the diurnal figures are image-only
and unreadable from the extracted text.