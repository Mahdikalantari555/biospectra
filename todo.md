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
- [x] Verify geometry/soil/cross-model scenarios, prior sensitivity, noise assumptions, uncertainty calculation, empirical coverage, Jacobian diagnostics and profile-likelihood analysis. Fix demonstrated scientific/performance defects; record any scientifically meaningful design change in FINDING.md.
  -> Executed the pre-registered five arms only. 2 failed fits (cross 18,
  combined 17; 0/3 starts) and 5 Cw boundary hits (matched 20, geometry 20,
  cross 4/20, combined 4) are flagged/counted. Cross-model is the only
  single-factor perturbation whose paired ΔMAE 95% CI excludes 0
  (+0.00196 cm, CI [+0.00054,+0.00338]); combined +0.00133 (CI includes 0).
  Coverage 0.79–0.96 vs nominal 0.95. Prior/noise sensitivity, profile
  likelihood, Jacobian rank/condition, detector sensitivity and covariance
  calibration are NOT done. See FINDING.md.
- [x] Record execution date, exact command, environment, seed, runtime, attempted/converged/failed/boundary-hit counts and artifact paths in FINDING.md and this TODO.
  -> Recorded in `experiments/03_robustness_benchmark/FINDING.md` (Results) and above.
- [ ] **Only after execution and scientific review:** change this experiment's status to completed/reviewed and summarize the finding. Synthetic evidence is not field validation.
  -> BLOCKED on the remaining audit items above (prior/noise sensitivity, profile likelihood, Jacobian diagnostics, detector run, arm-configuration test); status stays "executed, review partial".

### Experiment 05 — independent measured leaf EWT

- [x] Verify at least 3 GB free disk space (4 GB recommended); use micromamba `geo`.
  -> 310 GB free on `/home` (`df -h`); documented ~3 GB budget sufficient.
- [x] Download Dryad archive (~1.47 GB) plus Zenodo SAIHANBA canopy CSV (~131.2 KB); command:
  `micromamba run -n geo python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source all --include-dryad-archive`
  -> Zenodo CSV already valid (131,212 bytes). Dryad metadata retrieved (v6,
  CC0, 1,474,946,082 bytes) but `/download` returns HTTP 401: Dryad requires
  login. Nothing downloaded. **Blocker: log in to Dryad and download
  `README.md` + `Tracking_plant_condition_Dryad.zip` from the landing page
  into `data/raw/dryad_4qrfj6qr3/`, then rerun acquisition/inspection.**
- [x] Do **not** download optional Zenodo PROSAIL/PROSCALE synthetic CSVs (~4.2 GB total) unless separately justified.
  -> Confirmed not downloaded.
- [x] Inspect archive and run intake tests:
  `micromamba run -n geo python experiments/05_independent_ewt_validation/src/inspect_datasets.py`
  `micromamba run -n geo python -m pytest experiments/05_independent_ewt_validation/tests -q`
  -> inspect reports 2 files (acquisition report + Zenodo canopy CSV only;
  no Dryad archive); 3/3 tests pass. Intake is structural only.
- [ ] BLOCKED: obtain Dryad `README.md` + zip after login, then verify Dryad README, physiology workbook schemas, campaign/date plant-order tables, five-scan mapping and plant-code join. Confirm measured EWT field (g cm⁻²); do not substitute RWC/LWC/water potential.
- [ ] Build an auditable sample-to-spectrum manifest and exclusion report. Average five technical scans only when the published scan-order mapping is verified. Compare reported EWT with (FW-DW)/area as a unit/definition consistency check.
- [ ] Run leaf-level PROSPECT-D inversion on verified measured spectra; convolve the same spectra to Sentinel-2 S2A MSI bands and compare on identical biological samples and grouped splits. Never split technical scans across train/test.
- [ ] Report hyperspectral vs MSI bias/MAE/RMSE/R², grouped split, convergence, boundary hits, sample exclusions, runtime and artifact paths in `experiments/05_independent_ewt_validation/FINDING.md`.
- [ ] Keep Dryad leaf-level findings separate from Zenodo canopy reference and existing exploratory LOPEX results. Do not claim Khuzestan sugarcane canopy or Sentinel-2 field accuracy.
- [ ] Update this TODO at each state transition; mark complete only after data linkage, execution and scientific review.

## Experiment 04 — completed local run (2026-12-19; verify artifacts remain local)

- [x] Trained CWC MLP ensemble on 80,460 synthetic PROSAIL-D samples; 12-member ensemble, seed 42.
- [x] Ran LUT vs MLP benchmark on 5,000 synthetic holdout cases. Results: MLP MAE 0.304 vs LUT 0.424 kg/m²; RMSE 0.440 vs 0.629; R² 0.752 vs 0.492; throughput ~399,548 vs ~106,627 px/s.
- [x] Ran vectorized full-scene retrieval; `cwc_retrieval.tif`, quicklooks and `run_metadata.json` in `experiments/04_real_sentinel2/outputs/scene_full/`.
- [x] Corrected the angle-encoding test expectation and CLI entrypoint; 10/10 focused tests passed.
- [ ] Scientific limitation remains: synthetic holdout is not field validation; nominal near-nadir viewing geometry was used because product metadata did not provide view angles. Do not make a quantitative accuracy claim.

## Experiment 04 — remaining workstation / validation actions

- [ ] Confirm full-scene input product, reflectance preprocessing, cloud/shadow mask and geometry provenance; revisit nominal view geometry before accuracy interpretation.
- [ ] Obtain independent local leaf EWT (fresh/dry mass + leaf area) and compatible LAI/canopy reference for CWC validation.
- [ ] Keep leaf Cw/EWT, leaf-canopy CWC and total vegetation water distinct; current CWC excludes stem/sheath water.

## Current priority: Scientific Audit

- [ ] A — Reproducibility and clean-checkout run.
- [ ] B — Independent forward-physics verification and units.
- [ ] C — ESA SRF/ISRF provenance and observation-operator validation.
- [ ] D — Hierarchical inversion, prior sensitivity and uncertainty calibration.
- [ ] E — Cross-model, soil, geometry, detector and field validation.
- [ ] F — Final scientific assessment and supervisor review.

## Rules

- Preserve Experiment 01/02 baselines and historical outputs.
- Same-model synthetic recovery is not independent validation.
- Do not claim local sugarcane accuracy without independent local reference data.
- Keep raw datasets outside Git and preserve immutable run artifacts.
- Every experiment needs a `FINDING.md`; every run needs exact command, environment, seed, runtime and artifact locations recorded here.
