# SugarcaneRTM — Development Roadmap and Research Protocol

**Baseline commit:** `247e364b0d6a56e4e165c8d48b8ef45ae0636d83`  
**Application root:** `sugarcaneRTM/` (renamed from the misspelled `sugercaneRTM/` on 2026-12-29; all references updated)  
**Status:** FUTURE WORK — not under active development. Owner decision 2026-12-29: sugarcaneRTM is to be done in the future; it is currently too ambitious for him and must not be developed now. Research prototype; forward-model core has reference tests; no independent local field validation.

> This document is an implementation and research plan, not a claim that the proposed work has already been completed. Synthetic experiments establish internal consistency and controlled behaviour only. They do not establish retrieval accuracy for Khuzestan sugarcane.

## 1. Executive direction

Develop SugarcaneRTM as a **modular, sugarcane-aware canopy reflectance model and retrieval framework**, not as a new radiative-transfer solver written from scratch.

The near-term scientific question should be:

> Under which canopy, background and observation conditions does representing sugarcane row structure and lower-canopy/background components improve the simulation and retrieval of leaf water equivalent thickness (EWT) from Sentinel-2 reflectance, relative to a carefully matched generic PROSAIL baseline?

Keep three targets distinct:

- **Leaf EWT / PROSPECT Cw:** water mass per unit leaf area, represented in the current code as cm (equivalent water depth; numerically compatible with g cm⁻² for water density near 1 g cm⁻³).
- **Canopy water content (CWC):** water per unit ground area; requires leaf EWT and a defensible leaf-area/compartment definition.
- **Leaf-sheath moisture (LSM):** wet-basis mass fraction, (100(FW-DW)/FW). It is not EWT and cannot be substituted for it without paired measurements and a validated physiological relationship.

Do not claim that Sentinel-2 directly measures leaf EWT. Its bands sample broad spectral regions; the inversion is indirect and confounded by canopy structure, pigment, soil, trash and weeds.

## 2. Baseline architecture (as implemented)

| Layer | Current implementation | Development responsibility |
|---|---|---|
| Leaf optics | `src/model/prospect.ts`, spectral coefficients in `src/data/prospectSpectra.ts` | Preserve reference equivalence; clarify model variant and parameter semantics |
| Canopy RT | `src/model/sail.ts`, `src/model/lidf.ts` | Keep FourSAIL kernel independently tested |
| Sugarcane structure | `src/model/sugarcaneRTM.ts`, `src/model/background.ts`, `src/model/growthStages.ts` | Validate each extension separately; avoid treating first-order approximations as 3-D RT |
| Sensor operator | `src/model/sentinel2.ts`, `src/data/sentinel2Srf.ts` | Preserve official SRF provenance, platform and processing metadata |
| Inversion | `src/model/inversion.ts`, `src/model/parameterCatalog.ts` | Add robust validation, identifiability and calibrated uncertainty |
| Experiments | `src/experiments/`, `tools/run_campaign.ts` | Reproducible, versioned experiments and machine-readable outputs |
| UI | `src/pages/`, `src/components/` | UI must expose assumptions and uncertainty, not just point estimates |

The current leaf implementation is PROSPECT-D. Its code comments describe a PROSPECT-PRO-style independent Cw/Cm parameterization, but this does **not** make it a complete PROSPECT-PRO implementation. Do not use the PROSPECT-PRO name unless all required constituents, absorption coefficients and equations are implemented and independently validated.

## 3. Priority order

### P0 — Make the current model reproducible and safe

**Goal:** anyone can install, test, build and reproduce the published synthetic campaign from a clean checkout.

Tasks:

1. Remove machine-specific absolute paths from `tools/generate_data.py` and `tools/run_campaign.ts`. Use paths relative to the script/repository and CLI/environment overrides such as `--out`, `--srf-xlsx` and `SUGARCANE_RTM_RESULTS`.
2. Add scripts to `package.json`: `typecheck`, `test`, `test:physics`, `test:reference`, `experiment:campaign`, and `build`. Use a real test runner (Vitest is suitable for this Vite/TypeScript project) or a documented Node test harness.
3. Add CI for clean install, typecheck, unit tests, reference fixtures, physics invariants and production build. Keep the synthetic campaign as a separate bounded job.
4. Validate all public model inputs: finite values, physical parameter domains, array lengths, positive noise standard deviations, valid band names, LUT dimensions and non-empty LUTs. Fail loudly rather than silently replacing missing reflectances with zero.
5. Make all random seeds, model version, SRF version, parameter ranges, noise model and sample count part of each experiment manifest.
6. Make campaign outputs deterministic and write them to a user-selected path; do not overwrite committed reference results implicitly.
7. Add a license/provenance inventory for source code, reference spectra, soil spectra, ESA SRFs and generated fixtures. Check redistribution terms for every bundled asset; distinguish model-code license from data licenses.

**Acceptance gate P0**
- Clean install and production build succeed in CI.
- All tests pass from a fresh checkout without a developer-specific path.
- Re-running a fixed-seed campaign produces identical numerical results (within explicitly documented floating-point tolerance).
- Every bundled dataset has source, version, units, transformations and license/redistribution status.

### P1 — Establish a trustworthy model verification suite

**Goal:** verify equations, numerical behaviour and module interfaces before adding complexity.

Tasks:

1. Keep PROSPECT-D and FourSAIL reference tests separate from sugarcane extensions. Record reference package version, commit/release, parameter vectors, wavelength grid and maximum/RMSE tolerances.
2. Add edge and boundary tests: LAI=0; very low/high LAI; zero/non-zero background; nadir and oblique views; solar/view zenith limits; zero water/pigment; extreme but valid soil brightness/moisture; direct-only and diffuse-only illumination.
3. Add property-based/randomized tests for finite outputs, energy conservation, reflectance bounds, monotonicity only where physically justified, and symmetry/reciprocity where the formulation requires it.
4. Test the sensor convolution independently: wavelength-grid alignment, SRF normalization, missing/duplicate wavelengths, band aliases, S2A/S2B/S2C SRF selection and reflectance scale.
5. Add cross-module tests to verify that turning off rows, weeds or understory returns the documented baseline, and that toggles do not unintentionally alter unrelated modules.
6. Create golden fixtures from an independent implementation for the generic PROSAIL configuration and compare the same geometry and background conventions.

**Acceptance gate P1**
- Reference and physical tests pass in CI.
- Each extension has an isolated on/off test.
- No silent NaN, Infinity, negative reflectance or invalid physical state can pass unnoticed.

### P2 — Improve scientific fairness of the generic-vs-sugarcane comparison

**Goal:** determine whether improvements are due to sugarcane physics rather than extra information or an easier inverse problem.

The existing E4 comparison is promising but synthetic and controlled. Strengthen it:

1. Use identical observation vectors, noise realizations, free parameters, priors, LUT size, optimizer, stopping criteria and computational budget for all model arms.
2. Explicitly label information available to each arm. If the sugarcane arm is given measured MFIA, row spacing, row azimuth or weed state, the baseline must either receive the same ancillary information where relevant or the result must be described as the value of those ancillary measurements plus model structure—not structure alone.
3. Use a factorial ablation design:
   - generic homogeneous PROSAIL;
   - sugarcane LIDF only;
   - LIDF + row geometry;
   - LIDF + row + trash/stalk background;
   - LIDF + row + weeds;
   - full proposed model.
4. Evaluate multiple phenological stages, LAI regimes, soil types, row spacings, row azimuths, sun/view geometries, weed cover and trash fractions.
5. Include both matched-model inversion and **cross-model inversion**. Generate synthetic observations with a higher-fidelity or independent forward model, then invert with each candidate. This reduces inverse-crime risk.
6. Report parameter bias, RMSE, MAE, (R^2), spectral residuals by band, interval coverage/width, runtime and failure rate. Use paired bootstrap confidence intervals across scenes.
7. Include an error decomposition for structural mismatch, sensor noise, SRF mismatch and parameter uncertainty.

**Acceptance gate P2**
- Improvement persists across multiple stages and geometries, not just selected examples.
- Ablations identify which component causes the gain.
- Cross-model experiments do not collapse the reported advantage.
- Claims are limited to the tested synthetic domain.

### P3 — EWT identifiability and uncertainty for Sentinel-2

**Goal:** determine whether EWT is estimable from the available bands under realistic nuisance variability.

The existing E7/E8 results indicate that Cw competes with other variables. The six-free-parameter synthetic test had materially weaker EWT skill than the constrained four-free-parameter test. This is evidence of confounding, not a reason to fix nuisance variables without justification.

Tasks:

1. Perform global sensitivity analysis (e.g. Morris screening followed by Sobol indices where computationally feasible) over the documented parameter priors.
2. Compute local Jacobians, parameter correlation matrices, singular values/condition numbers and profile-likelihood curves for Cw.
3. Repeat identifiability tests with realistic band-specific uncertainty, correlated atmospheric/residual errors and alternative surface-reflectance quality masks.
4. Compare retrieval configurations:
   - S2 visible + NIR + red-edge + SWIR;
   - SWIR-only and selected-band subsets;
   - S2 plus temporal priors;
   - S2 plus independent LAI/phenology/soil ancillary constraints.
5. Do not free every parameter at once. Select free parameters based on sensitivity and external observability. Fix or regularize parameters only using documented independent priors; report the prior source and its influence.
6. Evaluate uncertainty calibration on a large independent test set (at least 500–1,000 scenes for initial simulation diagnostics, with held-out parameter combinations and seeds). Report nominal 50/80/90/95% coverage, interval width, bias and ESS.
7. Compare posterior approximations: current weighted-LUT posterior, profile likelihood, bootstrap and (if justified) a more formal Bayesian sampler. Check for particle degeneracy and multimodality.
8. Treat low ESS and broad intervals as diagnostic outcomes, not merely numerical inconveniences.

**Acceptance gate P3**
- EWT uncertainty has approximately nominal coverage on independent simulated test cases.
- Results are stable to plausible nuisance-parameter priors and noise assumptions, or sensitivity is explicitly reported.
- If Cw is not identifiable from S2 alone for a parameter regime, the product must say so and return a broad/flagged estimate rather than false precision.

### P4 — Independent leaf-level validation

**Goal:** validate leaf optical retrieval without claiming sugarcane-canopy validation.

Acquire public paired leaf spectra and EWT/LMA/chlorophyll data where available. Candidate resources to investigate include LOTUS, ANGERS, LOPEX, GSV-L and recent open hyperspectral EWT datasets. Verify the actual downloadable files, sample counts, units, species, instruments, spectral range, leaf side, measurement protocol and license before using any dataset.

Protocol:

1. Keep raw spectra and metadata immutable; record all filtering and resampling.
2. Harmonize reflectance/transmittance, wavelength grid, spectral resolution and measurement geometry.
3. Derive or verify EWT from measured water mass and leaf area only when the dataset provides the necessary paired measurements.
4. Split by species and/or campaign, not randomly by nearly duplicate spectra. Hold out entire species/campaigns for transfer tests.
5. Fit or constrain PROSPECT parameters using a calibration subset; evaluate on a genuinely held-out subset.
6. Compare simulated and measured leaf reflectance **and transmittance** when both are available. Report spectral RMSE, bias by wavelength and trait retrieval metrics.
7. Keep this track separate from sugarcane-specific canopy validation.

**Acceptance gate P4**
- At least one genuinely independent paired spectral–EWT dataset is validated end-to-end.
- Units and sample support are verified.
- Generalization limits across species and instruments are reported.

### P5 — Sugarcane-specific structural validation

**Goal:** validate the model components that make it sugarcane-aware.

Find or measure, by growth stage and cultivar where possible:

- row spacing and row width;
- row azimuth and planting geometry;
- canopy height and cover fraction;
- leaf angle distribution / MFIA and its within-field variability;
- vertical LAI distribution and leaf area by canopy layer;
- stalk/trash fraction and optical properties;
- weed cover, height and species composition;
- soil reflectance and moisture;
- sun/view geometry and acquisition date.

Prioritize peer-reviewed published measurements and open datasets. A literature-derived range is a prior, not a validation dataset. If only published summary statistics are available, use them as plausibility constraints and state that they do not validate point-level predictions.

For row geometry, compare against an independent row-resolving RTM or field measurements. Do not call a two-dimensional shading/fraction approximation a 3-D canopy model.

**Acceptance gate P5**
- Each sugarcane-specific module has an external measurement or independent-model comparison.
- Parameter uncertainty and within-field variability are represented.
- The model's domain of validity (stage, cultivar, row geometry, view geometry) is explicit.

### P6 — Sentinel-2 observation and local validation

**Goal:** connect the physical model to actual Sentinel-2 L2A and independent Khuzestan observations.

1. Use Sentinel-2 L2A surface reflectance for the primary comparison. Preserve product ID, processing baseline, tile, sensing time, S2A/S2B/S2C platform, scene classification, cloud/shadow/snow flags and quality masks.
2. Convolve simulated spectra with the platform-appropriate official SRFs. Document whether the input is reflectance fraction (0–1) or scaled integer (e.g. 0–10,000); never mix scales.
3. Match spatial support: field/plot samples must be buffered and aggregated consistently with the sensor point-spread function, pixel size and geolocation uncertainty. Avoid comparing a leaf sample to a mixed 10/20 m pixel as if they were identical observations.
4. Apply atmospheric/adjacency/cloud/shadow screening and test sensitivity to mask choices. Do not use TOA observations as if they were surface reflectance.
5. Request the Amir Kabir/Hajeb et al. (2023) ESU data if access is possible. Their LSM target is sheath wet-basis moisture; it is **not** leaf EWT. Use it for an LSM track only, unless paired leaf area and water-mass measurements support a separate EWT derivation.
6. For direct EWT validation, collect fresh leaf samples with:
   - sample/field ID, cultivar, ratoon, stage and date/time;
   - leaf rank and sampled canopy position;
   - fresh mass, leaf area, dry mass and drying protocol;
   - replicate count and instrument/protocol metadata;
   - paired Sentinel-2 acquisition and geolocation.
7. Compute EWT with a documented mass/area convention. Keep leaf-level EWT and canopy water content separate.
8. Split evaluation by field and/or date. Avoid random pixel splits that leak spatially or temporally correlated observations. Report an external holdout not used for calibration.

**Acceptance gate P6**
- At least one independent field campaign is paired to Sentinel-2.
- EWT and/or LSM labels are physically measured and correctly defined.
- Spatial/temporal leakage is prevented.
- Performance is reported against simple baselines and with uncertainty.

## 4. Recommended experimental matrix

| Experiment | Question | Minimum design | Status |
|---|---|---|---|
| V1 | Is the numerical core correct? | Independent reference fixtures + physical invariants | Existing; maintain |
| V2 | Which sugarcane module adds value? | Factorial ablations, paired scenes | Needs strengthening |
| V3 | Is EWT identifiable from S2? | Sensitivity, profiles, independent 500–1,000 case test | Needs strengthening |
| V4 | Does leaf model transfer to real spectra? | Held-out public paired leaf spectra/EWT | Not started |
| V5 | Are row/trash/weed structures realistic? | Independent measurements or higher-fidelity RTM | Not started |
| V6 | Does it work on real sugarcane fields? | Paired S2 L2A and independent local samples | Not started |

## 5. Engineering conventions

- Keep the pure forward model deterministic and side-effect free. Keep UI, file I/O and experiment orchestration outside the physical kernels.
- Use SI or explicitly documented remote-sensing units at module boundaries. Include units in names/types where ambiguity is likely.
- Use typed parameter objects and runtime validation. Do not silently clamp invalid scientific inputs unless the clamp is part of the published physical formulation.
- Keep parameter priors and literature citations in `parameterCatalog.ts`; every range must include the exact source and interpretation.
- Keep reference fixtures immutable and regenerate them only with a documented reference version and a deliberate review.
- Store experiment manifests with: Git commit, model version, seed, parameter priors, sample count, sensor/SRF, noise model, code version, runtime and output checksum.
- Do not commit large transient LUTs or duplicated outputs. Commit compact fixtures, manifests and summarized metrics; store large reproducible artifacts externally.
- Separate `synthetic_validation`, `leaf_external_validation`, `canopy_external_validation` and `field_validation` in both code and reporting.
- Use explicit status labels in the UI: **synthetic**, **externally validated at leaf scale**, **externally validated at canopy scale**, or **field validated**.

## 6. Immediate implementation backlog

Recommended next engineering batch, in order:

1. **Portability:** refactor `tools/generate_data.py` and `tools/run_campaign.ts` to remove absolute paths; add CLI output paths and clear dependency checks.
2. **Test infrastructure:** add Vitest (or an equivalent runner), test scripts, strict typecheck and CI workflow.
3. **Input validation:** add domain/shape/finite-value checks to PROSPECT, FourSAIL, Sentinel-2 convolution and LUT inversion; add negative tests.
4. **Campaign reproducibility:** emit a JSON manifest and deterministic result summary; make campaign output path configurable.
5. **Scientific ablation:** implement one-factor-at-a-time and factorial toggles for LIDF, row, trash/stalk and weeds, with identical data and inversion budgets.
6. **Independent inversion tests:** build held-out cross-model test cases and report calibrated interval coverage.
7. **Dataset acquisition:** create a dataset audit table before downloading or integrating public spectral datasets.

Do not begin a large 3-D solver, deep-learning surrogate or unrestricted multi-parameter inversion until P0–P3 show a specific unmet need. The CPU-first model should remain tractable on an ordinary laptop.

## 7. Definition of done for the next milestone

The next milestone is **M1: Reproducible and scientifically guarded prototype**. It is complete only when:

- clean install, typecheck, tests and build pass;
- no machine-specific absolute paths remain in executable tooling;
- input validation and failure modes are tested;
- fixed-seed campaign is reproducible and accompanied by a manifest;
- ablation comparisons use matched information and budgets;
- an independent cross-model synthetic evaluation is reported;
- EWT uncertainty coverage and identifiability are evaluated on a held-out test set;
- documentation distinguishes synthetic evidence from external/field validation.

**M1 does not mean field validated.** Field validation remains a later milestone requiring independent measurements.
