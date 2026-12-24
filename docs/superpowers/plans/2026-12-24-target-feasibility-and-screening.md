# Stage-1 Target Feasibility & Screening Implementation Plan

> **For agentic workers:** Executing natively task-by-task in `micromamba geo` per user instruction ("run it once and then we can reconsider"). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move and fix `identifiability/` under `proposal/identifiability/`, then build and execute `experiments/17_target_feasibility_and_screening/` covering WP0 (S2 L2A primary audit, local `Data/` + `data/` + `f0_20261222`, prior Exp 01–16 synthesis, and literature grounding from `/home/mahdi/Desktop/papers/`), WP1 (400–2500 nm spectral signatures, local/global sensitivity incl. Saltelli–Sobol + PRCC, S2A/B/C SRF diffs), WP2 (identifiability stress tests across `CORE_6`, `CANOPY_9`, `FULL_11/14/15` + equifinality pairs), WP3 (indices, vectorized LUT, `12×5n` `lbfgs` MLP, `ExtraTrees` across `14`-param broad headline + geometry ablation + `9`-param clean→stress + OOD/weed arms), 12 PNG figures, and an un-forced 7-criteria target-selection matrix.

**Architecture:** `proposal/identifiability/` is moved via `git mv` and repaired as the reusable PROSAIL-D / SRF / LHS / linear-mixture / local-Jacobian engine. `experiments/17_target_feasibility_and_screening/` imports it via repo-relative `sys.path` (zero duplication, zero global installs), runs modular WP0–WP3 stages via `src/run_experiment.py`, and writes immutable outputs under gitignored `outputs/<run_name>/`.

**Tech Stack:** Python `3.11.18` (`micromamba geo`), NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, matplotlib `3.11.2`, PROSAIL `2.0.5`, rasterio `1.4.4`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-24-target-feasibility-and-screening-design.md`

## Global Constraints

- Interpreter: `~/micromamba/envs/geo/bin/python` (no global installs, no system Python).
- Primary satellite sensor: Sentinel-2 L2A (`/home/mahdi/RS/Thesis/Data/s2_l2a/`, official ESA v5 SRFs in `experiments/shared/sentinel2_srf_v5/srf_v5_s2{a,b,c}_msi.csv`, `np.trapezoid`).
- PB `04.00` radiometric offset: apply `(DN - 1000) / 10000` **only** when `s2:processing_baseline >= 04.00` (scene `2021-12-26`), masking `DN == 0` first.
- Evidence classes labeled explicitly everywhere: `synthetic_prosail_d`, `real_s2_l2a_inventory_no_truth`, `selection_exposed_external`, `prior_experiment_synthesis`.
- Never modify `experiments/01–16`, never overwrite non-empty `--out` without `--force`, never commit raw data / `*.csv` / `*.png` / `outputs/`.
- Target decision remains **OPEN** (no fabricated cutoffs, weights, or composite scores).

## Review Focus

1. **`Farms.geojson` undeclared CRS and `Farms_subset.geojson` 3D `EPSG::4979` Z-coords:** verify bounds fall in Khuzestan lon/lat `[48..49, 30..32]`, strip Z before rasterizing, and reproject cleanly to `EPSG:32639`.
2. **PB `04.00` `uint16` underflow & `DN == 0` nodata:** cast to `float64` before subtracting `1000`, mask `DN == 0` to `NaN` first, and assert `2020-01-06`/`2020-07-24` (`02.12`) never have `1000` subtracted.
3. **Weed `crop_share` vs `total_pixel` gradient & edge case `f_weed = 0` or `LAI_total_pixel = 0`:** ensure exact gradient match for all 6 candidates and safe handling when `LAI_total_pixel <= 0`.
4. **Rank-deficient `FULL_11/14/15` Jacobians & degenerate targets:** ensure unregularized SE is `None` whenever `rank < p`, while `CORE_6`/`CANOPY_9` yield finite SE and `MAP` FIM uses `diag(1/(0.5*range)^2)`.
5. **Global `.gitignore` & `run_experiment.py` non-overwrite:** verify `--out` refuses non-empty dirs without `--force`, and `outputs/` stays ignored in both `proposal/identifiability/` and `experiments/17_target_feasibility_and_screening/`.

---

### Task 1: Move & Repair `proposal/identifiability/` + Update `.gitignore` & Proposal Docs
- [ ] `git mv identifiability proposal/identifiability`
- [ ] Update `.gitignore` to ignore `proposal/identifiability/outputs/` and `experiments/17_target_feasibility_and_screening/outputs/`.
- [ ] Update `proposal/identifiability/src/identifiability.py`:
  - Add `sample_lhs(bounds, n, seed) -> pd.DataFrame` using `scipy.stats.qmc.LatinHypercube`.
  - Add `PARAMETERS_FULL`, `GEOMETRY_PARAMS = ("tts", "tto", "psi")`, `DEFAULT_GEOMETRY`, `run_prosail_d_spectrum(params, geometry=None)`.
  - Add `weed_target_values(cane_params, weed_params, weed_fraction)` returning both `crop_share` and `total_pixel` dicts for `LAI, Cab, Cw, CWC_green, Cm, CCC`.
  - Fix `scenario_jacobian` (`cwc_gradient` scaled by `(1 - weed_fraction)` for `crop_share`, `weed_target` arg, `scenario_jacobian_at` helper for arbitrary base/param list/gradients/MAP FIM).
  - Add optional `geometry`, `noise_sigma`, `weed_target` to `generate_dataset` and `run`, plus `clean_to_stress` evaluation alongside `in_distribution_pooled` in `benchmark_retrieval`.
- [ ] Expand `proposal/identifiability/tests/test_identifiability.py` to pin LHS bounds/reproducibility, `(1 - f_weed)` gradient consistency, `total_pixel` vs `crop_share`, `clean_to_stress` disjointness, non-overwrite guard, and `scenario_jacobian_at` MAP FIM.
- [ ] Update `proposal/identifiability/{README,PROTOCOL,FINDING}.md`, `proposal/RESEARCH_DIRECTION_v0.1_{EN,FA}.md` (`20_`→`17_` sketch + `proposal/identifiability/` link), and root `todo.md`.

### Task 2: Create `experiments/17_target_feasibility_and_screening/` Modules & Tests
- [ ] Create `README.md`, `PROTOCOL.md`, `FINDING.md` (Pending execution), `pyproject.toml`, `src/__init__.py`.
- [ ] `src/common.py`: paths, `CANDIDATES`, `INDEX_NAMES`, `compute_indices(bands)`, `KHUZESTAN_GEOMETRY_RANGES`, `PROSAIL_FULL_RANGES`, `CORE_6`, `CANOPY_9`, `srf_loader`, `metadata` & `sha256_file`, `ensure_fresh_output_dir`, `peak_rss_mb`.
- [ ] `src/wp0_audit.py`: primary `Data/s2_l2a/` audit (screening cloud-threshold curve, monthly/platform counts, revisit gaps, `MTL.json`, PB `04.00` check, real S2B farm-median spectra over `Farms_subset.geojson` with `DN==0` & `SCL in {4,5}` & PB `04.00` offset); secondary inventory (`RoI/`, `mpc_clear_farms_subset_2020_2025/`, `Metric/`, `Processed/`, `Weather/`, `biospectra/data/` incl. `ecofi_cirad` `lai/spad/humaer/humtig/mslv/mslt/swc` + dates/coords, `f0_20261222/`); prior `experiments/01–16` synthesis (incl. `04`, `05`, `15_unknown_irrigation`); literature synthesis table grounded in `/home/mahdi/Desktop/papers/` (Hajeb 2023, Qiu 2025, Fang 2024, Filho 2025, Akbari/Hajeb 2025, Ma 2025, Zérah 2024).
- [ ] `src/wp1_sensitivity.py`: 400–2500 nm curves (candidate & confounder sweeps + weed mixture + S2A/B/C v5 SRF overlays), local finite-difference Jacobians (`nominal`, `low_LAI=0.5`, `mid_LAI=2.5`, `high_LAI=5.0`), global PRCC (clean & `combined_stress` with `weed_fraction`), 14-param Saltelli–Sobol (`S1`, `ST` Jansen/Saltelli estimators + 500 vectorized bootstrap 95% CIs), S2A vs S2B vs S2C reflectance/index diffs.
- [ ] `src/wp2_identifiability.py`: `CORE_6` & `CANOPY_9` unregularized FIM SE across scenarios, LAI strata, noise sweep (`σ ∈ {0.001, 0.003, 0.005, 0.010}`), and S2A/B/C; `FULL_11/14/15` SVD singular values, rank, right-singular vectors, cosine similarity, and prior-augmented MAP FIM; noisy equifinality nearest-neighbor pairs (`d_spec <= 2 * sqrt(10) * σ`).
- [ ] `src/wp3_baselines.py`: `14`-param broad headline (`train`/`val`/`test_id` at `σ ∈ {0, 0.003, 0.005}`, `test_s2b_transfer`, geometry ablation `[10b]` / `[10b+cos_sza]` / `[10b+cos_sza+cos_vza+cos_raa]`, `test_dense_slice`, `test_ood_high_lai`, `test_ood_corr_shift_pos`/`neg`, `test_weed_mixture` `crop_share`+`total_pixel`); `9`-param clean→stress attribution; predeclared indices (`val`-selected degree/α Ridge & best index); vectorized chunked LUT (`k=max(10, round(0.01*n_train))`, cap `50`); `MLP_12x5n` (`lbfgs`, `alpha=1e-3`); `ExtraTrees`; full stratified metrics + 2,000-rep paired bootstrap `ΔRMSE` CIs.
- [ ] `src/decision_matrix.py` & `src/plots.py` (12 PNGs) & `src/run_experiment.py` (`--mode {pilot,main}` CLI).
- [ ] `tests/test_core_and_contracts.py` & `tests/test_wp0_and_smoke.py`.

### Task 3: Test, Pilot, Main Run, Inspection & Findings Update
- [ ] Run pytest on `proposal/identifiability/tests` and `experiments/17_target_feasibility_and_screening/tests` in `micromamba geo`.
- [ ] Run `proposal/identifiability` pilot (`--samples-per-scenario 50 --seed 42 --out proposal/identifiability/outputs/pilot_20261224`).
- [ ] Run `experiments/17_` pilot (`--mode pilot --out experiments/17_target_feasibility_and_screening/outputs/pilot_20261224`), inspect runtime/RSS/outputs.
- [ ] Run `experiments/17_` main (`--mode main --out experiments/17_target_feasibility_and_screening/outputs/main_20261224`).
- [ ] Visually inspect key PNGs and review CSV/JSON metrics, warnings, convergence counts, boundary hits.
- [ ] Update `proposal/identifiability/FINDING.md`, `experiments/17_target_feasibility_and_screening/FINDING.md` (with thesis-subject options grounded in results + papers!), and root `todo.md`. Check `git status`.
