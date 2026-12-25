# Experiment 18 — Protocol (Frozen `LUT_top40` Presentation Package)

## 1. Frozen Decisions (Recorded 2026-12-25 in `STATUS.md`)

- **Anchor target:** `CWC_green = 10 · Cw · LAI` (**`kg m⁻²` ground**), green leaf-canopy only (excludes stems/sheaths; distinct from leaf `Cw/EWT` in `cm = g cm⁻²`, whole-plant `VWC`, `RWC`, `LWC`, Hajeb et al. 2023 `LSM` `% wb`, and water potential `Ψ`).
  - *Unit correction note:* the task prompt wrote `(10·Cw·LAI, g cm⁻²)`. Dimensionally, `Cw` (`cm = g cm⁻²`) × `LAI` (`m² m⁻²`) = `g cm⁻²`, and multiplying by `10` converts `g cm⁻²` → **`kg m⁻²`** (`1 g cm⁻² = 10 kg m⁻²`). All outputs use `kg m⁻²`.
- **Secondary target:** `CCC = 0.01 · Cab · LAI` (**`g m⁻²` ground**).
- **Frozen retrieval model:** Exact reproduction of Experiment 17 (`main_20261224`) `LUT_top40`:
  - `n_train = 4,000` seeded Latin Hypercube (`qmc.LatinHypercube`, `seed = 42`, `SeedSequence(5042)`) draws across `BROAD_14_RANGES` (`11` PROSAIL-D params + `tts ∈ [15,60]°`, `tto ∈ [0,12]°`, `psi ∈ [0,180]°`).
  - Convolved with official ESA v5 average **S2A** SRF (`experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv`, SHA-256 `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`).
  - Additive Gaussian noise `σ = 0.003`, `StandardScaler` fit on `bands_10` (`B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12`).
  - `k = 40` nearest neighbors in standardized 10-band Euclidean space, inverse-distance weights `w_i = 1 / (d_i + 1e-6)` normalized to sum to `1`.
  - **No MLP rerun, no retraining, no parameter or prior modifications.**
- **Uncertainty estimator:** `LUT_top40` inverse-distance weighted SD (`CWC_green_sd_lut`, `CCC_sd_lut`). Uncalibrated synthetic dispersion — **NOT conformal prediction and NOT field uncertainty**.
- **Primary abstention threshold:** **`CWC_green_sd_lut > 0.288828 kg m⁻²`** (`τ_sd` = `q90` of Exp 17 `main_20261224/wp3/wp3_test_id_predictions.csv`, `test_id_sigma003`, `n = 1,500`, where `[p05, p95]` coverage = `93.13%`, `|err| ≤ 1.645·SD` = `95.67%`; keeping `sd ≤ τ_sd` retains `90.0%` of in-domain synthetic draws). Threshold is computed directly from the committed-run CSV at runtime (asserted equal to `0.288828 ± 1e-6`).
  - Sensitivity companion threshold logged (not replacing primary): `q75 = 0.250959 kg m⁻²`.
  - Secondary `CCC` threshold logged: `q90 = 0.778815 g m⁻²` (`emp_90_interval_coverage_diag = 90.87%`).
- **Companion domain-gap flag (diagnostic, kept separate from spread abstention):** `recon_rmse_std > 0.327672` (`q99` of Exp 17 `test_id_sigma003` nearest-neighbor standardized distance `min(d_std) / √10`).

## 2. Inputs (Read-Only)

- Sentinel-2 L2A scenes: `/home/mahdi/RS/Thesis/Data/s2_output/` (`97` directories, `download_manifest.csv`, `screening_report.csv`, `run_summary.json`).
- Farm polygons: `/home/mahdi/RS/Thesis/Data/RoI/Farms.geojson` (`490` sugarcane polygons; **owner rule:** ignore `status` (`داشت`/`آیش`), treat ALL 490 as active).
- Official ESA v5 average SRFs: `experiments/shared/sentinel2_srf_v5/srf_v5_s2{a,b}_msi.csv`.
- Exp 17 reference table (for threshold derivation & exact reproduction test): `experiments/17_target_feasibility_and_screening/outputs/main_20261224/wp3/wp3_test_id_predictions.csv`.

## 3. Radiometry, Grid Alignment & Masking Rules

1. **Grid:** native 20 m grid (`735 × 733`, `EPSG:32639`). The four 10 m bands (`B2, B3, B4, B8`, shape `1471 × 1466`) align top-left with the 20 m grid and are aggregated via exact 2×2 block mean over rows `0:1470, cols 0:1466` after masking `DN == 0` as `NaN` (if any of the 4 sub-pixels is `DN == 0`, only valid sub-pixels are averaged; if all 4 are `0`, pixel is `NaN`).
2. **Processing baseline offset:** subtract `1000.0` *after* masking `DN == 0` and *only* where `s2:processing_baseline >= 04.00` (`sentinel_20211226_39RTQ_8T121313` only), then divide by `10000.0`.
3. **SCL masking:** keep only **`SCL ∈ {4, 5}`** (vegetation & bare soil/non-vegetated). Exclude `SCL 0,1,2,3,6,7,8,9,10,11` and track every class count explicitly.
4. **Physical reflectance guard:** mask pixels where any of the 10 optical bands is non-finite, `< 0.0`, or `> 1.0` (logging exact count per scene — e.g., `2020-08-23` SWIR hotspots/glint).
5. **Polygon rasterization:** assume `EPSG:4326` for `Farms.geojson` (since GeoJSON `crs` key is `None`), reproject to `EPSG:32639`, rasterize IDs `1..490` with `all_touched=False` (`301,709` pixels, `0` overlaps, `0` empty polygons).
6. **Duplicate & >5% cloud handling (no silent drops):**
   - Run `LUT_top40` and export per-farm/per-scene rows for **all 97** downloaded scenes.
   - Mark `sentinel_20211226_39RTQ_6T182320` (`PB 03.00`) as `is_duplicate_date=True, is_primary_date=False` and `sentinel_20211226_39RTQ_8T121313` (`PB 04.00`) as `is_duplicate_date=True, is_primary_date=True`; report pixel-by-pixel PB04 − PB03 diagnostics explicitly.
   - Use the **96 unique primary dates** for continuous time-series lines, plotting `2020-07-14` (`cloud_fraction = 0.0609 > 0.05`) with a distinct marker and annotating `2021-12-26 PB 03.00` separately.

## 4. Nominal Synthetic Comparison (Figures 4c & 4d)

- Generate one nominal **PROSAIL-D** spectrum (`ident.NOMINAL`: `LAI=3.0, Cw=0.015, Cab=40, Car=8, Cbrown=0, Cm=0.008, N=1.5, lidfa=50, hspot=0.10, psoil=0.5, rsoil=1.0`) per scene using that scene's `MTL.json` `s2:mean_solar_zenith` (`tto = 0.0, psi = 0.0`) and matching platform SRF (`S2A` vs `S2B` v5).
- In Figure 4c's 12-panel layout (`B1–B12`, excluding `B10`), render the 10 available optical bands and explicitly label `B1` and `B9` panels as `"Absent from s2_output/ (not in frozen 10-band LUT)"`.

## 5. Evidence & Claim Boundaries (L1/L2 Only)

- Allowed: data quality verification, spatial/temporal variability, physical consistency, domain gap (real minus nominal PROSAIL-D), spread/abstention rates, `PB 04.00` vs `PB 03.00` difference.
- Prohibited: accuracy claims, `R²`/RMSE against non-existent local truth, equating `CWC_green` to stalk/sheath water or Hajeb `LSM`, interpreting `LUT_top40` spread as calibrated field error bars.
