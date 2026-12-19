# Experiment 03 — Scientific finding

**Status: Executed 2026-12-19 (main run `outputs/agent_main_20261219_r3`); scientific review partial — remaining audit items listed below. Synthetic evidence only.**  
**Environment:** mandatory `micromamba geo` (see repository `AGENTS.md`).  
**Evidence class:** controlled synthetic PROSAIL experiment; not field validation.

## Research question

How sensitive is hierarchical Sentinel-2 inversion of PROSPECT-D leaf water content (`Cw`) to observation-geometry mismatch, soil-property mismatch, forward-model structural mismatch, and combinations of these errors? How reliable are the current local uncertainty diagnostics?

## Hypotheses

1. Matched forward/inverse physics should provide the strongest internal-recovery baseline, but does not establish real-world accuracy.
2. Geometry and soil mismatch can bias Cw because Sentinel-2 bands contain coupled canopy/soil/geometry information.
3. PROSPECT-5 truth inverted with PROSPECT-D measures sensitivity to a selected leaf-model discrepancy; it is not a universal model-error estimate.
4. Combined mismatch may be worse than any single perturbation, but interaction effects must be measured rather than assumed.
5. Local Jacobian standard errors may fail to achieve nominal empirical coverage under nonlinearity, bounds, parameter confounding or model mismatch.

## Current implementation reviewed

Entry point: `src/experiment.py`; shared forward/inversion code: `../shared/retrieval_core.py`.

Existing scenario arms:
- `matched`
- `geometry_mismatch`
- `soil_mismatch`
- `cross_model` (PROSPECT-5 truth, PROSPECT-D inverse)
- `combined_mismatch`

Existing output includes per-case Cw/CWC, spectral RMSE, local SE, multi-start spread, success flags, summary metrics and plots. Existing defaults are 24 LHS samples, 3 starts and absolute reflectance noise sigma 0.001.

## Scientific and engineering audit requirements before accepting results

- [ ] Verify PROSPECT-D `Cw` unit and the CWC conversion contract against the pinned `prosail==2.0.5` implementation. Keep leaf Cw/EWT separate from canopy CWC.
- [ ] Verify the actual geometry convention and ensure the mismatch arm changes only the declared truth geometry while the inverse uses the documented assumed geometry.
- [ ] Verify soil mismatch is isolated in its single-factor arm and that combined mismatch is explicitly described as an interaction scenario.
- [ ] Add/execute prior-scale sensitivity (at least weak / medium / strong) without selecting the scale on test outcomes.
- [ ] Add/execute a spectral-noise sensitivity or justify the single noise level. If correlated noise is added, label its covariance model and do not call it generic sensor noise.
- [ ] Audit the local covariance calculation: the current Jacobian includes prior residuals, and covariance scaling/coverage interpretation needs derivation. Do not label its intervals calibrated before empirical coverage and uncertainty intervals are reported.
- [ ] Add profile-likelihood or equivalent constrained re-optimization for Cw on a representative subset; record optimizer success, nuisance re-optimization and boundary hits.
- [ ] Report scaled Jacobian rank/condition and parameter correlations across representative LAI regimes. A local rank result is not proof of global identifiability.
- [ ] Report fit failures, max-evaluation exits, parameter-bound hits and excluded cases. Never silently drop failed fits.
- [ ] Make repeated runs safe: use a fresh output directory and record exact command, source revision, package versions, seed, elapsed time and hardware.
- [ ] Profile CPU runtime before optimization. Preserve a small pilot first; increase sample count only after confirming runtime and correctness.

## Execution protocol

From repository root, first run a small smoke pilot (choose a new output directory):

```bash
micromamba run -n geo python -m pytest experiments/03_robustness_benchmark/tests -q
micromamba run -n geo python experiments/03_robustness_benchmark/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 6 --starts 1 --seed 42 \
  --out experiments/03_robustness_benchmark/outputs/agent_pilot_20261219
```

If smoke run is correct and CPU cost is acceptable, run the pre-registered main synthetic comparison (new output path):

```bash
micromamba run -n geo python experiments/03_robustness_benchmark/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 24 --starts 3 --seed 42 \
  --out experiments/03_robustness_benchmark/outputs/agent_main_20261219
```

Optional detector sensitivity is a separate perturbation and should be run only after the primary five arms pass:

```bash
micromamba run -n geo python experiments/03_robustness_benchmark/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --detector-npz experiments/shared/sentinel2_srf_v5/isrf_per_detector_s2a_v1.npz \
  --detector-cases 4 --samples 24 --starts 1 --seed 42 \
  --out experiments/03_robustness_benchmark/outputs/agent_detector_20261219
```

Do not run commands if their referenced detector file is absent; first inventory the repository and update this finding/TODO.

## Required report metrics

For every scenario and prior/noise arm where implemented:
- number of attempted, converged, failed and boundary-hit fits;
- Cw bias, MAE, RMSE, R², and 95% confidence interval for summary metrics where feasible;
- spectral RMSE and residual diagnostics;
- local SE and multi-start dispersion, clearly distinguished;
- empirical coverage with Wilson/binomial confidence interval and nominal interval level;
- scaled Jacobian rank/condition and key parameter correlations;
- profile-likelihood interval or explicit reason not estimable;
- wall time, per-fit timing, peak memory if practical, software versions and seed.

## Acceptance criteria

- The run is reproducible from the documented command in `geo`.
- All five scenario arms have the intended forward/inverse configurations, tested by unit tests or auditable run metadata.
- No fit failure or boundary hit is hidden; summaries reconcile with per-case rows.
- The report does not call local covariance a calibrated posterior or treat synthetic metrics as field accuracy.
- Findings state which mismatch is most consequential in the tested design, with uncertainty and sample-size caveats.

## Results

Executed 2026-12-19 in the mandatory `micromamba geo` environment.

**Environment:** Python 3.11.18, numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, prosail 2.0.5.

**Commands**

Pilot (smoke, 1 start):

```bash
micromamba run -n geo python experiments/03_robustness_benchmark/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 6 --starts 1 --seed 42 \
  --out experiments/03_robustness_benchmark/outputs/agent_pilot_20261219
```

Main (pre-registered 24 samples × 3 starts; output `r3` is authoritative):

```bash
micromamba run -n geo python experiments/03_robustness_benchmark/src/experiment.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 24 --starts 3 --seed 42 \
  --out experiments/03_robustness_benchmark/outputs/agent_main_20261219_r3
```

`agent_main_20261219_r2` was the first main run. It produced identical fits
(max |Δretrieved Cw| = 0.0 vs r3) but its summary counted failed fits in the
denominator and did not flag Cw boundary hits. I fixed the reporting only
(`experiment.py`: add boundary flags, compute summary metrics/coverage over
converged fits, report failed/boundary counts), then re-runs into `r3`. No
scientific design, prior, noise, seed or scenario setting was changed. The
old `r2` directory is retained.

**Runtime/resources:** r3 wall 18:44.66, peak RSS 227,924 KB, 120 fits
(~9.4 s/fit mean). Pilot wall 2:33 for 30 single-start fits (peak RSS
239,248 KB). Exit status 0 for both.

**Tests:** 3 passed. Two test-only fixes were required before the run:
`np.trapz` (removed in NumPy 2) → `np.trapezoid`, and an exact float
comparison for `cwc_kg_m2(0.015, 3.0)` → `pytest.approx`. Production code
already used `np.trapezoid`; no scientific code changed for the test fixes.

**Summary metrics (converged fits only; nominal 95% local-SE coverage):**

| Scenario | n | converged | failed | boundary hits | bias (cm) | MAE (cm) | RMSE (cm) | R² | coverage | success |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| matched | 24 | 24 | 0 | 1 | −0.00284 | 0.00430 | 0.00624 | 0.809 | 0.79 (19/24) | 1.000 |
| soil_mismatch | 24 | 24 | 0 | 0 | −0.00208 | 0.00417 | 0.00581 | 0.835 | 0.83 (20/24) | 1.000 |
| geometry_mismatch | 24 | 24 | 0 | 1 | −0.00380 | 0.00444 | 0.00641 | 0.799 | 0.79 (19/24) | 1.000 |
| cross_model | 24 | 23 | 1 | 2 | −0.00229 | 0.00592 | 0.00770 | 0.715 | 0.91 (21/23) | 0.958 |
| combined_mismatch | 24 | 23 | 1 | 1 | −0.00211 | 0.00566 | 0.00706 | 0.751 | 0.96 (22/23) | 0.958 |

Coverage Wilson 95% CIs: matched/geometry [0.60, 0.91], soil [0.64, 0.93],
cross [0.73, 0.98], combined [0.79, 0.99].

**Fit failures (2 of 120), retained in `case_results.csv` and excluded from r3 summary metrics:**

| Scenario | sample | truth Cw (cm) | retrieved Cw (cm) | spectral RMSE | local SE (cm) | successful starts |
|---|---:|---:|---:|---:|---:|---:|
| cross_model | 18 | 0.035673 | 0.049749 | 0.001094 | 0.019300 | 0/3 |
| combined_mismatch | 17 | 0.007812 | 0.012674 | 0.002226 | 0.011914 | 0/3 |

Both have low truth LAI (0.82 and 0.70). The r2 summary included them; its
cross MAE was 0.00626 and combined MAE 0.00563, versus 0.00592 and 0.00566
in r3. Per-case rows are unchanged.

**Cw boundary hits (5 of 120, all marked `success=True` but at a bound):**

| Scenario | sample | truth Cw (cm) | retrieved Cw (cm) | error (cm) | successful starts |
|---|---:|---:|---:|---:|---:|
| matched | 20 | 0.013038 | 0.0001 (lower) | −0.012938 | 3/3 |
| geometry_mismatch | 20 | 0.013038 | 0.0001 (lower) | −0.012938 | 3/3 |
| cross_model | 4 | 0.040774 | 0.0500 (upper) | +0.009226 | 3/3 |
| cross_model | 20 | 0.013038 | 0.0001 (lower) | −0.012938 | 2/3 |
| combined_mismatch | 4 | 0.040774 | 0.0500 (upper) | +0.009226 | 3/3 |

No failed fit is also a boundary hit. Sample 20 (low Cw) recurs in
matched/geometry/cross; sample 4 (high Cw, low LAI 0.82) recurs in cross/combined.

**Paired comparison vs matched (mean absolute-error difference, n=24, 95% t-CI):**

| Scenario | Δ MAE (cm) | 95% CI |
|---|---:|---|
| soil_mismatch | −0.000126 | [−0.000688, +0.000437] |
| geometry_mismatch | +0.000145 | [−0.000596, +0.000887] |
| cross_model | +0.001961 | [+0.000542, +0.003381] |
| combined_mismatch | +0.001331 | [−0.000057, +0.002719] |

Cross-model mismatch is the only single-factor perturbation whose 95% paired
interval excludes zero; combined is borderline; geometry and soil are
indistinguishable from matched on this design.

**Uncertainty diagnostics:** across 118 converged fits, mean local SE 0.00986 cm
(max 0.1066 at a boundary hit) versus mean multi-start SD ≈ 1e-6 cm (max 5e-6);
correlation 0.116. All successful starts effectively converged to the same
optimum, so multi-start SD is not an independent check of global optimum, and
the local Jacobian SE is not a calibrated posterior or empirical interval.

**Interpretation.** In this synthetic PROSAIL-D design, cross-model mismatch
(PROSPECT-5 truth inverted with PROSPECT-D) is the most consequential tested
perturbation, followed by combined mismatch; geometry and soil mismatch are
small on average. Local 95% intervals undercover in matched/geometry and
soil (point estimates 0.79–0.83; Wilson upper bounds ≤0.93), directionally
supporting hypothesis 5, but the intervals are wide and cross/combined include
0.95, so this is not a calibration demonstration. This remains synthetic
recovery evidence, not field accuracy.

**Artifacts:** `outputs/agent_main_20261219_r3/{case_results.csv,summary.json,cw_error_by_scenario.png,cw_recovery.png}`
and its log; pilot under `outputs/agent_pilot_20261219`; pre-fix run under
`outputs/agent_main_20261219_r2`.

**Remaining audit / not done in this run:**

- [ ] Unit or metadata audit that each scenario arm changes only the intended
      forward/inverse configuration (geometry, soil, PROSPECT-5 truth).
- [ ] Prior-scale sensitivity (weak/medium/strong) — only the default 0.35 was run.
- [ ] Spectral-noise sensitivity / correlated-noise covariance model — only σ=0.001 was run.
- [ ] Derivation/calibration of the local covariance; profile-likelihood or constrained
      Cw re-optimization on a representative subset.
- [ ] Scaled Jacobian rank/condition and parameter correlations across LAI regimes.
- [ ] Max-evaluation/exit-status and per-fit timing in run metadata (boundary flags now present).
- [ ] Detector ISRF sensitivity run (detector NPZ files exist but were not run).
- [ ] Formal acceptance review; until then this is executed, not reviewed/complete.

## Limitations

The current design is based on simulated PROSAIL spectra and selected mismatch settings. It cannot establish accuracy for actual Sentinel-2 observations, Khuzestan sugarcane, other crops or total above-ground vegetation water. The CWC conversion depends on the one-sided LAI convention and excludes stem/sheath water.
