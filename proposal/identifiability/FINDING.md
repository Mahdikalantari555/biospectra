# Finding — Sentinel-2 CWC identifiability under soil and weed confounding

**Status:** **Moved to `proposal/identifiability/`, repaired, tested, and pilot-executed (`2026-12-24`).** Synthetic PROSAIL-D / linear-mixture evidence only; not field validation.

## Changes and Bug Fixes Applied (`2026-12-24`)

1. Moved from repository-root `identifiability/` to `proposal/identifiability/` (`git mv`).
2. Fixed sampling mismatch: replaced `rng.uniform` with seeded `scipy.stats.qmc.LatinHypercube` (`sample_lhs`).
3. Fixed weed-target gradient mismatch: `cwc_gradient_scaled` now multiplies `Cw`/`LAI` derivatives by `(1 - weed_fraction)` for `crop_share`, and stores both `CWC_crop_share_kg_m2` and `CWC_total_pixel_kg_m2` (with `--weed-target {crop_share,total_pixel}`).
4. Added `clean_to_stress` evaluation alongside `in_distribution_pooled` in `benchmark_retrieval`.
5. Added optional `geometry`, `noise_sigma`, `PARAMETERS_FULL` (11 params), `GEOMETRY_PARAMS`, `ccc_g_m2`, `weed_target_values`, and `scenario_jacobian_at` (with MAP prior-augmented FIM) so `experiments/17_target_feasibility_and_screening/` reuses this engine directly.

## Execution Record (`pilot_20261224`)

- **Tests:** `micromamba run -n geo python -m pytest proposal/identifiability/tests experiments/17_target_feasibility_and_screening/tests -q` → **22 passed in 21.48 s**.
- **Command:**
  ```bash
  micromamba run -n geo python proposal/identifiability/src/identifiability.py run \
    --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
    --samples-per-scenario 50 --seed 42 --noise-sigma 0.003 \
    --out proposal/identifiability/outputs/pilot_20261224
  ```
- **Environment:** Python `3.11.18` (`micromamba geo`), NumPy `2.4.6`, pandas `2.3.3`, scikit-learn `1.9.1`, PROSAIL `2.0.5`. SRF S2A v5 SHA-256 `6bbac657...faca0`.
- **Runtime / exit:** `21.54 s` / exit `0` / `0` out-of-`[0,1]` reflectance rows.
- **Pilot metrics (`n=50/scenario`, synthetic CWC `kg m⁻²`, `crop_share`):**
  - Pooled in-distribution ExtraTrees (`n=50` test): overall `RMSE = 0.177`, `R² = 0.793`, `Sp = 0.934` (`clean 0.777`, `soil 0.847`, `weed 0.756`, `combined 0.705`).
  - **Clean-train → stress-test ExtraTrees:** `clean_holdout n=13`: `RMSE = 0.303`, `R² = 0.629`; `soil n=50`: `RMSE = 0.241`, `R² = 0.702`; `weed n=50`: `RMSE = 0.184`, `R² = 0.642`, bias **`+0.080`**; `combined n=50`: `RMSE = 0.189`, `R² = 0.582`, bias **`+0.095`**.
- **Artifacts (gitignored):** `proposal/identifiability/outputs/pilot_20261224/`.

## Limitations

Small pilot (`n=50/scenario` — high sampling noise on `n=12–13` pooled folds); linear weed mixture omits two-layer multiple scattering (**Qiu et al., 2025**); synthetic PROSAIL soil controls only; local FIM SE is uncalibrated. See `experiments/17_target_feasibility_and_screening/FINDING.md` for the full `n=4,000` Stage-1 analysis across all 6 candidates and Khuzestan geometry.
