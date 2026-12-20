# BioSpectra — TODO

> **Agent rule:** root `AGENTS.md` is mandatory. Use only micromamba `geo`; update this file at design, implementation, local execution and result-review transitions. Every experiment must have a versioned `FINDING.md`. Never mark a run executed until it has actually completed.

## Immediate workstation actions — Experiments 03 and 05

### Experiment 03 — robustness benchmark

- [ ] Pull branch `research/prepare-experiments-03-05` (or its merged commit) and verify `micromamba run -n geo python --version`; use no other Python environment.
- [ ] Review `experiments/03_robustness_benchmark/FINDING.md` and audit/fix scientific and performance issues before the main run.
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
- [ ] **Only after execution and scientific review:** change this experiment's status to completed/reviewed and summarize the finding. Synthetic evidence is not field validation.
  -> BLOCKED on the remaining audit items above (prior/noise sensitivity, profile likelihood, Jacobian diagnostics, detector run, arm-configuration test); status stays "executed, review partial".

### Experiment 05 — CANCELLED (2026-12-19)

- **Decision:** Cancel the independent measured-leaf EWT experiment. Dryad requires account login and has informed the user that dataset downloads will not be enabled for approximately three weeks; the API currently returns HTTP 401.
- **Reason:** The primary evidence source (Dryad leaf spectra + physiological workbooks) is unavailable. The available Zenodo SAIHANBA CSV is canopy-scale (17 forest samples), not leaf EWT, and cannot answer this experiment's research question.
- **Work completed:** acquisition metadata inspected; Zenodo contextual CSV retained; intake inspection completed; 3/3 intake tests passed. No Dryad archive was downloaded, no sample-to-spectrum join was built, and no PROSPECT-D validation was run.
- **Disposition:** Keep the experiment's scripts, metadata, and finding as an auditable cancelled record. Do not retry downloads, spend compute, or treat the Zenodo canopy CSV as a substitute. Reopen only if the user explicitly decides to resume after Dryad access becomes available.
- [x] Cancelled and documented; no further execution tasks are active.


## Experiment 04 — completed local run (2026-12-19; verify artifacts remain local)

- [x] Trained CWC MLP ensemble on 80,460 synthetic PROSAIL-D samples; 12-member ensemble, seed 42.
- [x] Ran LUT vs MLP benchmark on 5,000 synthetic holdout cases. Results: MLP MAE 0.304 vs LUT 0.424 kg/m²; RMSE 0.440 vs 0.629; R² 0.752 vs 0.492; throughput ~399,548 vs ~106,627 px/s.
- [x] Ran vectorized full-scene retrieval; `cwc_retrieval.tif`, quicklooks and `run_metadata.json` in `experiments/04_real_sentinel2/outputs/scene_full/`.
- [x] Corrected the angle-encoding test expectation and CLI entrypoint; 10/10 focused tests passed.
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

## Experiments 07–09 — implementation roadmap (2026-12-20)

- [x] **07 — Stability implementation committed:** Panels A/B/C runner, independent-design logic, coefficient/term/prediction outputs and synthetic scenario reporting added under `experiments/07_stability/`. Status: implementation present; tests and local pilot pending. Do not treat synthetic sensitivity scenarios as empirical crop priors.
- [x] **08 — Applicability implementation committed:** independent synthetic challenge generation, standardized kNN spectral-domain detector, validation-only threshold, per-sample reason codes and coverage-risk output added under `experiments/08_applicability_domain/`. Status: implementation present; tests and local pilot pending.
- [x] **09 — Real Sentinel-2 pipeline implementation committed:** B11-native 20 m raster alignment, band-specific L2A BOA offsets/quantification, optional SCL masking, frozen candidate + Experiment 08 detector, CWC/domain/NDMI/reason GeoTIFFs and scene manifest added under `experiments/09_real_sentinel2/`. Status: implementation present; no local scene inventory or execution has occurred; no ground truth or accuracy claims.
- [x] Initial software implementation delivered for 07–09; focused tests and CI workflow added. **NOT RUN locally:** mandatory `micromamba geo` tests, CPU pilots, full synthetic experiments and real-scene inventory. Review/fix any CI or local failures before marking ready-for-run. Full scientific gates remain those in `docs/experiments_07_10_implementation_plan.md`.

## Experiments 07–09 — implementation and verification status

- [x] **07 Stability implementation:** Panels A/B/C, frozen Experiment 06 NDMI comparison, repeated-seed and independent-triplet designs, Cw–LAI sensitivity, failed-run retention, alpha/convergence records, term inclusion and coefficient sign/magnitude summaries, performance distributions, paired bootstrap intervals, prediction agreement/spread and collinearity diagnostics.
- [x] **08 Applicability implementation:** independent latent-parameter oracle, kNN and IsolationForest spectral detectors, validation-only thresholds, parameter/joint extrapolation and spectral corruption challenges, false acceptance/rejection, coverage-risk diagnostics and frozen hash-checked kNN bundle.
- [x] **09 Sentinel-2 implementation:** L2A BOA scaling/offsets, B11-native 20 m alignment, source nodata handling, SCL QA and halo-aware cloud-edge buffering, frozen candidate/detector inference, CWC/NDMI/domain/reason/accepted rasters, input/SRF provenance and geometry metadata.
- [x] **09 multi-scene diagnostics:** scene summaries, optional GeoJSON zone summaries, negative-control classes and date-sorted temporal differences without interpolation.
- [x] Focused GitHub Actions tests and synthetic CPU smoke pilots passed on Linux/Python 3.11.18. Synthetic end-to-end Sentinel-2 raster integration test added.
- [ ] Run full local test suite and CPU pilots in the required Fedora `micromamba geo` environment; record wall time and peak RSS. CI is not a substitute for this local environment.
- [ ] Inventory local Sentinel-2 L2A scenes, choose a small scene/time-series subset, and run Experiment 09. No scene availability is assumed and no ground-truth CWC is available.
- [ ] Review all outputs and scientific decision gates before treating any experiment as ready for research interpretation.

## Experiments 07–09 — latest verification update (2026-12-20)

- [x] Experiment 07 GitHub Actions CPU smoke: 1 successful Panel A, 1 successful Panel B, and 5 successful Panel C sensitivity scenarios; n=32 train, n=16 validation/test/reference; 0 failures; 9.79 s wall time; 365,136 KB peak RSS on Ubuntu 26.04/Python 3.11.18. Synthetic software check only.
- [x] Experiment 08 GitHub Actions CPU smoke: n=16 training and validation; 2.13 s on Ubuntu 26.04/Python 3.11.18. The resulting thresholds are tiny-smoke diagnostics only, not production thresholds.
- [x] Experiment 09 synthetic GeoTIFF integration: 32×32 pixels on a 20 m EPSG:32631 grid; verifies SCL cloud masking, one-pixel cloud-edge buffer, DN=0 no-data rejection, accepted mask and raster CRS. Synthetic fixture only.
- [x] Experiment 09 SAFE input preparation: standard zero-padded band filenames, metadata/offset extraction, mean sun and per-band viewing-angle provenance, and explicit refusal to assume zero offsets for PB >=04.00 when the offset list is absent.
- [x] Latest GitHub Actions suite passed on commit 39640d0: 16 passed, 7 upstream Rasterio PendingDeprecationWarnings in 6.32 s; CPU smoke pilots passed, all four Experiment 07/08 plots were asserted, the Experiment 09 temporal plot was covered, and exclusive QA reason counts were tested.
- [ ] Mandatory local Fedora micromamba geo test suite and CPU pilots remain NOT RUN because this agent session has no access to the user's local environment.
- [ ] No real SAFE inventory, real-scene execution, or ground-truth CWC validation has occurred. These remain separate from software readiness.

- [x] Diagnostic visualizations added: Experiment 07 performance/term-inclusion plots (including Panel C), Experiment 08 score-distribution and coverage-risk plots, and Experiment 09 temporal zone plot when matplotlib is available. CI verification of these new plots is pending.
