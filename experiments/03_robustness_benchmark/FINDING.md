# Experiment 03 — Scientific finding

**Status: Executed 2026-12-19 (main run `outputs/agent_main_20261219_r3`) and audited 2026-12-22 (`outputs/audit_20261222/`). Synthetic evidence only; not field validation.**  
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

- [x] Verify PROSPECT-D `Cw` unit and the CWC conversion contract against the pinned `prosail==2.0.5` implementation (`test_audit.py`). Keep leaf Cw/EWT separate from canopy CWC.
- [x] Verify the actual geometry convention and ensure the mismatch arm changes only the declared truth geometry while the inverse uses the documented assumed geometry (`test_audit.py`).
- [x] Verify soil mismatch is isolated in its single-factor arm and that combined mismatch is explicitly described as an interaction scenario (`test_audit.py`).
- [x] Add/execute prior-scale sensitivity (weak `1.0` / medium `0.35` / strong `0.15`) plus midpoint-centered diagnostic (`BOUNDS_MIDPOINTS` at `0.35`) in `outputs/audit_20261222/`.
- [x] Add/execute spectral-noise sensitivity (white `σ ∈ {0.0005, 0.001, 0.003, 0.005}`) and an explicitly labeled correlated-noise stress test (`AR(1)` ordered bands, `ρ=0.6`, NOT generic sensor noise).
- [x] Audit the local covariance calculation: unscaled Laplace `(JᵀJ)⁺` vs reduced-χ² `s²(JᵀJ)⁺` and range-scaled invariance derived and empirically evaluated with Wilson 95% CIs.
- [x] Add constrained profile-likelihood intervals for `Cw` (re-optimizing all 9 nuisance parameters) on 8 representative cases (100 grid fits), recording optimizer status, failures and nuisance boundary hits.
- [x] Report scaled Jacobian rank, condition number, singular-vector loadings and parameter correlations across low/mid/high LAI regimes (`spectral_only` and `prior_augmented`). Local rank is NOT proof of global identifiability.
- [x] Report fit failures, max-evaluation exits (`status=0`), parameter-bound hits and excluded cases; re-run both failed r3 fits with `max_nfev=400`. Never silently drop failed fits.
- [x] Make repeated runs safe: fresh output directory (`outputs/audit_20261222/`), exact command, git commit, package versions, SRF/NPZ SHA-256, seed, wall time, per-fit timing and peak RSS recorded.
- [x] Profile CPU runtime (`prosail` import, first/warm `forward`, per-arm and per-fit timings, peak RSS).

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

**Audit completed (2026-12-22):** see the dedicated **Scientific audit results (2026-12-22)** section below and `outputs/audit_20261222/`. All technical audit items listed earlier are now executed; this remains **synthetic-only evidence** and requires formal acceptance review before any downstream claim.

## Scientific audit results (2026-12-22)

**Code & tests:** added [src/audit.py](src/audit.py) and [tests/test_audit.py](tests/test_audit.py); left `src/experiment.py`, `../shared/retrieval_core.py` and all `outputs/agent_*` directories untouched. Verified unit tests in `micromamba geo`: **9 passed** (`test_core_contract.py` + `test_audit.py`), covering scenario isolation, `rsoil*1.25` cap at `2.0`, `psoil+0.15` clip to `[0,1]`, `Cw [cm]` vs `CWC = 10·Cw·LAI [kg m⁻²]` dimensional contract, PROSAIL-D SWIR water absorption direction, PROSPECT-5 vs PROSPECT-D difference, AR(1) covariance, Wilson CI, local covariance scaling/invariance, boundary-hit flags, and parity between `run_instrumented_hierarchical` and `retrieval_core.invert_hierarchical`.

**Environment & provenance (`outputs/audit_20261222/run_metadata.json`):**
- Interpreter: `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, `numpy 2.4.6`, `scipy 1.17.1`, `pandas 2.3.3`, `sklearn 1.9.1`, `prosail 2.0.5`, `rasterio 1.4.4`, `matplotlib 3.11.2`).
- Git commit: `6c044235bd20ba7abd71a37b3845ae205d51c1d2`, seed `42`, `samples=24`, `detector_cases=4`.
- SRF SHA-256 (`srf_v5_s2a_msi.csv`): `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`.
- Detector NPZ SHA-256 (`isrf_per_detector_s2a_v1.npz`): `68fed2f31989d86933b3eddfe70d2d58d7f81b7cea8ec4a37e0fec16f436e49a`.
- **Execution note:** the initial single-process run completed all 288 main-arm fits in **11:54** (`audit_all_fits.csv`, `prosail` import `19.93 s`, `forward` first `29.91 ms`, warm mean `3.32 ms`) before hitting a minor column-name `KeyError: 'truth_cw'` (column is `truth_cw_cm`). After fixing the lookup and adding `--resume-fits-csv`, the resumed run completed all remaining arms (`failed_r3_reruns` `84.4 s`, `jacobian_analysis` `0.43 s`, `profile_likelihood` `83.0 s` for 100 grid fits, `detector_isrf` `167.6 s` for 96+4 fits, plots and JSON/CSV metadata) in **360.95 s (6:15 wall)**, exit `0`, `prosail` import `8.50 s`, warm `forward` `3.14 ms`, peak RSS **166,228 KB**. Total: 407 hierarchical fits + 100 constrained profile grid fits.
- Exact resume command:
  ```bash
  micromamba run -n geo python experiments/03_robustness_benchmark/src/audit.py \
    --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
    --detector-npz experiments/shared/sentinel2_srf_v5/isrf_per_detector_s2a_v1.npz \
    --samples 24 --detector-cases 4 --seed 42 \
    --resume-fits-csv experiments/03_robustness_benchmark/outputs/audit_20261222/audit_all_fits.csv \
    --out experiments/03_robustness_benchmark/outputs/audit_20261222
  ```

**1. `r3` (3-start) vs audit (1-start) reconciliation:** `matched` max |ΔCw| `2.45e-6 cm` (0 vs 0 failures), `geometry_mismatch` `6.70e-6 cm` (0 vs 0), `soil_mismatch` `1.13e-4 cm` (1 vs 0), `cross_model` `4.16e-4 cm` (1 vs 1), `combined_mismatch` `2.11e-3 cm` (3 vs 1). Single-start fits occasionally hit `max_nfev=100` where 3-start succeeds.

**2. Prior-scale & prior-center sensitivity (`matched`, `σ=0.001`, white noise, `n=24`, 1 start):**

| Arm | Center | Scale | conv / fail | Cw bnd / any bnd | Bias (cm) | MAE (cm) | RMSE (cm) | R² | Mean s² | Cov95 unscaled `(JᵀJ)⁺` [Wilson] | Cov95 scaled `s²(JᵀJ)⁺` [Wilson] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `prior_weak_1.0` | `DEFAULTS` | 1.00 | 21 / 3 | 1 / 15 | −0.00167 | 0.00506 | 0.00669 | 0.750 | 0.422 | 1.000 (21/21) [0.845, 1.000] | 0.952 (20/21) [0.773, 0.992] |
| `matched_med_0.35_w0001` | `DEFAULTS` | 0.35 | 24 / 0 | 1 / 16 | −0.00284 | 0.00430 | 0.00624 | 0.809 | 0.979 | 0.875 (21/24) [0.690, 0.957] | 0.792 (19/24) [0.595, 0.908] |
| `prior_strong_0.15` | `DEFAULTS` | 0.15 | 24 / 0 | 1 / 15 | −0.00440 | 0.00548 | 0.00773 | 0.707 | 2.831 | 0.583 (14/24) [0.388, 0.755] | 0.750 (18/24) [0.551, 0.880] |
| `prior_midpoint_0.35` | `BOUNDS_MIDPOINTS` | 0.35 | 24 / 0 | 2 / 5 | **+0.00004** | **0.00416** | **0.00566** | **0.843** | 0.876 | 0.917 (22/24) [0.742, 0.977] | 0.917 (22/24) [0.742, 0.977] |

*Diagnosis of r3 negative Cw bias:* `DEFAULTS` is systematically off-center relative to uniform sampling over `BOUNDS` (`psoil=1.0` at upper bound `+0.50` of range, `hspot=0.1` at `−0.40`, `n=1.5` at `−0.25`, `car=8.0` at `−0.23`, `cm=0.009` at `−0.22`, `lai=3.0` at `−0.13`, `cab=40.0` at `−0.10`). Tightening the `DEFAULTS` prior amplifies the negative bias monotonically (`−0.00167 → −0.00284 → −0.00440 cm`), and in `matched` (`0.35`) samples with `truth_lai < 3.0` show mean LAI shift `+0.220` and mean `Cw` error `−0.00459 cm` (vs `−0.00179 cm` for `truth_lai ≥ 3.0`). Centering the prior at `BOUNDS_MIDPOINTS` reduces bias 67× to `+0.00004 cm` and cuts any-parameter boundary hits from `16/24` to `5/24` (note: this shifts the 2 Cw boundary hits from lower to upper).

**3. Spectral-noise sensitivity (`matched`, `DEFAULTS`, `prior_scale=0.35`, `n=24`, 1 start):**

| Arm | Noise model | σ | conv / fail | Bias (cm) | MAE (cm) | RMSE (cm) | R² | Spec. RMSE | Mean s² | Cov95 unscaled [Wilson] | Cov95 scaled [Wilson] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `noise_white_0.0005` | white | 0.0005 | 24 / 0 | −0.00221 | 0.00403 | 0.00562 | 0.845 | 0.00027 | 0.992 | 0.917 (22/24) [0.742, 0.977] | 0.875 (21/24) [0.690, 0.957] |
| `matched_med_0.35_w0001` | white | 0.0010 | 24 / 0 | −0.00284 | 0.00430 | 0.00624 | 0.809 | 0.00060 | 0.979 | 0.875 (21/24) [0.690, 0.957] | 0.792 (19/24) [0.595, 0.908] |
| `noise_white_0.003` | white | 0.0030 | 24 / 0 | −0.00393 | 0.00594 | 0.00792 | 0.693 | 0.00209 | 0.968 | 0.833 (20/24) [0.641, 0.933] | 0.792 (19/24) [0.595, 0.908] |
| `noise_white_0.005` | white | 0.0050 | 24 / 0 | −0.00441 | 0.00720 | 0.00949 | 0.559 | 0.00368 | 0.968 | 0.833 (20/24) [0.641, 0.933] | 0.833 (20/24) [0.641, 0.933] |
| `noise_ar1_rho0.6_0.001` | **AR(1), ρ=0.6*** | 0.0010 | 24 / 0 | −0.00324 | 0.00449 | 0.00648 | 0.794 | 0.00040 | **0.697** | 0.833 (20/24) [0.641, 0.933] | **0.708 (17/24) [0.508, 0.851]** |

*\*AR(1) across ordered bands (`B2..B12`, `Cov_ij = σ²·ρ^|i-j|`, inverted assuming diagonal white `σ=0.001`) is a correlated-covariance stress test, NOT generic Sentinel-2 sensor noise.*

**4. Local covariance derivation & mismatch arms (`σ=0.001`, `DEFAULTS`, `prior_scale=0.35`, `n=24`, 1 start):**

In `retrieval_core.py`, stage-4 residuals stack 10 spectral residuals (`(f(x)−y)/σ`) and 9 prior residuals (`(x−DEFAULTS)/(prior_scale·range)`), giving `m=19`, `p=10`, `dof=9`, and `2·cost = χ²_spectral + χ²_prior`. Because residuals are already standardized, the Laplace/Gauss-Newton posterior covariance is **unscaled `(JᵀJ)⁺`**, not `s²(JᵀJ)⁺` (`s² = 2·cost/dof`). Numerical invariance holds: `pinv(JᵀJ)` agrees with range-scaled `D(J_sᵀJ_s)⁺D` to **≤ 4.6×10⁻¹⁰ cm** across all arms. However, the `s²` multiplier produces opposite artifacts across regimes:
- `geometry_mismatch` (24/0 conv): `χ²_spec=3.81`, `χ²_prior=4.42`, mean `s²=0.914`; Cov95 unscaled `0.833 (20/24)` vs scaled `0.792 (19/24)`.
- `soil_mismatch` (23/1 conv): `χ²_spec=3.95`, `χ²_prior=5.02`, mean `s²=0.997`; Cov95 unscaled `0.870 (20/23)` vs scaled `0.826 (19/23)`.
- `cross_model` (23/1 conv): `χ²_spec=144.18`, `χ²_prior=9.00`, mean `s²=17.02`; mean SE inflates `0.00503 → 0.01615 cm` (3.2×); Cov95 unscaled `0.783 (18/23)` vs scaled `0.913 (21/23)` (Wilson `[0.732, 0.976]`).
- `combined_mismatch` (21/3 conv): `χ²_spec=148.44`, `χ²_prior=9.43`, mean `s²=17.54`; mean SE inflates `0.00498 → 0.01702 cm` (3.4×); Cov95 unscaled `0.810 (17/21)` vs scaled `0.952 (20/21)` (Wilson `[0.773, 0.992]`).

All-fits (including failed) coverage values are recorded in `audit_summary.json` and differ by at most `0.02`. **Neither unscaled nor reduced-χ² local SE is a calibrated posterior.**

**5. Re-running the 2 failed r3 fits (`failed_r3_reruns.json`):** both failures were `max_nfev=100` budget truncations (`status=0`, `"The maximum number of function evaluations is exceeded."`) in stage 4 (stages 1–3 converged). Raising `max_nfev` to `400` makes both converge cleanly (`status=2`, `ftol`, 3/3 starts):
- `cross_model` sample 18: `nfev=221` (1 start) / `125` (best of 3), `Cw=0.049945 cm`, `LAI=0.618`, spectral RMSE `0.001094`, `total_chi2=20.566` (unscaled SE `0.01272`, scaled SE `0.01923`).
- `combined_mismatch` sample 17: `nfev=201` (1 and 3 starts), `Cw=0.013536 cm`, `LAI=0.435`, spectral RMSE `0.002211`, `total_chi2=58.102`, `car:upper` bound hit (unscaled SE `0.00481`, scaled SE `0.01222`).

**6. Scaled Jacobian diagnostics across LAI regimes (`DEFAULTS`, `σ=0.001`, `prior_scale=0.35`; full matrices including midpoint variants in `jacobian_diagnostics.json`):**

| Regime | Mode | Rank (num / 1e-6) | Cond. # | Laplace SE Cw (cm) | Smallest SV top loadings |
|---|---|---:|---:|---:|---|
| `low_lai_0.5` | spectral-only | 10 / **9** | `2.14×10⁶` | 1.11546 | `hspot:+0.94, lidfa:+0.26, n:-0.18` |
| `low_lai_0.5` | prior-aug | 10 / 10 | `1,346.4` | 0.00623 | `psoil:-0.69, lidfa:-0.48, cw:+0.34` |
| `mid_lai_3.0` | spectral-only | 10 / 10 | `5.49×10⁴` | 0.06743 | `psoil:+0.91, rsoil:-0.27, hspot:-0.19` |
| `mid_lai_3.0` | prior-aug | 10 / 10 | `408.1` | 0.00374 | `n:+0.59, hspot:-0.45, lidfa:-0.43` |
| `high_lai_6.5` | spectral-only | 10 / 10 | `9.83×10⁵` | 0.02488 | `psoil:-0.94, rsoil:+0.34, lai:+0.03` |
| `high_lai_6.5` | prior-aug | 10 / 10 | `492.8` | 0.00350 | `n:-0.55, lidfa:+0.44, hspot:+0.43` |

Strong prior-augmented local correlations with `Cw`: at `LAI=0.5`, `psoil=−0.981`, `rsoil=+0.946`, `cm=−0.917`, `lai=−0.795`; at `LAI=3.0`, `cab=+0.973`, `lai=−0.973`, `lidfa=−0.971`, `n=+0.959`; at `LAI=6.5`, `cab=+0.995`, `n=+0.972`, `cm=+0.935`, `car=+0.923`. Full rank `10/10` is strictly local and does **not** prove global identifiability.

**7. Constrained profile-likelihood intervals for `Cw` (`profile_likelihood_cw.csv`, `profile_likelihood_summary.json`; `Δχ² ≤ 3.841`):**
100 constrained 9-nuisance re-optimizations across 8 cases; **1/100 failed** (`combined_s17_r3fail` at `Cw=0.01000`, `status=0`, `nfev=200`); **65/100** grid points hit at least one nuisance bound.

| Case | MLE Cw (cm) | Profile 95% CI (cm) | Wald unscaled 95% CI | Wald `s²`-scaled 95% CI | Notes |
|---|---:|---|---|---|---|
| `canon_low_lai_0.5` | 0.01499 | [0.01434, 0.02991] | [0.00273, 0.02725] | [0.01132, 0.01866] | 0 fail, 8/12 nuis bnd |
| `canon_mid_lai_3.0` | 0.01500 | [0.00996, 0.02136] | [0.00767, 0.02233] | [0.01500, 0.01500] | `s²` collapsed (`SE=3.7e-9`), 12/12 nuis bnd |
| `canon_high_lai_6.5` | 0.01654 | [0.01202, 0.02258] | [0.00963, 0.02346] | [0.01404, 0.01905] | 0 fail, 11/13 nuis bnd |
| `matched_s03` | 0.01525 | [0.01465, 0.01858] | [0.00813, 0.02238] | [0.01108, 0.01942] | 0 fail, 12/13 nuis bnd |
| `matched_s20_lobound` | 0.00010 | [0.00010, 0.00853] | [0.00010, 0.00645] | [0.00010, 0.00529] | lower-censored, 1/12 nuis bnd |
| `cross_s04_hibound` | 0.05000 | [0.02449, 0.05000] | [0.01950, 0.05000] | [0.00010, 0.05000] | upper-censored, 6/12 nuis bnd |
| `cross_s18_r3fail` | 0.04994 | [0.02622, 0.05000] | [0.02501, 0.05000] | [0.01226, 0.05000] | upper-censored, 2/13 nuis bnd |
| `combined_s17_r3fail` | 0.01354 | [0.00946, 0.01386] | [0.00411, 0.02296] | [0.00010, 0.03749] | **1 fail** (`0.010`), 13/13 nuis bnd |

**8. Per-detector ISRF sensitivity (S2A, 12 detectors × 4 cases × 1 start, `rng(seed+i)` matching `experiment.py:97`):**
`max_abs_diff(csv_avg, npz_avg) = 2.96e-8`; noiseless detector-vs-average reflectance RMSE mean `0.000282` (max `0.001263`).

| Mode | n (conv/fail) | Bias (cm) | MAE (cm) | RMSE (cm) | Mean \|Δ vs avg\| (cm) | Max \|Δ vs avg\| (cm) | Mean between-det SD (cm) | Max between-det range (cm) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `matched_detector` (existing contract) | 48 (48/0) | −0.00200 | 0.00200 | 0.00268 | `1.72×10⁻⁵` | `7.92×10⁻⁵` | `2.29×10⁻⁵` | `0.000141` |
| `detector_vs_average_mismatch` | 48 (48/0) | −0.00199 | 0.00210 | 0.00275 | `4.29×10⁻⁴` | `2.51×10⁻³` | `5.40×10⁻⁴` | `0.004515` |

The existing `experiment.py` line-98 contract (`obs` and `inverse` both use `dsrf`) hides detector-to-average mismatch; inverting detector spectra with the official average SRF increases between-detector Cw SD ~24× (max range `0.00452 cm`), though it remains smaller than the `DEFAULTS`-prior bias and cross-model error on average.

**Audit artifacts:** `outputs/audit_20261222/{audit_all_fits.csv,audit_summary.json,run_metadata.json,failed_r3_reruns.json,jacobian_diagnostics.json,profile_likelihood_cw.csv,profile_likelihood_summary.json,detector_isrf_sensitivity.csv,detector_isrf_summary.json,prior_and_noise_sensitivity.png,covariance_calibration.png,jacobian_diagnostics.png,profile_likelihood_cw.png,detector_isrf_sensitivity.png}`.

## Limitations

The current design is based on simulated PROSAIL spectra and selected mismatch settings. It cannot establish accuracy for actual Sentinel-2 observations, Khuzestan sugarcane, other crops or total above-ground vegetation water. The CWC conversion depends on the one-sided LAI convention and excludes stem/sheath water.
