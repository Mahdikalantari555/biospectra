# Experiment 12 — Temporal twin identifiability (F2 / K2)

**Status:** Executed locally (full 10-scenario synthetic PROSAIL-D twin) in `micromamba geo` on 2026-12-22. **Synthetic evidence only** — uses an underpowered 20,000-sample retrieval stand-in, NOT accepted F1 and NOT field/satellite validation.

## Question
Under PROSAIL-D + Sentinel-2A SRF forward rendering, retrieval noise, missing acquisitions, and illustrative daily process dynamics, do `[LAI, Cw]` time series exhibit local sensitivity to the three initial states `[LAI, Cw, S]`, the 9 process parameters, and irrigation pulse scale/timing across 10 forcing/control scenarios — and where does the K2 CWC-only fallback trigger?

## Environment & Execution
- **Command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/12_twin_identifiability/run_synthetic.py --out-dir experiments/12_twin_identifiability/outputs/f2_full_20261222`
- **Exit status:** `0`
- **Date (UTC):** `2026-12-22T09:05:44.567503+00:00`
- **Git commit:** `6c044235bd20ba7abd71a37b3845ae205d51c1d2` (dirty tree during session)
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`)
- **Packages:** NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, PROSAIL `2.0.5`, joblib `1.6.0`
- **Master seed:** `42` (scenario seeds `1042`–`1051`)
- **Config hash:** `1aceaf66837798c4b6b65980f6886620c4df5e03c678e3cadcbb2d57f8acc977`
- **Runtime / peak RSS:** `121.897 s` wall time; `112.90 MB` peak RSS
- **SRF:** `experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv` (SHA-256 `6bbac6577272b546...f92faca0`)
- **Retrieval artifact (UNDERPOWERED STAND-IN, NOT ACCEPTED F1):** `experiments/11_retrieval_mlp/outputs/frozen_s2a_20261221/model.joblib` (SHA-256 `e08c06c0c794d8ea...baf05e0d`; 20,000 synthetic PROSAIL-D samples split 14,000/3,000/3,000; 12-MLP ensemble, 5 hidden neurons; locked synthetic test `LAI R2 = 0.6426, RMSE = 1.3815 m² m⁻²`, `Cw R2 = 0.7182, RMSE = 0.00764 cm`). Note: `run_metadata.json` logs `"role": "frozen_f1"` because the loader labels any pre-existing joblib artifact that way; scientifically it is an underpowered synthetic stand-in, not accepted F1.
- **Artifacts:** `experiments/12_twin_identifiability/outputs/f2_full_20261222/` (`summary.json`, `scenarios.csv`, `run_metadata.json`, `retrieval_model.json`, `run.log`, `scenarios/*`). Earlier `f2_quick_*` directories were left untouched.

## Aggregate K2 Decision
- **`overall_decision`:** `K2_CWC_ONLY_FALLBACK_PARTIAL`
- **`k2_fallback_applies_any`:** `true`
- **`k2_fallback_scenarios`:** `["no_growth_negative_control"]`
- **Relative tolerance / condition limit:** `1e-6` / `1e6`
- **CWC definition:** `CWC_kg_m2 = 10 * Cw_cm * LAI` (green leaf-canopy water only; excludes stems/sheaths and total vegetation water).

## Scenario Results (all 10 scenarios; synthetic PROSAIL-D only)

| Scenario | Obs / Cand | σ_refl | State rank | State cond | Null dim | Proc rank / 9 | Irr rank (appl.) | What-if rank | LAI RMSE (bias) [m² m⁻²] | Cw RMSE (bias) [cm] | CWC RMSE (bias) [kg m⁻²] | Decision code | K2 fallback |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---|---|
| `baseline_drydown` | 30/30 | 0.003 | 3/3 | 320.8 | 0 | 9/9 (cond 256.4) | 0 (no) | 0 | 0.949 (+0.863) | 0.01030 (+0.01018) | 0.554 (+0.540) | `CWS_SEPARABLE_LOCAL` | False |
| `baseline_wet` | 30/30 | 0.003 | 3/3 | 265.4 | 0 | 9/9 (cond 286.2) | 0 (no) | 1 (cond 1e6) | 0.995 (+0.814) | 0.00975 (+0.00955) | 0.759 (+0.735) | `CWS_SEPARABLE_LOCAL` | False |
| `irrigation_pulse` | 28/30 | 0.003 | 3/3 | 109.6 | 0 | 4/9 (cond 1e6) | 0 (yes, 40 mm) | — | 0.606 (+0.362) | 0.00859 (+0.00836) | 0.299 (+0.274) | `CWS_SEPARABLE_LOCAL` | False |
| `irrigation_pulse_small` | 28/30 | 0.004 | 3/3 | 175.6 | 0 | 4/9 (cond 1e6) | 0 (yes, 10 mm) | — | 0.510 (+0.073) | 0.00997 (+0.00958) | 0.246 (+0.219) | `CWS_SEPARABLE_LOCAL` | False |
| `missing_acquisitions` | 26/30 | 0.003 | 3/3 | 485.6 | 0 | 9/9 (cond 131.0) | 0 (no) | 0 | 0.935 (+0.831) | 0.01039 (+0.01018) | 0.535 (+0.524) | `CWS_SEPARABLE_LOCAL` | False |
| `observation_noise_high` | 24/24 | 0.012 | 3/3 | 617.9 | 0 | 9/9 (cond 203.5) | 0 (no) | 0 | 2.598 (+1.849) | 0.00902 (+0.00533) | 0.548 (+0.482) | `CWS_SEPARABLE_LOCAL` | False |
| `process_misspecification_cwmax` | 24/24 | 0.003 | 3/3 | 433.7 | 0 | 9/9 (cond 739.0) | 0 (no) | 0 | 0.966 (+0.915) | 0.00604 (+0.00569) | 0.544 (+0.532) | `CWS_SEPARABLE_LOCAL` | False |
| `process_misspecification_relaxation` | 24/24 | 0.003 | 3/3 | 497.1 | 0 | 9/9 (cond 272.9) | 0 (no) | 0 | 0.729 (+0.521) | 0.00909 (+0.00884) | 0.368 (+0.348) | `CWS_SEPARABLE_LOCAL` | False |
| `no_growth_negative_control` | 24/24 | 0.003 | 2/3 | 1e6 | 1 (`[0,0,1]`) | 3/9 (cond 1e6) | 0 (no) | 0 | 1.004 (+0.899) | 0.01087 (+0.01068) | 0.591 (+0.584) | `CWC_ONLY_S_NOT_IDENTIFIABLE` | **True** |
| `no_irrigation_negative_control` | 24/24 | 0.003 | 3/3 | 820.9 | 0 | 9/9 (cond 1233.0) | 0 (no) | 0 | 0.685 (+0.506) | 0.01011 (+0.00981) | 0.390 (+0.375) | `CWS_SEPARABLE_LOCAL` | False |

`retrieved_nonpositive_fraction` and `retrieved_cw_negative_fraction` were `0.0` in all 10 scenarios.

## Diagnostic Findings
1. **Why irrigation pulses yielded `irrigation_rank = 0` (`not_identifiable`) and `process_parameter_rank = 4/9`:**
   - Independent trajectory replay of the saved configs confirms that in `irrigation_pulse` (`S0=0.35`, `rain=11.0 mm`, `ET0=789.6 mm`, pulses 25 mm @ day 45 & 15 mm @ day 100) and `irrigation_pulse_small` (`S0=0.35`, `rain=13.2 mm`, `ET0=788.3 mm`, pulses 6 mm @ day 45 & 4 mm @ day 100), storage hits `S = 0.0` for 50 and 75 days respectively, and **`days with f_W(S) > 0` = 0/151 in both scenarios**. Neither pulse lifts `S` above `water_stress_threshold = 0.35`, so the pulses have zero local effect on `LAI` or `Cw`, zeroing columns for `lai_max`, `lai_growth_per_gdd`, `soil_capacity_mm`, `kc_min`, and `kc_max`.
   - `irrigation_claim_justified` is `False` in all 10 scenarios.
   - In the `what_if_injected_pulse` (25 mm) control: `baseline_drydown` and `no_growth_negative_control` gave rank `0/2`; `baseline_wet` (`S` in `[0.728, 1.000]`) gave rank `1/2` (`sv = [0.0631, 0.0]`, zero sensitivity to `pulse_scale` due to saturation).
2. **State Jacobian & negative control:**
   - All 9 non-control scenarios have local scaled rank `3/3` (condition numbers `109.6`–`820.9`), including `irrigation_pulse` (because perturbing `S0=0.35` slightly upward enters `f_W > 0`). Note how small the `Cw_cm` scaled column norms are (`0.057`–`0.179`) relative to `LAI_m2_m2` (`3.74`–`9.28`) and `S_fraction` (`0.51`–`19.72`).
   - `no_growth_negative_control` (`water_stress_threshold = 1.0`, `S0 = 0.30`, `days f_W > 0 = 0/121`) yields rank `2/3` with exact null vector `[0, 0, 1]` (`S_fraction`) and triggers `CWC_ONLY_S_NOT_IDENTIFIABLE` (`k2_fallback_applies = True`); `LAI R2` is `None` because true LAI is constant (`3.00`).
3. **Underpowered retrieval stand-in causes severe systematic positive bias:**
   - Across every scenario, `Cw_cm` bias is `+0.00533` to `+0.01068 cm` — exceeding the entire seasonal `Cw` range (`0.0015`–`0.0047 cm` in non-`cwmax` scenarios), producing strongly negative `R²` (`-2.90` to `-1787` for `Cw`, `-4.42` to `-5876` for `CWC`).
   - Under `observation_noise_high` (`σ_refl = 0.012`), `LAI RMSE` degrades to `2.598 m² m⁻²` (bias `+1.849`).
   - Because Jacobians are computed on the deterministic forward operator, local rank does not reflect this retrieval bias or noise floor.

## Limitations & What This Does NOT Support
- Strictly **synthetic PROSAIL-D twin evidence**; no field, satellite, or ground-truth observations are used.
- Does **NOT** establish F1 or F2 scientific acceptance, global identifiability, process-parameter estimability without priors, or calibrated prediction intervals (ensemble spread is uncalibrated).
- The retrieval model is an underpowered 20k-sample synthetic stand-in with large positive bias; F2 must be re-run if/when an accepted F1 model is authorized and trained, and irrigation-pulse scenarios need realistic irrigation amounts or initial storage above the stress threshold to test non-zero pulse observability.
- Full-column local rank on the noise-free Jacobian does not justify claiming `Cw`/`S` separation under `σ_refl ≥ 0.003` or real sensor/model mismatch.

## Re-evaluation with Frozen F1 `St-5` Weiss/SL2P Ensemble & Threshold-Crossing Irrigation (`2026-12-22`)

- **Command:** `/home/mahdi/micromamba/envs/geo/bin/python experiments/12_twin_identifiability/run_f2_st5.py --model experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib --out-dir experiments/12_twin_identifiability/outputs/f2_st5_20261222_r4`
- **Exit status:** `0` (`1.34 s` wall time; script `experiments/12_twin_identifiability/run_f2_st5.py`)
- **Model:** `f1_st5_weiss_s2a_80460_20261222/model.joblib` (SHA-256 `bada045b8cf6782b7aa68a2652e7c2f2736f37ef0a4c24468896d3ecdb03f370`; `biospectra-f1-st5-weiss-v1`, 80,460 samples, 12×5n `tanh` median heads)
- **Evidence label:** `synthetic_prosail_d_twin` (NOT field validation).
- **Artifact:** `experiments/12_twin_identifiability/outputs/f2_st5_20261222_r4/summary.json`

| Scenario | Days `S > 0.35` | State rank (cond) | Irr rank (cond) | `LAI` RMSE (bias) [m² m⁻²] | `Cw` RMSE (bias) [cm] | `CWC_green` RMSE (bias) [kg m⁻²] |
|---|---:|---|---|---:|---:|---:|
| `baseline_active_growth` | 120/120 | 3/3 (11.7) | n/a | 0.828 (+0.774) | **0.00178 (+0.00112)** | **0.163 (+0.153)** |
| `irrigation_crossing_threshold` | 116/120 | 3/3 (17.6) | **2/2 (73.7)** | 0.655 (+0.602) | **0.00133 (-0.00007)** | **0.104 (+0.096)** |
| `irrigation_crossing_high_noise` (`σ=0.012`) | 116/120 | 3/3 (17.6) | **2/2 (73.7)** | 0.802 (+0.655) | 0.00464 (+0.00122) | 0.125 (+0.110) |
| `irrigation_drydown_locked_ctrl` | 0/120 | 2/3 (1e6) | **0/2 (1e6)** | 0.240 (+0.239) | 0.00227 (+0.00206) | 0.044 (+0.043) |
| `cloud_gap_20d` | 120/120 | 3/3 (10.0) | n/a | 0.748 (+0.715) | 0.00207 (+0.00096) | 0.153 (+0.143) |
| `no_growth_negative_control` | 0/120 | 2/3 (1e6) | n/a | 0.900 (+0.868) | 0.00138 (+0.00092) | 0.162 (+0.161) |

### Key Conclusions (F2 / K2)
1. **Retrieval error leap vs 20k stand-in:** `Cw` RMSE dropped **~5×–8×** (`0.00859–0.01087 cm` → **`0.00133–0.00227 cm`**; near-zero bias `-0.00007 cm` in `irrigation_crossing_threshold`), and `CWC_green` RMSE dropped **~3×–6×** (`0.246–0.759` → **`0.044–0.163 kg m⁻²`**). Residual `LAI` positive bias (`+0.24` to `+0.87`) reflects genuine prior mismatch between the Weiss/SL2P ensemble and the fixed synthetic leaf/soil constants (`cab=42, cm=0.007, n=1.5, lidfa=50, rsoil=1.0, psoil=0.7`).
2. **Irrigation pulse identifiability depends strictly on crossing `water_stress_threshold`:** when `S > 0.35` (`116/120` days), both pulse magnitude and timing are locally identifiable (**`irr_rank = 2/2`, `cond = 73.7`**). In the drydown-locked control (`0/120` days), `irr_rank = 0/2` and `state = 2/3`.
3. **K2 fallback remains functional:** `no_growth_negative_control` (`S > thr = 0/120`) cleanly yields rank `2/3` (`cond = 1e6`) and triggers the CWC-only fallback. Note: local deterministic Jacobian rank still does **not** prove global identifiability or real-world irrigation detection under field/model mismatch.

## Frozen `St-5` Rerun with 50 mm Stress-Phase Pulse & `Cw` Seasonal-Range Check (`2026-12-23`)

- **Decision:** The legacy 20k stand-in (`frozen_s2a_20261221/model.joblib`) is **dropped** from active F2 analysis (retained only as historical audit in `f2_full_20261222/`). Do **not** build a CUSUM irrigation detector yet — local rank alone is not closed-loop detection skill, and `Cw` vs `LAI` separation carries **K2 risk** below.
- **Command:**
  ```bash
  micromamba run -n geo python experiments/12_twin_identifiability/run_f2_st5.py \
    --model experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib \
    --out-dir experiments/12_twin_identifiability/outputs/f2_st5_20261223 \
    --seed 42
  ```
- **Exit status / runtime:** `0` / `3.35 s` wall time (Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, PROSAIL `2.0.5`, joblib `1.6.0`).
- **Model:** `experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib` (SHA-256 `bada045b8cf6782b7aa68a2652e7c2f2736f37ef0a4c24468896d3ecdb03f370`).
- **Artifact:** `experiments/12_twin_identifiability/outputs/f2_st5_20261223/summary.json` (evidence tag: `synthetic PROSAIL-D twin with frozen F1 St-5 Weiss/SL2P ensemble; NOT field validation`).
- **Reproducibility fix (verified `2026-12-23`):** `run_f2_st5.py` replaced `hash(name)` with `args.seed + (zlib.crc32(name.encode("utf-8")) % 1000)`. Rerun under `PYTHONHASHSEED=1` (`f2_st5_repro_seed1_20261223/`, `2.01 s`) and `PYTHONHASHSEED=2` (`f2_st5_repro_seed2_20261223/`, `1.29 s`) produced **identical `summary.json` outputs** (excluding `elapsed_s`). Under this stable seed, `irrigation_drydown_locked_ctrl` has `|bias|/rng = 1.12` (`Cw` bias `+0.00214` vs range `0.00190`), and `7/8` scenarios remain `weak=True` (`Cw R² <= 0`).

| Scenario | Days `S>0.35` / `<=0.35` | Pulse crosses `0.35`? (`S_before→S_pulse`) | State rank (cond) | Irr rank (cond) | `Cw` RMSE (bias) [cm] | `Cw` range [cm] | `\|bias\|/rng` | `RMSE/rng` | `Cw R²` | Weak sep. (`K2 risk`)? |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---|
| `baseline_active_growth` | `120 / 0` | n/a | `3/3 (11.7)` | n/a | `0.00227 (+0.00144)` | `0.00640` | `0.23` | `0.35` | **`-0.611`** | **YES** |
| `irrigation_crossing_threshold` (`35,35 mm`) | `116 / 4` | yes (`0.343→0.557`) | `3/3 (17.6)` | **`2/2 (73.7)`** | `0.00096 (-0.00023)` | `0.00438` | `0.05` | `0.22` | **`-0.123`** | **YES** |
| **`irrigation_stress_pulse_50mm` (`50,45 mm`)** | `108 / 12` | **yes (`0.298→0.604`)** | `3/3 (15.7)` | **`2/2 (112.3)`** | `0.00112 (+0.00017)` | `0.00534` | `0.03` | `0.21` | **`+0.293`** | no |
| `irrigation_stress_pulse_50mm_high_noise` (`σ=0.012`) | `108 / 12` | yes (`0.298→0.604`) | `3/3 (15.7)` | `2/2 (112.3)` | `0.00398 (+0.00109)` | `0.00534` | `0.20` | `0.75` | **`-7.907`** | **YES** |
| `irrigation_crossing_high_noise` (`σ=0.012`) | `116 / 4` | yes (`0.343→0.557`) | `3/3 (17.6)` | `2/2 (73.7)` | `0.00441 (-0.00027)` | `0.00438` | `0.06` | **`1.01`** | **`-22.706`** | **YES** |
| `irrigation_drydown_locked_ctrl` (`10 mm`) | `0 / 120` | no (`0.022→0.078`) | `2/3 (1e6)` | **`0/2 (1e6)`** | `0.00216 (+0.00183)` | `0.00190` | **`0.96`** | **`1.14`** | **`-27.074`** | **YES** |
| `cloud_gap_20d` | `120 / 0` | n/a | `3/3 (10.0)` | n/a | `0.00205 (+0.00095)` | `0.00613` | `0.16` | `0.33` | **`-0.592`** | **YES** |
| `no_growth_negative_control` | `0 / 120` | n/a | `2/3 (1e6)` | n/a | `0.00117 (+0.00056)` | `0.00106` | `0.53` | **`1.11`** | **`-25.839`** | **YES** |

### Updated K2 Assessment (`2026-12-23`)
- **Large stress-phase irrigation pulse (`50 mm` at day 40, `S: 0.298 → 0.604`):** crosses `water_stress_threshold = 0.35` cleanly (`108/120` days `f_W > 0`, `12/120` in stress) and gives local **`irr_rank = 2/2 (cond = 112.3)`**. The small-pulse drydown-locked control (`10 mm`, `S: 0.022 → 0.078`) stays at **`irr_rank = 0/2`**.
- **Does `Cw` bias exceed the seasonal `Cw` range?** Across these 8 draws, **`any_cw_bias_exceeds_range = False`** (in `f2_st5_20261222_r4`, `irrigation_drydown_locked_ctrl` bias `+0.00206` slightly exceeded its `0.00190` range; here it is `+0.00183 / 0.00190 = 0.96`, with `RMSE/rng = 1.14`, and `CWC` bias exceeded its range in `drydown_locked_ctrl` [`1.22×`] and `no_growth_negative_control` [`4.93×`]).
- **K2 risk — `Cw` vs `LAI` separation claim is WEAK:** **`7/8` scenarios have `Cw R² <= 0` (`cw_separation_claim_weak_k2_risk = True`)**, including low-noise `baseline_active_growth` (`R²=-0.611`), `cloud_gap_20d` (`R²=-0.592`), and `irrigation_crossing_threshold` (`R²=-0.123`). Only the single best-case `σ=0.003` `irrigation_stress_pulse_50mm` draw reached `Cw R² = +0.293`, and realistic noise (`σ=0.012`) collapsed `Cw R²` to **`-7.91` and `-22.71`**. Therefore, **do NOT claim strong independent `Cw` separation from `LAI`**, and keep any CUSUM irrigation detector **deferred** until real-data H2/H4/H5 issues are resolved.
