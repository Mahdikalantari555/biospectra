# Design — Stage-1 Target Feasibility, Spectral Sensitivity, Identifiability & Baseline Screening (Sentinel-2 L2A)

**Date:** 2026-12-24  
**Status:** Updated after builder check — awaiting final user approval  
**Proposal reference:** `proposal/RESEARCH_DIRECTION_v0.1_EN.md` (WP0, WP1, WP2, diagnostic WP3)  
**Target-variable decision:** OPEN (this design does not freeze a primary target)

---

## 1. Intent and Why

Follow `proposal/RESEARCH_DIRECTION_v0.1_EN.md` in its intended order before committing to any final target variable or temporal/deployment model over sugarcane in Khuzestan, Iran:

1. Keep **Sentinel-2 L2A** as the primary optical sensor (per user instruction and `/home/mahdi/RS/Thesis/Data/s2_l2a/`).
2. Move the existing standalone `identifiability/` workstream into `proposal/identifiability/` and fix its documented defects so it becomes a reusable CWC soil/weed stress-test module rather than an unexecuted parallel track.
3. Deliver all Stage-1 outputs (data/reference audit, prior-experiment synthesis, 400–2500 nm spectral signatures, local and global sensitivity, identifiability stress tests, diagnostic single-date baseline RMSE, figures, and target-selection matrix) in **one new sequential experiment folder**: `experiments/17_target_feasibility_and_screening/` (continuing cleanly after `16_smapvex16_leaf_water_index/`, replacing the proposal sketch's skipped `20_` prefix).

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Move & repair `identifiability/` → `proposal/identifiability/`:** preserve git history (`git mv`), fix its 3 spec/code mismatches (LHS sampling, weed-target gradient factor, clean-to-stress split), extend it cleanly for optional geometry/noise/11-parameter Jacobian/spectrum export, and update references in `todo.md` and `proposal/`.
- **WP0 — Sentinel-2-first data, reference, and prior-experiment audit:**
  - Deep read-only audit of `/home/mahdi/RS/Thesis/Data/s2_l2a/` (145 screened tile-`39RTQ` scenes, 3 downloaded S2B scenes, PB `04.00` `+1000` DN offset, missing `MTD_TL.xml` view angles, cloud-threshold availability curve, real S2B farm-median reflectance spectra with PB `04.00` offset applied).
  - Concise secondary/contextual inventory of `/home/mahdi/RS/Thesis/Data/{RoI,mpc_clear_farms_subset_2020_2025,Metric,Processed,Weather}` and repo-staged `biospectra/data/` (`ecofi_cirad`, `SUGARCANE-SP-23-25`, `zenodo_24381238`, `Ameriflux`, `githuball`, `catboostsugarcane_yield_prediction_regularized.csv`) plus verified F0 public data (`experiments/10_data_feasibility/data/f0_20261222/`).
  - Programmatic synthesis of key results from **all** `experiments/01–16`, including `04_real_sentinel2` (legacy S2B), `05_independent_ewt_validation` (cancelled Dryad HTTP 401 record), and `15_unknown_irrigation` (legacy synthetic pulse alongside `15_khuzestan_deploy`), reading actual output JSON/CSV artifacts where available and clearly marking missing/legacy/cancelled ones.
  - Explicit candidate-variable definitions table with units, scale (leaf vs canopy vs whole-plant), and organ exclusions.
- **WP1 — Spectral signatures and sensitivity:**
  - 400–2500 nm PROSAIL-D signatures sweeping candidate variables, nuisance/confounders (soil `psoil`/`rsoil`, generic weed linear mixture, Khuzestan solar/view geometry), overlaid with official ESA S2A/S2B/S2C v5 SRFs and real PB04-corrected S2B farm-median points.
  - Local finite-difference sensitivity (physical & range-scaled) across 10 S2 bands and all 11 PROSAIL parameters + `tts`, `tto`, `psi` + `weed_fraction` at low/mid/high LAI regimes.
  - Global sensitivity via LHS Partial Rank Correlation Coefficients (PRCC, including `weed_fraction` in the stressed pool) and 14-parameter clean Saltelli–Sobol first-order (`S1`) and total-order (`ST`) indices with 500 vectorized bootstrap CIs per band and per predeclared spectral index.
  - S2A vs S2B vs S2C average-SRF reflectance difference assessment.
- **WP2 — Identifiability stress tests:**
  - Reuse `proposal/identifiability/` across `clean_reference`, `geometry_variation`, `soil_variation`, `weed_mixture`, `noise_sweep`, and `combined_stress`, stratified by LAI density (`low`, `mid`, `high`, `nominal`).
  - Report full-system SVD singular values, rank (`<= 10`), right-singular-vector loadings, and cosine similarity for 11/14/15-param Jacobians, **plus** unregularized full-rank-gated FIM delta-method local SE for all 6 candidates (including `Cm`) on interpretable `<= 10`-param subsets (`CORE_6` and `CANOPY_9`), **plus** a clearly labeled prior-augmented (MAP) FIM diagnostic for 11/14/15-param systems. Include noisy near-indistinguishable spectra pairs (`d_spec` vs `|Δtarget|`).
- **Diagnostic WP3 — Single-date baselines and RMSE:**
  - **Primary (headline) training regime (`14`-param broad, no weed):** canopy + soil (`psoil`, `rsoil`) + Khuzestan geometry (`tts ∈ [15°, 60°]`, `tto ∈ [0°, 12°]`, `psi ∈ [0°, 180°]`) trained on official S2A SRF with additive noise `σ = 0.003`. Evaluates 3 baseline families across all 6 candidates (`LAI`, `Cab`, `Cw`, `CWC_green`, `Cm`, `CCC`): (1) predeclared spectral indices (univariate linear vs degree-2 Ridge selected on `val`, no index fishing), (2) vectorized LUT inversion with top-`k` ensemble spread, and (3) compact simulation-trained regressors (`12×5`-neuron `tanh` MLP ensemble with `lbfgs` + `ExtraTreesRegressor`).
  - **Geometry-feature ablation (aligned with `Data/s2_l2a/` angle availability):** compare `[10 bands]`, `[10 bands + cos_sza]` (matches local `MTL.json`), and `[10 bands + cos_sza, cos_vza, cos_raa]` (requires `MTD_TL.xml`) on the 14-param broad regime.
  - **Evaluation arms:** `test_id` (`σ ∈ {0, 0.003, 0.005}`), `test_s2b_transfer` (S2A-trained → S2B-tested), `test_dense_slice` (`LAI ∈ [4.0, 6.0]` in-domain diagnostic), true extrapolated `test_ood_high_lai` (`LAI ∈ [6.0, 8.0]`), `test_ood_corr_shift_pos` (`ρ = +0.7`) and `test_ood_corr_shift_neg` (`ρ = -0.7`), `weed_mixture` (`crop_share` primary + `total_pixel` side-by-side), and a **secondary `9`-param clean→stress attribution table** (nominal soil/geometry/no-weed train → `geometry`/`soil`/`weed`/`combined` stress tests).
  - Compute paired bootstrap CIs (`2,000` reps, `ΔRMSE` best ML/LUT vs `val`-selected best predeclared index), stratified errors (by LAI, soil, `f_weed`), non-physical/boundary prediction rates, and diagnostic-only spread vs `|error|`.
- **Target-selection matrix & `FINDING.md`:** emit raw WP0–WP3 metrics, within-candidate relative ranks, explicit flags, and qualitative/judgment columns marked `pending_user_review` for all 7 criteria from `RESEARCH_DIRECTION_v0.1_EN.md` §5.2 — no invented pass/fail cutoffs, weights, or composite scores before user review.

### Non-Goals
- No WP4 temporal smoothing / EKF / RTS assimilation run.
- No WP5 calibrated abstention / conformal prediction pipeline.
- No WP6 downloading of the remaining 93–96 S2 L2A scenes or full-scene Khuzestan GeoTIFF map production.
- No Landsat 8/9, HLS (`L30/S30`), or Sentinel-1 SAR modeling (inventory metadata only).
- No GPU, PyTorch, VAE, or PINN architectures.
- No external network requests or dataset downloads.

### Anti-Goals
- Do **not** freeze a final target variable automatically without user review.
- Do **not** describe synthetic RMSE/R² or real S2B reflectance spectra without ground truth as field validation.
- Do **not** conflate leaf `Cw/EWT`, green-leaf `CWC_green`, `CWC_total_pixel`, whole-plant `VWC`, `RWC`, or `LWC`.
- Do **not** silently drop failed fits, non-converged MLP members, or boundary hits.
- Do **not** modify `experiments/01–16` or overwrite existing run directories.
- Do **not** commit raw data or gitignored bulk outputs (`*.csv`, `*.png`, `outputs/`).

---

## 3. Constraints

- **Python environment (mandatory per `AGENTS.md`):** `~/micromamba/envs/geo/bin/python` (verified: Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, matplotlib `3.11.2`, PROSAIL `2.0.5`, rasterio `1.4.4`). Record exact executable, versions, git commit, SRF/input SHA-256, seed, wall time, and peak RSS in `run_metadata.json`.
- **Sensor & SRF contract:** official ESA S2 v5 average SRFs in `experiments/shared/sentinel2_srf_v5/srf_v5_s2{a,b,c}_msi.csv` (`B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12`). Use response-weighted trapezoidal integration (`np.trapezoid`) over `400–2500 nm` at `1 nm` sampling (`400–2400 nm` SRF domain, zero outside). Never mix platforms silently.
- **CPU budget:** pilot run finishes in `< 60 s`; main run targets `~3–8 min` on CPU with vectorized convolution/LUT distances and cached PROSAIL evaluations where identical. Measure pilot runtime and peak RSS before launching main.
- **External data rules:** `/home/mahdi/RS/Thesis/Data/` is read-only. Explicitly handle `Farms.geojson` having `crs = None` (document assumed `EPSG:4326` after bounds check) and `Farms_subset.geojson` having `EPSG::4979` (strip Z when rasterizing). Apply `(DN - 1000) / 10000` **only** to `s2:processing_baseline >= 04.00` (scene `2021-12-26`), never to `02.12` scenes, masking `DN == 0` before offset subtraction.
- **Unverified / off-target data:** label `biospectra/data/githuball/` (forage quality traits `TS, CP, ADF, IVOMD`) and `catboostsugarcane_yield_prediction_regularized.csv` (unverified provenance) as excluded from biophysical validation. Label `Data/Metric/` Landsat products (`LOW_QUALITY`) and `Data/mpc_clear_farms_subset_2020_2025/` (`S30/L30/S1`) as secondary/non-primary context only.
- **Evidence labelling:** every output table, JSON summary, figure subtitle, and `FINDING.md` section carries an explicit evidence class (`synthetic_prosail_d`, `real_s2_l2a_inventory_no_truth`, `selection_exposed_external`, or `prior_experiment_synthesis`).
- **Immutability:** refuse to write into a non-empty `--out` path unless `--force` is explicitly supplied.
- **Gitignore:** add `proposal/identifiability/outputs/` and `experiments/17_target_feasibility_and_screening/outputs/` to `.gitignore`. Note that `*.csv` and `*.png` are already globally gitignored.

---

## 4. Approaches Considered

| Approach | Summary | Tradeoffs | Decision |
|---|---|---|---|
| **1. Move/fix `identifiability/` → `proposal/identifiability/` + single new `experiments/17_target_feasibility_and_screening/`** | Clean `git mv` of the standalone CWC stress module into `proposal/identifiability/` (fixing its 3 bugs), reused by one new sequential experiment `17_` covering WP0–WP2 + diagnostic WP3 RMSE in one output folder. | Zero duplicate physics code; single folder to inspect; preserves `experiments/01–16` and repository `experiments/NN_name/` convention; WP4–WP6 wait for target approval. | **Selected by user** |
| 2. Split immediately into `20_target_feasibility/`, `21_prosail_sensitivity/`, `22_identifiability/`, `23_single_date_baselines/` | Matches the 7-folder sketch in `RESEARCH_DIRECTION_v0.1_EN.md`. | Scatters Stage-1 outputs across 4 folders before target selection is decided; duplicates CLI/metadata plumbing. | Rejected |
| 3. Expand `proposal/identifiability/` directly with WP0–WP3 | Everything under `proposal/`. | Blurs planning docs with executable experiment runs and breaks repo conventions. | Rejected |

**Numbering decision:** User noted Experiment 17 does not exist yet (`16_smapvex16_leaf_water_index/` is latest). Therefore the new folder is `experiments/17_target_feasibility_and_screening/` rather than `20_`, and the folder sketch in `proposal/RESEARCH_DIRECTION_v0.1_{EN,FA}.md` will be updated accordingly (`17_` now, `18_+` deferred after target decision).

---

## 5. Architecture and Specification

### 5.1 Part A — `proposal/identifiability/` (moved and repaired)

Move via `git mv identifiability proposal/identifiability`. Keep backwards-compatible CLI (`run`) and tests, with these targeted fixes and clean extensions:

1. **Bug fix 1 — True Latin Hypercube Sampling:** replace `rng.uniform` in `_sample_params` (and `weed_fraction`) with `scipy.stats.qmc.LatinHypercube(d=..., seed=...)` scaled to declared bounds, matching `PROTOCOL.md` §4. Keep a deterministic helper `sample_lhs(bounds: dict, n: int, seed: int) -> pd.DataFrame`.
2. **Bug fix 2 — Weed-target gradient consistency:** in `scenario_jacobian`, multiply `cwc_gradient` entries by `(1.0 - weed_fraction)` when `weed_target == "crop_share"` so it matches `target = 10 * Cw * LAI * (1 - weed_fraction)`. Also record `CWC_total_pixel_kg_m2 = (1 - f) * CWC_cane + f * CWC_weed` in `synthetic_samples.csv` and support `--weed-target {crop_share,total_pixel}` (default `crop_share`) so both definitions remain auditable.
3. **Bug fix 3 — Clean-train → stress-test separation:** keep the stratified in-distribution 75/25 `ExtraTreesRegressor` split labeled `in_distribution_pooled`, **and** add `clean_to_stress` evaluation (train on `clean_reference` only, evaluate on `soil_variation`, `weed_mixture`, `combined_stress`).
4. **Minimal reusable extensions:**
   - Optional `geometry: dict[str, float] | None` (`tts`, `tto`, `psi`) passed into `run_prosail_d` (defaults remain `30.0, 0.0, 0.0` for backwards compatibility).
   - `run_prosail_d_spectrum` returning the raw 400–2500 nm 1-nm array, and `convolve_spectra` remaining vectorized for `(n_spectra, 2101)`.
   - Optional `noise_sigma: float = 0.0` (Gaussian additive reflectance noise, clipped only if flagged — do **not** silently clamp; record out-of-range counts).
   - `PARAMETERS_FOR_FIM` kept as the 5-parameter legacy default; add `PARAMETERS_FULL` (all 11 PROSAIL parameters: `Cw, LAI, Cab, Car, Cbrown, Cm, N, lidfa, hspot, psoil, rsoil`) + `GEOMETRY_PARAMS` (`tts, tto, psi`).
   - Add `scenario_jacobian_at(base, weed_fraction, param_names, srf, sigma, ...)` so `experiments/17_` can evaluate local Jacobians at arbitrary LAI strata and candidate gradients without copying code.
5. **Doc & reference updates:** update internal paths in `proposal/identifiability/{README.md,PROTOCOL.md,FINDING.md}`, `todo.md`, and `proposal/RESEARCH_DIRECTION_v0.1_{EN,FA}.md` (updating the `20_..26_` sketch to `17_target_feasibility_and_screening/` + deferred `18_+` and linking `proposal/identifiability/`). Note: do not run `proposal/identifiability` inside `proposal/` with tracked outputs; its outputs go to gitignored `proposal/identifiability/outputs/<run_name>/`.

### 5.2 Part B — `experiments/17_target_feasibility_and_screening/`

```text
experiments/17_target_feasibility_and_screening/
  README.md
  PROTOCOL.md
  FINDING.md                 # pre-run "Pending execution", updated post-run
  pyproject.toml
  src/
    __init__.py
    common.py                # constants, candidate defs, indices, Khuzestan priors, I/O guards, metadata
    wp0_audit.py             # S2 L2A primary audit + secondary Data/data/f0 + Exp 01-16 synthesis
    wp1_sensitivity.py       # 400-2500 nm signatures, local Jac, global PRCC + Saltelli-Sobol, S2A/B/C SRF diff
    wp2_identifiability.py   # stress scenarios, LAI strata, SVD/loadings/cosine/FIM SE, twin-spectra pairs
    wp3_baselines.py         # index / LUT / 12x5n MLP / ExtraTrees across ID, OOD-regime, clean->stress, S2A->S2B
    decision_matrix.py       # proposal §5.2 7-criteria matrix + REPORT_SUMMARY.md
    plots.py                 # 12 publication-quality PNG figures (Okabe-Ito/viridis, explicit units & evidence tags)
    run_experiment.py        # CLI: --mode {pilot,main}, overrides, non-overwrite guard
  tests/
    test_core_and_contracts.py
    test_wp0_and_smoke.py
  outputs/                   # gitignored; immutable named runs (e.g. pilot_20261224/, main_20261224/)
```

`common.py` imports `proposal/identifiability/src/identifiability.py` via repo-relative `sys.path` insertion (zero global installs, no code duplication).

### 5.3 Candidate Variables & Weed-Mixture Ground-Truth Rules (Target Decision Remains OPEN)

| Candidate | Formula / Source | Unit | Scale | Stem/sheath water? | `weed_mixture` `crop_share` (primary) | `weed_mixture` `total_pixel` (side-by-side) | Key existing reference |
|---|---|---|---|---|---|---|---|
| `LAI` | PROSAIL `LAI` | m² m⁻² | canopy | n/a | `(1 - f) * LAI_cane` | `(1 - f) * LAI_cane + f * LAI_weed` | GROUNDED EO (`n=4,160`, non-sugarcane), SMAPVEX16 `PAI_TRUE` (`n=48`), EcoFi `lai` (check join) |
| `Cab` | PROSAIL `Cab` | µg cm⁻² | leaf | n/a | `Cab_cane` | `( (1-f)*LAI_cane*Cab_cane + f*LAI_weed*Cab_weed ) / LAI_total_pixel` | EcoFi `spad` (proxy only, not calibrated Cab) |
| `Cw` | PROSAIL `Cw` (EWT) | cm (≡ g cm⁻²) | leaf | excluded | `Cw_cane` | `( (1-f)*LAI_cane*Cw_cane + f*LAI_weed*Cw_weed ) / LAI_total_pixel` | None verified locally (Exp 05 Dryad cancelled) |
| `CWC_green` | `10 * Cw * LAI` | kg m⁻² | green leaf canopy | **excluded** | `10 * Cw_cane * LAI_cane * (1 - f)` | `(1 - f) * CWC_cane + f * CWC_weed` | SMAPVEX16 `Leaves PWC_AREA` (`n=55`, selection-exposed, non-sugarcane) |
| `Cm` | PROSAIL `Cm` (LMA) | g cm⁻² | leaf | n/a | `Cm_cane` | `( (1-f)*LAI_cane*Cm_cane + f*LAI_weed*Cm_weed ) / LAI_total_pixel` | EcoFi `mslv`/`mslt` are T/ha biomass, not LMA directly |
| `CCC` | `0.01 * Cab * LAI` | g m⁻² | canopy | n/a | `0.01 * Cab_cane * LAI_cane * (1 - f)` | `(1 - f) * CCC_cane + f * CCC_weed` | Derived benchmark (check consistency with `LAI`/`Cab`) |

*(Unit check: `Cab` is µg cm⁻² = `10⁻²` g m⁻² leaf, so `Cab [µg cm⁻²] * LAI [m² leaf m⁻² ground] * 0.01 = g m⁻² ground`. Verify via unit test. In WP2 weed Jacobians, `f_weed` is treated as fixed at `0.25` for `CORE_6`/`CANOPY_9` local SE comparison, and included as a free nuisance column only in the full 15-param SVD/MAP diagnostic with exact partial derivatives `d(target)/d(f_weed)` matching the selected target rule.)*

### 5.4 Simulation Parameter Ranges (Sugarcane-Oriented Screening Bounds, Not Local Field Priors)

Use the 11 PROSAIL parameters from `proposal/identifiability/src/identifiability.py` (`Cw: 0.005–0.030`, `LAI: 0.2–6.0`, `Cab: 10–80`, `Car: 3–20`, `Cbrown: 0.0–0.5`, `Cm: 0.002–0.020`, `N: 1.0–2.5`, `lidfa: 30–70`, `hspot: 0.01–0.50`, `psoil: 0.0–1.0`, `rsoil: 0.5–1.5`) **plus Khuzestan-informed geometry** verified directly from `Data/s2_l2a/` `MTL.json`:
- `tts`: `15°–60°` (local S2B scenes span `19.7°–56.7°`)
- `tto`: `0°–12°` (Sentinel-2 MSI cross-track swath)
- `psi`: `0°–180°` (relative azimuth symmetry)
- `weed_fraction`: `0.0–0.5` (generic PROSAIL-D linear areal mixture, fixed synthetic endmember)

Explicitly disclose these as broad screening bounds (not empirically fitted Khuzestan cultivar priors).

### 5.5 WP0–WP3 Detailed Specifications

- **WP0 (`wp0_audit.py`):**
  - Read `Data/s2_l2a/screening_report.csv`, `run_summary.json`, `download_manifest.csv`, and all 3 `sentinel_*/MTL.json` + band rasters/SCL. Verify PB `04.00` `+1000` DN offset on `2021-12-26` (comparing median DN vs `2020-01-06` and checking `DN == 0` count before offset), compute cloud-threshold counts (`0.0, 0.005, 0.01, 0.02, 0.05, 0.10, 0.20`), revisit-gap distribution, and monthly/platform availability.
  - Extract **real S2B farm-median reflectance** (with `SCL in {4, 5}`, `DN == 0` excluded, PB `04.00` offset applied to `2021-12-26` only, native 20 m grid with 10 m bands bilinearly resampled using nodata=0 guard) over `Farms_subset.geojson` (32 R11 farms, active `'داشت'` vs fallow `'آیش'`) — tagged `real_s2_l2a_inventory_no_truth`.
  - Secondary inventory: `Data/RoI/` attributes (blocks, varieties, cultivated/fallow), `Data/mpc_clear_farms_subset_2020_2025/manifest.csv` counts (`S30/L30/S1`), `Data/Metric/` + `Data/Processed/` metadata note, `biospectra/data/ecofi_cirad/` (`lai`, `spad`, `humaer`, `humtig`, `mslv`, `mslt`, `swc` counts, date span, trial/site/coordinate availability!), `SUGARCANE-SP-23-25/` count/CRS, `zenodo_24381238/` schema/dates, `Ameriflux/` sugarcane files, `githuball` & `catboostsugarcane...` exclusions, and `experiments/10_data_feasibility/data/f0_20261222/` counts.
  - Prior-experiment synthesis (`prior_experiments_summary.csv`): read key JSON/CSV outputs from **all** `experiments/{01,02,03,04_real_sentinel2,05_independent_ewt_validation,06,07,08,09,10,11,12,13,14,15_unknown_irrigation,15_khuzestan_deploy,16_smapvex16_leaf_water_index}` where present on disk, recording `artifact_found`, `status` (e.g., `active`, `legacy`, `cancelled`), exact key metrics, and evidence class. Never fabricate missing numbers.

- **WP1 (`wp1_sensitivity.py`):**
  - 400–2500 nm curves (1 nm) for nominal sugarcane + 5-level sweeps of `LAI, Cab, Cw, Cm, N, Cbrown, psoil, rsoil, tts` + generic weed linear mixture (`f_weed ∈ {0, 0.25, 0.5}`). Save tidy/compact curve CSVs + SRF overlays (`srf_v5_s2{a,b,c}_msi.csv`).
  - Local central-difference Jacobians (physical & range-scaled) over `PARAMETERS_FULL + GEOMETRY_PARAMS` (+ `weed_fraction` in weed scenarios) at `nominal`, `low_LAI (0.5)`, `mid_LAI (2.5)`, `high_LAI (5.0)`.
  - Global sensitivity: (a) **PRCC** from LHS design (`n_global`, including `weed_fraction ∈ [0, 0.5]` in a separate `combined_stress` PRCC pool) across 10 bands + 10 predeclared indices; (b) **Saltelli–Sobol (`S1`, `ST`)** on the **14 clean canopy/soil/geometry parameters** using `scipy.stats.qmc.Sobol` (power-of-2 `n_sobol_base`, Jansen estimator for `ST`, Saltelli estimator for `S1`, vectorized 500-replicate bootstrap 95% CIs on `S1`/`ST`: `N_base * (14 + 2)` calls → pilot `32` = `512` calls, main `256` = `4,096` calls). No separate 15-param weed Sobol pass (keeps CPU cost bounded; weed effect is captured by `combined_stress` PRCC and WP2/WP3).
  - **S2A vs S2B vs S2C SRF check:** convolve the exact same 1 nm spectra across all 3 official v5 SRFs and report per-band mean/max `|ΔR|` and index `|Δindex|`.

- **WP2 (`wp2_identifiability.py`):**
  - Scenarios: `clean_reference`, `geometry_variation`, `soil_variation`, `weed_mixture`, `combined_stress` (with `σ_refl ∈ {0.001, 0.003, 0.005, 0.010}` noise sensitivity sweep on FIM SE).
  - At `low_LAI (0.5)`, `mid_LAI (2.5)`, `high_LAI (5.0)`, and `nominal`, evaluate three explicit parameterizations so rank-deficiency (`p > 10` bands) never hides diagnostics:
    1. **`CORE_6 = (Cw, LAI, Cab, Cm, psoil, rsoil)`** (`6 ≤ 10` bands) — unregularized full-rank-gated FIM `(J^T J) / σ²` yielding finite delta-method SE for **all 6 candidates (including `Cm`)** and powering the `σ_refl` sweep.
    2. **`CANOPY_9 = (Cw, LAI, Cab, Cm, N, Car, lidfa, psoil, rsoil)`** (`9 ≤ 10` bands) — near-saturated 10-band spectral conditioning diagnostic.
    3. **`FULL_11/14/15` (`PARAMETERS_FULL`, `+ GEOMETRY_PARAMS`, `+ weed_fraction`)** — SVD singular values, rank (`<= 10`), right-singular-vector loadings (`V`), pairwise cosine similarity, unregularized SE reported strictly as `None` (since `rank < p`), **plus** clearly labeled **prior-augmented (MAP) FIM** `J^T J / σ² + diag(1 / (0.5 * range_j)²)` (echoing Exp 03's `spectral_only` vs `prior_augmented` split).
  - **Equifinality / confounding pairs:** in the noisy (`σ=0.003`) S2A band pool, find nearest-neighbor pairs whose Euclidean spectral distance is `<= sqrt(10) * σ * 2` (or top-percentile closest pairs) and summarize the distribution of latent `|Δtarget|` (and `Δtarget / range`), showing directly which candidates suffer large non-uniqueness!
  - Repeat `CORE_6` and `CANOPY_9` nominal Jacobians under S2A, S2B, and S2C.

- **WP3 (`wp3_baselines.py`):**
  - Independent, non-overlapping latent draws (`SeedSequence`):
    - **Primary (headline) dataset — `14`-param broad (no weed):** `train` (`n_train`), `val` (`n_val`), `test_id` (`n_test`), varying all 11 PROSAIL parameters + Khuzestan geometry (`tts ∈ [15°, 60°]`, `tto ∈ [0°, 12°]`, `psi ∈ [0°, 180°]`), official `S2A` SRF, additive Gaussian noise `σ = 0.003` (also evaluate `test_id` at `σ ∈ {0.0, 0.005}` and `test_s2b_transfer` convolving the same latent `test_id` spectra with `S2B`).
    - **Geometry-feature ablation on `14`-param broad:** evaluate LUT/MLP/ExtraTrees with three explicit feature sets: (1) `[10 bands]` (primary reflectance-only baseline), (2) `[10 bands + cos_sza]` (matches what local `Data/s2_l2a/` `MTL.json` currently supplies), and (3) `[10 bands + cos_sza, cos_vza, cos_raa]` (matches full `MTD_TL.xml`).
    - **Regime, extrapolation, and weed evaluation arms on the `14`-param broad model:**
      - `test_dense_slice`: `LAI ∈ [4.0, 6.0]` (explicitly labeled **in-domain dense slice**, not OOD).
      - `test_ood_high_lai`: `LAI ∈ [6.0, 8.0]` (true out-of-range extrapolation for mature sugarcane).
      - `test_ood_corr_shift_pos` & `test_ood_corr_shift_neg`: Gaussian-copula rank-correlated `Cw–LAI` shifts at Spearman `ρ = +0.7` and `ρ = -0.7` (`n_stress` each).
      - `test_weed_mixture`: `f_weed ∈ [0, 0.5]`, reporting metrics against **both** `crop_share` (primary) and `total_pixel` (side-by-side) per §5.3.
    - **Secondary attribution model — `9`-param clean→stress:** separate model trained at fixed nominal soil (`psoil=0.5, rsoil=1.0`), nominal geometry (`tts=30°, tto=0°, psi=0°`), and `f_weed=0` (`n_train` or configurable `n_clean_train = n_train`), evaluated strictly on `stress_geometry`, `stress_soil`, `stress_weed`, and `stress_combined` (`n_stress` each) to isolate single-factor vs interaction degradation.
  - **Predeclared spectral indices (no index fishing):** `NDVI(B8,B4)`, `EVI2(B8,B4)`, `NDRE_B8A_B5`, `NDRE_B8A_B7`, `CIrededge(B7/B5 - 1)`, `NDII_B8A_B11`, `NDMI_B8_B11`, `NDWI_B8A_B12`, `GVMI_B8A_B11`, `MSI_B11_B8A`. Fit univariate linear and degree-2 polynomial Ridge regressions (`α ∈ {0.0, 1e-4, 1e-3, 1e-2, 0.1, 1.0}`) on `train` only; **use `val` strictly** to pick `(degree, α)` and the **"best predeclared index"** per candidate before evaluating once on `test_id` and stress arms (zero test leakage).
  - **Vectorized LUT inversion:** compute Euclidean distance over the 10 standardized/raw bands (chunked NumPy matrix ops — zero Python loops over test rows) against `train` LUT, take top-`k` (`k = max(10, round(0.01 * n_train))`, capped at `50` — explicitly recorded), report inverse-distance-weighted median/mean prediction, ensemble SD & IQR, empirical 90% spread coverage (diagnostic), and spectral reconstruction RMSE. (For geometry-feature arms, standardize band + cosine features using `train` SD.)
  - **Compact simulation-trained regressors:**
    - `MLP_12x5n`: 12 independent `MLPRegressor(hidden_layer_sizes=(5,), activation="tanh", solver="lbfgs", alpha=1e-3, max_iter=...)` members with `StandardScaler` on X and y, median aggregation, ensemble SD, convergence count (`n_iter_ >= max_iter`), echoing Ma et al. (2025).
    - `ExtraTrees`: `n_estimators=160, min_samples_leaf=2, max_features=1.0` comparator.
  - **Metrics per candidate × model × test arm:** `n`, `RMSE`, `MAE`, `bias`, `nRMSE_range` (`RMSE / (max - min)` of `train` bounds), `nRMSE_std` (`RMSE / std(y_true)`), `R²`, `Pearson r`, `Spearman rho`, `non_physical_frac` (`< 0` or outside declared bounds), stratified RMSE by `LAI` bin (`<1`, `1–3`, `>3`), `rsoil` bin, and `f_weed` bin, plus **paired bootstrap (`2,000` reps) `ΔRMSE` 95% CIs** vs the `val`-selected best predeclared spectral index for each candidate.

- **Decision Matrix & Report (`decision_matrix.py`, `plots.py`):**
  - Build `target_decision_matrix.csv` & `.md` covering the 7 criteria of `RESEARCH_DIRECTION_v0.1_EN.md` §5.2 (`sensor_sensitivity`, `identifiability`, `simulation_realism`, `reference_data_compatibility`, `temporal_behaviour`, `practical_relevance`, `cpu_feasibility`). Output **raw quantitative metrics, within-candidate ranks, and explicit risk flags** (`rank_deficient_unreg`, `no_local_ref_data`, `stem_water_excluded`, `selection_exposed_external`) without inventing pass/fail cutoffs, weights, or a composite score. Qualitative columns (`simulation_realism`, `temporal_behaviour`, `practical_relevance`) are explicitly marked `pending_user_review`.
  - Generate the 12 PNG figures under `<out>/figures/` plus `REPORT_SUMMARY.md`, `manifest.json` (SHA-256 of inputs/SRFs/code), and `run_metadata.json`.
  - Pre-create `experiments/17_target_feasibility_and_screening/FINDING.md` with **Pending execution**, then update post-run with exact measured numbers, commands, environment, runtime, RSS, warnings, failures, exclusions, and evidence labels.

### 5.6 Run Modes & Defaults

| Mode | `n_train` | `n_val` | `n_test` | `n_stress` | `n_sobol_base` | `n_mlp_members` | `mlp_max_iter` | Purpose |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `pilot` | 200 | 80 | 100 | 80 | 32 | 3 | 150 | Fast end-to-end smoke check & timing/RSS measurement |
| `main` | 4,000 | 1,000 | 1,500 | 500 | 256 | 12 | 400 | Full CPU Stage-1 evidence run (adjust only if pilot shows >10 min) |

---

## 6. Left to the Builder

- Internal helper decomposition and caching of PROSAIL runs (e.g., sharing `clean_reference` 1 nm spectra across S2A/S2B/S2C convolutions so PROSAIL runs once instead of 3×).
- Chunk size for vectorized LUT distance computation (keep peak RSS modest, e.g., < 500 MB).
- Exact matplotlib figure aesthetics, axis labels, legends, and DPI (`>= 150`).
- Exact implementation of Jansen/Saltelli Sobol estimators (verified against an analytical test function in pytest).
- Whether `proposal/identifiability` exposes `scenario_jacobian_at` via a thin wrapper or refactored `scenario_jacobian`.

---

## 7. Verification & Acceptance Gates

1. **Unit & contract tests pass in `micromamba geo`:**
   - `micromamba run -n geo python -m pytest proposal/identifiability/tests experiments/17_target_feasibility_and_screening/tests -q`
   - Covers: LHS bounds/reproducibility, `(1 - weed_fraction)` gradient consistency (`crop_share` & `total_pixel`), clean→stress disjointness, `cwc_kg_m2`/`CCC` units, SRF convolution & S2A/B/C loading, Saltelli–Sobol estimator accuracy on an analytical function (e.g. linear/Ishigami), vectorized LUT exactness vs brute force, spectral index formulas, PB `04.00` `+1000` DN offset & `DN == 0` guard, non-overwrite guard, and a tiny PROSAIL smoke run.
2. **`proposal/identifiability/` pilot runs cleanly (exit 0)** into gitignored `proposal/identifiability/outputs/pilot_20261224/` (no overwrite).
3. **`experiments/17_target_feasibility_and_screening/` pilot runs cleanly (exit 0)** into `outputs/pilot_20261224/`; verify all expected CSV/JSON/MD/PNG files, zero NaNs in required columns, timing, and peak RSS.
4. **`main` run executes into a fresh directory** `outputs/main_20261224/` (pilot preserved untouched).
5. **Post-run review & docs:** update `experiments/17_target_feasibility_and_screening/FINDING.md`, `proposal/identifiability/FINDING.md`, `proposal/RESEARCH_DIRECTION_v0.1_{EN,FA}.md`, and root `todo.md` with exact commands, versions, seed, runtime, RSS, failures/boundary hits, and honest interpretation. Confirm via `git status` that zero raw data or bulky CSV/PNG outputs are staged.
