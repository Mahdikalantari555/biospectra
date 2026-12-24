# Research Direction Proposal v0.1
## Physics-constrained and temporally informed retrieval of biophysical variables from Sentinel-2 for sugarcane under limited ground-reference availability

**Status:** Research direction and feasibility proposal; not a frozen thesis protocol  
**Date:** 2026-12-24  
**Study context:** Sugarcane production areas in Khuzestan, Iran  
**Primary data source:** Sentinel-2 L2A optical time series  
**Target-variable decision:** OPEN — to be made after a documented observability and data-feasibility assessment

---

## 1. Executive summary

This proposal investigates whether a lightweight, physically constrained remote-sensing framework can retrieve useful vegetation biophysical information from Sentinel-2 observations over sugarcane when local field measurements are absent, sparse, or temporally mismatched.

The research problem is deliberately defined at the level of **retrieval methodology**, not around a preselected output variable. The final target variable is not fixed at this stage. Candidate variables may include canopy/leaf structural properties, pigment-related properties, and vegetation or canopy water properties, but no candidate is assumed to be observable or suitable merely because it is commonly estimated in the literature. The target will be selected only after examining (i) Sentinel-2 spectral sensitivity, (ii) PROSAIL identifiability, (iii) availability and compatibility of independent reference data, and (iv) practical relevance to the sugarcane study area.

The proposed framework has four connected components:

1. **Physics-based forward modelling:** use PROSAIL (PROSPECT-D coupled with 4SAIL) to simulate canopy reflectance under realistic parameter distributions, soil backgrounds, illumination/view geometries, and Sentinel-2 spectral response functions.
2. **Compact inverse retrieval:** establish reproducible baselines using conventional indices, lookup-table inversion, and small regression models trained on physically simulated spectra.
3. **Temporal information:** investigate whether multi-date Sentinel-2 observations and crop-season context improve retrieval stability and reduce implausible date-to-date fluctuations beyond single-date methods.
4. **Uncertainty, identifiability, and abstention:** quantify when a parameter is weakly identifiable, confounded with other parameters, outside the simulation/training domain, or unsupported by the available observations. The system must be allowed to report “not reliably retrievable” rather than always outputting a number.

The central scientific question is:

> **Under what spectral, temporal, canopy, and data-availability conditions can a physically constrained Sentinel-2 retrieval framework recover a defensible biophysical variable over sugarcane, and does temporal information improve retrieval beyond single-date physical inversion and conventional spectral baselines?**

This framing allows the thesis to make a useful methodological contribution even if the feasibility assessment concludes that a particular candidate variable cannot be reliably retrieved from Sentinel-2 alone.

---

## 2. Problem statement and motivation

Optical satellite observations are attractive for operational crop monitoring because they provide repeated, spatially consistent observations. However, the relationship between canopy reflectance and a biophysical variable is not one-to-one. The same spectral response may be produced by different combinations of canopy structure, leaf properties, soil background, viewing geometry, atmospheric residuals, and illumination conditions. This makes inversion an ill-posed problem.

A conventional spectral index can be useful as a baseline, but an index may respond to multiple biophysical factors and may saturate or lose sensitivity under dense canopies. A statistical model trained only on synthetic data can learn the simulator's assumptions rather than the real-world relationship. Conversely, a physically based model can be too weakly constrained to identify every input parameter from the limited number of Sentinel-2 bands.

Two recent studies provide complementary methodological foundations:

- **Ma et al. (2025)** demonstrate a practical PROSAIL-based retrieval strategy for canopy water content using realistic parameter distributions, soil spectra, sensor response functions, and a compact neural network. Their work is an important reference for designing a simulation-trained baseline and for understanding the value and limitations of multi-site assessment.
- **Zérah et al. (2024)** introduce PROSAIL-VAE, in which a variational encoder estimates distributions over PROSAIL parameters while a physical forward model reconstructs Sentinel-2 reflectance. The approach shows how unlabeled satellite observations can contribute to self-supervised physical inversion, while also highlighting the importance of priors, parameter identifiability, and uncertainty calibration.

Neither study, by itself, resolves the practical question addressed here: how to choose a defensible target variable for a specific crop and region when local field references are unavailable, and how to determine when temporal information genuinely adds retrieval value rather than merely smoothing a time series.

The proposed work therefore places **target-variable selection, identifiability analysis, and honest evaluation** before claims of retrieval accuracy.

---

## 3. Research aim and objectives

### 3.1 Overall aim

To design and evaluate a computationally lightweight, physics-constrained and temporally informed framework for retrieving Sentinel-2-supported vegetation biophysical information over sugarcane, with explicit assessment of target-variable observability, uncertainty, and transfer limitations.

### 3.2 Specific objectives

1. **Characterise candidate variables.** Quantify the sensitivity of Sentinel-2 bands and band combinations to plausible PROSAIL input and output variables under sugarcane-relevant canopy conditions.
2. **Assess identifiability.** Determine which candidate variables can be distinguished from confounding variables using Sentinel-2 multispectral observations, and identify parameter combinations that are non-identifiable or only conditionally identifiable.
3. **Build controlled baselines.** Implement and compare spectral-index, LUT, and compact simulation-trained regression baselines using the same simulation distributions, sensor response functions, and evaluation splits.
4. **Test temporal contribution.** Evaluate whether multi-date observations, phenological context, or a lightweight temporal prior improve retrieval stability and predictive performance relative to single-date inversion.
5. **Quantify uncertainty and define abstention.** Develop diagnostics for out-of-domain observations, weak identifiability, poor spectral reconstruction, and unreliable temporal updates.
6. **Assess transfer to the local study area.** Apply the selected and frozen method to available Sentinel-2 observations over sugarcane fields in Khuzestan, reporting coverage, uncertainty, temporal behaviour, and domain limitations without presenting unvalidated maps as ground truth.
7. **Deliver a reproducible research implementation.** Implement experiments, data manifests, configurations, metrics, and GIS outputs within BioSpectra.

---

## 4. Research questions and hypotheses

The exact target variable is intentionally left open. The questions below are designed to guide its selection and the methodological evaluation.

### RQ1 — Spectral support
Which candidate biophysical variables produce a sufficiently distinct and measurable response in Sentinel-2 bands after accounting for realistic canopy structure, soil background, sensor spectral response, and observation geometry?

**H1:** Sensitivity differs substantially among candidate variables and canopy conditions; some variables or parameter combinations will not be independently identifiable from Sentinel-2 multispectral reflectance.

### RQ2 — Inversion strategy
How do conventional indices, LUT inversion, and compact simulation-trained regression compare when evaluated under controlled and independent simulation conditions?

**H2:** Physics-based simulation can provide a more interpretable and controlled inversion baseline than an unconstrained empirical fit, but performance will depend strongly on the realism and coverage of the simulation prior.

### RQ3 — Temporal information
Does adding multi-date observations and crop-season context improve retrieval compared with a single-date inversion?

**H3:** Temporal information can improve stability and reduce implausible date-to-date variation when observations are sufficiently frequent and the temporal prior is appropriate. It will not necessarily improve accuracy when the prior is misspecified, the target changes rapidly, or cloud gaps are long.

### RQ4 — Reliability
Can uncertainty and domain diagnostics identify observations for which the retrieved variable should not be trusted?

**H4:** A selective retrieval system that abstains on weakly supported observations will have lower error among accepted predictions than a system that always returns a value, at the cost of reduced spatial or temporal coverage.

### RQ5 — Local transfer
What proportion of the available sugarcane observations falls within the model's supported domain, and what can be concluded from their temporal patterns without local field labels?

**H5:** Transfer to Khuzestan can be assessed in terms of domain coverage, reconstruction quality, temporal plausibility, and consistency with independent contextual information. These measures do not constitute local ground-truth validation.

---

## 5. Target-variable selection: an explicit first-stage decision

The final target variable must be selected by evidence, not preference. Candidate variables should be assessed through a common decision matrix before the main retrieval model is committed.

### 5.1 Candidate-variable families

The following are examples for screening, not a declaration that all will be modelled or that any one is the final target:

- **Canopy structure:** LAI or related leaf-area/cover descriptors.
- **Leaf biochemical properties:** chlorophyll-related variables such as Cab, where the available spectral information and validation sources support them.
- **Vegetation/canopy water properties:** leaf equivalent water thickness (Cw/EWT) and a canopy-level quantity derived from leaf water and leaf area, if identifiable.
- **Other PROSAIL parameters:** only where sensitivity, parameter definition, and independent reference data justify their inclusion.

A distinction must be maintained between a model parameter, a derived quantity, and an operationally meaningful crop variable. For example, a PROSAIL-derived canopy water quantity is not automatically equivalent to total above-ground crop water, especially where stems or stalks contribute substantially to crop water content.

### 5.2 Selection criteria

Each candidate will be scored and documented against:

1. **Sensor sensitivity:** magnitude, wavelength distribution, and stability of spectral response across realistic parameter ranges.
2. **Identifiability:** ability to distinguish the target from confounders; posterior correlation, profile likelihood, Jacobian conditioning, or equivalent diagnostics.
3. **Simulation realism:** confidence that PROSAIL represents the relevant physical process and that priors cover the local crop conditions.
4. **Reference-data compatibility:** availability, units, spatial support, temporal matching, and definition of independent reference measurements.
5. **Temporal behaviour:** expected rate of change and whether temporal constraints are physically defensible.
6. **Practical relevance:** whether the variable has a clear scientific or agricultural interpretation in the study context.
7. **Feasibility:** CPU cost, implementation complexity, and ability to complete the work within an MSc project.

### 5.3 Decision rule

A candidate should not become the primary target merely because it achieves a high score on randomly split synthetic simulations. It must pass minimum checks for spectral sensitivity, identifiability, and a credible evaluation pathway. If no candidate passes, the thesis should report the limitation and may instead focus on identifiability mapping, sensitivity analysis, or relative/qualitative monitoring.

The target-selection outcome, including rejected candidates and reasons, must be recorded in a dedicated feasibility report before the final model design is frozen.

---

## 6. Literature foundation and methodological implications

### 6.1 Ma et al. (2025): simulation-trained compact retrieval

The study “Satellite canopy water content from Sentinel-2, Landsat-8 and MODIS: Principle, algorithm and assessment” presents a PROSAIL-based approach for satellite canopy water content. Its methodological elements relevant to this proposal include:

- construction of simulation priors using vegetation trait information and realistic soil spectra;
- PROSAIL simulations convolved with sensor spectral response functions and perturbed with realistic noise;
- comparison of multiple band/index configurations;
- a compact neural-network retrieval model, rather than a very large deep architecture;
- assessment using field campaigns and comparisons across satellite products and independent contextual data.

The paper reports an overall Sentinel-2/Landsat-8 product correlation of approximately **R = 0.81** and **RMSE = 0.046 g cm⁻²** in its stated assessment. These are study-specific results and must not be interpreted as expected performance over sugarcane in Khuzestan. The field sites and measurement definitions also matter: a validation result for one set of vegetation types and sampling protocols cannot automatically be transferred to another crop or to a different definition of the target.

**Implication for this thesis:** reproduce a compact PROSAIL simulation-trained baseline as a methodological reference, but make the simulation prior, sensor convolution, evaluation split, and reference-variable definition explicit. Do not copy reported metrics as acceptance criteria without reproducing the same data and protocol.

### 6.2 Zérah et al. (2024): PROSAIL-VAE and self-supervised physical inversion

The study “Physics-constrained deep learning for biophysical parameter retrieval from Sentinel-2 images: Inversion of the PROSAIL model” presents a variational autoencoder architecture in which a learned encoder maps Sentinel-2 observations to distributions over physical parameters, while a PROSAIL-based decoder reconstructs reflectance. This enables learning from large collections of unlabeled satellite observations through a physical reconstruction objective.

Its key lessons are:

- unlabeled satellite imagery can help constrain a physical inversion;
- probabilistic outputs are useful because inversion is ill-posed;
- parameter priors strongly affect the retrieved distributions;
- good spectral reconstruction does not prove that every retrieved parameter is physically correct;
- uncertainty estimates require calibration and independent evaluation;
- validation of LAI or canopy chlorophyll does not establish validation of a different target variable such as canopy water content.

**Implication for this thesis:** use the physical reconstruction principle and probabilistic thinking, but do not assume that a full VAE is necessary. A compact LUT or small model plus explicit uncertainty and temporal constraints may be more feasible and easier to audit on a CPU-only workstation. A VAE-like approach can remain a later comparator if the baseline demonstrates a clear need.

### 6.3 Combined research gap

The proposed gap is not simply “using PROSAIL” or “using Sentinel-2 without local labels.” Both are established ideas. The research opportunity is to develop and evaluate a disciplined workflow that:

1. selects the target variable using sensor sensitivity and identifiability evidence;
2. compares controlled physical inversion baselines;
3. tests the incremental value of temporal information;
4. quantifies uncertainty and abstains when observations do not support a reliable estimate; and
5. documents what can and cannot be inferred when transferring the frozen method to a data-scarce sugarcane region.

A focused literature search is still required before claiming that this exact combination is novel. In particular, search for temporal data assimilation, crop-specific priors, identifiability-aware retrieval, selective prediction/abstention, and PROSAIL inversion studies.

---

## 7. Proposed methodology

### 7.1 Study area and observations

The application context is sugarcane fields in Khuzestan, Iran. Sentinel-2 L2A is the primary optical observation source. The existing field subset and available imagery should be inventoried before any new download or modelling decision.

The workflow should:

- use surface-reflectance products and document processing baselines;
- apply cloud, cloud-shadow, cirrus, snow, and invalid-pixel masking using the appropriate scene classification information;
- retain acquisition date, tile, processing baseline, view geometry, and quality metadata;
- preserve field boundaries and spatial masks;
- aggregate or sample pixels consistently to avoid mixing field edges, roads, bare soil, and neighbouring crops;
- quantify temporal gaps and the number of usable observations per field.

HLS may be used only as a clearly documented harmonized alternative or sensitivity analysis. Sentinel-2 L2A should remain the principal data source if that is the selected study design. No radar or thermal data are required for the core method.

### 7.2 PROSAIL forward simulation

Use PROSPECT-D + 4SAIL to generate canopy reflectance under plausible ranges of:

- leaf biochemical and structural parameters;
- canopy structure and leaf-area conditions;
- soil reflectance/background;
- illumination and observation geometry;
- relevant sensor spectral response functions;
- measurement and residual noise.

Use official Sentinel-2A and Sentinel-2B spectral response functions. Any HLS simulation must use the corresponding HLS band response definition rather than silently reusing Sentinel-2 response functions.

Simulation distributions should be crop-relevant but not artificially narrow. Their provenance, ranges, distributions, random seeds, and exclusions must be recorded. Sensitivity analysis should precede model training so that the model is not trained to retrieve variables that the sensor cannot observe.

### 7.3 Sensitivity and identifiability analysis

For each candidate target:

- calculate local and global sensitivity of simulated reflectance to each parameter;
- examine sensitivity across bands and band combinations;
- quantify parameter correlations and confounding;
- test whether different parameter combinations produce near-indistinguishable Sentinel-2 spectra;
- evaluate identifiability under realistic noise and geometry variation;
- identify conditions such as dense canopy, sparse canopy, exposed soil, or specific phenological stages where retrieval becomes weak.

A parameter with high sensitivity is not necessarily identifiable: two parameters may both strongly affect reflectance in similar ways. The analysis must distinguish sensitivity from identifiability.

### 7.4 Single-date retrieval baselines

Build a fair comparison with at least three baseline families:

**A. Spectral-index baseline**
- use a small, predeclared set of relevant indices;
- avoid large-scale index fishing;
- include NDMI or another appropriate water-sensitive index only if it is relevant to the selected target;
- report limitations such as saturation and confounding.

**B. Lookup-table inversion**
- generate a physically simulated LUT;
- compare observed spectra to simulated spectra using a documented distance or likelihood;
- retain multiple plausible solutions where inversion is ambiguous;
- derive uncertainty from the accepted solution ensemble rather than reporting only the single best match.

**C. Compact simulation-trained regression**
- use a small MLP or another CPU-efficient regressor;
- use independent model initialisations or an ensemble to estimate predictive spread;
- keep the architecture and training protocol fixed across comparisons;
- ensure the model is trained only on simulated data and that real satellite imagery is not accidentally used as labelled training data.

The Ma et al. (2025) compact-network design is a useful reproduction baseline, not a required final architecture.

### 7.5 Temporal extension

After the single-date baselines are stable, investigate one lightweight temporal strategy. The temporal component should be selected based on the behaviour and timescale of the chosen target rather than imposed in advance.

Possible options include:

- phenology-aware temporal priors;
- temporal regularisation or smoothing;
- state-space models with process and observation uncertainty;
- Bayesian filtering/smoothing;
- multi-date inversion in which several observations jointly constrain a smaller set of slowly varying parameters.

Start with the simplest method that tests the hypothesis. A Kalman filter, VAE, or complex crop-growth model should not be added merely for architectural sophistication. If a target changes rapidly or the time series has long cloud gaps, smoothing can introduce bias; this must be tested explicitly.

The key comparison is always:
**single-date physical retrieval vs. the same retrieval with temporal information**, using identical test cases and evaluation conditions.

### 7.6 Uncertainty and abstention

The system should distinguish at least four uncertainty/failure sources:

1. **Observation quality:** cloud, shadow, atmospheric residuals, mixed pixels, or poor coverage.
2. **Spectral reconstruction:** the forward model cannot reproduce the observed spectrum within an acceptable residual.
3. **Identifiability:** multiple parameter combinations explain the observation nearly equally well.
4. **Domain shift:** the observation lies outside the simulation/training distribution.

Possible diagnostics include spectral residuals, ensemble spread, LUT solution dispersion, distance to the training distribution, posterior correlations, and temporal innovation. Thresholds must be set using independent evaluation data or simulation stress tests, not selected to make maps look complete.

When the evidence is insufficient, the output should be a flagged unknown/abstention with a reason code. Report coverage-risk curves or equivalent analyses to show the trade-off between the fraction of accepted observations and their error.

### 7.7 Evaluation design

Use distinct evaluation levels and never merge them into a single claim of “accuracy”:

- **Synthetic controlled evaluation:** independent PROSAIL parameter combinations and noise/geometry conditions. Hold out parameter ranges or combinations, not only random pixels from the same simulation distribution.
- **External reference evaluation:** use public field datasets only after confirming the variable definition, units, spatial footprint, acquisition dates, and compatibility with the chosen target. Match satellite and field observations with a documented temporal window and spatial protocol.
- **Local transfer assessment:** apply the frozen model to Khuzestan and report domain coverage, reconstruction diagnostics, temporal consistency, and contextual plausibility. Without local field measurements, this is not local ground-truth validation.

Potential external datasets discussed in the literature include SMAPVEX16 and other field campaigns used by Ma et al. Their suitability must be checked against the selected target's exact definition. A dataset that measures a broader plant-water pool, for example, must not be treated as an exact reference for a leaf-only model quantity without an explicit mismatch analysis.

Other products or variables (e.g., coarse-resolution vegetation water products, microwave vegetation optical depth, precipitation, or evapotranspiration) may be used as contextual or corroborative evidence. They are not interchangeable with direct ground measurements of the target.

---

## 8. Experimental work packages

| Work package | Main question | Core tasks | Deliverable / decision gate |
|---|---|---|---|
| WP0 — Data and target feasibility | What can actually be evaluated? | Inventory S2 scenes, fields, candidate reference datasets, temporal overlap, variable definitions, units, and licences. | Data-feasibility report; no target frozen before this gate. |
| WP1 — Target sensitivity | Which variables affect S2 reflectance distinctly? | PROSAIL parameter ranges, SRF convolution, sensitivity and confounding analysis. | Candidate-variable ranking with explicit rejection reasons. |
| WP2 — Identifiability | Which variables can be separated under realistic conditions? | Noise/geometry stress tests, posterior or LUT ambiguity, parameter correlation, domain diagnostics. | Identifiability maps/tables; select, narrow, or reject candidates. |
| WP3 — Single-date baselines | What is the best defensible single-date baseline? | Indices, LUT, compact regressor, common simulation protocol and independent splits. | Reproducible benchmark report. |
| WP4 — Temporal contribution | Does time add information? | Compare single-date and one lightweight temporal method under controlled gaps and real S2 time series. | Incremental-value analysis; retain temporal method only if supported. |
| WP5 — Uncertainty and abstention | When should the system refuse a retrieval? | Calibrate diagnostics, test OOD and ambiguity, coverage-risk analysis. | Selective-retrieval report and reason codes. |
| WP6 — Local transfer | What can be responsibly mapped in Khuzestan? | Freeze model, process available S2 observations, produce field-level time series and GIS outputs. | Transfer assessment, not an unsupported accuracy claim. |
| WP7 — Thesis and release | Can the work be reproduced? | Document data manifests, configs, code, tests, limitations, and results. | Thesis-ready methods/results and reproducible repository state. |

WP0 and WP1 are the immediate priorities. Expensive modelling and local map production should not begin before the target feasibility decision.

---

## 9. Data and evidence hierarchy

Every result must be labelled by the type of evidence that supports it:

1. **Direct target reference:** field measurement that matches the target definition, units, spatial support, and date. This is the strongest evidence for predictive accuracy.
2. **Related biophysical reference:** a correlated or partially overlapping variable such as LAI when the target is different. This supports a limited consistency check, not direct target validation.
3. **Physical simulation evidence:** controlled recovery of known simulated parameters. This tests the inversion implementation and identifiability under the simulator assumptions, not real-world accuracy.
4. **Satellite reconstruction evidence:** agreement between observed and PROSAIL-reconstructed reflectance. This demonstrates spectral consistency, not necessarily correct parameter retrieval.
5. **Temporal/contextual evidence:** plausible seasonal dynamics or association with weather and other products. This supports interpretation, not direct validation.
6. **Local deployment evidence:** spatial coverage, quality flags, domain diagnostics, and time-series behaviour in Khuzestan. In the absence of local field data, it must not be described as local accuracy validation.

---

## 10. Scope, constraints, and non-goals

### Included
- Sentinel-2 optical observations as the core satellite source.
- PROSAIL-based physical simulation and inversion.
- CPU-efficient models and reproducible experiments.
- Target-variable feasibility and identifiability analysis.
- Single-date versus temporal comparison.
- Explicit uncertainty, domain diagnostics, and abstention.
- Public reference data where compatible and available.
- GIS-ready outputs for the local sugarcane study area.

### Excluded from the core thesis
- Assuming CWC, LAI, Cab, or any other variable is already the final target.
- Claiming local ground-truth accuracy without local field measurements.
- Treating synthetic performance as real-world validation.
- Treating coarse satellite products, VOD, weather, or ET as interchangeable ground truth.
- Heavy PINNs or large GPU-dependent architectures.
- Sentinel-1 radar or thermal data as required inputs.
- Direct irrigation recommendations or operational decisions unsupported by independent evidence.
- Expanding into a multi-variable operational monitoring platform before one target and one method are defensibly established.

---

## 11. Computational and implementation strategy

The implementation should remain feasible on a CPU-only laptop. Prefer NumPy, SciPy, scikit-learn, and the existing PROSAIL implementation. Use vectorised simulation, controlled batch sizes, caching, and compact model architectures. A differentiable PROSAIL emulator or a deep generative model is optional research, not a prerequisite.

Suggested experiment layout:

```text
biospectra/
  proposal/
    RESEARCH_DIRECTION_v0.1_EN.md
    RESEARCH_DIRECTION_v0.1_FA.md
    identifiability/            # reusable CWC soil/weed stress module (moved & fixed 2026-12-24)
  experiments/
    17_target_feasibility_and_screening/  # WP0 + WP1 + WP2 + diagnostic WP3 (target OPEN)
    18_temporal_retrieval/                # deferred until target decision
    19_uncertainty_abstention/            # deferred until target decision
    20_khuzestan_transfer/                # deferred until target decision
```

Each experiment should include:
- a concise research question and falsifiable hypothesis;
- input-data manifest (source, DOI/URL, licence, checksum, date, spatial/temporal coverage);
- configuration and random seed;
- software/environment information;
- train/validation/test split definition;
- metrics with units;
- generated figures and machine-readable tables;
- a finding report that separates observations, interpretation, and limitations.

Do not overwrite earlier experiments or silently change the target definition. Record all target-definition changes and their consequences.

---

## 12. Evaluation metrics

Metrics must follow the selected variable and its units. Do not choose metrics before defining the target and reference protocol.

Potential metrics include:
- RMSE and MAE in the target's physical units;
- bias and relative error where meaningful;
- R² and Pearson/Spearman correlation, clearly distinguished;
- rank-based metrics where absolute scale is not comparable;
- spectral reconstruction error;
- uncertainty interval coverage and width, only when calibration is actually evaluated;
- coverage-risk curves for abstention;
- temporal stability metrics that do not reward oversmoothing;
- performance stratified by canopy density, phenological stage, soil exposure, and observation geometry.

All evaluation should use spatially and temporally independent splits where possible. Avoid leakage from neighbouring pixels, repeated dates, or near-duplicate simulations across train and test partitions. Report sample counts and uncertainty intervals for metrics.

---

## 13. Risks and mitigation

| Risk | Consequence | Mitigation |
|---|---|---|
| No suitable external reference for a candidate | Predictive accuracy cannot be independently established | Reject or downgrade the candidate; focus on identifiability and feasibility rather than accuracy claims. |
| Strong parameter confounding | Unstable or non-unique retrieval | Reduce the parameter set, use defensible priors, report joint uncertainty, or abstain. |
| PROSAIL mismatch for sugarcane | Synthetic-to-real domain shift | Use crop-relevant ranges, soil backgrounds, geometry, residual diagnostics, and cautious local interpretation. |
| Temporal prior is wrong | Smoothing bias or delayed response | Compare against single-date retrieval; stress-test abrupt changes and long gaps; remove temporal component if it does not help. |
| Too few clear S2 observations | Weak temporal constraints | Quantify usable dates first; do not interpolate long gaps as if observed. |
| Apparent high synthetic accuracy | Overstated scientific claims | Use held-out parameter regimes, independent data, and a strict evidence hierarchy. |
| Scope expansion | MSc project becomes infeasible | Freeze one primary target only after WP0–WP2; defer all optional components. |

---

## 14. Expected contributions

The expected contribution is methodological and evidence-based, not a promise of a particular retrieval accuracy.

1. A transparent procedure for selecting Sentinel-2-supported biophysical targets using sensitivity, identifiability, and reference-data compatibility.
2. A controlled comparison of physical inversion baselines under realistic simulation assumptions.
3. An empirical assessment of the incremental value and failure modes of temporal information.
4. An uncertainty-aware selective retrieval strategy that can explicitly abstain.
5. A documented transfer assessment for sugarcane fields in Khuzestan that distinguishes retrieval outputs from validated measurements.
6. A reproducible implementation and experiment record in BioSpectra.

A successful outcome may be the identification of one reliably supported target. It may also be a scientifically useful finding that Sentinel-2 alone cannot distinguish a candidate variable under important sugarcane canopy conditions. Both outcomes are legitimate if the analysis is rigorous.

---

## 15. Immediate action plan

1. **Freeze no target yet.** Create the candidate-variable list and define each candidate precisely, including units and whether it is leaf-, canopy-, or whole-plant scale.
2. **Audit available observations and references.** Count clear Sentinel-2 dates by field and inspect external datasets for compatible target measurements.
3. **Run a compact PROSAIL sensitivity experiment.** Use official Sentinel-2 spectral response functions and realistic sugarcane-relevant parameter ranges.
4. **Run identifiability stress tests.** Determine whether different parameter combinations produce indistinguishable Sentinel-2 spectra under noise and geometry variation.
5. **Make a documented target decision.** Select one primary target only if it passes the predeclared feasibility criteria; otherwise revise the research question before implementing the main retrieval model.

**The next deliverable should be a target-variable feasibility and identifiability report — not a final retrieval model or a CWC map.**

---

## 16. Core references

1. Ma, et al. (2025). *Satellite canopy water content from Sentinel-2, Landsat-8 and MODIS: Principle, algorithm and assessment*. Remote Sensing of Environment, 326, 114801. https://doi.org/10.1016/j.rse.2025.114801
2. Zérah, A., Valero, S., & Inglada, J. (2024). *Physics-constrained deep learning for biophysical parameter retrieval from Sentinel-2 images: Inversion of the PROSAIL model*. Remote Sensing of Environment, 312, 114309. https://doi.org/10.1016/j.rse.2024.114309
3. Jacquemoud, S., et al. (2009). *PROSPECT + SAIL models: A review of use for vegetation characterization*. Remote Sensing of Environment, 113, S56–S66. https://doi.org/10.1016/j.rse.2008.01.026

Additional references and dataset documentation must be added as each candidate variable and reference dataset is assessed. Dataset definitions, access conditions, and matching protocols must be verified from their primary documentation before use.
