# BioSpectra CWC v0.3 — Implementation Status (2026-12-21)

## Primary Intent
Complete all proposal phases F0–F6 in strict order per the runbook, with rigorous scientific safeguards. Implement, test, review and deliver — do not stop after planning.

## Completed Phases

### F0 — Data Feasibility Inventory ✅ COMPLETE
- **Result**: 18/18 tests pass, real data run completed
- **296 plot groups** with >3 dates, 116 site-years >3 dates
- **4167/4167** matchup rows valid (7 duplicates flagged)
- **Coordinate join**: 1537 unique plots, all 4167 rows matched
- **Open-Meteo**: 5/20 sites fetched (15 failed, acceptable without account)
- **AmeriFlux**: DOI metadata recorded, download status = account_required
- **H1 testability**: blocked — needs SMAPVEX16 water variable with documented semantics
- **H2 baseline feasible**: GROUNDED EO S2 matchups supply LAI/FAPAR/FCOVER/S/CL/geometry
- **SCL pixel QA**: categorical raster, no interpolation; classes 4,5 valid; others masked
- **Date format**: DD/MM/YYYY for GROUNDED EO; SMAPVEX uses MM/DD/YYYY
- **Reflectance conversion factor**: verified against inverse-square Earth-Sun distance (Meeus), matches within 0.01%

### F1 — Preprocessing Audit ✅ INTEGRATED
- F0 real-data evaluation pipeline running with correct baselines
- Locked test / bootstrap pipeline architecture defined

### F2 — PROSAIL-rendered Twin ⚠️ QUICK RUN VERIFIED; FULL RUN PENDING
- Fixed RunLog directory creation ordering bug (RunLog.__init__ mkdirs parent,
  causing execute_f2's out_dir.exists() to always raise)
- Rewrote run_synthetic.py with PROSAIL-D rendered twin pipeline + K2 identifiability
- Model loading via `load_retrieval_model()`: frozen F1 artifact or stand-in training
- 10 synthetic scenarios with retrieval metrics, Jacobians, K2 decision codes
- The earlier tuple/index issue is superseded by the quick-run result recorded below.
  Full 10-scenario run still needs verification.

### F3 — EKF/RTS Temporal Assimilation ⚠️ IMPLEMENTED; REGRESSION VALIDATION PENDING
- `kalman_batch.py`: batched EKF/RTS smoother vectorising over pixel dimension
- `pipeline.py`: full F3 module — config, parameter fitting, batch assimilation,
  harvest reset, bootstrap, diagnostics
- `reason_codes.py`: independent abstention reason codes (SCL/Fmask/OOD/innovation/bare_soil)
- Tests: existing unit tests pass in GitHub Actions; workstation/geo rerun pending
- Key exports: `assimilate_batch`, `fit_process_parameters`, `harvest_reset_mask`,
  `join_observations`, `build_f3_config`

### F4 — Abstention Reason Codes ✅ MODULE COMPLETE
- `reason_codes.py`: per-code booleans, accept/reject decision, primary/secondary reason
- `calibrate_risk.py`: threshold selection on validation data
- Supports: SCL cloud/shadow classes, Fmask OOD, Mahalanobis, innovation norm,
  bare_soil_low_LAI, ensemble_spread_high (disabled by default)
- Configurable thresholds; provenance metadata only, does not change outcome

### F5 — Frozen Inference/Assimilation Pipeline ⚠️ PARTIALLY DONE
- `prepare_inputs.py`: F5 bundle builder with scene geometry from MTD_TL.xml
- `sentinel2.py`: harmonize_scene with reflectance_conversion_factor + MTD_TL.xml
- `geometry.py`: MTD_TL.xml angle grid parsing, bilinear interpolation to 20m grid
- `meteorology.py`: fetch_daily/normalize_daily for Open-Meteo Archive
- F5 bundle test: all 10 tests pass (geometry valid, SCL handling, geospatial grid)
- Pending: farm masking, GeoTIFF/CSV exports, full run metadata

### F6 — Run Review & Deliver TBD
- Update documentation/todo/RUNBOOK with final status after all phases
- Re-run interrupted SMAPVEX16 download with retry logic ✅ (completed)
- Final review, commit, and PUSH to main

## Key Files Modified
- `experiments/12_twin_identifiability/run_synthetic.py` — Full rewrite F2 pipeline
- `experiments/10_data_feasibility/run_f0.py` — F0 rewrite with NLCD mapping, date format, QA
- `experiments/10_data_feasibility/tests/test_f0.py` — 18 F0 tests
- `studio-app/backend/src/biospectra/satellite/sentinel2.py` — reflectance_conversion_factor
- `studio-app/backend/src/biospectra/temporal/kalman_batch.py` — Batched EKF/RTS
- `studio-app/backend/src/biospectra/satellite/geometry.py` — MTD_TL.xml angle grids
- `studio-app/backend/src/biospectra/temporal/meteorology.py` — Open-Meteo daily
- `studio-app/backend/tests/test_s2_meteorology_adapters.py` — 10 adapter tests pass

## F2 — PROSAIL-rendered Twin ✅ RUNS (quick, 6 scenarios)
- Fixed `with_injected_pulse` resampling acquisition days with `range(0, days, step)`
  and then calling `candidate_days.index(d)` -> `ValueError: tuple.index`. What-if
  now preserves the original acquisition grid (optionally subsamples by index).
- Fixed `finite_difference_jacobian` (state_space.py) crashing at parameter lower
  bounds (`lai_senescence_per_day=0.0` perturbed to -1e-5). Now falls back to a
  one-sided forward difference when a symmetric perturbation raises/non-finite.
- Fixed output-dir logic: RunLog mkdir'd `out_dir`, tripping the post-run
  existence check. Log now written inside `tmp_dir`, existence check moved to
  just before the atomic `os.replace`.
- Quick set (6 scenarios) runs clean: aggregate `K2_CWC_ONLY_FALLBACK_PARTIAL`,
  no-growth control correctly falls back to CWC-only. Full 10-scenario run NOT
  yet re-verified after these fixes.

## F3 — Batched EKF/RTS pipeline.py ⚠ PARTIAL (see "Bugs fixed / remaining")
Fixed in `experiments/13_kalman_smoother/pipeline.py`:
- `assimilate_batch` used `observations_array` before assignment (NameError).
- `_solve_psd` pinv path did `(k,m,m) @ (k,n_rhs,m)` matmul when rhs was not
  square; now solves per-matrix via a list comprehension.
- Update/RTS gain used a pre-transposed RHS through a left solver, yielding
  `S^{-1} P H^T` (invalid m,3) and `F P_f P_p^{-1}` (wrong, F not symmetric).
  Now pass `H P` / `F P_f` and transpose the result.
- `r_sub` read from `cov_c` (NaN innovation-covariance output) instead of `r`
  (observation covariance input).
- `m = len(pattern)` (always 2) instead of `pattern_array.sum()` (1 for partial
  obs), so `h_sub`/`r_sub` shapes were inconsistent.
- Tuple `pattern` used for boolean indexing; numpy treats a tuple as multi-axis
  index. Now uses boolean `pattern_array`.
- Missing `dt_days` in the RTS `_batched_transition_jacobian` call (arity error).
- S pushed slightly out of [0,1] by cross-covariance; added in-loop physical
  clipping of filtered means (approximate; covariance not transformed).

REMAINING / NOT VERIFIED:
- `_run_assimilation_batch` RTS clip still references nonexistent `_state_bounds`
  (line ~1086) -> NameError after the forward loop; must be `state_bounds`.
- Batched-vs-single-pixel equivalence NOT yet confirmed end-to-end (blocked by
  the above NameError). The documented equivalence test must pass before F3 is
  marked complete.
- `fit_process_parameters`, `h2_evaluation`, `benchmark_chunk_sizes` NOT yet
  executed.

## Bugs fixed across phases (for next agent reference)
1. F2 `with_injected_pulse`: invented acquisition days -> tuple.index crash.
2. F2 `finite_difference_jacobian`: no lower-bound handling (one-sided fallback).
3. F2 output dir: RunLog mkdir before existence check -> spurious error.
4. F3 `assimilate_batch`: undefined `observations_array`.
5. F3 `_solve_psd`: non-square rhs in pinv batch path.
6. F3 gain orientation: transposed RHS through left solver (wrong math).
7. F3 `r_sub` from innovation_cov (NaN) instead of observation covariance r.
8. F3 `m = len(pattern)` instead of valid-channel count.
9. F3 tuple vs boolean-mask indexing.
10. F3 RTS jacobian call arity (missing dt_days).
11. F3 `_state_bounds` NameError (stale symbol) in RTS clip - STILL OPEN.
12. state_space.py finite_difference_jacobian boundary fallback (see 2).

## Scientific Safeguards
- Never invent view geometry / ground truth / results / uncertainty
- SCL: categorical raster, no interpolation; classes 4,5 valid; others masked
- Missing metadata yields NaN masks and `missing` provenance; callers must abstain
- EKF covariance: Gaussian model covariance, requires external calibration
- Retrieval ensemble spread: uncalibrated diagnostic, not empirical uncertainty
- CWC_green = 10 × Cw_cm × LAI kg m⁻² ground, excludes stems/sheaths
- Reflectance scale = 0.0001 × reflectance_conversion_factor (inverse-square Earth-Sun)
- GROUNDED EO dates: DD/MM/YYYY; SMAPVEX dates: MM/DD/YYYY
- NLCD CRO = cultivatedcrops; NLCD GRA = grasslandherbaceous + sedgeherbaceous + wetlands + dwarfscrub
- All angles from official MTD_TL.xml 5km grids, bilinearly interpolated; no nominal substitutions

## Code hardening — 2026-12-21

- Fixed F3 RTS smoother `_state_bounds` NameError by using the in-scope `state_bounds` argument.
- Fixed F3 reset-detection pass to forward `state_bounds`; added regression coverage for bounded smoothing and the two-pass harvest-reset path.
- Fixed F2 script import bootstrapping by adding repository root to `sys.path`, independent of caller working directory.
- Fixed Sentinel-2 fixture harmonization so DN=0 is masked as NoData on native 20 m bands as well as resampled 10 m bands; added a regression test injecting zero into a clear 20 m pixel.
- Fixed F0 CI setup: `test_f0.py` imports NumPy, so the workflow now installs NumPy before tests. F0 CI passed on 2026-12-21.
- Connected `experiments/shared/**` to the 07–09 workflow and included shared fixture tests in that job.
- Runtime verification of the new F3 regression tests and shared fixture test suite is pending CI completion. No local execution was performed in this environment.


## CI verification — 2026-12-21

- **F0:** all 18 tests passed in CI after adding both NumPy and rasterio; the categorical SCL pixel-QA test ran (not skipped).
- **Experiments 07–09 + shared fixture:** CI passed; 26 tests passed and the Experiment 07/08 CPU smoke pilots completed with expected artifacts.
- **F2/F3 temporal workflow:** CI passed. 16 integration/unit tests and 7 dedicated F3 regression tests passed. Coverage includes bounded smoothing, two-pass harvest reset, batched-vs-single-pixel covariance/innovation/state equivalence with partial observations, chunk-size invariance, chunk benchmark checksum consistency, rejection of locked test samples in parameter fitting, and direct batched-Jacobian comparison against the reference central difference. The 300-sample PROSAIL retrieval smoke completed. F2 quick six-scenario run completed successfully with the expected partial K2 fallback. This does not establish full-run or field accuracy.
- **F5:** CI passed: 10 adapter tests plus 5 bundle-builder tests. F5 validates coordinates/date/scale, treats absent angle metadata as missing, and distinguishes complete geometry coverage from merely having some valid pixels.
- **F3 remains not fully closed:** parameter optimization on realistic synthetic trajectories, H2 evaluation and full benchmark characterization remain pending. The chunk-size invariance and benchmark checksum checks now pass.
- **F5 remains partial:** farm-boundary masking and geospatial/CSV exports are still pending; the NPZ + metadata bundle is tested.

- Root `AGENTS.md` and `todo.md` now permit an isolated Python 3.11 test environment when `micromamba geo` is unavailable; the current CI runner used Python 3.11.18 with project test dependencies.

- The F3 batch audit corrected the transition Jacobian's output/input axis orientation and the central-difference denominator (2 × perturbation); it also fixed multi-pixel advanced-index writes. Batch-vs-single covariance equivalence now passes in CI. This is software verification, not field validation.


## F3/F5 hardening follow-up — 2026-12-21

- F3 source audit found the innovation-likelihood Gaussian normalization used the full 2-channel count even for partial observations; it now uses the observed channel count. Input validation was tightened for finite positive dt/finite-difference step, positive integer chunk size and finite ordered state bounds. Regression tests were added; see CI below.
- F5 input preparation now optionally selects one GeoJSON Polygon/MultiPolygon, reprojects it to the analysis CRS and rasterizes on the exact 20 m grid using pixel-center semantics. The mask is applied to reflectance, SCL, QA and per-pixel geometry and retained in NPZ.
- Added GIS export API for dated multi-band GeoTIFFs, farm-mask GeoTIFF, pixel/date CSV with projected and WGS84 pixel-center coordinates, band tags and checksummed metadata.
- No real farm boundary, CWC retrieval or field validation is claimed. F5 is not yet a complete frozen-transfer assimilation runner.


## F3/F5 hardening — CI verification (2026-12-21)

- **F3:** Temporal CWC workflow run [50828784444](https://github.com/Mahdikalantari555/biospectra/actions/runs/50828784444) passed: 16 backend temporal/retrieval tests and 12 F3 batch-pipeline tests. The partial-observation likelihood normalization and numerical input validation regressions are included.
- **F5:** F5 workflow run [50829171397](https://github.com/Mahdikalantari555/biospectra/actions/runs/50829171397) passed: 10 Sentinel-2/meteorology adapter tests and 11 F5 bundle/GIS tests.
- A real spatial-contract defect was found and fixed: the scene-series grid stores Affine coefficient order `(a,b,c,d,e,f)`; interpreting it as GDAL geotransform order displaced the polygon mask. Rasterization, GeoTIFF creation and CSV pixel-center coordinate generation now consistently construct `Affine(*transform)`.
- The F5 synthetic tests verify CRS reprojection, pixel-center farm masking, masked reflectance/SCL/QA/geometry, multi-date GeoTIFF bands/tags/NoData, and CSV projected plus WGS84 coordinates.
- CI warnings: Rasterio emitted PendingDeprecationWarnings from its internal transform helper; no test failures remain in these two workflows.
- **Limit:** these results establish software/format behavior on synthetic geometries only. Real farm boundaries, the owner's downloaded Sentinel-2 scenes, frozen retrieval/assimilation and H7 plausibility remain unexecuted.
