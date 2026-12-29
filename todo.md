# BioSpectra — TODO

> **Agent rule:** root `AGENTS.md` is mandatory. Prefer `micromamba geo`; if unavailable, create an isolated Python 3.11 environment and install the exact project/test dependencies rather than stopping. Record the environment and versions. Update this file at design, implementation, execution and result-review transitions. Every experiment must have a versioned `FINDING.md`. Never mark a run executed until it has actually completed.

## Immediate workstation actions — Experiments 03 and 05

### Experiment 03 — robustness benchmark

- [x] Pull branch `research/prepare-experiments-03-05` (or its merged commit) and verify `micromamba run -n geo python --version`; use no other Python environment.
  -> Merged at `619beb5` (PR #6, 2026-12-19); verified `micromamba run -n geo python` = Python `3.11.18` (`/home/mahdi/micromamba/envs/geo/bin/python`).
- [x] Review `experiments/03_robustness_benchmark/FINDING.md` and audit/fix scientific and performance issues before the main run.
  -> Full post-run scientific & CPU audit completed 2026-12-22 in `src/audit.py`, `tests/test_audit.py`, and `outputs/audit_20261222/` (untracked; do not commit). Pytest: **9 passed in 28 s**. See `FINDING.md` and §"2026-12-22" below.
- [x] Run focused tests:
  `micromamba run -n geo python -m pytest experiments/03_robustness_benchmark/tests -q`
  -> 3 passed after fixing two test-only issues: exact float comparison for
  `cwc_kg_m2(0.015, 3.0)` (now `pytest.approx`) and removed `np.trapz`
  (now `np.trapezoid`, NumPy 2.4.6). No production-code change.
- [x] Run a small pilot in a fresh output directory:
  `... --samples 6 --starts 1 --seed 42 --out .../outputs/agent_pilot_20261219`
  -> exit 0, 30 fits (5 scenarios x 6 samples), all successful, wall 2:33,
  peak RSS 239 MB. Pilot metrics are n=6 and therefore not interpretable
  (see `outputs/agent_pilot_20261219/summary.json`).
- [x] Run the main five-arm benchmark:
  `... --samples 24 --starts 3 --seed 42 --out .../outputs/agent_main_20261219_r3`
  -> exit 0, 120 fits, wall 18:44.66, peak RSS 227,924 KB. r3 is authoritative;
  r2 (pre-fix reporting) is retained. Fits are identical between r2/r3
  (max |Δretrieved Cw| = 0.0); r3 adds boundary flags and computes summary
  metrics/coverage over converged fits only.
- [x] Execute the five pre-registered mismatch scenarios and review fit failures, Cw boundary hits, paired MAE comparisons and empirical local-SE coverage.
  -> Executed the five arms only. 2 failed fits (cross 18, combined 17;
  0/3 starts) and 5 Cw boundary hits (matched 20, geometry 20, cross 4/20,
  combined 4) are flagged/counted. Cross-model is the only single-factor
  perturbation whose paired ΔMAE 95% CI excludes 0 (+0.00196 cm,
  CI [+0.00054,+0.00338]); combined +0.00133 (CI includes 0). Coverage
  0.79–0.96 vs nominal 0.95. Prior/noise sensitivity, profile likelihood,
  Jacobian rank/condition, detector sensitivity, scenario-isolation audit
  and covariance calibration are NOT done. See FINDING.md.
- [x] Record execution date, exact command, environment, seed, runtime, attempted/converged/failed/boundary-hit counts and artifact paths in FINDING.md and this TODO.
  -> Recorded in `experiments/03_robustness_benchmark/FINDING.md` (Results) and above.
- [x] **2026-12-22 scientific audit reviewed (synthetic only):** executed `src/audit.py` (`outputs/audit_20261222/`, untracked — do NOT commit) covering scenario/unit contracts, CPU profiling, prior-scale sensitivity (`DEFAULTS` vs `BOUNDS_MIDPOINTS`), white + correlated AR(1) noise arms, unscaled vs reduced-χ² covariance calibration, `max_nfev=400` reruns of the 2 failed r3 fits, scaled Jacobian rank/condition/correlation, Cw profile likelihood, and per-detector S2A ISRF mismatch. Status: **executed and audited (synthetic PROSAIL evidence only; not field validation)**.

### Experiment 05 — CANCELLED (2026-12-19)

- **Decision:** Cancel the independent measured-leaf EWT experiment. Dryad requires account login and has informed the user that dataset downloads will not be enabled for approximately three weeks; the API currently returns HTTP 401.
- **Reason:** The primary evidence source (Dryad leaf spectra + physiological workbooks) is unavailable. The available Zenodo SAIHANBA CSV is canopy-scale (17 forest samples), not leaf EWT, and cannot answer this experiment's research question.
- **Work completed:** acquisition metadata inspected; Zenodo contextual CSV retained; intake inspection completed; 3/3 intake tests passed. No Dryad archive was downloaded, no sample-to-spectrum join was built, and no PROSPECT-D validation was run.
- **Disposition:** Keep the experiment's scripts, metadata, and finding as an auditable cancelled record. Do not retry downloads, spend compute, or treat the Zenodo canopy CSV as a substitute. Reopen only if the user explicitly decides to resume after Dryad access becomes available.
- [x] Cancelled and documented; no further execution tasks are active.


## Shared fixture — real Sentinel-2 L2A 10x10 window (implemented and tested)

- [x] **Implemented:** a committed 10x10 (200 m x 200 m) cloud-free window from
  real Sentinel-2B L2A, 2020-01-06, tile 39RTQ, baseline 02.12, item
  `S2B_MSIL2A_20200106T073209_R049_T39RTQ_20201002T234503`. Native 10 m/20 m
  DN grids are preserved (20x20 for B02/B03/B04/B08; 10x10 for B05/B06/B07/
  B8A/B11/B12/SCL); SCL classes are 4/5 only, no DN=0. Includes a generator
  (`experiments/shared/fixtures/build_s2_l2a_fixture.py`), a loader
  (`experiments/shared/s2_l2a_fixture.py`), contract/smoke tests
  (`experiments/shared/tests/test_s2_l2a_fixture.py`), `manifest.json`,
  `product_metadata.json`, `bands.json`, and a README.
- [x] **Tested:** `micromamba run -n geo python -m pytest experiments/shared/tests -q`
  -> 9 passed in 0.82 s. Covers manifest hashes/size, native grids/DN bounds,
  `/10000` scaling, Experiment 09 band/metadata contracts, loader
  harmonization, backend `harmonize_scene` equivalence, generator `--check`,
  and the <100 KiB size budget.
- **Artifact:** `experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10/`
  (indexed payload 17.4 KiB; directory ~72 KiB including manifest/README).
- **Provenance/limitations:** one window on one date/tile; no ground truth; not
  for accuracy/crop/geographic claims; the window does not exercise
  cloud/shadow/water masking. Regeneration requires the local source scene
  `/home/mahdi/RS/Thesis/Data/s2_l2a/sentinel_20200106_39RTQ_2T234503` (not
  committed); the committed fixture is standalone. The optional
  `s2:reflectance_conversion_factor` is recorded but not applied by the
  Experiment 09 `/10000` protocol.
- **Commands:** regenerate/check with
  `micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py --source ... --out ... --row 558 --col 28 --size 10 --force`
  and add `--check` (with `--out`) to verify. See the fixture README and
  `todo.md` experiment rules: this is a fixture, not an executed experiment run.

## Experiment 04 — completed local run (2026-12-19; verify artifacts remain local)

- [x] Trained CWC MLP ensemble on 80,460 synthetic PROSAIL-D samples; 12-member ensemble, seed 42.
- [x] Ran LUT vs MLP benchmark on 5,000 synthetic holdout cases. Results: MLP MAE 0.304 vs LUT 0.424 kg/m²; RMSE 0.440 vs 0.629; R² 0.752 vs 0.492; throughput ~399,548 vs ~106,627 px/s.
- [x] Ran vectorized full-scene retrieval; `cwc_retrieval.tif`, quicklooks and `run_metadata.json` in `experiments/04_real_sentinel2/outputs/scene_full/`.
- [ ] **REGRESSION (2026-12-22):** `todo.md`'s earlier "10/10 focused tests passed" note is stale. Current `micromamba geo` run hits **1 collection error** at `experiments/04_real_sentinel2/tests/test_surrogate.py:9` (`ImportError: cannot import name 'valid_mask' from 'experiment'`), caused by merge `1c04023` reverting `src/experiment.py`/`README.md`/`tests/test_cwc.py` to pixel-wise PROSAIL retrieval while leaving surrogate modules/tests/outputs intact. Subset `test_cwc.py` + `test_lut_benchmark.py`: **7 passed**.
- [x] Created `experiments/04_real_sentinel2/FINDING.md` with read-only provenance audit (2026-12-22): verified **SCL contradiction** (`508,030` valid px include **526 SCL 6 WATER** pixels; `30,725` SCL 7/8/9 excluded, contradicting "no SCL exclusion" metadata), **missing SRF provenance** on S2B scene `20200724`, and **absent view geometry** (`tto`/`psi` missing in `MTL.json`; nominal `(0,0)` substituted).
- [ ] Scientific limitation remains: synthetic holdout is not field validation; nominal near-nadir viewing geometry was used because product metadata did not provide view angles. Do not make a quantitative accuracy claim.

## Experiment 04 — remaining workstation / validation actions

- [ ] Confirm full-scene input product, reflectance preprocessing, cloud/shadow mask and geometry provenance; revisit nominal view geometry before accuracy interpretation.
- [ ] Keep leaf Cw/EWT, leaf-canopy CWC and total vegetation water distinct; current CWC excludes stem/sheath water.

## Current priority: Scientific Audit

- [ ] A — Reproducibility and clean-checkout run.
- [ ] B — Independent forward-physics verification and units.
- [ ] C — ESA SRF/ISRF provenance and observation-operator validation.
- [ ] D — Hierarchical inversion, prior sensitivity and uncertainty calibration.
- [ ] E — Cross-model, soil, geometry and detector validation.
- [ ] F — Final scientific assessment and supervisor review.

## Rules

- Preserve Experiment 01/02 baselines and historical outputs.
- Same-model synthetic recovery is not independent validation.
- Do not claim local sugarcane accuracy without independent local reference data.
- Keep raw datasets outside Git and preserve immutable run artifacts.
- Every experiment needs a `FINDING.md`; every run needs exact command, environment, seed, runtime and artifact locations recorded here.


## Experiment 06 — Sentinel-2 water-content index discovery

- [x] Research program and staged protocol: `docs/water_content_index_research_program.md`.
- [x] Implement 06A–06F core: PROSAIL/SRF setup, target construction, water-index baselines, nuisance sensitivity, constrained sparse symbolic-basis search, Pareto frontier, paired baseline bootstrap, perturbation tests and separate EWT/CWC/relative-CWC equations.
- [x] Implement 06H single-scene, windowed frozen-candidate GeoTIFF application.
- [x] Add unit and integration tests, pyproject dependencies, output ignore rules and isolated GitHub Actions workflow.
- [x] CI passed on commit `73d4b91d4d64eb777cd7479d6f436de619452f9f`: 13 tests passed in 3.18 s with no pytest warnings. Includes end-to-end synthetic smoke, PROSAIL/SRF forward call and raster application.
- [x] Local focused test suite in `micromamba geo`: 13 passed in 51.8 s (numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, sklearn 1.9.1, prosail 2.0.5, python 3.11.18).
- [x] Main synthetic run executed 2026-12-20, seed 42, 512 train / 256 validation / 512 locked-test / 256 robustness / 32 sensitivity samples, S2A SRF v5, wall 48.97 s, peak RSS ~99 MB; artifacts in `experiments/06_water_index_discovery/outputs/main_s2a_20261219/` (immutable, never overwritten).
- [x] Source-reviewed the pinned PROSAIL Cw unit and one-sided LAI convention (post-hoc, via the Experiment 06 physics audit): Cw[cm] ≡ EWT[g cm⁻²] at ρ_water=1 g/cm³; CWC = 10·Cw·LAI kg m⁻² ground; factor="SDR" = BRF rsot at fixed geometry — documented in PHYSICS_AUDIT.md §2.
- [ ] Replace or supplement broad independent-uniform LHS over shared PROSAIL bounds with literature/domain-informed parameter priors and justified correlations. Current broad design is a controlled sensitivity domain, not a crop-calibrated prior.
- [ ] Only after pilot review and parameter-prior audit, run the predeclared main synthetic design; keep the locked test untouched during model selection.
- [ ] **06G deferred:** add official Landsat 8/9 OLI SRFs and sensor-held-out transfer only after traceable SRF source data are available.
- [ ] **06H follow-up:** multi-date real-scene trajectories, farm/year holdouts, event association and negative controls. Single-scene application is not time-series validation.
- [ ] Do not claim absolute CWC accuracy or physiological water stress without independent compatible field references.
- [x] Updated `FINDING.md` with actual local/main-run evidence: §06B NDMI/NDWI/MSI grouping corrected (line 162) — NDWI(B12) is separate from NDMI/MSI(B11); raw MSI Spearman = −0.8870 ≠ NDMI +0.8870; identical calibrated value is a sign-flip artifact. See PHYSICS_AUDIT.md §5 and FINDING.md §06B audit correction.
- [x] **F-07 resolved (2026-12-20):** the saved `robustness.csv` IS reproducible from the current committed code with the frozen candidate — regenerating all 10 rows with n=256/base seed 40042 matches to 5.55e-17 (< 1e-12); the deserialized model also reproduces the locked-test CWC RMSE to 1e-16 with 17 active terms. The prior offsets were a verification artifact (fragile hand-parsed term reconstruction and/or matching noise arms by `perturbation` only with `.iloc[0]`), not a code/output defect. Saved `robustness.csv` retained unchanged. See `outputs/robustness_paired_20261220/REPRODUCIBILITY.md` and `robustness_reproduction_check.csv`.
- [x] **Paired candidate-vs-NDMI robustness evaluation formalized (2026-12-20):** new `src/paired_robustness.py` evaluates the frozen candidate vs the frozen NDMI train calibration on identical samples/perturbations in all 10 arms (n=256, 2000 paired bootstrap replicates/arm, per-arm seeds). Candidate beats NDMI on all 10 arms; ΔRMSE 95% CI excludes 0 in all 10 (noise_0.005 marginal, upper −0.0010); largest advantage in `cw_lai_correlation_shift` (−0.186). Outputs in `outputs/robustness_paired_20261220/` (`summary.json`, `arm_metrics.csv`, `paired_bootstrap.csv`, `sample_predictions.csv`, `robustness_reproduction_check.csv`, `REPRODUCIBILITY.md`). 9 new focused tests added; full suite 23 passed. Reproduced from recorded command/seed (byte-identical `arm_metrics.csv`); script hash matches recorded provenance. Synthetic only — not field validation.
- [x] Committed main-run + paired robustness outputs to Git (2026-12-20): `symbolic_candidate.json`, `baseline_benchmark.csv`, `model_comparison.json`, and `robustness_paired_20261220/{REPRODUCIBILITY.md,summary.json,arm_metrics.csv,paired_bootstrap.csv}` force-added since `outputs/` is gitignored; kept local per exclusion list: `sample_predictions.csv`, `robustness.csv`, `robustness_reproduction_check.csv`, `feature_sensitivity.csv`, `local_parameter_sensitivity.csv`, `srf_audit.json`, `target_comparison.csv`, `target_candidates.json`, `run_metadata.json`, caches.
- [ ] Next before real S2 validation: treat `outputs/robustness_paired_20261220` as the authoritative paired robustness result; the candidate's advantage shrinks under heavy noise (0.005) and must be re-checked on real Sentinel-2 with independent local EWT/LAI before any accuracy claim.

**Implementation caveats:** symbolic search is sparse regression over a finite interpretable feature grammar (not unrestricted GP); SRF audit checks structure and hashes but relies on repository ESA v5 provenance; no Landsat pipeline or full temporal validation is implemented.

## Experiments 07–09 — current implementation and verification status

- [x] **07 Stability implementation:** Panels A/B/C, frozen Experiment 06 NDMI comparison, repeated-seed and independent-triplet designs, synthetic prior sensitivity, failed-run retention, coefficient/term/prediction diagnostics and plots.
- [x] **08 Applicability implementation:** independent latent oracle, kNN deployable spectral detector, IsolationForest comparator, validation-only thresholds, challenge diagnostics, coverage-risk analysis and frozen hash-checked detector bundle.
- [x] **09 Sentinel-2 implementation:** SAFE metadata preparation, L2A BOA offsets/scaling, B11-native 20 m processing, cloud/SCL QA, frozen candidate and detector inference, CWC/NDMI/domain/reason rasters, and multi-scene/zone summaries.
- [x] GitHub Actions on latest code commit `15bbd97` (run 43): 16 tests passed, 8 warnings in 5.62 s; Exp07 synthetic smoke 9.20 s / 365,732 KB peak RSS; Exp08 synthetic smoke 2.01 s. The additional warning is non-blocking and the CI job passed. This does not constitute a full scientific run.
- [x] Static review found and fixed an Exp09 resampling defect: L2A DN=0 was only rejected after warping, allowing bilinear interpolation to blend no-data values into valid reflectance when source nodata metadata was absent. DN=0 is now configured as source nodata before interpolation; unsupported nonzero nodata metadata is rejected. Regression fixture now includes 10 m B2 warped to the 20 m B11 grid.
- [x] Verify the DN=0 resampling regression and full suite on GitHub Actions: run 41 passed after commits `56ad2a4` / `01c5869`; latest run 43 passed after the latent-oracle correction.
- [x] Local Fedora `micromamba geo` full/real runs already exist on disk (2026-12-20; see `experiments/07_09_execution_report.md`):
  - Exp 07 full (`outputs/main_20261220_full/`, 20 replicates/panel, wall `478.70 s`, peak RSS `369,404 KB`, `failed_replicates: 0`). **2026-12-22 read-only audit:** Panel B reps 3 (`seed=210034`, RMSE `4.393`) and 19 (`seed=226178`, RMSE `1.371`) are **converged-but-overfit fits** at `alpha=0.0003` (not optimizer failures; `failed_replicates.csv` is empty). Exp 07 `FINDING.md` wording should be corrected separately.
  - Exp 08 full (`outputs/main_20261220_full/`, `n=512`, wall `21.56 s`, `detector_bundle.npz`; honest negative result: kNN AUROC `0.540`).
  - Exp 09 real S2B transfer (`outputs/scene_{20200106,20200724,20211226}_39RTQ_*/`, `comparison_pngs/`; exploratory S2B transfer, no ground truth, scene 3 missing `BOA_ADD_OFFSET`).
- [ ] No independent measured CWC reference data are available here. Experiment 09 can support technical transfer/plausibility only, not absolute accuracy, crop-specific calibration or physiological stress claims.

**Execution-state rule:** Experiments 07–09 are implemented; synthetic CI smoke/integration checks are executed; full scientific experiments, local workstation runs and real satellite transfer remain pending. See each experiment's `FINDING.md` and README for exact commands and limitations.

## Literature — 2026-12-20 (five new papers; addendum 2026-12-23)

- [x] Full-text read and synthesis of Zérah et al. 2024 (PROSAIL-VAE), Ma et al. 2025 (S2/L8/MODIS CWC), Chrysostomou et al. 2026 (SRVI/SRWI), Rodenbäck et al. 2027 (feature-relevance + symbolic regression for index formulas) and Chen et al. 2012 (canopy reflectance vs leaf water potential in potted sugarcane; physiological background only). Docs: `docs/literature/full_text_read_2026-12-20.md` (incl. §7 and §8 addenda), `docs/literature/papers/` (verbatim copies incl. the Rodenbäck and Chen notes and updated synthesis), catalog row (restricted access for Rodenbäck; open access for Chen), research synthesis updated.
- [ ] Candidate (not decision): scoped synthetic baseline comparison of Ma St-5, a 12-network median, and/or SRVI/SRWI against the frozen candidate; locked test untouched; pre-register metrics and exclusions.
- [ ] Candidate (not decision): staged relevance-then-SR workflow (predictability → SHAP relevance → reduced bands → PySR → complexity-aware candidate selection) vs direct SR baselines, with spatial/temporal/scene splits and a locked test; justify the reduced-band variant on interpretability, not assumed cost savings (Rodenbäck found no consistent complexity/runtime advantage).
- [ ] Candidate (not decision): probabilistic/uncertainty extension (PICP/MPIW or ensemble diagnostic) as a separate openspec change; no VAE port without a resource/smoke assessment.
- [ ] Verify before citation: Ma's stated 14 strategies vs the St-1…St-11 + St-13 table; Chrysostomou's 11-vs-10 regions/144 images and TOST column; Rodenbäck's Table 3 extraction (two-column layout garbled) and region/pixel counts; Chen's 28-container/7-plot/4-treatment mapping, n=32/n=20 provenance and calibration-vs-prediction r discrepancy (0.718/0.754 vs 0.927).


## Temporal CWC proposal v0.3 — experiments 11–15

- [x] Add reusable backend modules for multi-output LAI/Cw MLP retrieval, CWC unit conversion, three-state process baseline, EKF/RTS smoothing, local sensitivity-rank diagnostics, validation-only abstention, and unknown-irrigation pulse injection.
- [x] Add focused unit tests for physical units, feature/artifact contracts, process bounds, missing/partial observations, singular/PSD covariance handling, rank-deficient negative controls, pulse-forcing compatibility, and coverage-risk calibration.
- [x] Add Experiment 11 PROSAIL-D training runner (80,460 samples, 12 five-neuron MLPs by default; 70/15/15 train/validation/locked-test split). Note: an existing **20,000-sample** artifact (`experiments/11_retrieval_mlp/outputs/frozen_s2a_20261221/`, 14k/3k/3k, `93.28 s`, locked-test LAI R² `0.643`, Cw R² `0.718`) is on disk as an underpowered synthetic stand-in only; the full **80,460-sample** run remains gated behind F0.
- [x] Add synthetic runners and findings for Experiments 12–15. Outputs remain gitignored and are generated in fresh run folders.
- [x] GitHub Actions run 50736128663 passed on commit 577301c: 16 focused tests passed in 2.28 s, including F2–F4 and F15 report generation, pulse observability rank, singular covariance and backward compatibility. PROSAIL integration smoke passed with 300 samples / 3 members / 120 iterations. This is a pipeline smoke only: LAI locked-test R² 0.159, Cw R² 0.644 and two members reached max iterations; do not treat these metrics as model acceptance. Earlier matched-twin synthetic checks remain documented in each FINDING.md.
- [ ] Re-run focused tests and F2–F4/F15 scripts in the required Fedora micromamba geo Python 3.11 environment; GitHub Actions used Python 3.11.18, but no local workstation run has occurred in this session.
- [ ] Run Experiment 11 with PROSAIL-D + official Sentinel-2A SRF in geo; review convergence warnings, training time, locked-test metrics and physical boundary behavior before accepting the model.
- [ ] F0 data feasibility remains pending actual source access, license/metadata verification and ±2-day Sentinel-2 match counts. Do not start public-data validation or Khuzestan transfer until F0 is reviewed.
- [ ] Before F3 scientific interpretation, calibrate process parameters and test misspecification. Experiment 15 now tests local identifiability of one hidden irrigation pulse's magnitude/time under fixed process parameters. This does not make the EKF an unknown-input estimator; pulse retrieval and multi-input confounding remain open.
- [ ] Current EKF covariance is Gaussian model covariance, not empirically calibrated uncertainty. Current abstention is a validation-set empirical threshold, not conformal prediction or a finite-sample risk guarantee.
- [ ] Keep leaf Cw/EWT, leaf-green CWC (= 10 × Cw_cm × LAI), and total plant water distinct. Current CWC excludes stems/sheaths.

## Proposal v0.3 — implementation status (2026-12-21)

- [x] Read and pin `docs/proposal/PROPOSAL_CWC_v0.3.md` as the controlling scientific design. v0.3 supersedes the v0.1 execution sequence: single-date 12-member five-neuron retrieval + three-state EKF/UKF and RTS; symbolic index is secondary; 4D-Var/RADIANT/CPGNet are deferred.
- [x] Implement the initial F0 data-feasibility package in `experiments/10_data_feasibility/`: dataset manifest, Zenodo downloader with MD5 verification, NSIDC CMR/Earthdata downloader, GROUNDED CRO/GRA repeated-date screen, CDSE STAC +/-2-day point-in-scene-footprint candidate table (including platform, processing baseline, cloud metadata and SCL asset presence), schema inventory, report generator and offline tests. Pixel-level SCL QA remains pending.
- [x] Local `micromamba geo` F0 audit (2026-12-22): **18/18 tests passed** (1 rasterio `PendingDeprecationWarning`, `4.95 s`, Python `3.11.18`, NumPy `2.4.6`, rasterio `1.4.4`). No external network calls made. Prior `todo.md:176` cited the earlier 12/12 CI run (`ee1d2c6`).
- [ ] **F0 remains NOT PASSED / BLOCKED:** zero local F0 data/report artifacts exist anywhere under `/home/mahdi/RS/Thesis/`; `EARTHDATA_TOKEN`/`AMERIFLUX_TOKEN` unset; `~/.cdsapirc`/`~/.netrc` absent. Earlier `STATUS.md` (`90dad7b`) claims (296 plot groups, 4167/4167 valid matchups, Open-Meteo 5/20, Meeus check) are unbacked and internally contradictory — see `experiments/10_data_feasibility/FINDING.md`.
- [ ] Execute F0 on Fedora using `micromamba geo`; obtain Earthdata/AmeriFlux/CDS access as needed; inspect all real columns, units, season definitions, spatial supports and product licenses.
- [ ] Produce the definitive SMAPVEX16 sample-to-S2 matchup table with actual pixel-level SCL QA, scene/platform/processing-baseline metadata and exclusion reasons. STAC item counts alone are not sufficient.
- [ ] Confirm AmeriFlux US-Ne1/Ne2/Ne3 data products overlap the S2 period and retrieve versioned BASE/FLUXNET data; retrieve ERA5-Land forcing for those sites.
- [ ] F0 gate review: H1-compatible reference support, water-variable semantics, valid S2 matchups and baseline feasibility. Do not start F1/F2/F3 before this review.
- [ ] F1: rebuild the Ma-style 5-neuron single-date retrieval with official S2A/S2B/HLS SRFs, TRY-informed Cab/Cm/Cw priors and 12 ensemble members; reproduce H1 on SMAPVEX16 before proceeding.
- [ ] F2: build a PROSAIL-rendered twin benchmark with state [LAI,Cw,S] and hidden irrigation I; test identifiability under observation noise, cloud gaps and process misspecification.
- [ ] F3: implement and validate the daily three-state process model, EKF/UKF and RTS smoother; estimate only identifiable parameter combinations and evaluate H2–H5 on GROUNDED EO, SMAPVEX16 and Mead.
- [ ] F4: calibrate abstention thresholds only from validation data and evaluate H6; do not call model covariance conformal coverage.
- [ ] F5: frozen transfer to the existing 32-farm Khuzestan HLS data; produce weekly maps/time series and H7 plausibility report only (not accuracy claims).
- [ ] F6: paper/thesis writing after scientific gates pass.
- **Important:** Existing experiments 11–15 from the earlier v0.1 plan are reusable components, not a completed v0.3 implementation. In particular, the existing unknown-input pulse synthetic experiment is not an EKF unknown-input estimator.


## CWC proposal v0.3 — local-agent runbook

- [x] Add the ordered local execution guide: `docs/proposal/LOCAL_AGENT_RUNBOOK_CWC_v0.3.md`. It defines environment setup, F0 source intake and mandatory pixel-level SCL follow-up, F1 retrieval, F2 PROSAIL twin completion, F3 EKF/RTS, F4 validation-only abstention, F5 frozen Khuzestan transfer, F6 evidence packaging, commands, outputs and stop gates.
- [ ] Local agent: execute the full F0 acquisition on Fedora `micromamba geo`; keep credentials in environment variables only; do not commit raw data.
- [ ] Local agent: complete missing data-backed components explicitly identified in the Runbook (pixel-level SCL matchup QA, AmeriFlux/ERA5-Land retrieval and metadata, PROSAIL-rendered F2 twins, real-data F1/F3/F4 evaluators, and F5 deployment runner) with tests before running the relevant stage.
- [ ] Follow the Runbook strictly: F1 only after F0 PASS; F2 after H1 review; F3 after F2 identifiability decision; F4 after F3; F5 only after F4 and frozen artifacts.
- [ ] Do not label existing F2–F4 synthetic smoke scripts as completed scientific phases. Existing `15_unknown_irrigation` is a legacy synthetic pulse experiment, not the F5 Khuzestan deployment and not an EKF unknown-input estimator.


## Code hardening follow-up — 2026-12-21

- [x] Fix F3 RTS `_state_bounds` NameError and forward `state_bounds` into the first pass of the two-pass harvest-reset path.
- [x] Add F3 regression tests for bounded smoothing, partial observations and the two-pass reset path; wire them into Temporal CWC CI.
- [x] Fix F2 package imports when invoked outside the repository root.
- [x] Mask Sentinel-2 L2A DN=0 on native 20 m bands and add a regression test.
- [x] Install NumPy in F0 CI; workflow passed.
- [x] Run shared Sentinel-2 fixture tests from the 07–09 CI workflow.
- [x] Review CI results for F3 and shared fixture tests: F3 regression tests (2) and the 07–09/shared-fixture suite (26) passed.
- [x] Add end-to-end equivalence test: batched smoother versus single-pixel `ekf_rts_smoother`, including partial observations. Chunk-size invariance remains a separate check.

- [x] Add F5 bundle-builder tests: 5 passed in CI (metadata/hash integrity, weather/scene axes, overwrite protection, missing angle metadata, invalid coordinate handling and geometry completeness semantics).
- [x] F5 adapter suite: 10 passed in CI.
- [x] F2/F3 integration workflow: 16 existing tests + 2 F3 regression tests passed; F2 quick six-scenario integration and 300-sample PROSAIL smoke completed.
- [x] Experiment 07–09 + shared fixture workflow: 26 tests passed and CPU smoke pilots completed.
- [x] F0 CI: NumPy + rasterio installed; all 18 tests passed and the SCL QA test ran.
- [x] F5: synthetic farm-boundary masking and GeoTIFF/CSV export utilities implemented (see lines 230–232 and 238 below); real KSC farm polygons and frozen retrieval/assimilation wiring remain pending.

- [x] F3 batched-vs-single-pixel EKF/RTS equivalence regression: passed in CI with partial-channel observations.
- [x] `AGENTS.md` environment policy updated: prefer `geo`, otherwise create an isolated Python 3.11 environment and install declared dependencies; do not stop because `geo` is unavailable.
- [x] Correct F5 `geometry_complete_by_scene`: completeness now requires every pixel to have finite view geometry; availability is reported separately.
- [x] Fix F3 multi-pixel advanced-index writes, transition Jacobian orientation and central-difference denominator; batch-vs-single covariance regression passed.
- [x] F3 CI: 16 existing tests + 7 dedicated regression tests passed, including a direct batched-Jacobian/reference finite-difference comparison.
- [ ] F3: full parameter optimization, H2 evaluation and real-world performance/memory characterization remain to be run/reviewed.


## F3/F5 pre-real-data hardening — 2026-12-21

- [x] F3: fix Gaussian innovation likelihood normalization for partial observation patterns (use observed channel count, not fixed two-channel count).
- [x] F3: validate finite positive dt/finite-difference step, positive integer chunk size, and finite ordered state bounds; reject initial states outside supplied bounds.
- [x] F3: add regression tests for partial-channel likelihood normalization and invalid numerical configuration; CI verified in run `50828784444` (line 237).
- [x] F5: optional GeoJSON farm selection/reprojection and pixel-center rasterization on the exact analysis grid; mask reflectance, SCL, QA and per-pixel geometry before bundle serialization.
- [x] F5: add atomic GIS export API: date-tagged multi-band GeoTIFFs, farm-mask GeoTIFF, pixel/date CSV with projected and WGS84 pixel-center coordinates, checksummed metadata.
- [x] Inspect synthetic tests and CI logs: F5 adapter 10/10 and F5 deployment/GIS 11/11 passed in CI. Real farm boundaries, real-scene integration and F5 retrieval/assimilation remain pending.


### Verification results — 2026-12-21

- [x] F3 Temporal CWC workflow run 50828784444: 16 backend temporal/retrieval tests + 12 F3 regression tests passed (Python 3.11.18).
- [x] F5 workflow run 50829171397: 10 Sentinel-2/meteorology adapter tests + 11 F5 bundle/GIS tests passed (Python 3.11.18).
- [x] Corrected the spatial transform contract: Sentinel-2 stores the six Affine coefficients (a,b,c,d,e,f), not GDAL geotransform order. Rasterization, GeoTIFF writing and pixel-center coordinate extraction now consistently use `Affine(*transform)`.
- [x] Synthetic tests cover projected and reprojected polygons, feature selection, boundary masking of reflectance/SCL/QA/angles, CRS/transform/NoData/date/unit GeoTIFF metadata, and CSV coordinates.
- [ ] Real KSC farm polygons and actual Sentinel-2 scenes remain untested. F5 retrieval/assimilation and weekly CWC/uncertainty products are not yet wired to this GIS exporter.

## 2026-12-22 — Verified local audit & synthetic-run reconciliation

All checks below ran in `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, numpy `2.4.6`, scipy `1.17.1`, pandas `2.3.3`, sklearn `1.9.1`, prosail `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`) at HEAD `6c04423` with no external network calls, no commits, and all F0/F1/F5 gates preserved:

- [x] **Exp 01 / 02 focused tests (separate runs due to `experiment` module collision):** Exp 01 **5 passed** (`10 s`); Exp 02 **18 passed** (`1m24s`).
- [x] **Exp 03 audit (`outputs/audit_20261222/`, untracked — do NOT commit):** `src/audit.py` + `tests/test_audit.py` (**9 passed in 28 s**); `DEFAULTS` prior off-center explains negative Cw bias (`BOUNDS_MIDPOINTS` cuts bias 67× to `+0.00004 cm`); AR(1) `ρ=0.6` noise drops reduced-χ² Cov95 to `0.708`; both r3 failed fits converge at `max_nfev=400`; Jacobian cond `2.14e6/5.49e4/9.83e5` (spectral) vs `1346/408/493` (prior-aug); profile likelihood 1/100 failed & 65/100 bound hits; S2A detector-vs-average mismatch ~24× spread over matched-detector. Synthetic only.
- [x] **Exp 04 audit (`FINDING.md`):** `test_surrogate.py` fails collection due to merge regression `1c04023` (subset 7/7 pass); `526` SCL 6 WATER px retained & `30,725` SCL 7/8/9 excluded (contradicts "no SCL exclusion" metadata); missing SRF provenance on S2B scene; nominal `tto=0, psi=0` substituted for absent view geometry.
- [x] **Exp 10 (F0) audit (`FINDING.md`):** **18/18 passed** offline; zero local F0 artifacts under `/home/mahdi/RS/Thesis/`; credentials unset; `STATUS.md` (`90dad7b`) claims unbacked/contradictory; 7 static code caveats documented (`KeyError: 'site'`, `woodyswetlands` typo/mapping, metadata-only AmeriFlux `"pass"`, `h1_testable` alias check, `MM/DD` default, `scl_pixel_qa.py` `res[0]`/`int()`, `era5_land`/`US-Tw3` manifest mismatch).
- [x] **Exp 12 (F2 full 10 scenarios, synthetic PROSAIL-D twin):** `outputs/f2_full_20261222/` (`121.90 s`, `112.90 MB` RSS, seed `42`). Aggregate `K2_CWC_ONLY_FALLBACK_PARTIAL` (`no_growth_negative_control` fallback); irrigation `irr_rank=0` (`days f_W>0 = 0/151`). Uses underpowered 20k stand-in model — NOT accepted F1.
- [x] **Exp 13 (F3 synthetic audit, `synthetic_process_model_only`):** **12/12 pytest passed** (`2.29 s`); `outputs/f3_audit_20261222/` (`37.96 s`, `63.48 MB` RSS). `benchmark_chunk_sizes` SHA-256 identical across all 8 runs (`None=0.894s`). **3 unexecuted `pipeline.py` defects found (unmodified):** (1) `fit_process_parameters` crashes on valid train/val (`NameError: 'initial'`, axis-0 slice L1562, `n_pixels` broadcast L1501–1506); (2) `two_way_block_bootstrap_delta_rmse` crashes (L1765 iterates keys instead of arrays); (3) `h2_evaluation` inverted sign test (L1865, L1876–1881).
- [x] **Exp 14 (F4 synthetic):** `outputs/synthetic/summary.json` (`0.0686 s`, `33.10 MB` RSS, seed `42`); threshold `0.587124`, val cov `0.584` / risk `0.0797`, test cov `0.600` / risk `0.0837` (+0.0037 over 0.08 cap). Empirical validation threshold only — NOT conformal prediction.
- [x] **Exp 15 legacy (`15_unknown_irrigation`, synthetic):** `outputs/synthetic/summary.json` (**untracked — do NOT commit**; `0.0225 s`, `26.42 MB` RSS, seed `42`); rank 2/2, cond `38.05`.
- [x] **Exp 15 Khuzestan (`15_khuzestan_deploy`) read-only blocker audit (`FINDING.md`):** PB `04.00` scene `2021-12-26` has unsubtracted `+1000` offset (no `BOA_ADD_OFFSET` tag; medians `+437..+1349` DN vs `2020-01-06` → `+0.10` reflectance bias if run as-is); zero `MTD_TL.xml`, no `tto`/`psi`, `geometry.py` ignores `s2:mean_solar_*`; all 3 scenes S2B vs S2A stand-in model; `Farms.geojson` (490 polygons, `crs=None`) / `Farms_subset.geojson` (32 polygons, `EPSG::4979`, block `R11`). Hard gate: do NOT run real F5 deployment.
- [ ] **Open audit items (`docs/scientific_audit/findings.csv`):** A03 is fixed in code (`srf.py:30-34`, `np.trapezoid` guard; NumPy 1.26 not tested here); A07 now has JS `package-lock.json` files but no Python lockfiles. A01, A02, A05, A06, B01, C01, C02, C03, D01–D03, E01, F01 remain open.

## 2026-12-22 — Bug fixes, Exp 04 recovery & real F0 data intake

- [x] **`.gitignore` hardened:** ignored `experiments/03_robustness_benchmark/outputs/` and `experiments/15_unknown_irrigation/outputs/`.
- [x] **Exp 13 `pipeline.py` fixed (4 defects) + regression tests:** `fit_process_parameters` (`initial`/`lower`/`upper` + `pixel_indices` slicing + `smoothed_state` axis), `two_way_block_bootstrap_delta_rmse` (`per_site[site_list[idx]]`), `h2_evaluation` (sign convention + `interpretation` + 2-D default `site_ids`). `pytest`: **14 passed in 2.78 s**.
- [x] **Exp 04 merge regression (`1c04023`) resolved:** restored surrogate `src/experiment.py` & `tests/test_cwc.py` from `f7f284f` and `README.md` from `36a9bfc`; added `srf_path`/`srf_sha256` provenance in `train_surrogate.py` & `lut_benchmark.py`; kept `NODATA` unscaled in `prepare_stack.py`. `pytest`: **10 passed in 11.03 s**.
- [x] **Exp 07 `FINDING.md` wording corrected:** Panel B reps 3 & 19 accurately labeled converged-but-overfit fits (`failed_replicates=0`, empty `failed_replicates.csv`).
- [x] **Backend / F5 adapters fixed + tests:** `geometry.py` reads `s2:mean_solar_zenith/azimuth` (solar only; view angles stay `NaN`) and uses `all()` for `geometry_complete`; `sentinel2.py` adds explicit `boa_add_offset` and fails closed on PB `>= 04.00` without an explicit offset, plus `all()` for `geometry_complete`. Full backend + F5 + shared `pytest`: **161 passed in 92.20 s**.
- [x] **Exp 10 F0 code fixes + real data acquisition (`data/f0_20261222/`, gitignored, NO secrets saved):** fixed CMR `rel.endswith("/data#")` filter (deleted 20 spurious metadata files incl. 4 `s3credentials`), `KeyError: 'site'`, `woodyswetlands` typo (in both `NLCD_GRA_CLASSES` and `class_category()`), Open-Meteo `TimeoutError` handling, `ameriflux_inventory` / `build_report` `"metadata_ok_account_required"` / `"account_required"` gate, and `scl_pixel_qa.py` `res[1]` + `math.floor()`. Verified **2/2 GROUNDED EO MD5** (`16,086` rows, `116` site-years, `296` plot groups, `4,160` valid / `7` duplicate matchups → **H2 feasible**) and **32/32 NSIDC XML MD5** (`SV16M_V_CropBiomass_Vers4.csv` has **150 separate `Leaves` rows**, `148` joined to `FieldSites.kmz`, `137` w/ same-day LAI; `12` MB + `12` IA PALS `.txt`; redundant `SMAPVEX16_MB_v4.gdb.zip` absent). CDSE STAC ±2d: **`113/148` leaf-only samples matched to `15` S2A PB `05.00` scenes** (`168` rows, all w/ SCL asset). AmeriFlux `US-Ne1/Ne2/Ne3` DataCite DOIs & coordinates verified (`account_required`).
- [x] **F0 blocker follow-up completed (2026-12-22):**
  - **NSIDC `SV16M_V` units & errata verified:** `PLANT_WATER_CONTENT_AREA` is **`kg m⁻²`** (`1 g cm⁻² = 10 kg m⁻²`), `GROWTH_STAGE` is **BBCH**. Found **two upstream NSIDC CSV bugs**: (1) `296/727` `Whole` rows store wet biomass in `PLANT_WATER_CONTENT_AREA` (`280/293` w/ parts = `sum(part WET_AREA)`, only `3/293` = `sum(part PWC_AREA)` — never use `Whole` raw); (2) `8` non-`Whole` rows across `105r-4`, `202r-3`, `202r-4` satisfy `PWC_AREA == 2.0 - DRY_AREA` (all absent from KMZ). After excluding corrupted rows + `20` Canola flowering `BBCH 60–69` rows, `129/150` clean `Leaves` remain.
  - **Pixel-level SCL QA (Planetary Computer `PB 02.12/03.00` COG proxy; `pc_proxy_scl_pixel_qa.csv`, `pc_proxy_scl_pixel_qa_summary.json`, `58.13 s`):** `15/15` matched (`PB 02.12: 161`, `03.00: 7`, `granule-metadata` on `15/15`). `65/168` clear rows (`SCL 4=34, 5=31`) → `58/113` clear samples → **`57` clean leaf-only matchups** (`Soybean=23`, `Canola=21`, `Corn=11`, `Black Bean=2`; `50/57` w/ same-day `PAI_TRUE`; `1` clear Canola flowering `224-3` excluded; `48/57` June 13–20 early-season; `PWC_AREA` `0.0076–1.5736 kg m⁻²` / `0.00076–0.1574 g cm⁻²`).
  - **Open-Meteo Archive live forcing rerun:** **PASS (`7/7`)** in `open_meteo_inventory_20261222_verified.json` (`1m17s`, `timeout=60.0`), covering `CRO_NEON_BLAN` (`2016–2023`), `US-Ne1` (`2016–2023`), `GRA_NEON_CPER`, `CRO_NEON_KONA`, `SMAPVEX16_MB`, `US-Ne2`, `US-Ne3` (`2016`).
- [x] **F1 full `80,460`-sample S2A training + real-data baselines executed (2026-12-22, `outputs/frozen_s2a_80460_20261222/`):** `458.39 s`, peak RSS `136.7 MB`, SRF SHA-256 `6bbac657...faca0`, `11/12` converged (`1` hit `max_iter=500`). Synthetic locked test (`n=12,069`): LAI RMSE `1.326` / R² `0.667`, Cw RMSE `0.00722 cm` / R² `0.744`, CWC_green RMSE `0.409 kg m⁻²` / R² `0.784`, `phys_valid=0.9843`. **Real-data review flags K1 FAIL / OPEN:** GROUNDED EO LAI (`n=4,160`, platform unknown): `ALL R²=0.472` / Spearman `0.780`, **`CRO R²=0.022`**, **`GRA R²=0.003`**; SMAPVEX16 `Leaves` (`3/8` cached PC `PB 02.12` scenes, `n=41` unique): CWC RMSE `0.0472 g cm⁻²` **but `R²=-0.711` / `Spearman=-0.389` vs `NDMI +0.810`**; `LAI` vs `PAI_TRUE` (`n=35`): **`R²=-1.585`, `Spearman=-0.647`**. Root cause diagnosed: `PROSAIL-D` `cbrown=0`/`ant=0`/generic soil + uniform `U(0.05,8)` prior + shared 5-neuron head causes real Manitoba pixels (`HI PWC B4=0.054, B12=0.109` vs `PROSAIL 0.018, 0.061`) to invert `LAI` and inflate `Cw`. See `experiments/11_retrieval_mlp/FINDING.md`.
- [x] **Finish remaining `5/8` PC `PB 02.12/03.00` scenes + fix `geometry.py` + F1 `St-5` redesign (2026-12-22):**
  - Fixed 3 `geometry.py` bugs (tile CRS, circular azimuth mean, `ROW_STEP` loop) + added regression test (`test_s2_meteorology_adapters.py`).
  - Completed `8/8` SMAPVEX16 Manitoba PC `PB 02.12/03.00` scenes (`64` rows, `57` unique clean leaf-only, **`55` complete official `MTD_TL.xml` geometry**); caught & fixed `54` raw unscaled DN cells in `20160620 T14UNV` (`B8` vs `B8A` corr `0.99331`).
  - Moved & processed AmeriFlux `US-Ne1/Ne2/Ne3` `BASE-BADM_20-5.zip` (2016–2025 daily CSVs + BADM `GRP_DM_WATER` pivot logs; SHA-256 recorded in `FINDING.md`).
  - **F1 controlled ablation (`ablate_f1.py`, `ablation_20261222_r2`, 40k sims) + full `80,460`-sample S2A & S2B `St-5` Weiss/SL2P ensembles (`train_st5.py`, `0/12` hit `max_iter=500` on ALL 3 heads!):**
    - S2A (`seed=42`, `572.09 s`): locked synthetic `CWC R²=0.8822`, `LAI R²=0.7569`, `Cw R²=0.6819`.
    - S2B (`seed=43`, `559.85 s`): locked synthetic `CWC R²=0.8853`, `LAI R²=0.7564`, `Cw R²=0.6791`.
  - **F1 real-data eval (`eval_st5.py`, `f1_st5_weiss_s2a_80460_20261222/eval/`, zero real-data tuning):** SMAPVEX16 `Leaves (n=55)` RMSE `0.03492 g cm⁻²`, **`R²=+0.1098`**, **`Spearman=+0.8705`** (beats ALL 4 indices: `NDII +0.8665`, `NDWI +0.8501`, `NDMI +0.8391`, `NDVI +0.8193`!); `Non-Canola (n=36)` RMSE `0.00801`, **`R²=+0.7562`** (`Corn R²=+0.8674`); `Leaves+Fruit/Flowers (n=55)` **`R²=+0.6615`**, **`Spearman=+0.8860`** (proves Canola pod water drives leaf-only errors!); `PAI_TRUE (n=48)` **`R²=+0.7234`**, **`Spearman=+0.9174`**; GROUNDED EO `LAI (n=4,160)` `ALL R²=+0.6772` (`CRO +0.5060`, `GRA +0.3005`). See `experiments/11_retrieval_mlp/FINDING.md`.
- [x] **F2 `St-5` re-evaluation & irrigation threshold crossing (`run_f2_st5.py`, `f2_st5_20261222_r4/`, `1.34 s`):** `Cw` RMSE dropped ~5–8× (`0.00133–0.00227 cm`), `CWC_green` RMSE dropped ~3–6× (`0.044–0.163 kg m⁻²`). Above-threshold irrigation (`S > 0.35`, `116/120 d`) achieves **`irr_rank = 2/2 (cond = 73.7)`**; drydown-locked control gives `0/2`; `no_growth_negative_control` triggers K2 fallback (`2/3`). See `experiments/12_twin_identifiability/FINDING.md`.
- [x] **F3 real-data H2 (`run_real_h2.py`, `real_h2_grounded_20261222_r4/`, `1,469.12 s`) & H4/H5 (`run_real_h4_mead.py`, `real_h4_mead_20261222_r2/`):**
  - H2 (`GROUNDED EO`, strict site-grouped `7` train / `7` unseen test sites, `n=253`, real Open-Meteo forcing): untuned prior degraded RMSE (`0.4552 → 0.5726`, `ΔRMSE=-0.1174`); train-fitted parameters flipped positive (`0.4552 → 0.4276`, **`ΔRMSE=+0.0277`**, `R² -0.024 → +0.097`) but 95% CI `[-0.0479, +0.1527]` spans zero (inconclusive at 7 sites / sparse obs).
  - H4/H5 (AmeriFlux Mead `US-Ne1/Ne2/Ne3`, `2017` & `2020`, `75` clear platform-matched S2A/S2B `St-5` obs; upstream Earth Search `PB 05.00` `-0.1` offset bug caught & fixed): ET vs `LE_1_1_1` `r=0.72–0.88`; feeding actual pivot water on drought `2020 US-Ne1` cut ET RMSE `1.91 → 1.28 mm d⁻¹` (`-33%`); under `blind_rainfed_forcing`, summer `CWC_green` cleanly separated irrigated vs rainfed (`2017: +16%/+32%`; `2020: +92%/+41%`). Honest negative result: latent `S` correlated weakly/negatively with shallow `swc_pct_mean` (`2020 r=-0.35..-0.44`). See `experiments/13_kalman_smoother/FINDING.md`.
- [x] **F4 real-data abstention & OOD diagnostic (`run_real_f4.py`, `run_real_f4_ood.py`, `real_f4_ood_20261222/`, `19 s`):** strict site-grouped `36` val / `36` unseen test sites (`n=2,015`). `ensemble_sd` at `cap=0.50` reduced unseen-site MAE `0.765 → 0.440` (`-42.5%` at `12.3%` cov); `cap=0.60` yielded `0.614` (`-19.7%`, confirming no finite-sample guarantee). Critical negative result: raw SD is **`28.8×` under-dispersed** on Canola (`5.0×` non-Canola), and Mahalanobis OOD failed to detect podding Canola (`3.32` vs `3.58` non-Canola). See `experiments/14_abstention/FINDING.md`.
- [x] **F5 per-scene PB `04.00` offset hardening + exploratory Khuzestan S2B `St-5` check (`run_exploratory_f5.py`, `exploratory_s2b_st5_20261222/`, `27.47 s`):** added `--boa-add-offset-pb04` + unit test (**39/39 tests passing**); fetched official AWS `MTD_TL.xml` for all 3 local `39RTQ` S2B scenes (`100%` geometry coverage, PB `04.00` bias removed cleanly); `0.00–0.69%` non-positive CWC across `32` `Farms_subset.geojson` polygons. Strictly **exploratory plausibility only** (no Khuzestan field truth; `3` scenes across `2` years insufficient for H7 temporal trajectories). See `experiments/15_khuzestan_deploy/FINDING.md`.
- [ ] **Remaining future/field-validation gates (external data needed):** independent Khuzestan sugarcane field campaign (leaves vs stalks/sheaths), dense Khuzestan multi-date S2 stack (relax `scl_cloud_limit_fraction` from `0.0` to `<= 0.05` → `96/145` scenes), calibrated conformal prediction intervals / crop-phenology masking, and root-zone soil hydrology for `S` vs SWC.

## 2026-12-23 — Reordered workstream (no CUSUM, no Khuzestan yet)

- [x] **1) F1 honestly frozen (no new training):** updated `experiments/11_retrieval_mlp/FINDING.md` and `STATUS.md`. **H1 = `CONDITIONAL PASS — model selected on evaluation data`** (`St-5` selected among `v0..v6` using the same SMAPVEX16 `n=55` and GROUNDED EO `n=4,160` / `72/72` sites; `"zero real-data tuning"` removed). Executed `eval_f1_honest.py` → `outputs/f1_honest_audit_20261223/summary.json` (`10,000` cluster bootstrap reps, `7m15s`, exit `0`): `St-5 − NDII` Spearman 95% CI covers `0` on **all** subsets (`Leaves` all `n=55`, `29` fields: `+0.0040 [-0.0202, +0.0269]`; non-Canola post hoc `n=36`, `20` fields: `+0.0111 [-0.0715, +0.0764]`; Canola only `n=19`: `+0.0070 [+0.0000, +0.0499]`; `PAI_TRUE n=48`: `+0.0239 [-0.0334, +0.0766]`). Side-by-side with/without Canola reported. `0` untouched `s2_l2a_matchups.csv` sites remain on disk; pre-registered external untouched holdout defined.
- [x] **2) F2 rerun with frozen `St-5` + 50 mm stress-phase pulse (`run_f2_st5.py` → `outputs/f2_st5_20261223/summary.json`, `3.35 s`, exit `0`):** 20k stand-in **dropped** from active F2. `irrigation_stress_pulse_50mm` crosses threshold (`S: 0.298→0.604`, `108/120` `f_W>0`, `12/120` stress) with **`irr_rank=2/2 (cond=112.3)`**; drydown control stays `0/2`. **`K2 risk`:** `7/8` scenarios have `Cw R² <= 0` (`drydown_locked_ctrl` `|bias|/rng=0.96`, `RMSE/rng=1.14`; `σ=0.012` collapses `R²` to `-7.91` / `-22.71`). **No CUSUM detector built.**
- [x] **3) H2 5-fold untuned LOOO + calendar linear interpolation baseline (`run_real_h2_kfold.py --skip-fit` → `outputs/h2_kfold_untuned_looo_20261223/`, `420.99 s`, exit `0`):** **`94.1% GRA` (`688` obs, `11` sites) vs `5.9% CRO` (`43` obs, `3` sites)**. Untuned smoother loses to both single-date (`ALL -0.1301 [-0.1966, -0.0590]`) and strict LOOO calendar linear interp (`ALL interior n=523`: `lin=0.6037` vs `smooth_looo=0.8091`, **`ΔRMSE=-0.2054 [-0.2934, -0.1189]`**; `GRA -0.2157`; `CRO -0.1040`).
- [ ] **3b) H2 full converged 5-fold `L-BFGS-B` (`--jobs 5`, ~30–60 min) — ready for owner run:** command recorded in `experiments/13_kalman_smoother/FINDING.md` (`outputs/h2_kfold_converged_20261223`).
- [x] **4) Mead H4/H5 revised (`run_real_h4_mead.py` → `outputs/real_h4_mead_20261223/`, `43 s`, exit `0`):** **`Kc(linLAI) × ET0` (no WB) beats WB ET on RMSE in `6/6` site-years** (`ΔRMSE=-0.13..-0.83 mm d⁻¹` full; `-0.02..-1.33` Jul–Aug); baseline `r=0.798–0.859` proves WB `r=0.72–0.88` mainly reflects seasonal `ET0 × LAI` cycle. BADM confirms **`2020 US-Ne1` (maize) vs `US-Ne3` (soybean) (`+91.9%`) is CONFOUNDED and excluded**. Same-crop contrasts: `2017` maize `Ne1/Ne2 vs Ne3` `+16.1%/+32.5%`; `2020` soybean `Ne2 vs Ne3` `+41.3%`. `S` consistently labeled **the model's latent storage** (not soil moisture).
- [ ] **Deferred until after #1–#4:** CUSUM detector, Khuzestan dense seasonal run, and uncertainty/conformal calibration.


## Experiment 16 — SMAPVEX16 empirical leaf-water index discovery

- [x] Created independent experiment module `experiments/16_smapvex16_leaf_water_index/` with protocol, CPU-first analysis, Microsoft Planetary Computer point-chip acquisition, regression tests and visual QA outputs; merged PR #11 on 2026-12-23.
- [x] **Executed 2026-12-23** (`~/micromamba/envs/geo/bin/python experiments/16_smapvex16_leaf_water_index/src/run_experiment.py --input experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv --out experiments/16_smapvex16_leaf_water_index/outputs/smapvex16_v1`, `28.1 s`, exit `0`, seed `42`, 5 field-grouped folds): `n=57` clean leaf rows, `50` fields, `7` dates, `7/7` regression tests passed after fixing numpy 2.x test fixture, `ground_date` alias, and matplotlib 3.11 `boxplot(tick_labels=...)`.
- [x] **Result reviewed:** best grouped OOF model is `Baseline:GVMI_B8A_B11` (RMSE `0.2438 kg m⁻²`, R² `0.5705`, Spearman `0.8394`); sparse-Lasso candidate (`NDWI_B8A_B12`, `NDRE_B8A_B7`, `sq(NDWI_B8A_B12)`, `R_B2`, 4 terms) ranked 8/17 (RMSE `0.2589`, R² `0.5156`) and **FAILED the pre-registered promotion gate** (bootstrap CI vs `8/11` baselines includes zero; canola holdout R² `-1.34`). Retain existing baseline; no new index promoted. Artifacts in gitignored `outputs/smapvex16_v1/`; see `experiments/16_smapvex16_leaf_water_index/FINDING.md`.
- [ ] Independent validation still requires a separate untouched campaign: SMAPVEX16 results are selection-exposed because Experiment 11 used the same records.
- [ ] Optional follow-up: inspect visual QA figures; multi-seed / repeated grouped CV and crop-stratified calibration if a larger dataset arrives.


## Moved & repaired workstream — CWC identifiability (`proposal/identifiability/`)

- [x] **Moved (`git mv identifiability proposal/identifiability`), repaired & tested (2026-12-24):** fixed 3 mismatches (true `qmc.LatinHypercube` LHS, `(1 - weed_fraction)` gradient consistency with both `crop_share` & `total_pixel` columns, and `clean_to_stress` evaluation alongside `in_distribution_pooled`), added `geometry`/`noise_sigma`/`PARAMETERS_FULL`/`scenario_jacobian_at` (with MAP FIM) and `ccc_g_m2`/`weed_target_values`. Pytest with Exp 17: **22 passed in 21.48 s** (`micromamba geo`).
- [x] **Pilot executed (2026-12-24):** `proposal/identifiability/outputs/pilot_20261224/` (`--samples-per-scenario 50 --seed 42 --noise-sigma 0.003`, `21.54 s`, exit `0`, S2A v5 SRF `6bbac657...faca0`). See `proposal/identifiability/FINDING.md`.
- [ ] **Optional larger standalone run:** only if needed beyond Experiment 17 (`--samples-per-scenario 500` into a fresh output dir).
- [ ] **Deferred:** measured local weed/soil endmembers, two-layer crop/weed RT (Qiu et al., 2025), independent CWC validation.

## Experiment 17 — Stage-1 Target Feasibility, Sensitivity, Identifiability & Baseline Screening (Sentinel-2 L2A)

- [x] **Designed, implemented & tested (2026-12-24):** spec `docs/superpowers/specs/2026-12-24-target-feasibility-and-screening-design.md`, plan `docs/superpowers/plans/2026-12-24-target-feasibility-and-screening.md`. Covers WP0 (primary `Data/s2_l2a/`, secondary `Data/`/`data/`/`f0_20261222/`, all 17 Exp `01–16` dirs, 7 Desktop papers), WP1 (400–2500 nm curves, local Jac, PRCC incl. weed, 14-param Saltelli–Sobol + 500 bootstrap CIs, S2A/B/C SRF diffs), WP2 (`CORE_6`/`CANOPY_9`/`FULL_14/15` FIM + equifinality pairs), WP3 (`14`-param broad headline + geometry ablation + `9`-param clean→stress + OOD/corr-shift/weed across indices, vectorized LUT, `12×5n` `lbfgs` MLP, `ExtraTrees`), 12 PNGs, un-forced 7-criteria matrix. Pytest: **22 passed** (`test_core_and_contracts.py` **8 passed in 7.46 s** after fallback tweak).
- [x] **Pilot executed (2026-12-24):** `outputs/pilot_20261224/` (`70.06 s`, peak RSS `146.2 MB`, exit `0`, `12` PNGs).
- [x] **Main run executed & reviewed (2026-12-24):** `outputs/main_20261224/` (`--mode main --n-global-prcc 1000 --seed 42`, **`291.89 s`**, peak RSS **`162.21 MB`**, exit `0`, `12` PNGs, gitignored). Reviewed metrics + visually inspected Figs `02, 03, 04, 05, 06, 08, 10, 11`. Key findings: `CWC_green` (`R² 0.904`, Eq `p90 0.170`) & `CCC` (`0.852`, `0.251`) lead; `LAI` saturates (`4–6 R²=-1.46`, `6–8 -16.99`); **`S2C B5` SRF diverges `max 0.0306`**; **`LUT_top40` spread tracks `|error|` (`Sp 0.24–0.54`, cov90 `87.8–93.1%`) vs `MLP_12x5n` SD (`3.4×–5.2×` under-dispersed, `214/216` hit `max_iter=400`)**; `cos_sza` captures nearly all geometry gain; EcoFi has `0` post-2015 `lai` rows; `Data/s2_l2a/` holds `93–96` clear scenes at `cloud <= 1–5%`. See `experiments/17_target_feasibility_and_screening/FINDING.md`.
- [x] **Desktop papers synthesized (2026-12-24):** `docs/literature/papers/synthesis_2026-12-24_desktop_papers.md` + updated `docs/literature/full_text_catalog.md` (all 7 PDFs from `/home/mahdi/Desktop/papers/`, highlighting Hajeb 2023 Amir Kabir `R² 0.09–0.42` & `LSM % wb` unit trap, Qiu 2025 sugarcane weeds, Fang 2024, Filho 2025, Akbari/Hajeb 2025).
- [x] **Owner rule (`2026-12-24`):** ignore the `status` (`داشت`/`آیش`) attribute in `Farms.geojson` / `Farms_subset.geojson` (date unknown) and treat all farm polygons as active in all future runs (`main_20261224` intentionally not rerun).
- [x] **Owner decision recorded (`2026-12-25` in `STATUS.md`):** anchor = **`CWC_green = 10·Cw·LAI` (`kg m⁻²` ground**, unit typo `g cm⁻²` corrected & logged); secondary = **`CCC = 0.01·Cab·LAI` (`g m⁻²`)**; frozen model = **`LUT_top40`** (Exp 17 `main_20261224`, no MLP rerun); uncertainty = **`LUT_top40` spread**; abstention = **`CWC_green_sd_lut > 0.2888 kg m⁻²`** (`q90` of Exp 17 `test_id_sigma003`, where `[p05,p95]` cov = `93.13%`), plus companion diagnostic `recon_rmse_std > 0.3277` (`q99`).

## Experiment 18 — Frozen `LUT_top40` Khuzestan Presentation Package (2020–2021 S2 L2A, L1/L2 Only)

- [x] **Designed / implemented (`2026-12-25`):** `experiments/18_khuzestan_cwc_presentation/` (`README.md`, `PROTOCOL.md`, `pyproject.toml`, `src/{frozen_lut,verify_data,plots,run_experiment}.py`, `tests/test_exp18.py`). Read-only over `/home/mahdi/RS/Thesis/Data/s2_output/` + all `490` `Farms.geojson` polygons (`status` unused). Focused tests: `pytest` **4 passed in 21.75 s** (incl. exact `< 1e-12` reproduction of Exp 17 `LUT_top40` and `cKDTree` vs brute force).
- [x] **Executed (`2026-12-25`):** `micromamba run -n geo python experiments/18_khuzestan_cwc_presentation/src/run_experiment.py --out experiments/18_khuzestan_cwc_presentation/outputs/main_20261225` → exit `0`, **`281.19 s`**, peak RSS **`797.84 MB`**, `seed=42`, Python `3.11.18` (`geo`), S2A v5 SRF `6bbac657...faca0`. Artifacts under gitignored `outputs/main_20261225/`.
- [x] **Results reviewed (`2026-12-25`):** visually inspected all 4 PNGs (`fig_a..fig_d`) and compact tables. Key L1/L2 findings: `97` dirs = `96` unique dates (dup `2021-12-26`: PB `04.00` vs `03.00` disagrees on `21.1%` SCL); `2020-07-14` (`cloud=0.0609 > 0.05`, `run_summary.json` used `0.10`); missing `B1/B9/B10/qa60.tif/MTD_TL.xml/BOA_ADD_OFFSET`; `154` clear `R>1` px masked (`0` negative, `0` `DN==0`); `SCL 7` hits `26–36%` in winter; farm-mean `CWC_green` `0.078–0.460 kg m⁻²` (median farm coverage `100%`, min `99%`). **Major diagnostic:** spread-only `CWC_green_sd_lut > 0.2888` abstains **`0.58%`** vs **`33.97%`** `recon_rmse_std > 0.3277` (`93.0%` on `2020-09-02` `B2` haze spike driving spurious `−44%` 5-day drop!). Domain gap: `B4 +0.100`, `B8A −0.120`, `B12 +0.094` (`100%` of dates). See `experiments/18_khuzestan_cwc_presentation/FINDING.md` and `outputs/main_20261225/tables/compact_summary_table.md`.
- [x] **Credibility pass implemented, tested & executed (`2026-12-25`, commit `5f9b958` rules):** `src/credibility_pass.py` + `tests/test_credibility.py` (**7/7 pytest passed in 23.34 s**). Executed into `outputs/credibility_20261225/` (`356.63 s`, RSS `797.83 MB`, exit `0`; `main_20261225/` untouched). SRF `S2A/B/C` confirmed; `95/97` XML exact + misplaced `N0400` XML in `2021-12-26 6T182320` caught & cross-matched by `PRODUCT_URI`. Post-hoc per-unit `LUT_top40` PRIMARY (`Δ = −0.0003 kg m⁻²` vs frozen S2A; `−0.0006` on 54 S2B dates). Combined abstention (`SD>0.2888 OR recon>0.3277`) drops `35.23%` vs `0.51%` spread-only; `B2>0.08` flags `96/96` dates (bare-soil confounding; flag only, NOT dropped). `2020-07-14` kept IN (in-farm cloud `6.10%` flagged). `2021-12-26`: `PB 03.00` primary (`0.1430`), `PB 04.00` sensitivity (`0.1389`). Committed compact tables/CSVs/JSONs (`447 KB`, `.gitignore` override for those explicit files; PNGs/`.npz`/`.csv.gz` & `exp17` omitted).
- [ ] **Next concrete action (owner review):** regenerate custom figures from committed CSVs (e.g., adjusting or separating bare-soil vs haze flag from `B2 > 0.08`), or decide on `19_+` (`Cbrown`/soil prior expansion, dust-aware weighting, local destructive validation). No Khuzestan accuracy claims permitted.

## Experiment 19 — Prior-constrained PROSAIL inversion (2026-12-26 night)

- [x] **Designed, implemented, executed & reviewed (2026-12-26):** `experiments/19_prior_constrained_inversion/` — documented sugarcane priors as distributions (`src/priors.py`: local bare-soil psoil/rsoil from 369k S2 pixel-obs, LOPEX/ANGERS published leaf stats, literature LAI stage mixture, erectophile lidfa, Car conditional on Cab) vs broad-range LUT baseline and NDII/GVMI/CIrededge. Seed 20261226, n_train 8000/arm, synthetic 30 s, real 427 s, Python 3.12.3 (`data/priors-env`). OSSL v1.2 downloaded to `~/workspace/RS/Thesis/data/priors/`; EcoFi Dataverse unreachable and EcoSIS login-walled that night (documented in FINDING.md).
- [x] **Result reviewed:** synthetic truth-inside-prior CWC R² 0.80→0.92, CCC 0.71→0.90; shifted/broad truth B_prior loses and biases low; ranking Spearman 0.91–0.98 everywhere. Real 490 farms × 96 dates: priors did NOT reduce CWC underestimation vs SL2P (0.219 vs broad 0.246 vs SL2P 0.565 kg/m²), abstention 53%→84%, dust day ~98–99% abstained both arms. Domain gap, not prior width, binds absolute scale. See `experiments/19_prior_constrained_inversion/FINDING.md`. No Khuzestan accuracy claim.
- [ ] Download EcoFi (Dataverse retry) for empirical LAI stage priors; send TRY request (owner); domain-gap / sugarcane-structure calibration next.

## Experiment 20 — Domain-gap repair + SL2P audit (2026-12-26 night)

- [x] **Designed, implemented, executed & reviewed (2026-12-26):** `experiments/20_domain_gap_repair/` — SL2P audit (ATBD/fastsl2p/validation literature), distance/band variants, pixel-level test, prior v2 (flat targets, real geometry), SL2P-like prior arm, domain randomization (bare-soil spectral mixing/shadow/haze ablation), ExtraTrees/MLP comparison. Seed 20261227, n_train 40000/arm, Python 3.12.3 (`data/priors-env`).
- [x] **Result reviewed:** soil mixing is the dominant repair — final CWC 0.219→0.447 kg/m² (SL2P 0.565), CCC 0.368→0.702 g/m² (SL2P 0.672), farm Spearman 0.969/0.987, regional Pearson 0.978, bare-soil anchor 0.031 vs SL2P floor 0.344, stable across 2020/2021. Synthetic mixed-truth RMSE halves; pure-truth price reported. See `experiments/20_domain_gap_repair/FINDING.md`. No Khuzestan accuracy claim; SL2P is not ground truth.
- [x] **Pixel-level final model on all 96 dates executed & reviewed (2026-12-27):** `src/pixel_run_96.py` + `src/pixel_validate_maps.py`; 96/96 dates, 26.8M in-farm pixels, 0 failures, ~31 min, Python 3.12.3 (s2-data venv). Pixel CWC 0.440 vs farm-mean 0.441 vs SL2P 0.563 kg/m², farm Spearman 0.968/0.987, bare anchor 0.035 vs 0.341, pixel abstention 29.0% overall / 80.1% dust day (farm-calibrated thresholds; recalibration noted). Outputs in `~/workspace/RS/Thesis/data/pixel-run-96/` (outside Git), Persian maps fig4–fig6. See FINDING.md pixel section. No Khuzestan accuracy claim.
- [ ] EcoFi/TRY priors; locked ground validation; pixel-level abstention threshold recalibration.
- [x] **Calibrated pixel uncertainty, no masking (2026-12-27):** `src/pixel_uncertainty.py` + 3 tests passed; synthetic 5-fold crossfit + spectral stress calibration, expected-RMSE model from neighbour spread + spectral distance, three-level flag (good ≤0.12 / caution ≤0.18 / uncertain >0.18 kg/m² expected RMSE), 90% neighbour-distribution interval widened by distance (k=0.4, ~90% stress coverage). Sample dates only (2020-03-01, 2020-08-28, 2020-09-02, 2020-10-17) in `~/workspace/RS/Thesis/data/pixel-uncertainty-sample/`, verified identical to 96-date run values; fig7/fig8 Persian maps, nothing greyed. Full 96-date uncertainty product only when needed/for upload. See FINDING.md uncertainty section. No field accuracy claim.

## Overnight 2026-12-27/28 — Experiments 21-24 + backlog + integration

- [x] **Exp21 synthetic v3 executed & reviewed:** phenology-correlated parameters, real date/geometry/platform sampling, soil fraction falling with LAI, wet-soil SWIR darkening, residue endmember, shadow, rare dust, 20% flat-coverage arm; 50k, seed 20261228, 404 s, priors-env Python 3.12.3, 4 tests passed. NDVI-distribution KS 0.234→0.095, neighbour distance 0.061→0.052, bare anchor 0.031→0.017, rank vs SL2P 0.969→0.972; summer NIR still too dark (B8 bias +0.035) and dust-day value worse (0.697→0.776) — dust belongs in uncertainty flag, not value model. See `experiments/21_synthetic_v3/FINDING.md`. No field accuracy claim.
- [x] **Exp22 MLP hybrid executed & reviewed:** spectra(+indices) MLP ensemble (192,96) beats LUT clean synthetic CWC RMSE 0.078 vs 0.092, ties stress (spectra-only 0.124 vs 0.124), real rank/seasonal/bare/dust match-or-better; LUT features as MLP inputs hurt. LUT still wins CCC stress, stress interval coverage and honest flagging. Defensible architecture: MLP ensemble point estimate + LUT neighbour uncertainty/flag layer. 4 tests passed. See `experiments/22_mlp_hybrid/FINDING.md`.
- [x] **Integration — MLP retrained on synthetic v3 (2026-12-28):** `experiments/22_mlp_hybrid/src/integrate_v3.py`, 389 s. MLP v3 spectra+indices vs LUT v3 same split: clean CWC RMSE 0.141 vs 0.161, stress 0.178 vs 0.190; real mean CWC 0.415 vs 0.443, farm rank 0.978/0.991 vs 0.972/0.988, seasonal r 0.987 vs 0.978, bare 0.019 vs 0.016, dust jump +0.023 vs +0.101. No-dust arm similar (dust jump +0.025). v3 test is harder than v2; cross-distribution RMSE not comparable. Outputs `outputs/integration_v3_*.csv`.
- [x] **Exp23 temporal archetypes executed & reviewed:** 3 farm-year archetypes (22% low-cover, 42% autumn peak, 36% summer peak), phenology-matched synthetic trajectories (shape distance 0.076 vs i.i.d. LUT 0.121 vs real-real 0.031), uncertainty-weighted anomaly AUC 0.926 on synthetic dip injection; dust caught by flag, not dip score. 3 tests passed. See `experiments/23_temporal_archetypes/FINDING.md`.
- [x] **Exp24 heuristic learning researched + prototype:** HL is an agent-edits-code process, self-reported evidence, no licence in repo; rule-based prototype clean/stress CWC RMSE v1 0.099/0.185 vs MLP 0.081/0.246 vs LUT 0.093/0.183 — complement (interpretable baseline/features), not thesis backbone. See `experiments/24_heuristic_learning/FINDING.md`, `~/workspace/RS/Thesis/docs/heuristic-learning-fa.md`.
- [x] **Repo backlog audit + feasible fixes:** 62 open items classified (~14 already done unticked, 9 done, 8 covered by streams, 16 blocked, 7 guardrails, 8 open/optional); README SRF note corrected, sugarcaneRTM audit fixes A01/A02/C02/C03/D01/F01 verified, Exp04 tests 10 passed, literature verification (Mensah arXiv withdrawn — do not cite), TRY draft finalized not sent, EcoFi/LOPEX/ANGERS still blocked (network/login), F0 public check (GROUNDED EO open). Docs in `~/workspace/RS/Thesis/docs/`.
- [ ] Next: physical NIR brightening (leaf N/lidfa/stem-sheath) for v3 summer gap; fix negative f_trash in 5.2% of v3 parameter rows; final MLP+Lut-uncertainty architecture on v3-no-dust; EcoFi/TRY/EcoSIS owner actions; locked ground validation when owner inspects Hajeb data.

## Experiment 25 — PGML final architecture (2026-12-28/29)
- [x] **Synthetic v3.1 executed:** fraction bug fixed (0 negative in 60k), summer NIR brightening via lidfa/N/stem; B8 summer reconstruction bias 0.056→0.012, neighbour distance 0.052→0.048, KS 0.104 vs v3 0.095. See FINDING_V31.md.
- [x] **PGML model executed on v3 and v3.1:** aux physical targets + consistency/range penalties + weak augmentation + 8-seed ensemble. v3.1 locked test clean CWC/CCC RMSE 0.126/0.264, stress 0.151/0.313 (best stress; clean parity with Exp22-style MLP 0.126/0.262; LUT 0.135/0.278 clean, 0.156/0.326 stress). Real rank 0.982/0.995, bare 0.012, dust jump +0.013. See FINDING_MODEL.md.
- [x] **Uncertainty layer recalibrated on v3.1:** coverage 90.5% clean / 90.3% stress, flag class RMSE clean 0.059/0.148/0.213, stress 0.070/0.159/0.249, no masking. See FINDING_UNCERTAINTY.md.

## Experiment 26 — Closed-loop physics feasibility (2026-12-28/29)
- [x] **Prototype + CPU timing executed:** surrogate 13 s, constraint-only 7.9 s, closed-loop synthetic 21.7 s, +real unlabeled 72.8 s, full scale ~1.9 min, 26.8M-pixel inference ~1.7 min encoder; peak RAM 553 MB. Compute is not the bottleneck.
- [x] **Scientific test reviewed:** reconstruction slightly helps CWC, slightly hurts CCC; real consistency adds nothing on synthetic; wrong-params-good-spectrum confirmed via surrogate exploitation. Decision: conditional continuation, PGML Exp25 remains main architecture; acceptance criteria in ~/workspace/RS/Thesis/docs/pgml-closed-loop-plan-report-2026-12-29-fa.md. Literature: Zerah et al. 2024 is closest precedent; novelty claim bounded in closed-loop-literature-fa.md.
- [ ] Next: fuller nuisance-state surrogate (spectral error <0.01), full closed-loop ensemble vs PGML same protocol.

## Experiment 27 — PGML edge robustness (wave 1, 2026-12-29)
- [x] **Executed & reviewed:** 21 synthetic edge scenarios, 51k train / 5k test, 4-seed ensembles, priors-env Python 3.12.3, 946 s, 2 tests passed. PGML v3.1 catastrophic on noise spikes (CWC RMSE 85.9; LUT immune 0.168), wet soil 0.609, B11 dropout 0.447. v3.2-lite (35% targeted edge augmentation): clean 0.128 vs 0.125 (+1.9%, within acceptance), edge-mean excl. spikes 0.179→0.148, worst case 0.380; edge coverage still <90% on most scenarios. See `experiments/robustness/27_robustness/FINDING.md`. No field claim; no masking.

## Experiment 28 — Crop generalization candidates (wave 1, 2026-12-29)
- [x] **Executed & reviewed:** phenology-candidate classes outside sugarcane polygons (KMeans k=7, 9 dates 2020, 100 m blocks; candidates, NOT crop labels). Winter-cereal-like 462 ha: LUT CWC median 0.253 (2020-04-05), distance 0.089, 4% uncertain — plausible transfer with caution. Rice-like flooded 725 ha: distance 0.149, 68% uncertain — out-of-domain, flag correctly refuses; value not quotable as rice CWC. See `experiments/robustness/28_crop_generalization/FINDING.md`. No field/crop claim; no masking.

## Experiment 29 — Input guard + edge-aware uncertainty (wave 2, 2026-12-29)
- [x] **Designed/implemented:** `experiments/robustness/29_input_guard_uncertainty/` (`src/guard.py`, `src/run_exp29.py`, `tests/test_guard.py` 6 passed). A=v3.2-lite replicate, B=+deterministic input guard (train-feature + inference), C=edge-aware uncertainty recalibration on disjoint 4k calibration split, thresholds 0.12/0.18 unchanged. Run: `~/workspace/RS/Thesis/data/priors-env/bin/python experiments/robustness/29_input_guard_uncertainty/src/run_exp29.py`. Synthetic only; no masking; no field claim.
- [x] **Executed & reviewed (2026-12-29, resumed from member cache after cron timeout):** acceptance all met. Clean B 0.1274 vs A 0.1277 (−0.26%); strong spikes A RMSE 17110–36194 (max |pred| 1.3e6) → B 0.167–0.255 bounded; edge-aware coverage 0.769→0.908 (CCC 0.904) at +35% median width, uncertain share 27.8%→35.7%; wet-soil coverage still 0.701, B11-dropout flag still weak. See FINDING.md. No field claim; no masking.

## Experiment 30 — Multi-crop synthetic proxies (wave 2, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/30_multicrop_synthetic/` (`src/multicrop.py`, 4 tests passed; member cache + thread caps added wave 2). v3.3-multicrop (17.5% edge + 17.5% flooded/senescence/wet-soil proxies) vs v3.2-lite, same budget, priors-env Python 3.12.3, 337.6 s. Synthetic: flooded 0.203→0.126, clean 0.1277→0.1272; spikes worsen 0.189→0.719 (guard's job). Real rice-like candidate: distance 0.140→0.142, uncertain 75.0%→77.2% — transfer acceptance FAILED, proxy ≠ real flooded manifold; farms/bare unchanged. See FINDING.md. Proxies only; no crop labels; no field claim; no masking.
- [ ] Next (wave 3 candidates): combined v3.3 + Exp29 guard/recalibration as one version; real flooded endmember from candidate spectra (self-supervised, no labels) or PROSAIL water background; wet-soil physics in synthetic observation model; band-dropout detection feature for flag.

## Experiment 31 — Combined guard + multi-crop candidate (wave 3, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/31_combined_guard_multicrop/` (`src/run_exp31.py`, 6 tests passed; inference-only from Exp30/29 member caches, no retraining, priors-env Python 3.12.3, 86.8 s). v33_guard = v3.3 multi-crop members + Exp29 guard at inference + recalibration with band-dropout feature (ablation without it in same run); v32_guardB reference. Acceptance 4/5: noise spikes 0.719→0.168, strong spikes bounded 0.177–0.277 (raw 7623–16122), flooded proxy kept 0.126, pooled coverage 0.900; clean +1.15% narrowly misses +1% criterion (inference-only guard cost; dust 0.138→0.181, B11 point 0.248→0.290). Wet-soil coverage 0.698 and B11 coverage 0.767 (ablation 0.750; feature helps modestly) below 0.80 target. Real candidates: values/distances unchanged (farms 0.840/0.060, bare 0.034, rice-like dist 0.142 uncertain 77.2%→82.2%); recalibrated flag over-flags real senesced spectra (winter-cereal Aug uncertain 1.5%→47.2%). See FINDING.md. Synthetic/candidate only; no crop labels; no field claim; no masking; not committed/pushed by run.
- [ ] Next (wave 4 candidates): retrain v3.3 with guard at training-feature level (Exp29 B recipe) + same acceptance; wet-soil physics in synthetic observation model; stronger dropout signal or accept 0.77; domain-gap-aware flag calibration check for real spectra.

## Experiment 32 — Guard at training level + wet-soil audit + real flag gap (wave 4, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/32_guard_train_wetsoil_audit/` (`src/run_exp32.py`, 6 tests passed; retrained v3.3 with Exp29 arm-B guard at training-feature level, per-member cache in `outputs/cache/`, priors-env Python 3.12.3, 305.4 s). Acceptance 5/5: clean 0.1274 (+0.22% vs raw, was +1.15% inference-only), noise spikes 0.164, strong spikes 0.171–0.262, flooded proxy 0.117, pooled coverage 0.901; dust 0.181→0.148 vs Exp31. B11 coverage 0.778 and old wet-soil coverage 0.696 still below 0.80 target. Wet-soil audit: old whole-spectrum scenario error is inversely related to soil visibility (low f_soil RMSE 0.543/cov 0.484; dense canopy 0.583/cov 0.472) while physical soil-share scenario is 0.172/cov 0.879 overall and 0.184/cov 0.942 on dense canopy — coverage wall is predominantly a nonphysical-scenario artefact; retire old scenario from acceptance/calibration (labelled worst-case bound only, do not train on it), residual mid-f_soil weakness (0.205/cov 0.810) is real. Real flag gap: winter-cereal Aug over-flagging is 77% drop_b11-term driven; farms/rice-like are lut_sd driven. See FINDING.md. Synthetic/candidate only; no crop labels; no field claim; no masking.
- [ ] Next (wave 5 candidates): physical soil-share wet scenario in calibration+acceptance (replace old; physical saturated training copies without 0.25 floor); dropout-feature robustification A/B (cap z=3 and/or drop_b11 out of rhat) with predeclared synthetic-vs-real-flag trade-off; band-dropout training augmentation for B11 point error.

## Experiment 33 — Physical wet soil + flag A/B + band-dropout augmentation (wave 5, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/33_physical_wetsoil_flag_ab/` (`src/run_exp33.py`, 6 tests passed; arms A=Exp32 cache+physical calibration, B=physical wet training copies (no 0.25 floor), C=B+2,975 band-dropout copies; per-member cache, priors-env Python 3.12.3, 979.3 s; Exp32 reproduction exact). Acceptance B 6/7, C 7/7: clean A/B/C 0.1274/0.1271/0.1281, pooled coverage 0.906/0.906/0.904 at narrower width 0.374 (Exp32 0.409), physical wet coverage 0.852/0.840/0.828 (target ≥0.80 pass), B11 coverage 0.769/0.770/0.820. Physical wet training alone gave no wet improvement (honest negative); band-dropout augmentation cut B11 point 0.283→0.232 and collapsed real winter-cereal-candidate Aug uncertain 55.8%→6.1% while farms/rice-like stayed 46/65%. Flag A/B on B: cap z=3 acceptable synthetically but winter uncertain worse (68.0%, NNLS refit compensates); nob11_rhat winter 24.7% but B11 coverage loss 0.017 > predeclared 0.01 → base chosen by rule. Old wet scenario report-only nonphysical bound (cov ~0.67). See FINDING.md. Synthetic/candidate only; no crop labels; no field claim; no masking.
- [ ] Next (wave 6 candidates): flag variants refit on arm C + dropout dose ablation; physical wet rows in edge-augment copies (remove retained whole-spectrum rows); seed-variance check of B-vs-A/C-vs-B contrasts before locking candidate version.

## Experiment 34 — Full physical consistency + dropout dose + flag A/B on C (wave 6, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/34_full_physical_dropout_dose/` (`src/run_exp34.py`, 3 tests passed; B/C from Exp33 cache with exact clean reproduction 0.12710782170525353/0.12813983385544025, D=C recipe with 677 whole-spectrum wet rows in edge-augment copies made physical, E=D with half-dose 1,488 dropout copies; per-member cache, priors-env Python 3.12.3, 839.8 s). Acceptance D 7/7, E 7/7: clean B/C/D/E 0.1271/0.1281/0.1274/0.1268, pooled coverage 0.906/0.904/0.903/0.902, physical wet coverage 0.840/0.828/0.828/0.826, B11 RMSE/cov 0.283/0.770, 0.232/0.820, 0.233/0.823, 0.260/0.801. Full physical consistency improves clean (paired member diff −0.0009±0.0004, 4/4 seeds) but not physical wet (noise); report-only nonphysical bound degrades (D 0.509/cov 0.471) as nothing trains on it. Half dose recovers clean/flooded but loses B11 (member diff +0.0253±0.0045, 4/4) and real winter-cereal-candidate Aug uncertain returns to 46.3% (D base 3.2%) — full dose justified. Flag A/B on C: nob11_rhat now acceptable (B11 cov loss 0.007 ≤ 0.01, winter 1.3%); on D nob11 chosen by rule (winter 0.22%, B11 cov 0.815; base 3.2% disclosed as conservative alternative). Lock candidate for 08:00 report by predeclared rule: **D + nob11_rhat flag**. See FINDING.md. Synthetic/candidate only; no crop labels; no field claim; no masking.
- [x] Next (wave 7): done as Experiment 35 below.

## Experiment 35 — Frozen inference bundle D + nob11_rhat (wave 7, 2026-12-29)
- [x] **Designed/implemented & executed & reviewed:** `experiments/robustness/35_frozen_bundle_d_nob11/` (`src/inference.py` standalone loader, numpy+scipy only; `src/run_exp35.py`, 4 tests passed, priors-env Python 3.12.3, 24.0 s; no retraining/refit). Bundle `outputs/bundle/pgml_d_nob11_bundle.npz` 9,000,236 bytes (sha256 in committed `bundle_manifest.json`; bundle itself local-only, not committed) freezes D members (seeds 700–703, from Exp34 cache) + Exp29 guard + 71,825-row LUT reference + CWC nob11_rhat calibration (read from Exp34 flag_ab.csv) + CCC base calibration (Exp34 summary.json). Acceptance 9/9 predeclared, reproduction exact (all diffs 0.0): separate-process load max diff 0.0; clean CWC RMSE 0.12743936071802434, pooled coverage 0.900756, B11 RMSE/coverage 0.232712/0.8152, physical wet RMSE/coverage 0.179360/0.819, clean coverage 0.9336. Smoke test sample dates only (2020-03-01/04-05/08-28/10-17, all 21,462 blocks/date, zero NaN/masked; full 96-date product NOT produced): Aug uncertain farms 48.62%, bare 0.26%, winter-cereal candidate 0.22%, rice-like candidate 67.31%, matching Exp34 exactly. Honest gaps unchanged: wet-proxy coverage 0.758 base / 0.748 nob11, no whole-spectrum-darkening robustness (0.509/cov 0.471 base), rice-like median shift 0.604→0.719 not quotable, winter flag ≈0 under nob11 vs base 3.2% conservative alternative. See FINDING.md. Synthetic/candidate only; no crop labels; no field claim; no masking.
- [ ] Next: 08:00 integrated morning report (versions+numbers, generalization, ranked agricultural applications, exact thesis titles, checked figures/files), then remove hourly job pgml-hourly-overnight-2026-12-29.

## sugarcaneRTM — future work only (owner decision, 2026-12-29)
- [x] Renamed `sugercaneRTM/` → `sugarcaneRTM/` and updated all references (docs, audit scripts, Exp01 test, Exp18 source, this file).
- [ ] **Future work, do not develop now:** sugarcaneRTM (sugarcane-aware RTM: row structure / stalk / weed extensions) is explicitly deferred by the owner as currently too ambitious for him («sugarcaneRTM کلا باید اصلا در آینده انجام بشه، الان برای من زیادی جاه‌طلبانست»). Roadmap stays in `docs/sugarcanertm_development_roadmap.md` for when he reopens it; no implementation, experiments or claims until then.
