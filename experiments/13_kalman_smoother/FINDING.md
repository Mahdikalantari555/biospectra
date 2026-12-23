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

## Post-Fix Verification & Real-Data Evaluations (`2026-12-22`)

*(All 3 previously reported `pipeline.py` defects are now fixed and verified by `pytest experiments/13_kalman_smoother/tests` → **14/14 passing**.)*

### 1. Real-Data H2 — `GROUNDED EO` Repeated-Date `CRO`/`GRA` Plot-Years
- **Command:** `/home/mahdi/micromamba/envs/geo/bin/python experiments/13_kalman_smoother/run_real_h2.py --out-dir experiments/13_kalman_smoother/outputs/real_h2_grounded_20261222_r4`
- **Exit status / runtime:** `0` / `1,469.12 s` (seed `42`; real daily Open-Meteo Archive forcing for all `14` sites cached under `open_meteo_f3_h2/`)
- **Artifact:** `experiments/13_kalman_smoother/outputs/real_h2_grounded_20261222_r4/summary.json`
- **Evidence label:** `real_data_grounded_eo_lai_only` *(sparse `5–11` obs/plot-year; lacks S2A/S2B platform column; no measured `Cw`/`CWC`)*.
- **Strict site-grouped 50/50 split (zero leakage):**
  - Train (`7` sites, `68` plot-years): `ABBY, DCFS, KONZ, LAJA, NOGP, STER, WOOD`
  - Held-out test (`7` sites, `36` plot-years, `n = 253` valid obs; `32 GRA`, `4 CRO`): `BLAN, CPER, DSNY, KONA, NIWO, OAES, TOOL`
- **Train-only parameter fit (`L-BFGS-B`, `maxiter=20`, hit iteration limit):** NLL `-962.13 → -1,066.67`; `lai_growth_per_gdd = 0.000893`, `lai_senescence_per_day = 0.003625`, `cw_relaxation_days = 20.87`.

| Configuration (unseen test sites, `n=253`) | Single-date LAI RMSE | Filtered LAI RMSE | Smoothed LAI RMSE | `ΔRMSE` (`single − smoothed`) | 7-site block-bootstrap 95% CI | Single → Smoothed `R²` | Single → Smoothed Spearman |
|---|---:|---:|---:|---:|---|---|---|
| `untuned_prior` | `0.4552` | `0.6324` | `0.5726` | **`-0.1174`** | `[-0.3542, +0.0761]` *(86.6% neg)* | `-0.024 → -0.620` | `0.795 → 0.688` |
| **`train_site_fitted`** | `0.4552` | `0.4454` | **`0.4276`** | **`+0.0277`** | `[-0.0479, +0.1527]` *(24.3% neg)* | **`-0.024 → +0.097`** | `0.795 → 0.674` |

- **Honest interpretation:** applying an untuned prior to sparse real-data series **hurts** accuracy (`ΔRMSE = -0.1174`). Fitting just 3 parameters strictly on training sites flips the point estimate positive (`+0.0277 m² m⁻²`, `R² -0.024 → +0.097`), **but the 95% CI still spans zero (inconclusive at `7` test sites / `253` sparse observations)**, and smoothing reduces Spearman rank correlation (`0.795 → 0.674`).

### 2. Real-Data H4/H5 — AmeriFlux Mead `US-Ne1/Ne2` (Irrigated) vs `US-Ne3` (Rainfed Control), `2017` & `2020`
- **Command:** `/home/mahdi/micromamba/envs/geo/bin/python experiments/13_kalman_smoother/run_real_h4_mead.py --out-dir experiments/13_kalman_smoother/outputs/real_h4_mead_20261222_r2`
- **Exit status:** `0` (window `Apr 15 – Oct 31`, `200 d/year`)
- **Artifacts:** `experiments/13_kalman_smoother/outputs/real_h4_mead_20261222_r2/{summary.json,mead_2017_2020_s2_st5_corrected.csv,mead_s2_st5_platform_matched_preds.csv,mead_daily_blind_forcing.csv}`
- **Evidence label:** `real_data_ameriflux_mead_exploratory_h4_h5` *(platform-matched S2A `42` rows / S2B `33` rows = **`75` clear observations**: `2017` `8/8/7`, `2020` `17/17/18`; tower ET = `LE_1_1_1 >=18/24h` because `LE_PI_F_1_1_1` is `0%` on `Ne1/Ne3`; SWC = `swc_pct_mean`; `P = P_PI_F_1_1_1`; no leaf-level CWC harvest truth)*.
- **Upstream data-integrity bug caught & fixed:** Element84 Earth Search v1 backfilled `2020` `PB 05.00` scenes (`22/75` rows) reported `raster:bands[0].offset = -0.1` despite raw COGs **not** carrying `+1000` DN (producing impossible `B4 = -0.07945` on peak-green corn `2020-09-04`). Verified empirically against adjacent `PB 02.14` dates (`US-Ne1` `2020-10-11` `+0.10` = `B4 0.1955, B8A 0.3219, B11 0.4301` vs `2020-10-01` `0.1973, 0.3319, 0.4299`), reverted cleanly in `run_real_h4_mead.py`, and asserted all 75 rows strictly inside `[0, 1]`.

| Year | Site (BADM `GRP_DM_WATER`) | Forcing regime | `n` S2 | Tower `P` [mm] | ET `r` / `sp` | ET RMSE (bias) [mm d⁻¹] | Jul–Aug ET bias | `S` vs SWC `r` (`sp`) | `S` JA mean | `LAI_max` | `CWC_green` JA [kg m⁻²] |
|---:|---|---|---:|---:|---|---:|---:|---|---:|---:|---:|
| `2017` | `US-Ne1` (6 pivot) | `actual_water` | 8 | 844.3 | `0.823 / 0.779` | **`1.18`** (`-0.69`) | `-0.73` | `+0.321 (+0.259)` | `0.956` | `3.56` | `0.817` |
| `2017` | `US-Ne1` (6 pivot) | `blind_rainfed` | 8 | 654.6 | `0.823 / 0.774` | `1.28` (`-0.85`) | `-0.98` | `+0.233 (+0.282)` | `0.896` | `3.58` | **`0.787`** |
| `2017` | `US-Ne2` (5 pivot) | `actual_water` | 8 | 806.5 | `0.787 / 0.745` | **`1.22`** (`-0.57`) | `-0.42` | `-0.359 (-0.346)` | `0.947` | `4.07` | `0.953` |
| `2017` | `US-Ne2` (5 pivot) | `blind_rainfed` | 8 | 654.6 | `0.767 / 0.728` | `1.32` (`-0.71`) | `-0.83` | `-0.203 (-0.165)` | `0.845` | `4.11` | **`0.898`** |
| `2017` | `US-Ne3` (0 rainfed) | `rainfed` | 7 | 654.6 | `0.720 / 0.680` | `1.45` (`-0.91`) | `-1.64` | `+0.276 (+0.327)` | `0.730` | `3.41` | **`0.678`** |
| `2020` | `US-Ne1` (10 pivot) | `actual_water` | 17 | 532.6 | **`0.876 / 0.836`** | **`1.28`** (`-0.87`) | `-0.98` | `-0.350 (-0.107)` | `0.888` | `3.57` | `0.774` |
| `2020` | `US-Ne1` (10 pivot) | `blind_rainfed` | 17 | 277.5 | `0.773 / 0.802` | `1.91` (`-1.45`) | `-2.44` | `-0.022 (+0.174)` | `0.528` | **`3.60`** | **`0.633`** |
| `2020` | `US-Ne2` (6 pivot) | `actual_water` | 17 | 466.9 | **`0.848 / 0.835`** | `1.74` (`-1.34`) | `-2.14` | `-0.371 (-0.431)` | `0.821` | `3.10` | `0.514` |
| `2020` | `US-Ne2` (6 pivot) | `blind_rainfed` | 17 | 277.5 | `0.872 / 0.851` | `1.95` (`-1.54`) | `-2.56` | `-0.434 (-0.393)` | `0.714` | **`2.98`** | **`0.466`** |
| `2020` | `US-Ne3` (0 rainfed) | `rainfed` | 18 | 277.5 | `0.814 / 0.820` | `2.05` (`-1.61`) | **`-2.95`** | `-0.438 (-0.430)` | `0.604` | `2.52` | **`0.330`** |

- **What this supports:** Strong daily ET correlation (`r = 0.72–0.88`) against independent flux-tower `LE_1_1_1`; feeding actual pivot water on drought `2020 US-Ne1` slashes ET RMSE **`1.91 → 1.28 mm d⁻¹` (`-33%`)**; even under `blind_rainfed_forcing` (model NOT told about irrigation), irrigated towers cleanly separate from rainfed `US-Ne3` in summer `CWC_green` (`2017`: `+16%/+32%`; drought `2020`: **`+92%/+41%`**!).
- **Honest negative result (`S` vs tower `swc_pct_mean`):** Latent single-bucket storage `S` correlates weakly/negatively with measured shallow SWC (`2020`: `r = -0.35` to `-0.44`), and drought `2020 US-Ne3` sustained `500.6 mm` ET on only `267.4 mm` rainfall via deep subsoil extraction (driving the `-2.95 mm d⁻¹` Jul–Aug dry bias). Do **NOT** claim absolute root-zone soil moisture recovery without calibrated local soil hydrology.

## 2026-12-23 Revisions — H2 Linear-Interp Baseline & Mead No-WB / Same-Crop Audit

### 1. H2 — Site-Grouped 5-Fold CV + Strict LOOO Calendar Linear Interpolation (`run_real_h2_kfold.py`)
- **Dataset composition (disclose prominently):** `14` sites, `104` plot-years, `731` valid obs (`min_obs=5` / plot-year, calendar-year proxy, S2A SRF applied to all rows because platform column is absent):
  - **`GRA`: `11` sites, `97` plot-years, `688` obs (`94.1%`)**
  - **`CRO`: `3` sites (`BLAN`, `KONA`, `STER`), `7` plot-years, `43` obs (`5.9%`)**
  - **H2 is tested mostly on `GRA`**, not `CRO`.
- **Executed untuned-prior 5-fold baseline (`--skip-fit`, exit `0`, `420.99 s`):**
  - **Artifact:** `experiments/13_kalman_smoother/outputs/h2_kfold_untuned_looo_20261223/{summary.json,oof_predictions.csv}`
  - **Command:** `micromamba run -n geo python experiments/13_kalman_smoother/run_real_h2_kfold.py --skip-fit --n-folds 5 --n-boot 2000 --seed 42 --out-dir experiments/13_kalman_smoother/outputs/h2_kfold_untuned_looo_20261223`
  - **Evaluation panels:**
    - **Panel A (denoising, all obs visible to smoother):** `single_date` vs `filtered` vs `smoothed`.
    - **Panel B (strict leave-one-observation-out, apples-to-apples):** masks observation `t_i` (both `LAI` and `Cw`) from **both** calendar-day `linear_interp_no_filter` and `EKF/RTS` (`interior_only`, `n=523`, avoids endpoint clamping; clamped `all_dates` reported separately in `summary.json`).

| Subset | `n_all` / `n_int` (`sites`) | Panel A `single` → `smooth` RMSE (`sp`) | Panel A `ΔRMSE` [95% site-boot CI] | Panel B `single` / `linInterp` / `smooth_looo` RMSE (`sp`) | Panel B `ΔRMSE(lin − smooth_looo)` [95% CI] |
|---|---:|---|---|---|---|
| **`ALL`** | `731 / 523` (`14`) | `0.5478 (0.900)` → `0.6780 (0.771)` | **`-0.1301`** `[-0.1966, -0.0590]` | `0.5858 (0.886)` / **`0.6037 (0.775)`** / `0.8091 (0.638)` | **`-0.2054`** `[-0.2934, -0.1189]` |
| **`GRA`** | `688 / 494` (`11`) | `0.5352 (0.892)` → `0.6719 (0.784)` | **`-0.1367`** `[-0.2106, -0.0678]` | `0.5656 (0.875)` / **`0.5755 (0.806)`** / `0.7912 (0.668)` | **`-0.2157`** `[-0.3132, -0.1358]` |
| **`CRO`** | `43 / 29` (`3`) | `0.7209 (0.737)` → `0.7692 (0.671)` | `-0.0483` `[-0.4547, +0.1381]` | `0.8603 (0.912)` / **`0.9645 (0.580)`** / `1.0685 (0.459)` | `-0.1040` `[-0.3687, +0.0599]` |

  - *(Note: on clamped `all_dates`, `ALL` `lin=0.7453` vs `smooth_looo=0.8774` [`ΔRMSE=-0.1320`, CI `[-0.2602, +0.0359]`]; `CRO` `lin=1.4557` vs `smooth_looo=1.1311` [`ΔRMSE=+0.3246`, CI `[-0.5183, +0.6527]`] reflects endpoint clamping noise on 14 `CRO` edge dates across 3 sites.)*
  - **Untuned verdict:** the untuned smoother **significantly loses** to both single-date retrieval (`-0.1301`) and no-filter calendar linear interpolation (`-0.2054` interior) on `ALL` and `GRA`.
- **Full converged 5-fold `L-BFGS-B` run — PENDING OWNER EXECUTION (long CPU run, ~30–60 min with `--jobs 5`):**
  - Single full-14-site `_innovation_nll` evaluation was profiled at `33.89 s` (`41` site-year batches). `run_real_h2_kfold.py` normalizes parameters to `[0, 1]^3` (`lai_growth_per_gdd`, `lai_senescence_per_day`, `cw_relaxation_days`) to remove the `10,000×` scale mismatch that stalled `r4` at `maxiter=20`, and logs `converged`, `status`, `message`, `n_iter`, `n_fev`, `max_abs_grad_scaled`, `nll_initial/fitted`, and boundary hits per fold.
  - **Exact run command:**
    ```bash
    micromamba run -n geo python experiments/13_kalman_smoother/run_real_h2_kfold.py \
      --n-folds 5 --maxiter 200 --ftol 1e-9 --gtol 1e-6 --jobs 5 --n-boot 2000 --seed 42 \
      --out-dir experiments/13_kalman_smoother/outputs/h2_kfold_converged_20261223
    ```

### 2. Mead H4/H5 — `Kc(linLAI) × ET0` No-Water-Balance Baseline, BADM Crop Check & Latent Storage `S`
- **Command (executed, exit `0`, `43 s`):**
  ```bash
  micromamba run -n geo python experiments/13_kalman_smoother/run_real_h4_mead.py \
    --out-dir experiments/13_kalman_smoother/outputs/real_h4_mead_20261223
  ```
- **Artifact:** `experiments/13_kalman_smoother/outputs/real_h4_mead_20261223/summary.json` (plus `mead_daily_blind_forcing.csv`).
- **Terminology correction:** `S` is **the model's latent storage** (dimensionless `[0, 1]` bucket state), **NOT** measured soil moisture.
- **BADM `GRP_DM_PLANTING` crop rotation (programmatically extracted, raw comments archived in `summary.json`):**
  - `US-Ne1` (irrigated): continuous **maize** (`2016`, `2017`, `2018`, `2020`, `2021`; `2019` absent from BADM).
  - `US-Ne2` (irrigated): `2016` soybean, **`2017` maize**, `2018` soybean, `2019` maize, **`2020` soybean**, `2021` maize.
  - `US-Ne3` (rainfed): `2016` soybean, **`2017` maize**, `2018` soybean, `2019` maize, **`2020` soybean**, `2021` maize.
  - **CONFOUNDING RETRACTION:** the previously reported `2020 US-Ne1 vs US-Ne3` `+91.9%` summer `CWC_green` contrast (`0.633 vs 0.330 kg m⁻²`) compared **irrigated maize vs rainfed soybean** and is **EXCLUDED**. Valid same-crop contrasts under `blind_rainfed_forcing`:
    - `2017` maize vs maize: `US-Ne1 vs US-Ne3` **`+16.1%`** (`0.787 vs 0.678`), `US-Ne2 vs US-Ne3` **`+32.5%`** (`0.898 vs 0.678`).
    - `2020` soybean vs soybean: `US-Ne2 vs US-Ne3` **`+41.3%`** (`0.466 vs 0.330`).

| Year | Site (crop, `n_s2`) | `ET0`-only `r` / RMSE | **`Kc(linLAI)×ET0` (no WB) `r` / RMSE (bias)** | WB `actual_water` `r` / RMSE (bias) | `ΔRMSE` (`KcLin−WB`) full / span / JA | `Δr` (`WB−KcLin`) | `Kc(smLAI)×ET0` no-WB RMSE | Latent `S` vs SWC `r` |
|---:|---|---|---|---:|---|---|---:|---:|
| `2017` | `US-Ne1` (maize, 8) | `0.582 / 2.23` | **`0.839 / 1.05 (-0.50)`** | `0.823 / 1.18 (-0.69)` | **`-0.13 / -0.08 / -0.02`** | `-0.016` | `1.05` | `+0.321` |
| `2017` | `US-Ne2` (maize, 8) | `0.521 / 2.26` | **`0.834 / 1.03 (-0.32)`** | `0.787 / 1.22 (-0.57)` | **`-0.19 / -0.13 / -0.06`** | `-0.047` | `1.05` | `-0.359` |
| `2017` | `US-Ne3` (maize, 7) | `0.437 / 2.50` | **`0.824 / 0.98 (-0.28)`** | `0.720 / 1.45 (-0.91)` | **`-0.47 / -0.50 / -0.90`** | `-0.104` | `1.05` | `+0.276` |
| `2020` | `US-Ne1` (maize, 17) | `0.597 / 2.56` | **`0.859 / 1.03 (-0.28)`** | `0.876 / 1.28 (-0.87)` | **`-0.25 / -0.25 / -0.42`** | `+0.018` | `1.07` | `-0.350` |
| `2020` | `US-Ne2` (soybean, 17) | `0.481 / 2.72` | **`0.836 / 1.16 (-0.45)`** | `0.848 / 1.74 (-1.34)` | **`-0.58 / -0.66 / -0.87`** | `+0.012` | `1.32` | `-0.371` |
| `2020` | `US-Ne3` (soybean, 18) | `0.476 / 2.79` | **`0.798 / 1.22 (-0.55)`** | `0.814 / 2.05 (-1.61)` | **`-0.83 / -0.95 / -1.33`** | `+0.016` | `1.37` | `-0.438` |

- **Honest H4 verdict:** **`Kc(linearly interpolated LAI) × ET0` (with NO water balance) beats the water-balance ET model on RMSE in `6/6` site-years across all windows** (full: `-0.13` to `-0.83 mm d⁻¹`; inside S2 span: `-0.08` to `-0.95 mm d⁻¹`; Jul–Aug: `-0.02` to `-1.33 mm d⁻¹`). Its correlation alone is `0.798–0.859`, showing that the previously cited `r = 0.72–0.88` mainly reflects the seasonal `ET0 × LAI` cycle (`Δr = -0.104` to `+0.018`). `Kc(smoothed LAI) × ET0` (no WB) nearly matches `Kc(linLAI) × ET0` (`1.05–1.37` vs `0.98–1.22`), isolating the uncalibrated water-stress multiplier `(0.35 + 0.65 × f_W(S))` as the source of the severe dry bias. **H4 is NOT supported by the uncalibrated single-bucket water balance.**

## Pre-registered Decision Rules (Committed BEFORE Execution, 2026-12-23)

> Both rules below are frozen and committed to `main` **before** running the converged H2 5-fold fit or the full H3 SMAPVEX16 evaluation. No post-hoc threshold changes are permitted.

### Pre-registered H2 Decision Rule — `GROUNDED EO` 5-Fold Converged `L-BFGS-B`
- **Primary metric:** Panel B (**strict leave-one-observation-out, interior dates only**), **`ALL` sites** (`n_int = 523`, `14` sites), **`ΔRMSE(linInterp − smooth_looo)`** with **site-cluster bootstrap 95% CI** (`n_boot = 2000`, resampling whole sites with replacement).
- **Decision rule:**
  - **`H2 PASS`:** CI lower bound **`> 0`** (the smoother beats no-filter calendar linear interpolation). Beating single-date retrieval alone does **not** count.
  - **`H2 REJECTED`:** CI upper bound **`< 0`**.
  - **`H2 INCONCLUSIVE`:** CI covers **`0`** (the smoother is not claimed as an improvement).
- **Scope caveat:** **`CRO` (`n = 29` interior, `3` sites)** is reported as **descriptive only, never as evidence**.

### Pre-registered H3 Decision Rule — SMAPVEX16 20 Multi-Date Manitoba Fields
- **Script:** `experiments/13_kalman_smoother/run_real_h3_smapvex16.py`
- **Comparison:** single-date `St-5` `CWC_green`, calendar-day linear interpolation of `St-5` `CWC_green` (leave-one-date-out), and EKF/RTS smoothed `CWC_green` (leave-one-date-out) against measured `Leaves` `CWC` on the **20 multi-date Manitoba fields** (`≥ 2` harvest dates per field).
- **Equivalence margin:** **`0.01 g cm⁻²`** (`0.10 kg m⁻²`), as in `docs/proposal/PROPOSAL_CWC_v0.3.md`.
- **Mandatory stratification:** every metric reported **with Canola** and **without Canola** side by side.
- **Decision rule (primary = all 20 multi-date fields, field-cluster bootstrap 95% CI, `n_boot = 2000`):**
  - **Smoother improvement (`H3 PASS`):** `ΔRMSE(linInterp − smooth_looo)` 95% CI lower bound **`> 0`**, **and** smoother RMSE / bias magnitude within `0.01 g cm⁻²` equivalence margin against measured `Leaves` CWC where equivalence is tested.
  - **Equivalence check:** two-sided 90% (TOST) / 95% CI of mean bias `smooth_looo − measured` inside **`[-0.01, +0.01] g cm⁻²`**.
  - **`H3 REJECTED`:** `ΔRMSE(linInterp − smooth_looo)` 95% CI upper bound **`< 0`**.
  - **`H3 INCONCLUSIVE`:** `ΔRMSE(linInterp − smooth_looo)` 95% CI covers **`0`** (smoother is not claimed as an improvement).
  - Non-Canola subset is reported side by side as a sensitivity check; it cannot rescue a failed or inconclusive primary result.

## Executed Results Against Pre-registered Rules (`2026-12-23`)

### 1. H2 Converged 5-Fold CV (`GROUNDED EO`) — **`H2 REJECTED`**
- **Command:** `micromamba run -n geo python experiments/13_kalman_smoother/run_real_h2_kfold.py --n-folds 5 --maxiter 200 --ftol 1e-9 --gtol 1e-6 --jobs 5 --n-boot 2000 --seed 42 --out-dir experiments/13_kalman_smoother/outputs/h2_kfold_converged_20261223`
- **Exit status / runtime:** `0` / `6,862.14 s` (`1h54m29s`)
- **Artifact:** `experiments/13_kalman_smoother/outputs/h2_kfold_converged_20261223/summary.json`
- **Optimizer diagnostics:** `all_folds_converged = false` (`4/5` folds `status=0`; fold 3 `status=2 ABNORMAL`); folds `2, 3, 4` hit upper bound `cw_relaxation_days = 25.0`.
- **Primary pre-registered metric** (Panel B, LOOO **interior**, `ALL` sites, `n=523`, `14` sites):
  - `single_date` RMSE `0.5858` (`sp=0.886`) | `linear_interp_no_filter` RMSE **`0.6037`** (`sp=0.775`) | `smoothed_looo` RMSE **`0.7276`** (`sp=0.599`)
  - **`ΔRMSE(linInterp − smooth_looo) = -0.1239 m² m⁻²`**, 95% CI **`[-0.2141, -0.0591]`** (`frac_delta_le_zero = 1.0`).
  - **Pre-registered verdict:** CI upper bound `-0.0591 < 0` → **`H2 REJECTED`**.
- **By subset:**
  - `GRA` (`n_int=494`, `11` sites): `ΔRMSE(lin − smooth_looo) = -0.1308 [-0.2357, -0.0610]`.
  - `CRO` (descriptive only, `n_int=29`, `3` sites): `ΔRMSE(lin − smooth_looo) = -0.0602 [-0.2203, +0.0598]`.
  - *(Note: clamped `all_dates` `CRO` `n=43` shows `+0.4015 [+0.0073, +0.6527]`, which is an endpoint-clamping artifact on 3 descriptive sites and NOT the pre-registered primary metric.)*
- **Panel A (denoising, `n=731`):** `single=0.5478` vs `smoothed=0.6050`, `ΔRMSE = -0.0571 [-0.1215, -0.0080]`.

### 2. H3 Full (`SMAPVEX16`, 20 Multi-Date Manitoba Fields) — **Beats LinInterp, FAILS Equivalence**
- **Command:** `micromamba run -n geo python experiments/13_kalman_smoother/run_real_h3_smapvex16.py --n-boot 2000 --seed 42 --out-dir experiments/13_kalman_smoother/outputs/h3_smapvex16_full_20261223`
- **Exit status / runtime:** `0` / `80.92 s` (`20` fields, `46` field-date obs)
- **Artifact:** `experiments/13_kalman_smoother/outputs/h3_smapvex16_full_20261223/summary.json`

| Subset | `n_obs` (`fields`) | `single` RMSE (bias, `R²`, `sp`) | `linInterp` RMSE (bias, `R²`, `sp`) | `smooth_lodo` RMSE (bias, `R²`, `sp`) | `ΔRMSE(lin − smooth_lodo)` [95% CI] | TOST 90% CI (`±0.01 g cm⁻²`) |
|---|---:|---|---|---|---|---|
| **With Canola (primary)** | `46 (20)` | `0.0381 (-0.0058, 0.033, 0.849)` | `0.0395 (-0.0107, -0.040, 0.655)` | `0.0316 (-0.0018, 0.334, 0.727)` | **`+0.0079 [+0.0020, +0.0153]`** | **`FAIL`** (`[-0.0110, +0.0061]`) |
| **Without Canola** | `27 (11)` | `0.0087 (-0.0013, 0.757, 0.627)` | `0.0161 (-0.0051, 0.173, 0.107)` | `0.0151 (+0.0104, 0.270, 0.572)` | `+0.0010 [-0.0086, +0.0103]` | **`FAIL`** (`[+0.0067, +0.0142]`) |

- **Honest verdict:** On all 20 fields (with Canola), `smooth_lodo` beats `linear_interp_lodo` (`+0.0079 [+0.0020, +0.0153]`, script flag `H3_PASS_PENDING_EQUIVALENCE`), **but fails the `±0.01 g cm⁻²` TOST equivalence check** (90% CI `[-0.0110, +0.0061]`) and does **not** beat `single_date` (`+0.0065 [-0.0072, +0.0191]`). Without Canola (`11` fields), `smooth_lodo` is indistinguishable from `linear_interp_lodo` (`+0.0010 [-0.0086, +0.0103]`) and **significantly worse than `single_date`** (`-0.0064 [-0.0100, -0.0029]`).


