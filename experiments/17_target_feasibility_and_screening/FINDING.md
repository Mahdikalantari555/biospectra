# Experiment 17 — Scientific Finding (Stage-1 Target Feasibility & Screening)

**Status:** **Executed & reviewed (`2026-12-24`) — Target decision remains `OPEN` pending owner review.**  
**Evidence classification:** `synthetic_prosail_d` + `real_s2_l2a_inventory_no_truth` + `selection_exposed_external` + `prior_experiment_synthesis` + literature review (`docs/literature/papers/synthesis_2026-12-24_desktop_papers.md`). **NOT field validation and NOT a local Khuzestan accuracy claim.**

---

## 1. Execution Record

- **Focused tests:** `micromamba run -n geo python -m pytest proposal/identifiability/tests experiments/17_target_feasibility_and_screening/tests -q` → **22 passed in 21.48 s** (post-fallback tweak: `test_core_and_contracts.py` **8 passed in 7.46 s**).
- **Pilot run:** `micromamba run -n geo python experiments/17_target_feasibility_and_screening/src/run_experiment.py --mode pilot --seed 42 --out experiments/17_target_feasibility_and_screening/outputs/pilot_20261224` → exit `0`, **`70.055 s`**, peak RSS **`146.2 MB`**, `12/12` PNGs. Preserved untouched.
- **Main run (authoritative):**
  ```bash
  micromamba run -n geo python experiments/17_target_feasibility_and_screening/src/run_experiment.py \
    --mode main --n-global-prcc 1000 --seed 42 \
    --out experiments/17_target_feasibility_and_screening/outputs/main_20261224
  ```
  - Exit status: `0`
  - Wall time: **`291.891 s`** (`wp0=6.55 s`, `wp1=40.64 s`, `wp2=7.40 s`, `wp3=212.48 s`, `plots=24.35 s`)
  - Peak RSS: **`162.21 MB`**
  - Git base commit: `f43618bc3cfc69d56b0a61b32adc61f3f6e0cc10` (working tree includes Exp 17 & moved `proposal/identifiability/`)
  - Environment: `/home/mahdi/micromamba/envs/geo/bin/python` — Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, matplotlib `3.11.2`, PROSAIL `2.0.5`, rasterio `1.4.4`
  - Official ESA v5 SRFs (`experiments/shared/sentinel2_srf_v5/`):
    - S2A SHA-256: `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`
    - S2B SHA-256: `e9a73c4f6edae597008c87e12c43f729d41663d94317f93db73befa554e2f24a`
    - S2C SHA-256: `171ca01be6e36116c22f250a0b5e95bf9ab44793e691a78e9d22b889ffdf3f07`
  - Artifacts (gitignored): `experiments/17_target_feasibility_and_screening/outputs/main_20261224/` (`REPORT_SUMMARY.md`, `target_decision_matrix.csv`, `run_metadata.json`, `wp0/`, `wp1/`, `wp2/`, `wp3/`, `figures/01..12_*.png`).

---

## 2. WP0 — Sentinel-2 L2A & Data Reality Check (`real_s2_l2a_inventory_no_truth`)

- **Primary archive (`/home/mahdi/RS/Thesis/Data/s2_l2a/`):** 145 tile-`39RTQ` scenes screened (`2020-01-06` to `2021-12-31`, `73 S2A` + `72 S2B`).
  - Current rule (`cloud_fraction <= 0.0`): only **3 scenes** downloaded (all S2B; median gap `360 d`, max `520 d`).
  - Relaxing to `cloud_fraction <= 0.01`: **93 scenes** (`41 S2A`, `52 S2B`; median gap **`5.0 d`**, max `50.0 d`).
  - Relaxing to `cloud_fraction <= 0.05`: **96 scenes** (`42 S2A`, `54 S2B`; median gap **`5.0 d`**, max **`30.0 d`**; `3–12` scenes every calendar month).
- **PB `04.00` `+1000` DN offset confirmed:** `2021-12-26` (`PB 04.00`) vs `2020-01-06` (`PB 02.12`) shows median DN shifts of `+1198` (`B2`), `+1105` (`B3`), `+1250` (`B4`), `+1028` (`B5`), `+1156` (`B11`), `+1349` (`B12`); zero `DN==0` pixels in all 3 scenes. After applying `(DN - 1000) / 10000` only to `PB >= 04.00`, `0` farm pixels fall outside `[0, 1]`.
- **Owner rule (`2026-12-24`) — `Farms_subset.geojson` `status` field prohibited:** on `2020-07-24`, polygons labeled `fallow` (`'آیش'`) had slightly *higher* median `B8A` (`0.365`) than `active_cultivated` (`0.354`). The owner confirmed the acquisition date of the `status` attribute is **unknown**. **Binding rule for all future runs:** do **not** filter or stratify by `status` (`داشت`/`آیش`); treat **all** polygons in `Farms.geojson` / `Farms_subset.geojson` as active. (`main_20261224` was intentionally not rerun per owner instruction; `wp0_audit.py` matches `main_20261224` verbatim for reproducibility.)
- **Real S2B vs nominal PROSAIL gap (Fig. 03):** local active farm medians sit brighter in visible/SWIR2 (`B4: 0.060–0.117`, `B12: 0.098–0.158`) and darker in `B8A` (`0.219–0.354`) than nominal `LAI=3, Cbrown=0` PROSAIL (`B8A ~0.44`, `B4 ~0.02`), consistent with Experiment 11's Manitoba domain gap.
- **EcoFi CIRAD (`biospectra/data/ecofi_cirad/`):** `53,510` plant observation rows (`lai=621`, `humaer=2417`, `humtig=600`, `mslv=507`, `spad=36`, `swc=0`), spanning `1987-04-12` to `2016-04-02`, with **`0` `lai` rows after Sentinel-2's launch (`2015-06-23`)**. Useful for sugarcane parameter priors only, **not** for S2 validation matchups.
- **Prior `experiments/01–16` synthesis:** recorded in `wp0/prior_experiments_summary.csv` (all 17 directories incl. `04`, `05` cancelled, `15_unknown_irrigation`). Key cross-checks: `St-5` MLP (`Exp 11`) did not beat `NDII` on Spearman ranking; `Exp 12` showed `K2 risk` on `Cw`; `Exp 13` rejected `H2` smoother vs linear interpolation; `Exp 14` & `08` showed ensemble-SD under-dispersion and kNN OOD blindness (`AUROC 0.54`); `Exp 16` failed to promote a discovered Lasso index over `GVMI`.

---

## 3. WP1 & WP2 — Spectral Sensitivity, SRF Platforms & Identifiability (`synthetic_prosail_d`)

### 3.1 Saltelli–Sobol (`ST`, clean 14 params, `N_base=256`, `4,096` calls, 500 bootstrap CIs)
- **`LAI`** dominates `B2 (0.802)`, `B4 (0.831)`, `B12 (0.691)`, `B8/B8A (0.469)`, `B7 (0.460)`, `B11 (0.385)`.
- **`Cab`** leads `B5 (0.493)` and `B3 (0.443)`.
- **`Cw`** peaks in **`B11 (0.253 [0.20, 0.33])`**, behind `LAI (0.385)` and barely ahead of `psoil (0.196)`.
- **`Cm`** peaks in **`B8A (0.186 [0.15, 0.22])`**, behind `LAI (0.469)` and `lidfa (0.234)`.
- Soil controls (`psoil`, `rsoil`) remain substantial across nearly every band (`psoil ST 0.17–0.31`).

### 3.2 Sentinel-2A / 2B / 2C Official v5 SRF Comparison (Fig. 06)
- **`S2A vs S2B`:** modest, peaking at **`B6` (`p95 = 0.0089`, `max = 0.0136`)** and `B7` (`p95 = 0.0046`); `S2A -> S2B` transfer drops `R²` by only `0.002–0.017`.
- **`S2A vs S2C` (critical finding!):** **`B5` shifts massively (`mean = 0.0155`, `p95 = 0.0252`, `max = 0.0306`)** — roughly **`8×–10×` the assumed `0.003` reflectance noise**! Any future inclusion of Sentinel-2C (launched Sep 2024) must apply S2C's own SRF, especially for `Cab`, `CCC`, `NDRE_B8A_B5`, and `CIrededge_B7_B5`.

### 3.3 Identifiability & Equifinality (Fig. 05)
- Conditioning deteriorates rapidly with parameter count: `CORE_6` nominal `cond = 403.5` → `CANOPY_9` `cond = 2,763.1` → `FULL_14` unregularized **`rank = 10 < 14` (`SE = None`)**, `MAP cond = 16,834.4` (`prior_std_scaled = 0.5`).
- **Noisy twin pairs (`σ = 0.003`, `45` pairs within `r = 2√10·σ = 0.0190` among `1,000` clean draws):**
  - Lowest equifinality: **`CWC_green`** (median `6.7%` of span, p90 **`17.0%`**) and **`CCC`** (median `8.2%`, p90 **`25.1%`**).
  - Worst equifinality: **`Cm`** (median `19.3%`, p90 **`49.0%`**, max `73.7%`!), **`LAI`** (median `15.9%`, p90 **`38.8%`**), **`Cw`** (median `11.6%`, p90 **`37.9%`**, max `66.4%`).

---

## 4. WP3 — Single-Date Baselines, Geometry, Stress & Uncertainty (`synthetic_prosail_d`)

### 4.1 Headline `14`-Param Broad Screening Matrix (`bands_10`, `σ = 0.003`, `n_test = 1,500`)

| Candidate | Unit | Best `val` Index (R²) | `LUT_top40` R² | `ExtraTrees` R² | `MLP_12x5n` R² (RMSE, nRMSE) | `S2A→S2B` R² | Dense `4–6` R² | OOD `6–8` R² | Weed `crop_share` R² | Weed `total_pixel` R² |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| **`CWC_green`** | kg m⁻² | `NDII_B8A_B11` (`0.853`) | `0.833`* | `0.875` | **`0.904`** (`0.121`, `0.067`) | `0.896` | `0.83` | `0.343` | **`0.822`** | **`0.884`** |
| **`Cab`** | µg cm⁻² | `NDRE_B8A_B5` (`0.478`) | `0.748` | `0.844` | **`0.880`** (`6.99`, `0.100`) | `0.878` | `0.86` | **`0.877`** | `0.789` | `0.817` |
| **`CCC`** | g m⁻² | `CIrededge_B7_B5` (`0.759`) | `0.795` | `0.804` | **`0.852`** (`0.401`, `0.084`) | `0.843` | `0.73` | `0.254` | `0.715` | `0.831` |
| **`LAI`** | m² m⁻² | `NDWI_B8A_B12` (`0.615`) | `0.744` | `0.775` | **`0.805`** (`0.739`, `0.127`) | `0.793` | **`-1.46`** | **`-16.99`** | `0.510` | `0.751` |
| **`Cw`** | cm | `GVMI_B8A_B11` (`0.361`) | `0.584` | `0.690` | **`0.751`** (`0.0036`, `0.144`) | `0.735` | `0.84` | `0.806` | `0.679` | `0.730` |
| **`Cm`** | g cm⁻² | `EVI2_B8_B4` (`0.159`) | `0.353` | `0.463` | **`0.651`** (`0.0031`, `0.170`) | `0.635` | `0.77` | `0.798` | `0.560` | `0.542` |

*\*Note: for `CWC_green`, `LUT_top40` lost to `NDII_B8A_B11` (`ΔRMSE = +0.0098 [+0.0045, +0.0154]`). On all 6 candidates, `MLP_12x5n` beat the best predeclared index with paired-bootstrap 95% CIs strictly below 0 (e.g., `CWC_green ΔRMSE = -0.0288 [-0.0337, -0.0238]`). Exact numbers for all models sit in `wp3/wp3_metrics.csv`.*

### 4.2 Key Mechanistic Findings
1. **Convergence warning (`wp3_mlp_convergence.csv`):** **`214 / 216` `lbfgs` MLP members hit `max_iter = 400`** (only 2 `Cab` members converged early). Predictions were still stable and accurate in-domain, but future frozen models should test higher `max_iter` / looser tolerance / early stopping.
2. **Geometry ablation (directly answers missing `MTD_TL.xml` in `Data/s2_l2a/`):** adding `cos_sza` (already present in local `MTL.json`!) improved `LAI` (`0.805 → 0.816`), `CCC` (`0.852 → 0.857`), and `CWC_green` (`0.904 → 0.905`). Adding full `(cos_sza, cos_vza, cos_raa)` yielded **`≤ +0.003 R²`** beyond `cos_sza` alone (and dipped `0.001–0.002` on `Cab/CWC_green/CCC`). Within PROSAIL's `tto ∈ [0°, 12°]`, **missing view angles are a minor factor compared to `SZA`, soil, `Cbrown`, and weed layers**.
3. **Clean-9 → stress attribution (Fig. 08B, `ExtraTrees` `R²`):**
   - **Soil** hits leaf-intensive traits hardest: `Cm` (`0.584 → 0.304`), `Cw` (`0.801 → 0.545`), `Cab` (`0.858 → 0.721`).
   - **Weed** hits canopy-extensive traits hardest: `LAI` (`0.805 → 0.400`, `crop_share` bias **`+0.604 m² m⁻²`**, matching **Qiu et al. 2025**'s sugarcane overestimation!), `CCC` (`0.828 → 0.606`).
   - **Combined stress** collapses `LAI` to **`R² = -0.024`** while `CWC_green` stays highest (`0.706`).
4. **Uncertainty discovery (Fig. 10 — huge methodological finding!):**
   - **`MLP_12x5n` SD is `3.4×–5.2×` under-dispersed** even *within its own simulator* (`MAE / mean SD`: `LAI 5.17×`, `Cm 4.91×`, `Cab 4.60×`, `Cw 4.36×`, `CCC 3.59×`, `CWC_green 3.41×`) and uncorrelated with `|error|` (`Spearman -0.10 to +0.16`).
   - **`LUT_top40` posterior dispersion tracks `|error|`** (`Spearman +0.24 to +0.54`; empirical 90% spread coverage **`87.8%–93.1%`** in-domain!). For uncertainty/abstention design, **LUT dispersion vastly outperforms neural ensemble SD**. (Still *not* calibrated field uncertainty!)
5. **High-`LAI` saturation (`LAI 4–6` and `6–8`):** `LAI` collapses inside `4–6` (`R² = -1.46`; `LAI_>3` Spearman `0.418`) and blows up on extrapolated `6–8` (`R² = -16.99`), whereas `CWC_green` (`0.343`) and `CCC` (`0.254`) remain positive. Note that `Cab`, `Cw`, and `Cm` look misleadingly strong on `LAI 6–8` in simulation simply because high `LAI` suppresses soil background — **in real imagery, `Cw/Cm` still suffer severe equifinality (`p90 = 38–49%`) and zero local reference data**.

---

## 5. What This Supports vs. Does NOT Support

- **Supports:**
  - Sentinel-2 L2A alone (`Data/s2_l2a/` relaxed to `cloud <= 1–5%`) provides dense 5-day-median coverage (`93–96` scenes in 2020–2021).
  - Canopy-extensive traits (**`CWC_green`**, **`CCC`**) show the strongest combined synthetic sensitivity, lowest equifinality, and best robustness across noise, S2A→S2B transfer, and weed stress.
  - `S2C` `B5` SRF divergence (`max 0.031`) cannot be ignored if combining S2A/B with S2C.
  - `LUT_top40` dispersion is far more informative for in-domain uncertainty than `MLP_12x5n` ensemble SD.
- **Does NOT support:**
  - Any Khuzestan absolute accuracy claim (zero local field labels; Hajeb et al. 2023 showed even 136 destructive ESUs in Amir Kabir achieved `R² = 0.09–0.42`!).
  - Comparing `CWC_green` (kg m⁻², leaf-blade only) or `Cw` (cm) against Hajeb's `LSM` (% wb, leaf sheath) or whole-plant sugarcane stalk water.
  - Using EcoFi `lai` for S2 validation (`0` post-2015 `lai` rows).
  - Using `MLP_12x5n` SD as calibrated prediction uncertainty (or treating `214/216` max-iter hits as converged).
  - Treating `proposal/identifiability/`'s linear weed mixture as a two-layer radiative transfer model.

---

## 6. Candidate Thesis Directions for Owner Review (Decision OPEN)

Grounded in Experiment 17 + `Experiments 01–16` + `/home/mahdi/Desktop/papers/`:

1. **Option T1 — `CWC_green` (or `CCC`) with Physics-Constrained Retrieval + LUT Uncertainty / Abstention:** strongest synthetic SNR (`R² 0.904 / 0.852`, lowest equifinality `0.17 / 0.25`), best fit to Ma et al. (2025) & Zérah et al. (2024). *Must solve:* zero local sugarcane destructive leaf-water labels, real S2B-vs-PROSAIL visible/NIR domain gap, and `CWC_green` excludes stalk water.
2. **Option T2 — Multi-Target Identifiability, Confounding & Selective Abstention Study (Sugarcane S2 Feasibility Thesis):** directly publishes *when* Sentinel-2 works vs fails (weed layers at `LAI < 3` per Qiu 2025, `LAI > 4` saturation, `S2C B5` shift, `LUT` vs `MLP` uncertainty, `cos_sza` vs missing view angles, soil/prior bias). Strongest scientifically **with zero new local field campaign**.
3. **Option T3 — Relative Seasonal Change / Within-Field Anomaly Monitoring over Khuzestan S2 L2A (2020–2025):** downloads the `93–96` clear S2A/S2B scenes (`cloud <= 1–5%`), sidesteps absolute `kg m⁻²` bias and static soil/variety confounding, and uses contextual weather/phenology checks without claiming unvalidated absolute accuracy.

*(Note: Option T1 + T2 naturally pair well — download `93–96` clear S2A/S2B scenes only after you pick the thesis direction and consider whether external validation data like `BelSAR`, `FRM4VEG`, or a Khuzestan collaboration is available.)*
