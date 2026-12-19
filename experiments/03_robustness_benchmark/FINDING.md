# Experiment 03 — Scientific finding

**Status: Prepared; local execution and scientific review pending.**  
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

Pending local execution. The agent must append actual results and link immutable run artifacts here. Do not replace this status with “complete” until execution and scientific review are both done.

## Limitations

The current design is based on simulated PROSAIL spectra and selected mismatch settings. It cannot establish accuracy for actual Sentinel-2 observations, Khuzestan sugarcane, other crops or total above-ground vegetation water. The CWC conversion depends on the one-sided LAI convention and excludes stem/sheath water.
