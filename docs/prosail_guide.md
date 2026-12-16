# PROSPECT / PROSAIL practical guide for water retrieval

## 1. Forward model and inverse problem

PROSAIL couples a leaf optical model with a canopy reflectance model:

- **PROSPECT** predicts leaf reflectance/transmittance from biochemical composition and internal structure.
- **SAIL / 4SAIL** propagates leaf optical properties through the canopy, accounting for canopy density, leaf-angle distribution, soil background and illumination/view geometry.
- **PROSAIL** maps a parameter vector to a continuous canopy reflectance spectrum, usually over roughly 400–2500 nm.

The forward model simulates reflectance for specified physical parameters. Retrieval is the inverse problem: find parameters whose simulated spectrum matches satellite observations.

\[
\hat{\theta}=\arg\min_{\theta\in\Omega}
[y_{S2}-H_{S2}(F_{PROSAIL}(\theta))]^T W
[y_{S2}-H_{S2}(F_{PROSAIL}(\theta))]
\]

F is PROSAIL, H is convolution with Sentinel-2 spectral response functions (SRFs), W weights bands by observation uncertainty, and Ω contains plausible parameter bounds/priors.

## 2. Main parameters

Exact names and units vary by PROSPECT/SAIL version. Record the package/version and verify its API.

### Leaf parameters — PROSPECT

| Symbol | Meaning | Unit / interpretation |
|---|---|---|
| N | Mesophyll structure parameter | Dimensionless |
| Cab | Chlorophyll a+b per leaf area | µg cm⁻² |
| Car | Carotenoid content | µg cm⁻² |
| Cw | Equivalent water thickness (EWT) | Often cm or g cm⁻²; implementation-dependent |
| Cm | Dry matter per leaf area | g cm⁻² |
| Cbrown | Brown pigment | Version-dependent |
| Canth | Anthocyanin | µg cm⁻² in supported variants |
| Cp / CBC | Protein / carbon-based constituents | Version-dependent |

PROSPECT-4/5, PROSPECT-D and PROSPECT-PRO do not expose identical biochemical variables. Do not pass parameters unsupported by the selected variant.

### Canopy / observation parameters — SAIL family

| Symbol | Meaning | Unit |
|---|---|---|
| LAI | Leaf area index | m² leaf m⁻² ground |
| ALA / LIDFa, LIDFb | Mean leaf angle / leaf-angle distribution | Degrees or coefficients |
| hspot | Hotspot parameter | Model-specific |
| psoil / rsoil | Soil wetness/brightness or soil mixture controls | Dimensionless |
| tts | Solar zenith | Degrees |
| tto | View zenith | Degrees |
| psi | Relative sun-sensor azimuth | Degrees |
| skyl | Diffuse radiation fraction | 0–1 |
| fCover | Fractional vegetation cover, if implemented | 0–1 |

Some SAIL variants expose extra variables such as clumping, leaf width or vertical structure. Tie parameter names to the exact implementation.

## 3. Selecting free input variables

Do not invert every available parameter simultaneously. Sentinel-2 has few broad bands and many parameter combinations can produce similar reflectance.

| Stage | Free parameters | Constrained/informed | Goal |
|---|---|---|---|
| A | Cw | All nuisance parameters fixed to known synthetic values | Verify forward/inverse plumbing |
| B | Cw, Cab | LAI, N, Cm, ALA and soil fixed | Target sensitivity |
| C | Cw, Cab, LAI | N, Cm, ALA, soil informed | Quantify LAI confounding |
| D | Cw + selected nuisance set | Geometry from metadata; other priors from data/literature | Robust inversion |
| E | Cw, Cab, LAI if identifiable | Remaining parameters constrained | Multi-output retrieval |

For a Cw-first study: estimate Cw; constrain LAI with independent field information or a validated Sentinel-2 LAI product; use crop-informed priors for Cab, Cm and N; derive tts/tto/psi from acquisition metadata; constrain soil using a measured spectrum or a mixture model in sparse canopies.

Sugarcane LAI and architecture vary across phenology and ratoon. A single fixed LAI/leaf-angle value across the entire season is not a defensible default.

## 4. Sentinel-2 observation operator

For band b:
\[
R_b=\frac{\int R(\lambda)SRF_b(\lambda)d\lambda}
{\int SRF_b(\lambda)d\lambda}
\]

Use official SRF curves for the relevant platform. ESA/SentiWiki published SRF V5.0 in August 2026 for S2A/B/C; select the version appropriate to acquisition/product baseline and record it. Do not replace SRFs with band centers or Gaussian approximations in the scientific run.

A practical starting band set is B2, B3, B4, B5, B6, B7, B8, B8A, B11 and B12. Use sensitivity/identifiability tests to select bands. Sentinel-2 has no dedicated 970 nm water absorption band, so Cw retrieval is indirect and confounded.

Use atmospherically corrected L2A surface reflectance for the application. Classic PROSAIL generally represents canopy reflectance, not the complete atmospheric path; do not compare top-of-atmosphere reflectance directly with a bare PROSAIL spectrum. Account for geometry and residual atmospheric/BRDF mismatch in the error model.

## 5. Inversion methods

| Method | Principle | Strength | Limitation / decision |
|---|---|---|---|
| LUT | Simulate parameter vectors; select spectra nearest observation | Simple, auditable, parallelizable | First baseline; depends on sampling/prior |
| Top-k aggregation | Summarize several best LUT solutions | Less dependence on one optimum | Preserve multimodality; do not average distinct modes blindly |
| Bounded nonlinear least squares | Optimize weighted spectral residual | Efficient for few free parameters | Local minima / initialization dependence |
| MAP / Bayesian | Combine likelihood with parameter priors | Explicit constraints and uncertainty | Wrong priors bias results |
| Optimal estimation | Jacobian plus observation/prior covariance | Sensitivity and uncertainty diagnostics | Local linearization |
| Genetic algorithm / PSO | Stochastic global search | May escape local minima | More evaluations; fallback only |
| ANN / RF / XGBoost / GPR | Learn spectra-to-parameter mapping | Fast inference after training | Simulation-to-real gap; secondary benchmark |
| Physics-constrained VAE | Embed PROSAIL in probabilistic learning | Can use unlabeled satellite data | Complex; literature comparator, not first step |

LUT cost:
\[
D_i=\sum_b w_b\rho(y_b-\hat y_{ib})
\]
where w_b weights bands and ρ is squared error or a robust loss such as Huber. Retain the top-k parameter vectors and their spread.

MAP objective:
\[
J(\theta)=(y-H(F(\theta)))^T\Sigma_y^{-1}(y-H(F(\theta)))
+(\theta-\mu)^T\Sigma_\theta^{-1}(\theta-\mu)
\]
The first term fits reflectance; the second penalizes implausible parameters. μ and Σθ must be justified by crop/site data or tested assumptions.

## 6. Sensitivity and identifiability

Approximate band-wise derivative:
\[
S_{bj}\approx\frac{R_b(\theta_j+\Delta)-R_b(\theta_j-\Delta)}{2\Delta}
\]

Normalize Jacobian columns by parameter ranges; inspect sensitivity-vector correlations, singular values/condition number and Cw profile loss while profiling nuisance parameters. Repeat across canopy stages, soil backgrounds and noise levels. High sensitivity does not guarantee identifiability.

## 7. Implementation recipe

1. Pin a PROSAIL implementation/version and test known parameter vectors.
2. Download official ESA SRFs and convolve spectra to MSI bands.
3. Generate a modest crop-informed Latin-hypercube LUT.
4. Run sensitivity/identifiability diagnostics before inversion.
5. Invert synthetic holdouts; label these as synthetic recovery, not field validation.
6. Apply to real L2A observations and validate independently.
7. Add temporal priors only after single-date inversion is characterized.

## 8. References and software

- PROSPECT documentation: https://jbferet.gitlab.io/prospect/
- Python PROSAIL: https://github.com/jgomezdans/prosail
- ESA Sentinel-2 SRFs: https://sentiwiki.copernicus.eu/web/s2-documents
- Zérah et al. (2024): https://doi.org/10.1016/j.rse.2024.114309
- Rivera et al. (2013): https://doi.org/10.3390/rs5073280
- Boren & Boschetti (2020): https://doi.org/10.3390/rs12172803
