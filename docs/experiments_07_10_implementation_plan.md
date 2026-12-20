# Experiments 07–10 — Implementation and Validation Plan

**Status:** design approved for implementation; no code or new experiment has been executed by this document.  
**Parent evidence:** Experiment 06, commit `adb6d6e8da727caac98b4a5efbcac9f4e0762faa`; frozen candidate and paired robustness artifacts are described in `experiments/06_water_index_discovery/FINDING.md` and `outputs/robustness_paired_20261220/REPRODUCIBILITY.md`.  
**Primary target:** green-leaf canopy water content (CWC, kg m⁻² ground), derived as (10\,C_w\,LAI) under the pinned PROSAIL convention. Leaf EWT/Cw (g cm⁻²) remains a distinct target. The current candidate excludes stem/sheath water and is a 17-term sparse empirical retrieval equation, not a universal physical index.

## 1. Research sequence and evidence gates

| Experiment | Question | Evidence level | Main deliverable | Gate |
|---|---|---|---|---|
| 07 — Stability | Does the frozen discovery procedure produce a stable equation and stable predictions? | Synthetic PROSAIL | Stability report and candidate ensemble | No claim of robust discovery unless term/coefficient and prediction stability pass |
| 08 — Applicability domain | Can we identify when the candidate is interpolating, extrapolating or unsafe, and abstain? | Synthetic challenge sets, then frozen transfer checks | Applicability detector, coverage–risk curves, domain maps | No unrestricted real-scene map without a valid/abstain mask |
| 09 — Real Sentinel-2 | Does the frozen candidate produce technically valid, physically plausible and temporally coherent outputs on real BOA imagery? | Real satellite observations, **no ground truth** | QA-controlled maps and time-series diagnostics | Supports transfer/plausibility only; not accuracy validation |
| 10 — Independent field validation | Does the frozen retrieval agree with independently measured, definition-compatible CWC/EWT? | Independent field observations | Held-out field validation report | Only this stage can support an absolute accuracy claim for the sampled population/domain |

Do not merge these evidence levels. Experiment 09 is not a substitute for Experiment 10. A successful synthetic test does not validate real imagery; plausible real maps do not validate absolute CWC.

## 2. Shared scientific contract

1. **Target identity:** leaf EWT/Cw, green-leaf canopy CWC, physiological RWC, total vegetation water and water potential are different quantities. Do not relabel or interchange them.
2. **Unit contract:** (EWT[g\,cm^{-2}] = C_w[cm]) under water density 1 g cm⁻³. (CWC[kg\,m^{-2}] = 10\,C_w[cm]\,LAI), for one-sided green LAI and leaf water only. Preserve units in every CSV, raster metadata, plot and report.
3. **Frozen model:** use the exact 17-term candidate from `experiments/06_water_index_discovery/outputs/main_s2a_20261219/symbolic_candidate.json` and the frozen NDMI calibration from the same run. Record SHA-256 hashes. Do not silently refit, recalibrate or alter coefficients in Experiments 08–10.
4. **Fair baselines:** compare on identical valid samples, pixels, dates and spatial supports. NDMI is B8A/B11. MSI is its monotonic inverse and is not an independent baseline. NDWI(B12) is distinct. Record baseline calibration provenance.
5. **Leakage control:** all preprocessing, scaling, feature selection, applicability thresholds and hyperparameters are learned from training/validation data only. Keep the final test locked until the protocol is frozen.
6. **Independent units:** synthetic observations must be independent parameter draws, not noisy copies split across partitions. Real imagery is spatially autocorrelated; never treat millions of pixels as millions of independent field samples.
7. **Reproducibility:** mandatory `micromamba geo`, Python 3.11.18-compatible code, CPU-first. Record git SHA, dependency versions, command, seeds, runtime, peak RSS, hashes, exclusions and warnings. Outputs go to new gitignored directories; never overwrite existing runs.
8. **Negative results:** failed fits, invalid predictions, boundary hits, abstentions, negative controls and unsupported scenarios remain in the report.

## 3. Experiment 07 — Seed, model-selection and prior stability

### 3.1 Research question and hypotheses

**RQ:** Is the 17-term candidate a stable consequence of the discovery procedure, or is its performance dependent on a particular random design and PROSAIL parameter prior?

- H1 (performance stability): candidate-vs-NDMI paired performance advantage persists across independent training designs.
- H2 (structural stability): the same terms recur with consistent coefficient signs and broadly similar standardized magnitudes.
- H3 (prediction stability): separately trained candidates make similar predictions on a common independent reference design.
- H4 (prior robustness): conclusions are not an artifact of one arbitrary independent-uniform parameter design.

These are separate hypotheses. Stable metrics do not imply a stable equation; stable terms do not imply unbiased CWC retrieval.

### 3.2 Design — three complementary panels

**Panel A — repeated training, fixed validation and locked test**

- Generate one immutable validation design and one immutable locked-test design using independent design seeds, disjoint from all training samples.
- Train/select the symbolic model on at least 20 independent training seeds; use the same fixed validation set for alpha/model selection and the same locked test for final comparison.
- Candidate selection may use training and validation only. Evaluate each selected candidate on the common locked test only after all settings are frozen.
- This panel isolates training-sample / optimizer / model-selection variability conditional on one test population.

**Panel B — repeated independent full designs**

- Run at least 20 independent train/validation/test design triplets, each generated from independent parameter draws and seeds. No latent parameter vector or noisy variant may cross partitions.
- For each replicate, select alpha on its own validation set and evaluate once on its own locked test.
- Compare the distribution of performance and selected equations across replicate designs. This panel estimates design-population variability, not merely optimizer randomness.
- Report all seeds and failed/non-converged fits; do not silently drop difficult replicates.

**Panel C — parameter-prior sensitivity**

- Retain the current broad independent-uniform LHS design as the reference controlled domain.
- Add scientifically defensible alternative prior scenarios only after documenting the source/rationale for each bound and dependence. Separate evidence-backed crop priors from deliberately synthetic stress priors.
- At minimum test: (i) independent Cw–LAI; (ii) weak/moderate positive rank dependence as explicit stress scenarios; (iii) plausible alternative LAI and Cw support limits; and (iv) a dense-canopy stress scenario. Do not call these sugarcane priors unless supported by published or measured local distributions.
- If no defensible empirical prior is available, label the alternatives as sensitivity scenarios, not probability distributions of real crops. Do not invent a single “best” prior.
- Re-run the discovery procedure per prior scenario with independent designs. Do not use the locked test to choose a preferred prior.

### 3.3 Required diagnostics

**Equation/selection stability**
- Term inclusion frequency across replicates, with denominator and convergence count.
- Per-term coefficient sign frequency, median, IQR and percentile interval; distinguish standardized coefficients from original-unit effects.
- Active-term count distribution and expression-complexity distribution.
- Pairwise feature correlation / condition diagnostics for recurrent terms; identify interchangeable terms caused by collinearity.
- Intercept and alpha distributions; convergence warnings and optimization gaps.

**Prediction stability**
- Predictions from each replicate candidate on one common, independently generated reference grid.
- Pairwise prediction correlation, RMSE disagreement, rank agreement and prediction spread by CWC quantile, LAI stratum and nuisance stratum.
- Do not use a model's own training samples as the common reference grid.

**Performance stability**
- MAE, RMSE, bias, R² and Spearman for candidate and frozen NDMI on the same samples.
- Paired bootstrap CIs for ΔRMSE and ΔMAE (candidate minus NDMI; negative favours candidate).
- Summaries across replicate runs: median, IQR and 2.5–97.5% empirical interval. Distinguish variability across design seeds from within-run bootstrap uncertainty.
- Report candidate-vs-NDMI win frequency and the frequency with which the CI excludes zero. Do not claim universal superiority based on the proportion of runs alone.

### 3.4 Pre-registered decision rules

- **Stable performance:** candidate has lower median RMSE than NDMI across independent designs, and the paired advantage is not driven by one or two seeds; report the full distribution and uncertainty.
- **Stable expression:** report term inclusion frequency and coefficient sign consistency. Do not set an arbitrary pass threshold after seeing results; pre-register a threshold in the implementation config before the main run. Recommended interpretation: a term is “core” only if inclusion and sign consistency both meet the pre-registered threshold.
- **Unstable expression but stable predictions:** retain the method only as a prediction procedure; do not market the exact symbolic equation as a uniquely discovered index.
- **Prior-sensitive performance:** explicitly restrict claims to the tested prior/domain; if plausible alternative priors reverse the ranking, the current result is not robust.
- If the candidate fails, preserve the failure and compare simpler baselines; do not retune against the locked test.

### 3.5 Outputs and acceptance

Create `experiments/07_stability/` with:
- `README.md`, `FINDING.md` (initial status: Pending execution), `src/`, `tests/`, configuration/protocol file and gitignored `outputs/`.
- `replicate_metrics.csv`, `term_inclusion.csv`, `coefficient_stability.csv`, `prediction_agreement.csv`, `prior_scenario_metrics.csv`, `summary.json`, diagnostic plots and `REPRODUCIBILITY.md`.
- Tests for seed determinism, split disjointness, no leakage, coefficient extraction, term-frequency accounting, paired bootstrap and output immutability.
- Pilot first (e.g. 3 replicates per panel) to estimate CPU time/RAM. Scale to the pre-registered replicate count only after profiling. Pilot metrics are not confirmatory.

**Ready-for-run condition:** the frozen candidate and baseline files exist and hashes match; design seeds and prior scenarios are committed; tests pass; pilot runtime/memory are recorded; no test sample participates in model selection.

## 4. Experiment 08 — Extrapolation and applicability domain

### 4.1 Research question

Can the pipeline distinguish reliable interpolation from unsupported input, and prevent the candidate from emitting apparently precise CWC values outside the domain represented by the training design?

### 4.2 Challenge-set construction

Build independent challenge sets with known latent PROSAIL parameters and known CWC labels. Keep them separate from training and validation:
- **In-domain interpolation:** independent draws inside the frozen training support.
- **Near-boundary:** samples close to one or more parameter support boundaries.
- **Single-parameter extrapolation:** Cw, LAI, Cab, Cm, N, leaf-angle, soil brightness/moisture and geometry outside training support, one factor at a time.
- **Joint extrapolation:** combinations of multiple shifted nuisance parameters, including dense canopy / high LAI and Cw–LAI dependence.
- **Spectral perturbation:** plausible reflectance noise, band bias, missing/contaminated bands and invalid reflectance values. Keep physical parameter shift separate from sensor/processing corruption.
- **Structural mismatch:** alternative canopy/soil assumptions or a second forward-model configuration only where its provenance and parameter mapping are defensible. Label synthetic mismatch as such.

Do not extrapolate every parameter to arbitrary extremes. Document why each range is physically meaningful or explicitly mark it as a numerical stress test.

### 4.3 Applicability detector

Implement and compare at least two complementary detector families:

1. **Latent-parameter domain (synthetic oracle):** normalized distance to training support, per-parameter boundary flags and multivariate distance. This is diagnostic only; latent Cw/LAI are unknown for real satellite pixels.
2. **Spectral-domain detector (deployable):** distance or density diagnostics in the frozen model's input feature space, using training-only scaling. Candidate options include robust standardized distance / robust covariance and k-nearest-neighbour distance. Compare them on the independent synthetic challenge sets; avoid a high-dimensional detector that is unstable under collinearity.
3. Optional model-disagreement detector: only if Experiment 07 produces a defensible ensemble of independently trained candidates; calibrate disagreement thresholds on validation data only.

A detector must not use the target CWC label at inference. Save its scaler, feature schema, threshold, training-domain hash and version with the candidate. Missing bands, invalid reflectance, impossible feature values and failed preprocessing are hard-invalid conditions, not merely “low confidence”.

### 4.4 Selective prediction and calibration

- Calibrate in-domain / out-of-domain thresholds on a dedicated validation set, then freeze them before the challenge test.
- Plot coverage–risk curves: fraction retained vs RMSE/MAE/bias among retained samples. Report risk at predeclared coverage levels and coverage at predeclared risk limits.
- Report AUROC/AUPRC or balanced accuracy for in-domain vs extrapolation detection, but do not use classification metrics as a substitute for CWC error.
- Report false acceptance (OOD accepted) and false rejection (in-domain abstained) separately.
- Evaluate calibration of any uncertainty interval separately from applicability detection; a domain score is not a prediction interval.
- At inference, emit CWC only where the hard QA checks pass and the frozen applicability rule accepts the pixel. Else emit nodata/abstain plus a reason code. Never clamp unsupported values silently to a plausible range.

### 4.5 Outputs and decision gate

Create `experiments/08_applicability_domain/` with a versioned `FINDING.md`, source, tests and config. Outputs:
- challenge-set manifest and hashes;
- per-sample domain scores, known OOD labels and candidate predictions;
- detector comparison and threshold provenance;
- coverage–risk curves and false-accept / false-reject table;
- per-parameter and joint extrapolation diagnostics;
- frozen deployable detector bundle and `REPRODUCIBILITY.md`.

**Gate to Experiment 09:** no silent extrapolation; all out-of-domain and invalid pixels can be flagged; the detector has a measured false-accept/coverage trade-off on independent synthetic challenges. If no detector performs adequately, Experiment 09 may run only as an explicitly exploratory diagnostic with the entire map marked unvalidated and no automated “valid CWC” claim.

## 5. Experiment 09 — Real Sentinel-2 BOA transfer and plausibility

### 5.1 Research question and limits

Test whether the frozen candidate and applicability detector can be applied consistently to real Sentinel-2 L2A BOA observations. This stage evaluates data engineering, observation-domain transfer, spatial/temporal plausibility and failure behaviour. **There are no ground-truth CWC labels in this experiment unless independent field measurements are separately acquired.** No accuracy, crop-specific calibration or physiological stress claim is allowed.

### 5.2 Input data and provenance

- Prefer official Sentinel-2 MSI L2A BOA products with traceable product IDs, processing baseline, sensing time, tile, orbit, platform (S2A/B/C), CRS, quantification value and per-band offsets.
- Required bands: B2, B3, B4, B5, B6, B7, B8, B8A, B11 and B12. Preserve the candidate's exact expected order and units. Do not assume all bands share one native resolution.
- Use B11/B12 at native 20 m as the analysis grid; resample 10 m bands once using a documented method. Do not create fictitious 10 m SWIR detail. Record resampling kernel and grid alignment.
- Apply product-specific BOA scaling and offsets exactly once from metadata. Validate reflectance range and retain negative BOA values only where the processing convention permits them; do not blindly clip all reflectances into [0,1].
- Use official scene classification/cloud probability and cloud/shadow/snow/cirrus masks where available. Add conservative cloud-edge/shadow buffering; record the exact mask recipe and valid-pixel fractions.
- Use actual platform-specific SRF provenance for S2A/S2B/S2C. If the candidate was discovered with S2A, do not assume the same coefficients are sensor-invariant; Experiment 06's S2B/C synthetic SRF test is not real-sensor validation.
- Viewing geometry: use product metadata (mean/per-band or pixel-level angles as available), record the source and spatial/temporal aggregation. If reliable angles are unavailable, label nominal geometry as a limitation and do not claim geometry-corrected retrieval.
- Keep raw products outside Git. Store product identifiers, source URLs/provider, checksums, acquisition metadata and preprocessing manifest in the run output.

### 5.3 Study design

- Begin with one small, well-screened scene and a separate small time series over the same AOI. Do not download large archives until a local-data inventory and a small pilot are reviewed.
- If KSC sugarcane imagery is available locally, use it as an exploratory case study; otherwise do not assume its presence. Select dates across phenological phases and include multiple farms/fields where data coverage permits.
- Freeze candidate coefficients, baseline calibration, detector, preprocessing and all QA thresholds before inspecting the final time-series patterns.
- Summarize at 20 m pixel level and at field/farm level. For field summaries, require adequate valid-pixel coverage and record the denominator. Bootstrap or summarize by field/date, not by treating adjacent pixels as independent.
- Include negative controls: bare soil, non-crop, post-harvest / sparse canopy and cloud/shadow edges. Use controls to test failure behaviour, not to “correct” the model after seeing the output.
- Compare trajectories with NDMI, NDVI and available independent phenology/LAI/weather context. These are consistency checks, not water-content truth.
- Hold out farms and years for descriptive transfer checks where sufficient scenes exist. Since there are no CWC labels, describe these as spatial/temporal transfer diagnostics, not predictive validation.

### 5.4 Required QA and diagnostics

- Band identity/order, scale/offset, nodata, saturation, CRS, affine transform, pixel size, resampling, alignment and mask consistency.
- Platform/SRF and observation geometry provenance.
- Input feature distributions vs Experiment 06 training distribution; spectral applicability scores and accepted/abstained proportions.
- Candidate output range, negative/implausible values, spatial seams, edge artefacts and sensitivity to mask/geometry choices.
- Maps: exploratory CWC estimate, applicability score, accepted/abstained mask, reason codes, NDMI and QA masks.
- Time series: scene-level valid fraction, farm/field median and spread, observation count, platform and processing baseline; no interpolation across long gaps without explicit method.
- Negative-control response and comparisons with independent contextual covariates.
- Run at least one reproducibility check on a second scene / date and compare stable pixels; record differences and failure rates.

### 5.5 Outputs and decision gate

Create `experiments/09_real_sentinel2/` with `FINDING.md`, data manifest, preprocessing report, frozen config, scripts, tests and gitignored outputs. Include GeoTIFFs with explicit units/nodata/CRS, QA layers, quicklooks, scene-level and field-level CSVs, time-series plots and `REPRODUCIBILITY.md`.

**Gate to Experiment 10:** the pipeline is technically reproducible, input preprocessing is audited, invalid/OOD pixels are masked, and limitations are documented. Passing this gate still does not establish absolute CWC accuracy.

## 6. Experiment 10 — Independent field validation

### 6.1 Research question

Does the frozen Sentinel-2 retrieval agree with independent, compatible ground measurements of leaf EWT and green-leaf canopy CWC at matching spatial and temporal support?

### 6.2 Required reference measurements

**Minimum for leaf EWT:**
- Fresh mass and dry mass of sampled green leaves, measured with documented balance precision and drying protocol.
- Leaf area measured with a calibrated area meter or validated method.
- (EWT=(FW-DW)/A_{leaf}), reported in g cm⁻² with the exact area convention and sample aggregation.
- Replicate leaves per plot/field and explicit treatment of plant/leaf position and canopy strata.

**Minimum for green-leaf canopy CWC:**
- Independent one-sided green LAI at the plot/field support and date, with instrument/method, calibration, clumping/row-structure assumptions and uncertainty documented.
- Compatible EWT and LAI samples from the same plot and date; compute (CWC=10\,EWT\,LAI) kg m⁻².
- This reference estimates leaf-water CWC only. If the intended target includes stalk/sheath water, a different field protocol and target definition are required; do not compare that target to the present candidate.

**Spatial/temporal matching:**
- Georeferenced plot polygons or precise plot centres, coordinate reference system, GPS accuracy, plot dimensions and field boundary.
- Measurement timestamp and satellite acquisition timestamp; same-day measurement is preferred. Any allowed time window must be pre-registered and justified by crop/water dynamics.
- Plot must be large and homogeneous enough for the 20 m Sentinel-2 support; quantify mixed pixels, boundary buffers and valid satellite-pixel count.
- Record cultivar/crop, growth stage, management/irrigation/rainfall context, canopy closure, lodging, weeds, soil exposure and recent disturbance where available.

**Measurement uncertainty and provenance:**
- Instrument calibration, operator, replicate count, fresh/dry weighing precision, leaf-area precision, drying temperature/duration and missing-data reasons.
- Keep raw field records immutable and outside public Git unless explicitly consented and anonymized. Version the data dictionary and processing script.

### 6.3 Validation design and leakage prevention

- Freeze candidate, NDMI baseline, preprocessing, applicability detector and thresholds before field labels are opened.
- Use a prospective or genuinely independent dataset. If any field data are used for calibration, reserve separate farms/fields/years for final validation.
- Split by farm/field (and preferably year), never by individual leaves or pixels from the same plot across train/test.
- Prefer leave-one-farm-out or grouped holdout when enough independent farms exist. With few farms, report the limitation and use farm-cluster bootstrap; do not claim broad generalization.
- No post-hoc coefficient fitting on the final validation set. If recalibration is scientifically necessary, create a separately named calibration model and preserve a sealed final test.
- Sample-size planning should be based on a pilot estimate of between-field variance and a predeclared desired CI width / detectable error difference. Do not invent a convenient sample count and call it statistically powered.

### 6.4 Statistical analysis

- Primary metrics: RMSE, MAE, bias and R² in physical units; report Spearman as secondary. Include confidence intervals.
- Compare candidate vs NDMI on identical matched plots with paired errors and paired bootstrap.
- Bootstrap at the independent field/farm cluster level (not pixels or leaves as independent observations).
- Report performance by CWC quantile, LAI stratum, phenological stage, farm/year, platform, viewing geometry and applicability score when sample size permits.
- Report measurement uncertainty and satellite/reference support mismatch; include uncertainty propagation from EWT and LAI to CWC.
- Report coverage and error after applicability abstention, plus performance on rejected observations where reference labels exist.
- Include calibration plots and residual diagnostics; inspect heteroscedasticity, systematic bias and influential fields. Do not rely on R² alone.
- If sample size is insufficient, report estimates with wide intervals and call the result preliminary / underpowered.

### 6.5 Outputs and claim rules

Create `experiments/10_field_validation/` with protocol, data dictionary, anonymized manifest, scripts, tests and a versioned `FINDING.md`. Raw field data stay outside Git. Report paired field-level results, cluster-bootstrap CIs, measurement uncertainty, exclusions and complete provenance.

Only if the independent held-out field results are adequate may the thesis state a quantitative accuracy claim, and then only for the sampled crop, sensor, season, geography, canopy-water definition and applicability domain. Otherwise report the limits honestly and retain the candidate as exploratory.

## 7. Cross-experiment execution order and commands

Implementation order:
1. Implement Experiment 07 and its tests; run a small pilot only after tests pass.
2. Review Experiment 07 findings and freeze the selected candidate/version (or conclude that the equation is structurally unstable).
3. Implement Experiment 08 against that frozen candidate; validate the abstention detector on independent challenge sets.
4. Implement Experiment 09 as a separate real-data pipeline. First inventory existing local scenes; do not download data or overwrite Experiment 04/06 outputs.
5. Implement Experiment 10's protocol, data schema and analysis pipeline. It can be implemented before field data arrive, but cannot be executed or marked complete until compatible independent observations exist.

Suggested command patterns (the implementation agent must replace these with actual CLI options after designing the runners; do not claim these commands work before implementation):

```bash
micromamba run -n geo python -m pytest experiments/07_stability/tests -q
micromamba run -n geo python experiments/07_stability/src/experiment.py --config experiments/07_stability/config/default.yaml --out experiments/07_stability/outputs/pilot_<date>
```

Equivalent isolated test and runner paths should be used for Experiments 08, 09 and 10. Every run directory must be new and gitignored.

## 8. Definition of done for the implementation agent

- Read root `AGENTS.md`, Experiment 06 source, `FINDING.md`, `PHYSICS_AUDIT.md`, frozen candidate, baseline calibration and paired robustness reproducibility report before coding.
- Implement the protocols as separate, modular experiment packages; do not combine all four into one monolithic script.
- Add tests for scientific invariants, units, split leakage, deterministic seeds, frozen-model hashes, QA masks, abstention semantics, spatial matching and cluster bootstrap.
- Provide small CPU pilots and report measured runtime/RSS; do not launch large confirmatory runs without reviewing pilot performance.
- Do not download field datasets, invent field observations, generate bulk data into Git, or mark Experiments 09/10 executed without real inputs.
- Do not alter the Experiment 06 candidate, source, tests or immutable outputs to make later experiments pass. Any discovered defect must be documented and fixed in a separately traceable change.
- Update each experiment's README and Pending-execution `FINDING.md`, root `todo.md`, and this plan if implementation reveals a scientifically material design change.
- Keep the user's single-main-branch workflow: work on `main`, do not create side branches or PRs. Make one meaningful commit after implementation/tests/review; never force-push.
- Report what is implemented vs what is executed, exact test commands/results, unrun pilots, data blockers, output paths and next action.
