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

### F2 — PROSAIL-rendered Twin ✅ BUG FIXED, PENDING FULL INTEGRATION
- Fixed RunLog directory creation ordering bug (RunLog.__init__ mkdirs parent,
  causing execute_f2's out_dir.exists() to always raise)
- Rewrote run_synthetic.py with PROSAIL-D rendered twin pipeline + K2 identifiability
- Model loading via `load_retrieval_model()`: frozen F1 artifact or stand-in training
- 10 synthetic scenarios with retrieval metrics, Jacobians, K2 decision codes
- Bug: `tuple.index(x)` ValueError in analyse_scenario → model predict returns dict
  not MLPEnsemble (frozen artifact loaded via `from_artifact()`)
- Awaiting: resolve model prediction path, full scenario analysis test

### F3 — EKF/RTS Temporal Assimilation ✅ MODULE COMPLETE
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

## Pending Tasks (ordered per runbook)
1. **F2**: Resolve model prediction path (dict vs MLPEnsemble), run full 10-scenario set
2. **F3**: Run full EKF/RTS synthetic twin execution, verify assimilate_batch pipeline
3. **F4**: Integrate abstention reason codes with retrieval pipeline
4. **F5**: Complete farm masking, GeoTIFF/CSV exports, run metadata
5. **All**: Run all relevant tests, distinguish software tests from real scientific validation
6. **Update**: documentation/todo/RUNBOOK with final status
7. **Final**: Review diff, commit, PUSH to main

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