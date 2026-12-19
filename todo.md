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


## New research priority: Experiment 06 — Sentinel-2 water-content index discovery

- [x] Write the multi-experiment research protocol: `docs/water_content_index_research_program.md`.
- [x] Create Experiment 06 design and pending scientific finding:
  - `experiments/06_water_index_discovery/README.md`
  - `experiments/06_water_index_discovery/FINDING.md`
- [ ] **06A — target/unit audit:** verify PROSAIL Cw unit, one-sided LAI convention, CWC conversion and current code before generating any target labels. Keep EWT, green CWC and relative Cw/CWC separate; physiological RWC is out of scope without FW/DW/TW measurements.
- [ ] **06A — official Sentinel-2 SRF:** inventory available ESA MSI SRF assets; verify platform/version and convolution implementation. Do not use the exploratory Gaussian approximation for final index discovery.
- [ ] **06B — baseline benchmark:** implement and test NDMI/NDII, explicitly defined NDWI variants, MSI, GVMI, NMDI, NDVI and selected red-edge controls; record exact formulas and avoid duplicate-name comparisons.
- [ ] **06C — sensitivity/feature screening:** controlled sensitivity to Cw/CWC vs LAI, Cab, Car, Cm, N, soil and geometry; freeze a compact feature grammar before symbolic search.
- [ ] **06D — symbolic discovery:** compare direct, structure-compensated and context-residual formula families; use grouped independent synthetic designs, protected operators, complexity penalty and repeated seeds.
- [ ] **06E — falsification:** noise, SRF/platform, soil, geometry, structure, LAI–Cw correlation and out-of-domain tests; preserve failures and boundary cases.
- [ ] **06F — target comparison:** compare EWT, CWC and normalized relative target separately; do not call normalized PROSAIL Cw physiological RWC.
- [ ] **06G — optional Landsat 8/9:** start only after Sentinel-2 discovery is stable; use official OLI SRFs and sensor-held-out transfer tests.
- [ ] **06H — real-scene plausibility:** apply the frozen candidate to screened Sentinel-2 time series with farm/year holdouts and negative controls. Without field observations, report plausibility only, not absolute CWC accuracy.
- [ ] All Python work must use `micromamba geo`; CPU-first pilot/profile before scaling; no raw data or bulk generated arrays in Git.
- [ ] No Experiment 06 module is executed yet. Update this TODO and `FINDING.md` only after real implementation/test/run milestones; never infer execution from documentation.

