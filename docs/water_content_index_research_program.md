# Research program: discovering Sentinel-2 vegetation water-content indices

**Status:** approved research design; no new index has yet been demonstrated.  
**Primary target:** green-canopy water content (CWC, kg m-2 ground).  
**Primary sensor:** Sentinel-2 MSI.  
**Method:** PROSAIL-informed feature analysis + constrained symbolic regression + independent synthetic stress tests.  
**Repository experiment:** Experiment 06.  
**Evidence boundary:** without independent measurements, the program can establish simulated physical sensitivity, identifiability and robustness, but not real-world CWC accuracy.

## 1. Research objective

Develop and rigorously test a compact, interpretable Sentinel-2 spectral index that is more specifically sensitive to green-canopy water content than established baselines, while being less confounded by canopy amount, leaf structure, chlorophyll, soil background, illumination/view geometry and sensor response.

The goal is not to invent a formula first and then demonstrate it. The goal is to search a physically constrained feature space, discover candidate expressions, and reject candidates that do not generalize outside the conditions on which they were discovered.

### Primary question

Can Sentinel-2 MSI reflectance support a compact index that tracks PROSAIL-derived green CWC across realistic canopy, soil and geometry conditions, and does it add information beyond NDII/NDMI, MSI, NDWI variants, GVMI and simple red-edge/canopy controls?

### Secondary questions

1. Is the information more identifiable for leaf EWT/Cw than for canopy CWC?
2. Does a normalized or stage-conditioned relative-water proxy behave more robustly than an absolute CWC proxy?
3. Which Sentinel-2 bands and feature families carry water-related information after accounting for LAI and nuisance parameters?
4. Does adding Landsat 8/9 improve temporal continuity or cross-sensor transfer, or does it introduce more harmonization uncertainty?
5. Which operating domain (sparse/dense canopy, early/peak/late growth, soil type, CWC range) supports a defensible use claim?

## 2. Target variables and terminology

Targets must remain separate throughout simulation, training, metrics and reports.

| Target | Definition | Unit | Role in this program |
|---|---|---|---|
| Leaf EWT / PROSAIL Cw | Water mass per unit one-sided leaf area; PROSAIL Cw is commonly represented as an equivalent water thickness | cm or g cm-2, after verifying the pinned model convention | Secondary physical target |
| Green-canopy CWC | Leaf water mass per unit ground area, approximated by leaf EWT × compatible green LAI | kg m-2 ground | **Primary target** |
| Relative Cw / relative CWC | Target normalized to a declared reference range or within a controlled stage/canopy stratum | dimensionless | Secondary proxy target |
| Physiological RWC | (FW − DW)/(TW − DW) × 100 | % | Not retrievable or labelable from PROSAIL Cw alone |
| Whole-plant water | Water in leaves, sheaths, stalks and other organs | mass/area | Out of scope for standard PROSAIL green-leaf CWC |

For the program's primary convention:

\[
CWC_{green}=EWT_{leaf}\times LAI_{green}
\]

If EWT is in cm and water density is taken as 1 g cm-3, then:

\[
CWC_{green}[kg\,m^{-2}]=10\times EWT[cm]\times LAI_{green}
\]

This conversion must be verified against the exact PROSAIL package version, its Cw convention and the one-sided LAI convention before labels are generated. Do not silently use total LAI, PAI or whole-plant water as interchangeable quantities. Current Experiment 04's CWC convention excludes stalk and sheath water.

**Important:** relative Cw/CWC is a mathematically normalized model target, not physiological RWC. True RWC requires fresh, dry and turgid mass (or another defensible physiological reference).

## 3. Research hypotheses

- **H1 — spectral information:** Sentinel-2 NIR–SWIR features contain information about PROSAIL CWC beyond greenness-only indices.
- **H2 — confounding:** raw water indices are materially affected by LAI, soil, leaf structure, chlorophyll and geometry; controlling or compensating for these factors improves conditional CWC sensitivity.
- **H3 — compact expression:** constrained symbolic regression can find a simpler expression with competitive held-out performance compared with established indices and flexible models.
- **H4 — robustness:** a useful candidate retains direction and performance under realistic noise, SRF/platform differences, soil and geometry mismatch, and held-out regions of parameter space.
- **H5 — target dependence:** the best formula and operating range may differ for EWT, CWC and relative-water proxy; one universal index should not be assumed.
- **H6 — sensor trade-off:** Landsat may add temporal coverage but does not necessarily improve information content or cross-sensor stability.

These are hypotheses to test, not expected outcomes.

## 4. Physical and spectral foundation

### Sentinel-2 feature families

Use the official per-platform Sentinel-2 MSI spectral response functions (SRFs), not Gaussian approximations or band-centre-only sampling, for final simulations.

| Feature family | Sentinel-2 bands | Role |
|---|---|---|
| Visible / pigment | B2, B3, B4 | Pigment, soil and illumination context |
| Red edge | B5, B6, B7, B8A | Canopy structure, chlorophyll and LAI-related context |
| NIR | B8, B8A | Canopy scattering / structure and water-index numerator |
| SWIR1 | B11 | Strong water-sensitive contrast; native 20 m |
| SWIR2 | B12 | Complementary SWIR response; native 20 m |
| Geometry | solar/view zenith, relative azimuth where available | Observation-condition control |

Sentinel-2 does not directly sample all narrow water absorption features used by hyperspectral indices. The discovery search must therefore be restricted to the information actually available in MSI bands. B11/B12 are 20 m; resampling them to 10 m does not create 10 m SWIR information.

### Baseline indices

Implement each with explicit band definitions and sign convention:

- NDMI / Gao-NDWI / NDII family: (NIR − SWIR1)/(NIR + SWIR1); document naming differences.
- SWIR2 normalized difference: (NIR − SWIR2)/(NIR + SWIR2).
- MSI: SWIR1/NIR; generally higher values are interpreted as drier canopy, subject to canopy/background effects.
- GVMI: implement the published definition exactly, including constants and band mapping.
- NMDI: implement the published NIR/SWIR1/SWIR2 definition exactly.
- NDVI and selected red-edge indices as canopy/pigment controls, not water truth.

Do not count alternate names for the same mathematical expression as independent baselines. Store formula metadata and source citation for every baseline.

## 5. Proposed hybrid discovery architecture

\[
\text{PROSAIL latent parameters}
\rightarrow \text{reflectance}
\xrightarrow{\text{official MSI SRF}}
\text{Sentinel-2-like bands}
\rightarrow \text{features}
\rightarrow \text{constrained symbolic search}
\rightarrow \text{independent stress tests}
\]

### Layer A — physically controlled synthetic population

Generate PROSAIL-D spectra with independently sampled parameters. Include Cw, LAI, Cab, Car, Cm, leaf structure parameter N, leaf-angle distribution, hotspot, soil brightness/spectral variability and solar/view geometry. Define realistic parameter distributions and correlations from literature or defensible domain assumptions; also include deliberately decorrelated designs to diagnose identifiability.

Avoid an unrealistic Cartesian product that overweights implausible combinations. Use a documented space-filling design (e.g. Latin hypercube) plus targeted boundary and interaction cases. Preserve latent parameters and all random seeds.

### Layer B — sensor observation operator

Integrate high-resolution simulated spectra against the correct official MSI SRFs for Sentinel-2A/B/C as applicable. Store platform, SRF source/version, wavelength grid and convolution method. Apply declared quantization/noise/reflectance perturbations in separate experiment arms; do not hide them inside the forward model.

### Layer C — feature library

Create a feature library containing:
- raw reflectances for selected MSI bands;
- established water indices;
- selected red-edge and greenness controls;
- physically motivated pairwise normalized differences and ratios;
- bounded interactions among water-sensitive and structure-sensitive features;
- optional geometry features, clearly separated from purely spectral index candidates.

Do not feed every possible expression into a huge search by default. First use sensitivity analysis and redundancy screening to define a compact, auditable feature set.

### Layer D — constrained symbolic regression

Search for equations predicting CWC. Start with interpretable primitives: addition, subtraction, multiplication, protected division, square root, log1p and low-order powers. Add operators only if their physical/numerical behaviour is justified.

Constraints:
- protected denominators with explicit epsilon and denominator-domain diagnostics;
- no expressions with excessive complexity or unstable extrapolation;
- no use of target-derived variables or hidden label leakage;
- training-only normalization and feature selection;
- complexity penalty / Pareto frontier between error and expression length;
- repeat discovery across seeds and report expression stability;
- test monotonicity and sign consistency only within a declared physical domain, not globally by assumption.

A simple linear/GAM model and tree-based model should be retained as controls. The purpose of symbolic regression is a compact, inspectable expression, not merely the lowest training error.

### Layer E — physical compensation and residual alternatives

Test at least three model families:

1. **Direct index:** symbolic expression of spectral features predicts CWC.
2. **Structure-compensated index:** symbolic expression combines water-sensitive features with red-edge/NIR structure proxies.
3. **Residual index:** predict the expected water-sensitive response from non-water context (LAI/phenology/soil/geometry), then calculate a standardized residual.

Do not call the residual a physiological stress score. In the no-ground-truth setting it is a relative spectral anomaly proxy.

## 6. Experimental stages and decision gates

The research program is intentionally larger than one run. Each stage has its own outputs and go/no-go decision.

| Stage | Experiment module | Main question | Gate |
|---|---|---|---|
| 06A | Target, parameter and SRF audit | Are targets, units, sampling and observation operator correct? | No model training until audit passes |
| 06B | Baseline index benchmark | How do standard indices respond to CWC and nuisance factors? | Establish baseline and identifiability limits |
| 06C | Sensitivity and feature screening | Which bands/features carry conditional CWC information? | Freeze compact feature grammar |
| 06D | Symbolic discovery | Can compact formulas outperform baselines on held-out synthetic cases? | Retain only stable Pareto candidates |
| 06E | Robustness / falsification | Do candidates survive noise, SRF, soil, geometry and domain shifts? | Reject brittle candidates |
| 06F | Target comparison | Does the best candidate target EWT, CWC or normalized relative water more reliably? | Choose explicit target-specific product |
| 06G | Cross-sensor extension | Does Landsat 8/9 help, and can formulas transfer? | Add only if transfer evidence supports it |
| 06H | Real-image plausibility | Does the frozen index behave coherently on actual Sentinel-2 time series? | Limited plausibility statement, not absolute validation |

### Stage 06A — target and forward-model audit

- Verify PROSAIL version, Cw units, LAI convention and CWC conversion independently.
- Verify spectral wavelength grid and integration against official MSI SRFs.
- Unit-test every baseline formula against hand-calculated examples.
- Check parameter ranges, distributions, invalid spectra and reflectance bounds.
- Record all assumptions and exact SRF provenance.

### Stage 06B — baseline benchmark

For every sample, calculate CWC, EWT, relative target and baseline indices. Quantify:
- univariate and conditional associations;
- sensitivity across target ranges;
- dependence on LAI, Cab, Cm, soil and geometry;
- performance by sparse/intermediate/dense canopy and target quantiles;
- rank correlations and nonlinear response curves.

A high correlation alone is insufficient: an index can correlate with CWC mainly because both respond to LAI.

### Stage 06C — sensitivity and feature screening

Estimate normalized finite-difference or local sensitivity for each reflectance/feature with respect to Cw, LAI, Cab, Cm, soil and geometry. Include interaction diagnostics. Report sensitivity in dimensionless or carefully scaled units and avoid comparing raw derivatives with different parameter units.

Use partial dependence / conditional permutation or controlled paired perturbations to estimate whether a feature adds Cw information after nuisance variables are held fixed. Freeze a compact feature grammar before symbolic search.

### Stage 06D — symbolic discovery

- Train on a space-filling subset.
- Validate on independent parameter draws, not random pixels from the same spectra.
- Keep a final untouched synthetic test design.
- Use repeated seeds and retain a Pareto set (accuracy vs expression complexity).
- Compare against every baseline and simple regression controls.
- Save the full equation, feature definitions, fitted constants, expression tree, training domain and run metadata.

### Stage 06E — falsification and robustness

Pre-register perturbation arms:
- reflectance noise at multiple justified levels;
- spectral calibration / SRF perturbation;
- Sentinel-2A/B/C response differences;
- soil spectra and brightness shifts;
- geometry mismatch;
- leaf-structure and Cab mismatch;
- LAI/Cw correlation shift;
- sparse canopy and exposed soil;
- out-of-range CWC and nuisance parameters;
- missing/contaminated bands and cloud-edge-like reflectance perturbations (clearly synthetic).

Report failure and boundary rates, not just successful-case metrics. Candidate rejection is a valid result.

### Stage 06F — target comparison

Run separate discovery/evaluation for:
- leaf EWT/Cw;
- green-canopy CWC;
- normalized relative Cw/CWC.

Compare target-specific performance and confounding. True physiological RWC is not included unless suitable FW/DW/TW measurements become available. Do not optimize one equation for all targets and relabel its output.

### Stage 06G — Landsat extension

Only after Sentinel-2 discovery is stable:
- use official Landsat 8/9 OLI SRFs;
- harmonize band definitions and surface-reflectance conventions;
- compare Sentinel-only, Landsat-only and harmonized multi-sensor features;
- test sensor-held-out transfer (discover on S2, test on Landsat-like observations and vice versa);
- quantify resolution, temporal sampling and spectral-response effects.

Do not simply substitute similarly named bands. If the sensor response differs materially, use sensor-specific coefficients or a shared latent feature design and report the distinction.

### Stage 06H — real Sentinel-2 plausibility analysis

Apply the frozen candidate to a small, well-screened time series, initially KSC sugarcane if the available scenes and masks pass QA. Compare trajectories with NDMI/MSI, NDVI/LAI context, phenological phase, observation count, cloud/shadow quality and weather/event context if available.

Use farm-level and year-level holdouts. Test negative controls (bare soil, non-crop, post-harvest and cloud/shadow edges). Aggregate at compatible spatial support and bootstrap by farm, not by millions of correlated pixels.

This stage tests transfer and temporal plausibility. Without independent local water observations, it does not validate absolute CWC or prove physiological water stress.

## 7. Data splits and leakage prevention

Use three disjoint synthetic designs:
1. discovery/training;
2. model-selection validation;
3. final locked test.

The split must be based on independent parameter draws/design seeds and include explicit extrapolation tests. Do not split multiple noisy versions of the same latent spectrum across sets. Any scaling, screening, feature selection or coefficient fitting must use training data only.

For real imagery, use grouped farm and year splits; never random pixel splits that place adjacent pixels from the same field/date in both train and test. Freeze the symbolic expression before opening the final test set.

## 8. Metrics

### Prediction metrics

- MAE, RMSE, bias and R² in physical units for EWT/CWC;
- normalized RMSE only with the normalization range stated;
- Spearman/Pearson correlation as secondary diagnostics;
- metrics by target quantile, LAI stratum and scenario;
- bootstrap confidence intervals over independent parameter draws or farms.

### Physical selectivity and robustness

- normalized sensitivity to Cw/CWC and nuisance parameters;
- paired performance differences against baselines;
- direction/sign stability across strata;
- expression complexity and coefficient stability;
- out-of-domain degradation and boundary/failure rates;
- denominator stability and numerical range;
- feature ablation and nuisance-conditioned tests.

Avoid a single composite score until its normalization and weighting have been justified. Report the full metric vector first.

## 9. Acceptance criteria

A candidate may be called a **promising Sentinel-2 CWC index under the tested PROSAIL domain** only if:
1. target units, conversion, SRF and baseline formula audits pass;
2. it beats the strongest baseline on the locked synthetic test by a predeclared practically meaningful margin, with paired uncertainty;
3. the gain remains under multiple nuisance strata and at least the principal mismatch arms;
4. expression and coefficients are stable across discovery seeds;
5. the expression is numerically stable and sufficiently compact;
6. its gain is not explained only by LAI or another nuisance variable;
7. all failures, exclusions and limitations are reported.

If it does not outperform baselines, report that result and retain the best established index. If it only predicts EWT or relative Cw, name it accordingly. No synthetic result authorizes a claim of field-validated CWC.

## 10. Compute and reproducibility

- Mandatory Python environment: `micromamba geo`; no new environment.
- CPU-first; no GPU requirement and no heavyweight neural network.
- Profile a small pilot before scaling sample counts or symbolic population size.
- Cache PROSAIL spectra and SRF convolution where scientifically safe; use vectorized operations and bounded memory.
- Use deterministic seeds, immutable output directories and complete metadata.
- Keep raw data and large generated arrays outside Git.
- Record wall time, peak memory, software versions, source revision and exact commands.
- Tests must cover units, formulas, SRF integration, target conversion, split leakage, protected division and reproducibility.

## 11. Expected outputs

- Audited synthetic spectral library and latent parameter table.
- Baseline benchmark tables/plots.
- Sensitivity and nuisance-confounding report.
- Symbolic candidate library with expression trees and Pareto frontier.
- Robustness/falsification report.
- Target comparison (EWT vs CWC vs normalized relative proxy).
- Optional Landsat transfer report.
- Real-scene plausibility maps and time-series summaries.
- Versioned `FINDING.md` for every module and a top-level synthesis report.

## 12. Risks and explicit non-goals

- PROSAIL structural mismatch, sugarcane row architecture and non-leaf water can limit transfer.
- Synthetic labels are internally consistent with the forward model and can reward model-specific shortcuts.
- Sentinel-2 SWIR spatial resolution and SRF differences constrain pixel-scale claims.
- No dense ground truth means no absolute local CWC validation.
- True RWC, water potential, stomatal stress and total plant water are not inferred by this index without independent physiological data.
- The research does not assume the new index will outperform existing indices; falsification is part of the design.

## 13. Core references to verify and extend during implementation

- Gao, B.-C. (1996). NDWI—A normalized difference water index for remote sensing of vegetation liquid water from space. *Remote Sensing of Environment*, 58, 257–266. https://doi.org/10.1016/S0034-4257(96)00067-3
- Hunt, E. R. Jr., et al. (2016). Evaluation of the normalized difference water index for monitoring vegetation water content. (Verify exact bibliographic metadata before citing in a manuscript.)
- Ma, H., et al. (2025). Satellite canopy water content from Sentinel-2, Landsat-8 and MODIS: Principle, algorithm and assessment. *Remote Sensing of Environment*, 326, 114801. https://doi.org/10.1016/j.rse.2025.114801
- Ceccato, P., Flasse, S., Tarantola, S., Jacquemoud, S., & Grégoire, J.-M. (2001). Detecting vegetation water content using reflectance in the optical domain. *Remote Sensing of Environment*, 77, 22–33. https://doi.org/10.1016/S0034-4257(01)00191-2
- PROSAIL / PROSPECT-D documentation and the pinned `prosail==2.0.5` source must be cited for implementation-specific units and equations.

Bibliographic details and formula definitions must be checked against primary sources before publication. This design document is a research protocol, not a literature review or evidence that a novel index has already been found.
