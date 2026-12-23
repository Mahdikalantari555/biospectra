# Literature Review: Physically Constrained Retrieval of Leaf and Canopy Water from Optical Satellite Data

## 1. Research question and scope

How can leaf equivalent water thickness (Cw / EWT), canopy water content (CWC), and leaf chlorophyll content (Cab) be retrieved from optical multispectral observations using PROSPECT / PROSAIL, while improving retrieval stability without relying on computationally heavy neural networks?

The inverse problem can be written as:

\[
\mathbf{y}=\mathcal{H}_{S2}\left[\mathcal{F}_{PROSAIL}(\boldsymbol{\theta})\right]+\boldsymbol{\epsilon}
\]

Here, F_PROSAIL is the leaf-canopy forward radiative-transfer model, H_S2 convolves the continuous spectrum with Sentinel-2 spectral response functions (SRFs), and theta contains target and nuisance parameters. The observation vector y is the available multispectral surface reflectance.

Targets:
- Cw: leaf equivalent water thickness (EWT).
- Cab: leaf chlorophyll a+b content.
- Optionally CWC, calculated from leaf-level water content and canopy structure only when LAI is sufficiently reliable and units are consistent.

Nuisance parameters include LAI, PROSPECT structure N, dry matter Cm, leaf-angle distribution, hotspot, soil reflectance / brightness, illumination and viewing geometry. A retrieval that fixes all nuisance parameters may look accurate on synthetic data while failing when those parameters vary in real scenes.

The review separates three method classes:
1. Physical inversion: LUT, direct numerical optimization, variational / MAP inversion and optimal estimation.
2. Physics-guided statistical regularization: parameter priors, parameter correlations, spectral weighting, band selection and uncertainty-aware cost functions.
3. Learned hybrid retrieval: ANN, GPR, KRR, RF and boosting trained from RTM simulations. These are useful benchmarks, but not the preferred first implementation.

## 2. Why the inverse problem is difficult

### 2.1 Ill-posedness and parameter equifinality

Different combinations of leaf biochemistry, canopy structure and soil background can produce similar multispectral reflectance. More unknown parameters than independent spectral observations is one source of non-uniqueness; similar spectral sensitivities are another.

Boren and Boschetti (2020) discuss the coupled influence of PROSPECT parameters Cm and Ns with Cw in the SWIR, and the additional ambiguity introduced by SAIL canopy parameters. Their results are particularly important because they used HLS / Sentinel-2 / Landsat-8 observations and field measurements over multiple growing seasons. Increasing a priori information and regularization improved CCWC retrieval, while constraining Ns alone did not improve the inversion. Sentinel-2 performed better than Landsat-8 in their tested configurations. This argues for testing the value of each prior rather than adding arbitrary constraints.

Verrelst et al. (2019) used global sensitivity analysis of coupled leaf-canopy-atmosphere radiative-transfer models to examine which variables drive observed radiance. Sensitivity analysis should precede inversion. Sensitivity is necessary but not sufficient for identifiability: two parameters may both affect reflectance but remain difficult to distinguish if their spectral response vectors are highly correlated.

### 2.2 Sentinel-2 spectral limitation

Hyperspectral studies can exploit narrow absorption features around 970 nm and other water-sensitive regions. Sentinel-2 does not contain a dedicated band at 970 nm. It samples broad visible, red-edge, NIR and SWIR regions. Thus Cw / EWT retrieval from Sentinel-2 is an indirect multispectral inference problem.

The SWIR bands B11 and B12 are relevant to water and dry-matter absorption, while red-edge and NIR bands provide information on pigments and canopy structure. However, broad bandpasses and a limited number of bands increase the risk that Cw, Cm, N and LAI compensate for one another. The first experiment must quantify sensitivity and joint identifiability after convolution with actual Sentinel-2 SRFs.

### 2.3 Leaf EWT versus canopy water content

The terms must remain distinct:
- Leaf EWT / Cw: water-equivalent thickness per unit leaf area.
- CWC / CCWC: water amount per unit ground area for the canopy.

A common approximation is:

\[
CWC \propto C_w\,LAI
\]

The proportionality and numerical conversion depend on whether Cw is represented as a length (e.g. cm) or mass per leaf area (e.g. g cm-2). Clevers et al. (2010) studied the 970 nm canopy water absorption feature and defined CWC as leaf EWT multiplied by LAI. Their results also illustrate the simulation-to-field gap: high relationships in simulations do not guarantee equally strong relationships in real field spectra. Wocher et al. (2018) showed that canopy penetration and plant compartments matter; leaf-level EWT multiplied by LAI does not necessarily describe all water observed from the canopy, especially when stalks, ears or fruits contribute to the signal.

## 3. Evidence from CWC / EWT retrieval studies

### 3.1 Direct optical and PROSAIL-based CWC retrieval

Boren and Boschetti (2020) is one of the closest methodological precedents. They inverted PRO4SAIL LUTs against HLS reflectance, using 225 independent leaf measurements to parameterize LUTs and 102 field observations from 2015–2017 for validation. Their best CCWC configuration used stronger a priori information and regularization. The paper reports that retrieval of LAI and leaf Cw was substantially weaker than retrieval of CCWC in several configurations. This warns against assuming that a canopy-level target is always obtained by accurately retrieving each leaf/canopy parameter independently.

Pan et al. (2019) compared spectral-index empirical models, neural networks and PROSAIL LUT inversion for winter wheat using Sentinel-2 MSI. The experiment included 22 fields and 110 plots. The LUT approach performed best among the tested methods; reported CWC RMSE was 0.41 kg m-2 (RRMSE 32%). The authors nevertheless described CWC inversion as challenging. This is a useful multispectral crop baseline and supports retaining a LUT benchmark even when more complex methods are available.

Ma et al. (2025) developed a sensor-independent optical CWC algorithm for Sentinel-2, Landsat-8 and MODIS. It uses an ANN trained on PROSAIL simulations parameterized with TRY plant-trait and OSSL soil spectral databases, and reports validation across multiple campaigns and biomes. The study is a major state-of-the-art benchmark, but its ANN is not the appropriate starting architecture for a CPU-constrained project. Use it to understand target definitions, spectral inputs, parameter distributions and validation design—not as the initial implementation.

Zhu et al. (2023) combined PROSAIL-5B simulations with GPR, neural networks and kernel ridge regression for wheat CWC retrieval from Sentinel-2. They tested Gaussian noise to reduce simulation-to-observation mismatch; their reported best result was for GPR with RMSE 0.0096 g cm-2 and RRMSE 22.2% under the selected noise setting. GPR / KRR are not deep networks, but their computational cost and training requirements still need benchmarking. They should remain optional comparison methods, not prerequisites.

Miao et al. (2024) compared RF / AdaBoost, PROSAIL-D and hybrid RTM-plus-ML methods for mangrove canopy EWT from Sentinel-2. The best RTM result was weaker than the best boosting result, and the hybrid was not automatically superior. This is useful negative evidence: coupling a physical model with a learner does not guarantee improvement. The ecosystem differs from cropland, so its numerical performance should not be transferred to sugarcane.

### 3.2 Hyperspectral physical retrieval

Wocher et al. (2018) used Beer-Lambert reasoning and a LUT of 50,000 PROSPECT spectra over the 930–1060 nm range. They compared modelled water content with destructive measurements for leaves, stalks and fruits. The strongest relationships were crop- and compartment-dependent (reported R2 up to 0.86 for corn leaves and up to 0.72 for wheat leaves / ears). The method is not directly transferable to Sentinel-2 because it uses a narrow hyperspectral interval, but it is important for understanding the physical interpretation of canopy water and the distinction between leaf and canopy water.

Danner et al. (2019) evaluated PROSAIL parameterization against field spectra and measurements for winter wheat and silage maize across seven campaigns. PROSAIL did not always reproduce field spectra when measured inputs were used; fitting leaf inclination and EWT, and then brown pigment, improved spectral agreement. They reported RMSE of 14.5 degrees for leaf inclination and 0.020 cm for EWT in the fitting exercise. The authors caution against treating the inverted leaf-angle parameter as a literal physical leaf-angle measurement. This is critical evidence against overly rigid parameter fixing.

### 3.3 Sugarcane-specific context

Hajeb et al. (2023) is directly relevant by crop and sensor: it simultaneously retrieves four sugarcane variables from Sentinel-2 using a Bayesian regularized neural network. It is an important sugarcane benchmark and potential source for variable definitions, field-sampling design and local phenological context. However, it is a learned neural retrieval method, not a lightweight PROSAIL inversion, and it should not be presented as evidence that the proposed lightweight physical method has already been validated for sugarcane.

## 4. Physics-guided and lightweight inversion methods

The following studies are the most useful additions for improving retrieval relative to a basic LUT without resorting to a large neural network.

### 4.1 Cost-function design, noise and multiple LUT solutions

Rivera et al. (2013) compared 18 cost functions for PROSAIL LUT inversion and tested added noise and averaging multiple best solutions. The study found that robust M-estimates and selecting / averaging several good solutions could substantially improve retrievals. The best LCC configuration reported relative error 17.6% (R2=0.73); the best LAI configuration reported relative error 15.3% (R2=0.74). Verrelst et al. (2014) extended the optimization comparison to Sentinel-2 / Sentinel-3 configurations and found that the best cost function depended on the retrieved variable; conventional RMSE was not universally optimal.

Project implication: implement a standard weighted RMSE baseline, then compare one robust loss (e.g. Huber or an M-estimator), multiple-best-solution aggregation, and realistic reflectance perturbation. Do not select the cost function solely because it is common.

### 4.2 Correlated priors and Bayesian regularization

Quan et al. (2015) introduced correlations between free PROSAIL parameters into a prior joint probability distribution. In their Landsat-8 case study, increasingly informative joint priors improved reported LAI and CWC results; the most complex multivariate Gaussian prior achieved R2=0.82, RMSE 0.44 m2 m-2 for LAI, and R2=0.84, RMSE 166 g m-2 for CWC. The method is Bayesian / statistical regularization, not a neural network.

Abdelbaki et al. (2019) used a Cholesky decomposition to incorporate a known LAI–fractional-cover correlation into LUT sampling. Their regularized LUT improved LAI retrieval modestly over the standard LUT on 27 potato plots (reported R2=0.74, NRMSE 24.45%, versus R2=0.71, NRMSE 25.57%). This supports using physically/ecologically plausible parameter correlations, but warns that the prior correlation matrix must be crop- and site-appropriate. A wrong prior can force the solution toward an unrealistic parameter combination.

Project implication: use transparent parameter bounds first. Add correlated priors only where the relationship is defensible from crop physiology, published distributions or independent data. Do not invent a Cw–LAI or Cab–LAI correlation simply to improve synthetic metrics.

### 4.3 Variational / MAP inversion and multi-scale optimization

Chaabouni et al. (2021) formulated RTM inversion in a Bayesian cost-function framework and proposed multi-scale variational inversion to address nonlinearity and bright soil background in dryland agriculture. Their method progressively solves a simplified problem and gradually returns to the full problem. Reported field validation for LAI and Cab was strong in their tested system (LAI RMSE 0.18 m2 m-2, R2=0.92; Cab RMSE 0.2 μg cm-2, R2=0.89). The study is not a Cw retrieval benchmark, but it is a strong candidate for a lightweight optimization strategy.

Chaabouni and Kallel (2016) also describe a variational multi-scale PROSAIL inversion with prior information, evaluated on synthetic data. Its evidence is weaker because the available abstract reports synthetic experiments and does not establish real-scene validation.

Project implication: a bounded MAP objective is a reasonable second-stage alternative to LUT:

\[
J(\theta)=
(\mathbf{y}-\mathcal{H}[F(\theta)])^T
\Sigma_y^{-1}
(\mathbf{y}-\mathcal{H}[F(\theta)])
+
(\theta-\mu)^T
\Sigma_\theta^{-1}
(\theta-\mu)
\]

The first term fits observed reflectance; the second penalizes implausible departures from prior parameter distributions. Start with a low-dimensional free parameter set and use bounds. A multi-scale schedule can then release nuisance parameters progressively.

### 4.4 Optimal estimation and Jacobian-based uncertainty

Ji et al. (2024) applied an optimal-estimation inversion framework coupling PROSAIL with an atmospheric radiative-transfer model to synchronously retrieve Cab and LAI from wheat UAV multispectral data. They reported R2=0.835, RMSE 14.357 for Cab, and R2=0.892, RMSE 0.564 for LAI. The study claims fast estimation without prior measurements or training. Its observation scale is UAV, not Sentinel-2 satellite; nevertheless, optimal estimation is a useful non-neural formulation.

Optimal estimation typically uses a forward model, a Jacobian, observation-error covariance and prior covariance. It provides a natural path to uncertainty estimates and parameter identifiability. It should be evaluated as a candidate, but not assumed superior to LUT without a controlled comparison.

### 4.5 Prior-informed parameter ranges and band selection

Ferreira et al. (2025) evaluated trait-informed parameter ranges, spectral band selection and soil-background effects in PROSAIL inversion for Eucalyptus plantations. Their abstract reports that band selection reduced RMSE by up to 69% for EWT and 58% for chlorophyll; tailored parameter ranges also improved retrieval. This is recent evidence for combining prior knowledge with sensor-specific spectral selection. The study is forest-focused, so the exact parameter ranges and selected bands must not be copied into a crop application.

Project implication: rank Sentinel-2 bands using the sensitivity and uncertainty of the forward model, not only univariate correlation. Compare all-band inversion against a small physically motivated subset. Preserve enough bands to distinguish target parameters from nuisance parameters.

### 4.6 Computationally efficient search

Mridha et al. (2015) compared LUT, genetic algorithm and ANN inversion of PROSAIL for soybean traits, including equivalent leaf water thickness. Their study found LUT and genetic algorithm performance comparable, while ANN was weaker in that experiment; water thickness was the least accurately retrieved variable among the reported traits. Wu and Qin (2018) proposed a PSO-coupled bi-LUT for simultaneous LAI / LCC retrieval from Sentinel-2 and reported lower retrieval time than their baseline approach, with RMSE 0.79 for LAI and 7.1 μg cm-2 for LCC.

These methods are worth knowing but should not all be implemented. LUT and bounded least squares are simpler to audit. A genetic algorithm or PSO is a fallback if local minima prevent stable convergence, not the default.

## 5. Synthesis: what is supported, and what remains unknown

### Supported by the literature

1. PROSAIL inversion is physically interpretable but ill-posed; nuisance parameters and prior distributions matter.
2. A constrained LUT is a credible baseline for Sentinel-2 and HLS CWC retrieval.
3. Multiple best solutions, robust cost functions, realistic noise and defensible priors can improve retrieval stability.
4. Correlated parameter priors can reduce unrealistic combinations, but their value depends on correct crop/site parameter relationships.
5. Band selection and crop-specific parameter ranges can improve inversion; neither is universally transferable.
6. Hyperspectral EWT retrieval is physically better supported around narrow water absorption features than Sentinel-2 multispectral EWT retrieval.
7. CWC is not the same target as leaf EWT; LAI and unit conversion are required for canopy scaling.
8. Hybrid ML is not automatically better than physical inversion. Heavy ANN / Transformer architectures are not necessary for the first scientific test.

### Not yet established for this project

- Whether Sentinel-2 bands can jointly identify Cw and Cab when LAI, Cm, N, leaf angle and soil parameters vary.
- Whether a lightweight constrained LUT or MAP inversion improves Cw retrieval over a simple baseline under realistic Sentinel-2 noise and model mismatch.
- Whether a retrieved leaf-level Cw can be reliably scaled to CWC without independent LAI information.
- Whether priors from wheat, maize, Eucalyptus or other crops transfer to sugarcane in Khuzestan.
- Whether synthetic performance persists with real Sentinel-2 reflectance, atmospheric-correction residuals, mixed pixels and field heterogeneity.

### Important novelty caution

A general claim that “PROSAIL plus physical constraints improves vegetation parameter retrieval” is not novel by itself. LUT regularization, Bayesian parameter correlations, variational inversion, optimal estimation, trait-informed parameter ranges and band selection have already been studied. A defensible contribution would need to be narrower and evidence-based, for example:

- a careful identifiability analysis of Cw and Cab under Sentinel-2 SRFs and crop-relevant nuisance variation;
- a lightweight, uncertainty-aware constrained inversion specifically evaluated for leaf water / chlorophyll separation;
- a controlled ablation showing which physical prior or regularizer improves retrieval and under what conditions;
- a clear analysis of when CWC is estimable versus when only leaf EWT or a water-sensitive proxy is defensible.

## 6. Recommended method stack for the project

### Stage 0 — validate the forward model

- Pin the PROSAIL implementation and version.
- Verify units and parameter names, especially Cw, Cm, Cab, LAI, leaf-angle parameters and soil inputs.
- Obtain official Sentinel-2A / 2B SRFs and record the source and version.
- Convolve the full PROSAIL spectrum with SRFs; do not use band centers or Gaussian approximations for scientific results.

### Stage 1 — identifiability experiment

Use the existing experiment scaffold in experiments/01_parameter_identifiability:
- Scenario A: vary Cw and Cab only.
- Scenario B: vary Cw, Cab and LAI.
- Scenario C: vary all plausible nuisance parameters.
- Add local finite-difference Jacobians, normalized sensitivity-vector correlations, singular values, condition numbers, profile-loss plots and parameter-recovery tests.
- Split synthetic parameter samples into calibration and held-out sets; do not evaluate retrieval on the same samples used to build the inversion LUT.

The current scaffold's retrieval benchmark is a direct nonlinear least-squares baseline with nuisance parameters fixed to nominal values. It currently evaluates the generated samples directly and does not implement a true held-out split. Its metrics should not be described as generalization performance until that is corrected.

### Stage 2 — compare lightweight inversion methods

Implement in this order:
1. Baseline LUT: nearest-neighbour / weighted spectral distance; report top-1 and top-k solutions.
2. Robust LUT: compare weighted RMSE with one robust M-estimator (e.g. Huber); average or take the median of the best k solutions.
3. Constrained least squares: bounded scipy.optimize.least_squares for a small free-parameter set, multiple deterministic initializations.
4. MAP / Bayesian regularization: add a prior penalty using defensible parameter ranges and, only if justified, a covariance matrix.
5. Band ablation: all eligible Sentinel-2 bands versus water-sensitive SWIR / NIR / red-edge subsets selected from sensitivity diagnostics.

Do not implement every method in the literature. Use one controlled experiment to determine whether each added component improves target retrieval and uncertainty.

### Stage 3 — synthetic-to-real transfer stress test

Before field validation:
- add reflectance noise matched to expected surface-reflectance uncertainty;
- test small spectral bias and band-specific noise;
- vary soil brightness and soil spectra;
- perturb leaf-angle and canopy-structure assumptions;
- test platform SRF differences (S2A / S2B);
- report uncertainty and failure rates, not only average RMSE.

### Stage 4 — real Sentinel-2 pilot

Only after synthetic identifiability is acceptable, run a small number of clear, homogeneous crop observations. Do not label outputs as validated CWC or leaf water content without independent measurements. A real-image spectral fit is not independent validation if the same PROSAIL model generated the prediction.

## 7. Final recommendation

The best first research path is:

**PROSAIL + official Sentinel-2 SRFs + identifiability diagnostics + constrained LUT / robust cost function + optional MAP regularization.**

This path is CPU-feasible, interpretable and supported by existing literature. It avoids a large neural network while retaining a meaningful methodological question: which physically defensible constraints genuinely reduce the ambiguity of Cw and Cab retrieval?

The initial deliverable should be a validated forward model and a careful synthetic identifiability report—not a stress / water-content map and not a neural-network architecture.

---

## 8. Additions from full-text reads (2026-12-20; addendum 2026-12-23)

Four new papers were read in full and documented in
`full_text_read_2026-12-20.md`; an addendum (2026-12-23) records a fifth
(Chen et al. 2012), water-physiology background only:

- **Zérah et al. (2024), RSEE 312:114309 — PROSAIL-VAE.** A differentiable
  PROSAIL decoder inside a VAE trained on unlabeled Sentinel-2 patches; best
  model (Pix-B2-L) reached overall LAI RMSE 1.16 vs SNAP 1.24 and CCC RMSE
  42.33 vs 88.08 μg cm⁻², but was worse on BelSAR LAI (1.30 vs 1.22) and
  Barrax 2021 LAI (0.72 vs 0.48). Ill-posedness/weak identification and model
  selection on test data are acknowledged; V100/64 GB compute; Europe only.
  Relevant as a conceptual reference for probabilistic outputs and priors, not
  as a CPU-only implementation template.
- **Ma et al. (2025), RSEE 326:114801 — CWC retrieval.** St-5 (B4+B8a+B11+NDII+
  geometry) gave R 0.81 and RMSE 0.046 g cm⁻² on combined ground data
  (N = 444); site R 0.59–0.88; all band strategies were close (0.046–0.054);
  gains over SNAP V0 were mixed and often small. Five ground campaigns, 301
  LANDVAL sites and five VOD products were used; formal CEOS stage-2/3
  validation was not achieved. Use for CWC definitions, band baselines and
  validation design, not as an implementation or an accuracy claim.
- **Chrysostomou et al. (2026), Sci Rep 16:4491 — SRVI/SRWI.** SRVI =
  (2NIR − 3Red)/(NIR + Red + 0.5(Green + SWIR1)); SRWI =
  (Green + Blue − NIR − SWIR1)/(Green + Blue + NIR + SWIR1). JM: SRVI 1.15 vs
  0.98–1.13 for vegetation/non-vegetation and SRWI 1.53 vs 0.78–1.48 for water.
  Thematic separability only; no ground biophysical validation. The text names
  eleven regions/144 images but Table 1 lists ten (Mekong Delta omitted); the
  TOST column is counterintuitive for small within-vegetation differences —
  verify before citation.
- **Rodenbäck et al. (2027), SGAI 2026, LNAI 17245:146–159 — feature relevance
  + symbolic regression.** Staged workflow: RF/NN predictors → SHAP relevance
  (τ = 0.95, 2–6 bands) → PySR → simplest expression within 1% of best
  validation MSE. NDVI recovered exactly; the aquatic-plant benchmark reached
  0.992 but not the exact expression; real-world aquatic-vegetation targets
  were much lower (RF 0.285 harvester / 0.740 UAV; SR 0.160 / 0.468). Band
  selection reduced inputs without a marked mean R² loss but did not consistently
  reduce complexity or runtime. Not open access; full text read from the locally
  supplied PDF. Random pixel-level splits leak spatial/temporal correlation;
  small label-dependent datasets; Table 3 extraction is partially garbled.
  Relevant to Experiment 06 as a staged-workflow and recoverability-diagnostic
  reference, with spatial/temporal/scene splits required for any local adoption.
- **Chen et al. (2012), Physics Procedia 25:595–600 — canopy reflectance vs
  leaf water potential (sugarcane).** Pot trial (Guangzhou, 2009; cultivar
  T22; 28 containers, 4 irrigation levels; FieldSpec 3 canopy spectra
  350–2500 nm; PSYPRO leaf water potential); five linear regressions of leaf
  water potential on RRVI/RNDVI from {460,560} × {860,960,1200} nm; calibration
  n=32, prediction n=20, prediction r 0.772–0.927 (best 460+1200 and 560+960,
  r=0.927). Background only: no CWC/EWT, no PROSAIL, no Sentinel-2 (960 and
  1200 nm bands do not exist on S2), single season/cultivar/site; design and
  sample provenance unclear, prediction r > calibration r and Conclusion 2's
  r=0.754 vs the abstract's 0.927. Not evidence for any index, CWC value or
  stress claim.

**Bottom line for BioSpectra.** Ma is the closest methodological benchmark for
CWC definitions/bands/validation; Zérah is a conceptual reference for
probabilistic physics-guided inversion and uncertainty; Chrysostomou supplies
compact index baselines and a symbolic-regression workflow; Rodenbäck adds a
relevance pre-filter + symbolic-regression staged workflow and a
predictability/diagnostic framing; Chen supplies only sugarcane
leaf-water-potential physiology background (not a retrieval). None validates
sugarcane/Khuzestan CWC or stress, and no experiment, frozen candidate or
locked test was changed. Any adoption (St-5, ensemble median, PICP/MPIW
diagnostics, SRVI/SRWI baselines, relevance-then-SR workflow) must be a
separate scoped change with pre-registered metrics, a CPU smoke test and no
locked-test tuning. See `full_text_read_2026-12-20.md` §5 for candidate actions.
