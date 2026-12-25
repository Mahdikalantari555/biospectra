# Experiment 18 — Scientific Finding (Khuzestan Frozen `LUT_top40` Presentation Package)

**Status:** **Executed & reviewed (`2026-12-25`).**  
**Evidence classification:** `real_s2_l2a_unvalidated_l1_l2` + `synthetic_prosail_d_nominal_comparison`.  
**Claim boundary:** **NO local Khuzestan field truth exists. NO accuracy claims (`R²`/RMSE vs field data) are made anywhere.** All findings strictly concern data verification, spatial/temporal variability, physical consistency, domain gap, and spread/abstention diagnostics.

---

## 1. Frozen Decision & Execution Record

- **Frozen decision recorded in `STATUS.md` (`2026-12-25`):**
  - **Anchor target:** `CWC_green = 10 · Cw · LAI` (**`kg m⁻²` ground**; green leaf-canopy only, **excludes stems/sheaths**, distinct from `Cw/EWT`, `VWC`, `RWC`, `LWC`, Hajeb et al. 2023 `LSM` `% wb`, and water potential `Ψ`).
    - *Unit correction documented:* the task request wrote `(10·Cw·LAI, g cm⁻²)`; because `Cw` is in `cm (= g cm⁻²)` and `LAI` is `m² m⁻²`, multiplying by `10` yields **`kg m⁻²`** (`1 g cm⁻² = 10 kg m⁻²`), matching `common.py`, `identifiability.py`, and Experiment 17.
  - **Secondary target:** `CCC = 0.01 · Cab · LAI` (**`g m⁻²` ground**).
  - **Frozen model:** Experiment 17 (`main_20261224`) **`LUT_top40`** — `4,000` seeded LHS draws (`seed = 42`), `BROAD_14_RANGES`, official ESA v5 average **S2A** SRF (`6bbac657...faca0`), `σ = 0.003`, `StandardScaler` on `bands_10`, `k = 40`, inverse-distance weights `1 / (d + 1e-6)`. **No MLP rerun; no model or data modifications.**
  - **Exact reproduction verified:** `cKDTree(leafsize=32, workers=-1)` reproduced Experiment 17's `wp3_test_id_predictions.csv` to machine precision: `max|Δ|` = `1.07e-15` (`CWC_green_pred_lut`), `7.22e-16` (`CWC_green_sd_lut`), `4.22e-15` (`CCC_pred_lut`), `1.78e-15` (`CCC_sd_lut`).
  - **Uncertainty estimator:** `LUT_top40` inverse-distance weighted SD (uncalibrated synthetic dispersion; **not** conformal prediction or field error bars).
  - **Primary abstention threshold:** **`CWC_green_sd_lut > 0.288828 kg m⁻²`** (`τ_sd` = `q90` of Exp 17 `test_id_sigma003`, `n = 1,500`, where `[p05, p95]` coverage = `93.13%`, `|err| ≤ 1.645·SD` = `95.67%`; keeping `sd ≤ τ_sd` retains `90.0%` of in-domain synthetic draws, cutting synthetic RMSE `0.1591 → 0.1451 kg m⁻²` vs dropped `0.2519 kg m⁻²`). Sensitivity companion: `q75 = 0.250959 kg m⁻²`; secondary `CCC q90 = 0.778815 g m⁻²`.
  - **Companion out-of-hull diagnostic (kept separate from spread abstention):** `recon_rmse_std > 0.327672` (`q99` of Exp 17 `test_id_sigma003` nearest-neighbor standardized distance `min(d_std) / √10`).
  - **Owner rule enforced:** `Farms.geojson` `status` (`داشت`/`آیش`) attribute was **never read or used**; all **`490`** polygons were treated as active.

- **Focused tests:** `micromamba run -n geo python -m pytest experiments/18_khuzestan_cwc_presentation/tests -v` → **4 passed in 21.75 s** (fixed `sys.path` ordering in `frozen_lut.py` using `append` so `run_experiment` resolves cleanly inside Exp 18).
- **Full 97-scene run:**
  ```bash
  micromamba run -n geo python experiments/18_khuzestan_cwc_presentation/src/run_experiment.py \
    --out experiments/18_khuzestan_cwc_presentation/outputs/main_20261225
  ```
  - Exit status: `0`
  - Git base commit: `f17677572a75f4dc2db460983b1ceb6d9b8c814c`
  - Wall time: **`281.19 s`** (`verify=2.08 s`, `build_lut=16.69 s`, `lut_97_scenes=251.37 s`, `aggregate_tables=6.53 s`, `plots=4.52 s`)
  - Peak RSS: **`797.84 MB`**
  - Environment: `/home/mahdi/micromamba/envs/geo/bin/python` — Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, matplotlib `3.11.2`, PROSAIL `2.0.5`, rasterio `1.4.4`.
  - Official ESA v5 SRFs (`experiments/shared/sentinel2_srf_v5/`): S2A `6bbac657...faca0`, S2B `e9a73c4f...f24a`, S2C `171ca01b...3f07`.
  - Output directory (gitignored): `experiments/18_khuzestan_cwc_presentation/outputs/main_20261225/` (`verification/`, `per_farm/`, `regional/`, `tables/`, `maps/`, `figures/fig_{a,b,c,d}_*.png`, `frozen_lut_provenance.json`, `run_metadata.json`).

---

## 2. Step 1 — Data Verification Findings (`/home/mahdi/RS/Thesis/Data/s2_output/` & `Farms.geojson`)

Nothing was silently dropped; all 12 archive findings are logged in `verification/verification_summary.json`:

1. **Scene count & duplicate date:** `97` downloaded directories = **`96` unique dates** (`2020-01-06` to `2021-12-26`), all tile **`39RTQ`**, relative orbit **`49`**, `42` Sentinel-2A + `55` Sentinel-2B (`0` S2C). Processing baselines: `02.12` (`71`), `03.00` (`25`), `04.00` (`1`). **`2021-12-26` is duplicated** (`PB 03.00` `sentinel_20211226_39RTQ_6T182320` and `PB 04.00` `sentinel_20211226_39RTQ_8T121313`). Both were processed; `PB 04.00` is marked primary for continuous 96-date lines.
2. **Cross-baseline diagnostic (`2021-12-26`, `PB 04.00 − PB 03.00` after `-1000` offset):** SCL disagreed on **`63,716 / 301,709` (`21.1%`)** farm pixels, recovering **`+61,942` valid pixels** (`231,740 → 293,682`). On the `230,962` clear-overlap pixels, mean shifts ranged from **`+0.00739` (`B2`)** down to **`+0.00118` (`B12`)** (`max|d| = 0.8482` on `B8`). Resulting `CWC_green` shifted modestly: farm-mean `0.1359` (`PB 04.00`) vs `0.1401` (`PB 03.00`), pooled `0.1356` vs `0.1470 kg m⁻²`.
3. **Cloud-limit mismatch:** `run_summary.json` actually used **`scl_cloud_limit_fraction = 0.1` (`10%`)**, not `0.05`. One scene — **`2020-07-14`** (`cloud_fraction = 0.0609`, farm cloud `6.10%`) — exceeds `5%`; retained, processed, and marked explicitly (`▲`) on plots. (Screening report had `145` scenes / `141` unique dates; `48` excluded with `cloud_fraction ≥ 0.103`, median `0.697`.)
4. **Unmasked inputs & missing assets:** `cloud_mask_applied = False` in `run_summary.json` and all `97` manifest rows. **`B1`, `B9`, `B10`, `qa60.tif`**, `MTD_TL.xml` (view angles), and `BOA_ADD_OFFSET` metadata keys are absent from all `97` scene directories (`mgrs:grid_square` is also empty `""`). Only `10` optical bands (`B2..B8A, B11, B12`) + `scl.tif` + `MTL.json` exist. One directory (`sentinel_20210624_39RTQ_5T171209`) contains an extra `swir16.tif.aux.xml` sidecar. GeoTIFF `nodata` tag shifts from `None` (`71` scenes) to `0.0` (`26` scenes from `2021-06-24` onward).
5. **Mixed native resolutions:** `B2, B3, B4, B8` are 10 m (`1471×1466`) while `B5, B6, B7, B8A, B11, B12, SCL` are 20 m (`735×733`). Exact `2×2` block mean over `[0:1470, 0:1466]` after masking `DN == 0` aligned them onto the `EPSG:32639` 20 m grid (`-1000` subtracted only for `PB 04.00`).
6. **Gaps & winter `SCL 7`:** Two orbital intervals were absent from STAC screening (`2020-10-02 → 10-12`, `10 d`; `2021-10-12 → 11-06`, `25 d`). Primary downloaded gaps: min `5 d`, median `5 d`, p90 `15 d`, max `30 d` (`2020-11-11 → 12-11`; `6` intervals `> 15 d`). Across all `97` scenes inside farms, `SCL 4` = `53.63%`, `SCL 5` = `39.04%`, **`SCL 7 (Unclassified)` = `6.02%`** (peaking at `26–36%` in Nov–Jan, dropping `2021-12-01` clear fraction to `58.2%`!), `SCL 6 (Water)` = `0.74%`, `SCL 2` = `0.35%`, cloud/shadow/cirrus = `0.21%`, `SCL 0/1/11` = `0.00%`.
7. **Out-of-range reflectance guard:** Across all `97` scenes, **`0` `DN == 0`** pixels and **`0` negative reflectances** occurred inside farms, while **`154` clear `SCL ∈ {4,5}` pixels across `21` scenes had `R > 1.0`** (max `72` on `2020-08-23`, `B11` up to `1.469`, `B12` up to `1.514` — consistent with August pre-harvest burning hotspots or specular glare) and were masked with counts logged.
8. **`Farms.geojson` geometry:** `crs` key is `None` (assumed `EPSG:4326`). Reprojected to `EPSG:32639`: `490` unique `OGC_FID` / `Farm` names (`croptype = 'نیشکر'`), **`0` invalid geometries**, **`0` outside raster bounds**, **`0` overlapping 20 m pixels**, **`0` empty polygons**, **`301,709` 20 m pixels** (`12,068.4 ha` raster vs `12,070.6 ha` vector; `57–870` px/farm, median `630`). Across the `96` primary dates: **`26,890,966 / 28,964,064` (`92.84%`)** valid pixel-scene observations.

---

## 3. L1/L2 Physical Consistency, Domain Gap & Key Discoveries

### 3.1 Per-Farm & Regional `CWC_green` Dynamics (No Monthly Averaging)
- **Date coverage:** median/p25/p75 = **`100.0%`**, min = **`99.0%`** (`95/96` dates); valid farms per primary date ranged `464` (`2021-12-01`) to `490`.
- **Two-year seasonal cycle (regional farm mean closely tracks pooled-pixel mean):** trough `0.078 kg m⁻²` (`2020-03-01`) → grand-growth peak `0.460 kg m⁻²` (`2020-08-28`, S2A; pooled `0.463`), secondary 2021 peak `~0.37 kg m⁻²` (`Sep 2021`). Across `490` farms, temporal-mean `CWC_green` spans `0.063–0.439 kg m⁻²` (median `0.262`, IQR `0.188–0.308`); `CCC` spans `0.155–0.806 g m⁻²` (median `0.447`).
- **Representative map (`fig_a`, `2020-08-28`, S2A, PB `02.12`, SZA `26.5°`, clear `98.7%`):** captures crisp parcel-scale contrast between bare/sparse strips (`~0.05 kg m⁻²`) and peak canopies (`0.8–1.05 kg m⁻²`), `mean = 0.463 kg m⁻²`, `mean SD = 0.150`, abstained `3.9%` (`11,554 px`). Notice heteroscedasticity: bare/low-`CWC_green` strips show very low `SD` (`0.02–0.05`), pulling regional mean `SD` down.
- **Individual-farm rotation signal (`fig_b`):** without ever reading `status`, `R16-20` (`p10`, `100%` cov) stayed flat at `~0.06 kg m⁻²` throughout 2020 then surged to `~0.43` in 2021 (fallow/planting → canopy growth), while `R13-28` (`p90`) peaked at `~0.61 kg m⁻²` in 2021.

### 3.2 Critical Finding #1 — Spread-Only Abstention vs. Out-of-Hull Domain Gap
| Rule | Threshold | Pooled Px (%) | Date Median (%) | Date Range (%) | Farm-Mean Avg (%) |
|---|---:|---:|---:|---|---:|
| **`CWC_green_sd_lut > q90` (PRIMARY)** | `0.2888 kg m⁻²` | **`0.58%`** | **`0.26%`** | `[0.00%, 5.39%]` | **`0.54%`** |
| `CWC_green_sd_lut > q75` (sensitivity) | `0.2510 kg m⁻²` | `2.27%` | `1.13%` | `[0.00%, 15.74%]` | `2.11%` |
| `CCC_sd_lut > q90` (secondary) | `0.7788 g m⁻²` | `0.10%` | `0.00%` | `[0.00%, 1.88%]` | `0.09%` |
| **`recon_rmse_std > q99` (OOD diagnostic)** | **`0.3277` std** | **`33.97%`** | **`30.85%`** | **`[4.44%, 93.02%]`** | **`34.15%`** |

- **Only `1` primary date exceeded `5%` spread-abstained pixels** (`2020-10-22`, `5.39%`).
- **Yet `33.97%` of all real pixels (up to `93.02%` on `2020-09-02`!) exceeded Exp 17's 99th-percentile spectral distance (`recon_rmse_std > 0.3277`).**
- **Two mechanisms explain this:** (1) out-of-hull real spectra snap to sparse low-LAI/high-soil boundary corners of the LUT, yielding deceptively *low* `CWC_green_sd_lut`; and (2) `τ_sd = 0.2888` is a *global* absolute threshold calibrated across `LAI ∈ [0.2, 6.0]`, whereas real regional means sit at `0.08–0.46 kg m⁻²` (so `SD = 0.15` at `CWC_green = 0.25` is a 60% relative spread yet passes `SD ≤ 0.2888`). **Implication:** future operational abstention must pair dispersion with spectral-reconstruction distance (and/or relative spread) — NOT spread alone.

### 3.3 Critical Finding #2 — Blue-Band (`B2`) Haze/Dust Drives 5-Day `CWC_green` Swings (NOT S2A/S2B!)
- Summer 2020 `S2A` vs `S2B` averages are nearly identical (`farm_mean_cwc_green`: `0.333` vs `0.324`, `B8A`: `0.357` vs `0.357`).
- Instead, the sharp late-summer 2020 oscillations in `fig_b` track **`B2` (490 nm) residual aerosol/dust spikes**:
  - `2020-08-28` (`S2A`): `B2 = 0.0627` → `CWC_green = 0.460`, `abs90 = 3.9%`, `recon>q99 = 24.9%`.
  - **`2020-09-02` (`S2B`): `B2 = 0.1023 (+0.040!)` → `CWC_green = 0.256 (−44% in 5 d!)`, `abs90 = 0.01%`, `recon>q99 = 93.0%`!**
  - `2020-09-12` (`S2B`): `B2 = 0.0534` → `CWC_green = 0.429 (+61% vs Sep 7!)`, `abs90 = 4.2%`, `recon>q99 = 22.7%`.
- Because `StandardScaler` weights `B2` equally with `B8A`/`B11`, residual blue-band atmospheric haze pulls `LUT_top40` downward and simultaneously silences spread-based abstention while tripping `recon_rmse_std > q99`.

### 3.4 Systematic Real-vs-Nominal PROSAIL-D Domain Gap (`fig_c`, `fig_d`)
Across all `96` primary dates (nominal PROSAIL-D: `LAI=3, Cw=0.015, Cbrown=0, psoil=0.5, rsoil=1.0`, scene SZA, S2A/S2B v5 SRF):
- **Visible + `B5` + `B12`: real brighter on `100%` of dates** (`B2 +0.0484`, `B3 +0.0428`, **`B4 +0.1002`**, `B5 +0.0688`, **`B12 +0.0935`**).
- **`B6–B8A`: real darker on `100%` of dates** (`B6 −0.0875`, **`B7 −0.1311`**, `B8 −0.1208`, **`B8A −0.1198`**). Notice the `S2A` vs `S2B` v5 SRF sawtooth is directly visible in `fig_c` panel `B6` (`nom_B6`: `0.3510` vs `0.3434`).
- **`B11`: mixed** (`mean +0.0230`, `86% > 0`, range `[−0.0326, +0.0739]`).
- *Note on `B1` & `B9`:* shown explicitly as absent placeholder panels in `fig_c` (not in `s2_output/`, not in the frozen 10-band LUT).

---

## 4. What This Supports vs. Does NOT Support

- **Supports:**
  - The 97-dir / 96-date Khuzestan archive is geometrically aligned and usable once `SCL ∈ {4,5}`, `PB 04.00` `-1000`, `R ∈ [0,1]`, and duplicate-date handling are applied.
  - `LUT_top40` produces spatially coherent parcel-level contrast and realistic 2-year phenology/rotation signatures without using `status`.
  - Spread-only abstention misses out-of-hull domain shift (`0.58%` vs `33.97%` `recon_rmse_std > q99`) and residual blue-band haze (`2020-09-02`).
  - A persistent, large real-vs-nominal PROSAIL-D domain gap (`B4 +0.10`, `B8A −0.12`, `B12 +0.09`) motivates local soil/senescence (`Cbrown`)/atmosphere priors before any absolute biophysical claim.
- **Does NOT support:**
  - Any Khuzestan absolute accuracy claim (`kg m⁻²` or `g m⁻²`), calibration error bar, or validation against stalk/sheath water or Hajeb (2023) `LSM`.
  - Treating `2020-08-28 → 09-02` `−44%` swings as real sugarcane water loss.
  - Using `LUT_top40` spread alone (`0.2888 kg m⁻²`) as a sufficient OOD safety gate.

---

## 5. Figures & Key Outputs (gitignored under `outputs/main_20261225/`)

- `figures/fig_a_khuzestan_cwc_map.png` — `2020-08-28` side-by-side `CWC_green` & `LUT_top40` spread/abstention map.
- `figures/fig_b_cwc_time_series.png` — 96-date regional mean/IQR, pooled mean, 3 farms (`R16-20`, `R15-08`, `R13-28`), `±` spread band, abstention-period bar strip, flagged `2020-07-14` & `2021-12-26 PB 03.00`.
- `figures/fig_c_real_vs_synth_12bands.png` — 12-panel `B1–B12` (excl. `B10`) real mean/IQR vs nominal PROSAIL-D (`B1`/`B9` explicitly marked absent).
- `figures/fig_d_domain_gap_b4_b8a_b11.png` — `B4`, `B8A`, `B11` `ΔR = real − nominal` 96-date curves + boxplot strip.
- `tables/compact_summary_table.md`, `tables/band_domain_gap_summary.csv`, `tables/abstention_summary.csv`.
- `per_farm/farm_date_metrics.csv.gz` (`47,530` rows), `per_farm/farm_summary_490.csv` (`490` rows), `regional/regional_time_series_97.csv`.
- `verification/verification_summary.json`, `verification/scene_inventory_97.csv`, `verification/scl_counts_by_scene.csv`, `verification/duplicate_20211226_pb04_vs_pb03.csv`, `verification/farm_metadata_490.csv`.
- `frozen_lut_provenance.json`, `run_metadata.json`, `maps/rep_date_cwc_spread.npz`.
