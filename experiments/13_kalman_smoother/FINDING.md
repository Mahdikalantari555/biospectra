# Experiment 13 — EKF / RTS synthetic smoother (F3)

**Status:** Legacy smoke reproduction, pytest suite, and pipeline export audit executed locally in `micromamba geo` on 2026-12-22. **Three blocking defects were discovered in previously unexecuted `pipeline.py` functions (`fit_process_parameters`, `two_way_block_bootstrap_delta_rmse`, and `h2_evaluation`).** Strictly `synthetic_process_model_only` — no PROSAIL observations, no field/satellite data, and no F3 scientific acceptance.

## Question
Can the three-state extended Kalman filter and Rauch–Tung–Striebel backward smoother (`[LAI, Cw, S]`) reconstruct synthetic trajectories across missing channels/days, and do the unexecuted `pipeline.py` helpers (`fit_process_parameters`, `h2_evaluation`, `benchmark_chunk_sizes`, `assimilate_batch`, `build_f3_config`, `write_run_metadata`) execute correctly?

## Environment & Execution
- **Pytest command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python -m pytest -q experiments/13_kalman_smoother/tests` → **12 passed in 2.29s** (exit `0`).
- **Audit command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/13_kalman_smoother/outputs/f3_audit_20261222/run_audit.py` → exit `0`.
- **Date (UTC):** `2026-12-22T09:14:32.415277+00:00`
- **Git commit:** `6c044235bd20ba7abd71a37b3845ae205d51c1d2`
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`)
- **Packages:** NumPy `2.4.6`, SciPy `1.17.1`, PROSAIL `2.0.5`
- **Seed / config hash:** `42` / `ed989934c62f8d664aa32dc25d7d5d8be713d5f4c82350f88141196369fbf569`
- **Runtime / peak RSS:** `37.96 s` total audit wall time; `63.48 MB` (`65004 KB`) peak RSS
- **Evidence label:** `synthetic_process_model_only`
- **Artifacts:**
  - Existing untouched smoke output: `experiments/13_kalman_smoother/outputs/synthetic/summary.json`
  - Fresh audit run: `experiments/13_kalman_smoother/outputs/f3_audit_20261222/` (`run_audit.py`, `summary.json`, `run_metadata.json`)

## 1. Legacy Smoke Reproduction & Batch Parity (PASS)
- In-memory replay of `run_synthetic.py` (without touching `outputs/synthetic/`) matched `outputs/synthetic/summary.json` to **`0.0` absolute difference** on all 6 metrics:
  - `lai_rmse`: `0.023294 m² m⁻²`
  - `cw_rmse_cm`: `0.00035131 cm`
  - `storage_rmse_fraction`: `0.019800`
  - `missing_full_observation_days`: `18` (`partial_or_full_missing_channels`: `47`)
  - `minimum_smoothed_covariance_eigenvalue`: `3.1750e-7`
- `assimilate_batch` vs single-pixel `ekf_rts_smoother` max absolute difference: smoothed state `2.59e-12`, filtered state `4.33e-12`, smoothed covariance `2.53e-13`; `n_reset_days = 0`, `n_state_clips = 0`, `all_outputs_finite = True`.

## 2. `fit_process_parameters` Audit (BLOCKING DEFECT FOUND)
- **Leakage guards work:**
  - Overlapping `locked_test_slice` (`[0, 45)` vs `[40, 60)`) → rejected with `ValueError: fit_slice and locked_test_slice must not overlap`.
  - `splits` containing `'test'` inside `fit_slice` → rejected with `ValueError: fit window contains non-train/validation splits: ['test']`.
- **Valid train/validation fit CRASHES:**
  - Calling `fit_process_parameters` on a clean non-overlapping train/val window (`fit_slice=[0, 45)`, `locked_test_slice=[45, 60)`, 2 params `lai_growth_per_gdd`, `cw_relaxation_days`) raises:
    `NameError: name 'initial' is not defined` at `pipeline.py:1527` (`initial`, `lower`, `upper` are never constructed before `scipy.optimize.minimize`).
- **Additional defects identified by code inspection (not patched here):**
  - `pipeline.py:1562`: `run.smoothed_state[: fit_obs.shape[1], :2]` slices pixel axis `0` instead of time axis `1` (array shape is `(P, T+1, 3)`).
  - `pipeline.py:1501-1506`: `p0` and `q` broadcast using `n_pixels` instead of `len(pixel_indices)` when a subset of `pixel_indices` is supplied.

## 3. `h2_evaluation` & `two_way_block_bootstrap_delta_rmse` Audit (TWO BLOCKING DEFECTS FOUND)
- **Direct call to `pipeline.h2_evaluation` CRASHES:**
  - On `P=12`, `T=120`, `eval_slice=[60, 120]`, calling `h2_evaluation` raises:
    `ValueError: zero-dimensional arrays cannot be concatenated` at `pipeline.py:1774` inside `two_way_block_bootstrap_delta_rmse`.
  - Root cause: `pipeline.py:1765` sets `site_list = list(per_site)` (dictionary **keys** = site strings), and line 1770 indexes `indices = site_list[int(chosen_index)]` instead of `per_site[site_list[int(chosen_index)]]`.
- **Sign inversion bug in `pipeline.h2_evaluation` (code inspection):**
  - Line 1865 defines `delta = rmse(flat_single) - rmse(flat_smoothed)`, which is **positive** when the smoother beats single-date observations.
  - Lines 1876–1881 label `ci_upper < 0` as `supported_synthetic_twin` and `ci_lower > 0` as `rejected_synthetic_twin` (and `interpretation` repeats the inverted wording).
- **Contract caveat:** parameters named `truth_lai`, `filtered_lai`, `smoothed_lai` actually require shape `(P, T, 2)` matching `observations`, though only channel `0` (`LAI`) is evaluated (`Cw` is excluded).
- **Outside-pipeline reference calculation** (fixing `per_site[site]` lookup in `run_audit.py` only; `pipeline.py` unmodified; `P=12`, `T=120`, `eval_slice=[60, 120]`, 720 valid LAI obs, synthetic noise σ_LAI=`0.15 m² m⁻²`, σ_Cw=`0.003 cm`, matched simulator):
  - Single-date noisy obs LAI RMSE: `0.152635 m² m⁻²`
  - Filtered LAI RMSE: `0.049178 m² m⁻²`
  - Smoothed LAI RMSE: `0.033401 m² m⁻²`
  - `ΔRMSE (single − smoothed)`: **`+0.119234 m² m⁻²`**
  - Site/date 7-day block bootstrap (`n_boot = 1000`, 12 sites, seed `42`): mean `+0.121367`, SD `0.011287`, 95% CI **`[+0.099413, +0.143853]`**.
  - `gap_only_smoothed_lai_rmse`: `None` (injected full gap `[25:43]` lies outside `eval_slice [60:120]`; `[80:91]` drops only Cw).

## 4. `benchmark_chunk_sizes` (PASS — Bit-Exact Equivalence)
Grid: `P = 256` pixels, `T = 120` days, synthetic gaps in full & partial channels. All 8 runs (4 isolated + 4 sequential) produced **identical SHA-256** `2708675dd1d15b70de443ea1c04c1935e46b150e506ab13471443de47e227c36`.

| `chunk_pixels` | Isolated (1 rep, `mp.Pool(4)`) [s] | Isolated peak RSS [MB] | Seq. best-of-3 [s] | Rel. to `None` (seq.) |
|---|---:|---:|---:|---:|
| `None` (all 256) | 1.542 | 63.48 | **0.894** | 1.00× |
| `128` | 1.580 | 63.48 | 1.145 | 0.78× |
| `64` | 1.842 | 63.48 | 1.793 | 0.50× |
| `16` | 3.797 | 63.48 | 3.624 | 0.25× |

Isolated total wall time: `5.134 s`; sequential total wall time: `29.335 s`. Note: `isolated=True` launches all 4 workers concurrently via `mp.Pool(processes=4)`, adding contention to isolated timings, and `63.48 MB` reflects the spawned Python baseline RSS high-water mark at this modest grid size.

## Limitations & Next Steps
- **Strictly `synthetic_process_model_only`**: identical illustrative `CanopyWaterProcess` generates and filters the twin; no PROSAIL-rendered observations, no weather forcing from real sites, no field/satellite validation, and Gaussian EKF covariance is **uncalibrated** (retrieval ensemble spread is NOT calibrated observation error).
- No UKF is implemented; harvest reset two-pass was exercised only in synthetic pytest fixtures.
- Prior implementation audit (2026-12-21) fixed batched Jacobian axis/central-difference factor and advanced-indexing writes; those fixes are verified by the 12 passing tests above.
- **Required code fixes (separate authorized change):** define `initial`/`lower`/`upper` and fix axis-1 slice + `pixel_indices` broadcasting in `fit_process_parameters`; fix `per_site[site]` lookup in `two_way_block_bootstrap_delta_rmse`; fix the inverted `ci_upper < 0` / `ci_lower > 0` status test in `h2_evaluation`; add unit tests exercising both functions end-to-end.
