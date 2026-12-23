# Experiment 11 — Sentinel-2 canopy water retrieval MLP (F1)

**Status:** **FROZEN (`2026-12-23`) — H1: `CONDITIONAL PASS — model selected on evaluation data`.** No new training was performed for this freeze. Controlled ablation (`v0..v6`) selected `St-5` (`v2_weiss_st5_direct`) using the **same** SMAPVEX16 (`n=55`) and GROUNDED EO (`n=4,160`, `72/72` sites) datasets reported below. **Neither dataset is an independent test set**, and calling this `"zero real-data tuning"` is **not accurate** (MLP weights were trained only on synthetic PROSAIL-D simulations, *but* architecture, prior family, noise flag, and feature-set selection used both real datasets). Paired cluster bootstrap (`10,000` reps, resampling by `field` and by `SITE_ID`) confirms **the MLP does NOT beat `NDII` (or `NDMI`, `NDWI`, `NDVI`) on Spearman ranking** — its value is **only in physical units (`g cm⁻²` / `kg m⁻²` / `m² m⁻²`) and in attempting to separate `LAI` from `Cw`** (see Experiment 12 for `K2 risk` on `Cw` separation). Excluding Canola is **post hoc**; all SMAPVEX16 metrics are reported **with and without Canola side by side**.

## Question
Can a compact five-hidden-neuron MLP ensemble trained on synthetic PROSAIL-D simulations retrieve green-leaf canopy water content (`CWC_green = 10 × Cw_cm × LAI` [kg m⁻²] = `Cw_cm × LAI` [g cm⁻²]), `LAI` [m² m⁻²], and leaf `Cw` [cm] from Sentinel-2 surface reflectance and acquisition geometry — and does it beat raw spectral index baselines (`NDII`, `NDMI`, `NDWI`, `NDVI`) in ranking under cluster resampling?

## 1. Environment & Artifacts
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`)
- **Packages:** NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, PROSAIL `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`
- **Historical baseline preserved untouched:**
  - `outputs/frozen_s2a_20261221/model.joblib` (20k stand-in, uniform `cbrown=0`, shared 5n mean)
  - `outputs/frozen_s2a_80460_20261222/model.joblib` (80,460 uniform `cbrown=0`, shared 5n mean; `v0` below)
- **Controlled ablation (`40,000` sims, seed `42`, `989.66 s`, peak RSS `132,876 KB`):** `outputs/ablation_20261222_r2/ablation_summary.json` (`experiments/11_retrieval_mlp/ablate_f1.py`)
- **Full `80,460`-sample frozen `St-5` Weiss/SL2P ensembles (`experiments/11_retrieval_mlp/train_st5.py`, 12×5n `tanh` median heads per target; synthetic-only weights, variant selected on SMAPVEX16 + GROUNDED EO):**
  - **S2A:** `outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib` (SHA-256 `bada045b8cf6782b7aa68a2652e7c2f2736f37ef0a4c24468896d3ecdb03f370`; SRF `srf_v5_s2a_msi.csv` SHA-256 `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`; seed `42`; **`572.09 s`**, peak RSS `138,752 KB`; **`0/12` hit `max_iter=500` on ALL 3 heads!**)
  - **S2B:** `outputs/f1_st5_weiss_s2b_80460_20261222/model.joblib` (SHA-256 `087fbcecb8bd062a09370830668474baccaf59d9e6e41a8ba819df12c26c45f6`; SRF `srf_v5_s2b_msi.csv` SHA-256 `e9a73c4f6edae597008c87e12c43f729d41663d94317f93db73befa554e2f24a`; seed `43`; **`559.85 s`**, peak RSS `138,332 KB`; **`0/12` hit `max_iter=500` on ALL 3 heads!**)
- **Full real-data evaluation (`experiments/11_retrieval_mlp/eval_st5.py`, `18 s`, exit `0`):** `outputs/f1_st5_weiss_s2a_80460_20261222/eval/` (`eval_st5_summary.json`, `smapvex16_st5_predictions.csv`, `grounded_eo_st5_predictions.csv`).

## 2. Controlled Ablation: Why `v0` Failed and `St-5` Weiss/SL2P Succeeded (`ablation_20261222_r2`)
Following Ma et al. (RSE 2025), replacing the uniform `cbrown=0`, noiseless, 10-band shared-head baseline (`v0`) with `St-5` (`B4, B8A, B11, NDII, cos_sza, cos_vza, cos_raa`; no blue `B2`), separate 12×5n `tanh` median heads, Weiss/SL2P-style priors (`cbrown > 0`, coupled `LWC` with `Cm`, right-skewed `LAI`), and Gaussian TOC noise completely flipped K1 on `n=55` real SMAPVEX16 Manitoba `Leaves` + `n=4,160` GROUNDED EO:
- **Raw index baselines (`SMAPVEX16 n=55`):** `NDMI(B8,B11)` Spearman `+0.8391` (`Pearson +0.8021`), **`NDII(B8A,B11)` `+0.8665` (`+0.7975`)**, `NDWI(B8A,B12)` `+0.8501` (`+0.8051`), `NDVI(B8,B4)` `+0.8193` (`+0.7410`).
- **`v0_frozen_80460_shared` (old baseline):** SMAP CWC RMSE `0.0486` / **`R² = -0.7223`** / **`Spearman = -0.1534`** / valid `0.800`; `PAI` R² `-0.1334` / sp `-0.2524`; GRND `ALL` R² `+0.4719` (`CRO +0.0218`, `GRA +0.0027`).
- **`v1_unif_st5_direct_cwc` (uniform priors, only `St-5` + separate heads):** SMAP CWC RMSE `0.0410` / R² `-0.2278` / sp **`+0.7642`** / valid `0.982`; `PAI` R² **`+0.6587`** / sp `+0.8806`; GRND `ALL` R² `+0.6944` (`CRO -0.3067`, `GRA -1.1166`).
- **`v2_weiss_st5_direct` (winner — 5n, `St-5` + Weiss/SL2P + noise):** SMAP CWC RMSE **`0.0352 g cm⁻²`** / **`R² = +0.0969`** / **`Spearman = +0.8791`** / valid `0.982`; `PAI` R² `+0.7211` / sp `+0.9159`; GRND `ALL` R² `+0.6816` (`CRO +0.4826`, `GRA +0.2686`).
- **`v3_weiss_st7_direct` (`+B12, NDWI`):** physical validity dropped sharply to `0.782` (sp `+0.8266`).
- **`v4`/`v5` (`SNAP-8 + NDII`, 5n/16n):** valid `0.873`; `16n` strictly worse than `5n`.
- **`v6_weiss_st5_16n`:** comparable on CWC (`sp +0.8697`, valid `0.982`), slightly higher `PAI` (`R² +0.7801`) and GRND `CRO/GRA` (`+0.522/+0.313`); `5n` (`v2`) kept as authoritative per parsimony and Ma (2025).

## 3. Full `80,460`-Sample Synthetic Locked Test (`n=12,069` each; `0/12` hit `max_iter=500`)
| Model | Target | RMSE | MAE | Bias | R² | Spearman | `phys_valid` |
|---|---|---:|---:|---:|---:|---:|---:|
| **S2A** (`seed=42`) | `cwc_green_g_cm2` | `0.01610` | `0.00903` | `-0.00020` | **`0.8822`** | **`0.9511`** | `0.9947` |
| **S2A** (`seed=42`) | `lai_m2_m2` | `0.81405` | `0.55784` | `-0.00282` | **`0.7569`** | **`0.9200`** | `0.9997` |
| **S2A** (`seed=42`) | `cw_cm` | `0.00727` | `0.00505` | `-0.00010` | **`0.6819`** | **`0.8387`** | `1.0000` |
| **S2B** (`seed=43`) | `cwc_green_g_cm2` | `0.01598` | `0.00915` | `-0.00003` | **`0.8853`** | **`0.9533`** | `0.9952` |
| **S2B** (`seed=43`) | `lai_m2_m2` | `0.81535` | `0.55266` | `+0.00547` | **`0.7564`** | **`0.9234`** | `0.9988` |
| **S2B** (`seed=43`) | `cw_cm` | `0.00729` | `0.00506` | `+0.00003` | **`0.6791`** | **`0.8350`** | `1.0000` |

## 4. Real-Data Independent Evaluation (`f1_st5_weiss_s2a_80460_20261222/model.joblib`)
### A. SMAPVEX16 Manitoba (`8/8` PC `PB 02.12/03.00` scenes, `n=55` complete official `MTD_TL.xml` geometry; `2` detector-edge `NaN` rows excluded)
*(Note: sub-organ sums recomputed from NSIDC Vers4 `PLANT_TYPE != 'Whole'`; raw `Whole.PWC_AREA` equals wet biomass and is never used.)*

| Target / Subset | n | RMSE [g cm⁻²] | ubRMSE | MAE | Bias | R² | Spearman | Pearson R | `phys_valid` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`Leaves` (all)** | 55 | **`0.03492`** | `0.03450` | `0.01800` | `-0.00535` | **`+0.1098`** | **`+0.8705`** | `0.6228` | `0.9818` |
| `Leaves` (`|Δd|=0`) | 28 | `0.04495` | `0.04493` | `0.02453` | `-0.00150` | `-0.2353` | `+0.8358` | `0.5600` | `1.0000` |
| `Leaves` (`|Δd|=2`) | 27 | `0.01970` | `0.01734` | `0.01122` | `-0.00934` | **`+0.6150`** | **`+0.8736`** | `0.8542` | `0.9630` |
| **`Leaves` (non-Canola)** | 36 | **`0.00801`** | `0.00781` | `0.00517` | `-0.00178` | **`+0.7562`** | `+0.7189` | **`0.8815`** | `0.9722` |
| `Leaves` — `Black Bean` | 2 | `0.00138` | `0.00135` | `0.00135` | `-0.00031` | `+0.9112` | n/a | n/a | `1.0000` |
| `Leaves` — `Corn` | 11 | **`0.00909`** | `0.00838` | `0.00737` | `-0.00353` | **`+0.8674`** | `+0.6182` | **`0.9485`** | `1.0000` |
| `Leaves` — `Soybean` | 23 | **`0.00779`** | `0.00772` | `0.00444` | `-0.00107` | `+0.2824` | **`+0.7945`** | `0.8085` | `0.9565` |
| `Leaves` — `Canola` | 19 | `0.05837` | `0.05710` | `0.04231` | `-0.01211` | **`-1.5445`** | `+0.5965` | `0.3014` | `1.0000` |
| **`Leaves + Fruit/Flowers`** *(repro-tissue check)* | 55 | **`0.02625`** | `0.02433` | `0.01528` | `-0.00986` | **`+0.6615`** | **`+0.8860`** | **`0.8460`** | `0.9818` |
| `Whole` (recomputed sum, secondary) | 55 | `0.07638` | `0.06325` | `0.04336` | `-0.04282` | `+0.3349` | `+0.8934` | `0.8323` | `0.9818` |
| **`PAI_TRUE`** [m² m⁻²] | 48 | **`0.79773`** | `0.78098` | `0.40042` | `-0.16262` | **`+0.7234`** | **`+0.9174`** | `0.8666` | `1.0000` |

### B. GROUNDED EO Single-Date `LAI` *(platform column absent; S2A SRF applied to all rows; LAI only, NOT CWC)*
| Subset | n | RMSE [m² m⁻²] | MAE | Bias | R² | Spearman | Pearson R | `phys_valid` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ALL_valid` | 4,160 | **`0.9982`** | `0.7022` | `-0.2640` | **`+0.6772`** | **`+0.8975`** | `0.8573` | `0.9986` |
| **`CRO`** | 162 | **`0.5963`** | `0.3953` | `+0.2949` | **`+0.5060`** | **`+0.8759`** | `0.8727` | `1.0000` |
| **`GRA`** | 1,067 | **`0.5607`** | `0.4605` | `+0.3943` | **`+0.3005`** | **`+0.8434`** | `0.8323` | `0.9953` |
| `other` (mostly forest) | 2,931 | `1.1314` | `0.8071` | `-0.5346` | `+0.6240` | `+0.8908` | `0.8603` | `0.9997` |

## 5. Scientific Interpretation & Limitations
- **Honest freeze disclosure (`2026-12-23`):** `St-5` (`v2_weiss_st5_direct`) was selected among `v0..v6` by `ablate_f1.py` after loading **all `55/55` SMAPVEX16 Manitoba rows and all `4,160/4,160` valid GROUNDED EO rows (`72/72` sites)**. These two datasets are **no longer independent test sets**, and `"zero real-data tuning"` is **not accurate**. **H1 status: `CONDITIONAL PASS — model selected on evaluation data`.**
- **Does `St-5` beat `NDII` on ranking? NO.** Paired cluster bootstrap (`10,000` reps, `seed=42`, `eval_f1_honest.py` → `outputs/f1_honest_audit_20261223/summary.json`, `7m15s`, exit `0`):
  - **Command:** `micromamba run -n geo python experiments/11_retrieval_mlp/eval_f1_honest.py --out-dir experiments/11_retrieval_mlp/outputs/f1_honest_audit_20261223 --n-boot 10000 --seed 42`
  - Plainly: the 95% CI covers zero on **every** target, **both** clustering units (`field`, `SITE_ID`), **both** with and without Canola, and against **all 4 indices** (`NDII`, `NDMI`, `NDWI`, `NDVI`). **The MLP does NOT beat `NDII` on ranking; its value is only in physical units (`g cm⁻²` / `kg m⁻²` / `m² m⁻²`) and in attempting to separate `LAI` from `Cw`** (see Experiment 12 for `K2 risk`).

| Target | Subset *(Canola exclusion is post hoc)* | `n` (`fields` / `SITE_ID`) | `St-5` RMSE [unit] | `R²` | `St-5` Spearman | `NDII` Spearman | `ΔSp` (`St-5 − NDII`) | 95% CI by **`field`** (`frac≤0`) | 95% CI by `SITE_ID` |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `Leaves` | **All (with Canola)** | `55` (`29 / 48`) | `0.03492` | `+0.1098` | `+0.8705` | `+0.8665` | `+0.0040` | **`[-0.0202, +0.0269]`** (`0.387`) | `[-0.0178, +0.0312]` |
| `Leaves` | Non-Canola *(post hoc)* | `36` (`20 / 31`) | `0.00801` | `+0.7562` | `+0.7189` | `+0.7079` | `+0.0111` | **`[-0.0715, +0.0764]`** (`0.439`) | `[-0.0612, +0.1043]` |
| `Leaves` | Canola only *(post hoc)* | `19` (`9 / 17`) | `0.05837` | `-1.5445` | `+0.5965` | `+0.5895` | `+0.0070` | **`[+0.0000, +0.0499]`** (`0.588`) | `[+0.0000, +0.0499]` |
| `Leaves+Fruit/Flowers` | **All (with Canola)** | `55` (`29 / 48`) | `0.02625` | `+0.6615` | `+0.8860` | `+0.8825` | `+0.0035` | **`[-0.0217, +0.0266]`** (`0.412`) | `[-0.0185, +0.0299]` |
| `Leaves+Fruit/Flowers` | Non-Canola *(post hoc)* | `36` (`20 / 31`) | `0.01075` | `+0.7484` | `+0.7194` | `+0.7086` | `+0.0108` | `[-0.0738, +0.0735]` (`0.432`) | `[-0.0614, +0.0971]` |
| `Leaves+Fruit/Flowers` | Canola only *(post hoc)* | `19` (`9 / 17`) | `0.04215` | `+0.1777` | `+0.8175` | `+0.8088` | `+0.0088` | `[+0.0000, +0.0563]` (`0.590`) | `[+0.0000, +0.0585]` |
| `Whole` (recomp., sec.) | **All (with Canola)** | `55` (`29 / 48`) | `0.07638` | `+0.3349` | `+0.8934` | `+0.8914` | `+0.0020` | `[-0.0274, +0.0265]` (`0.475`) | `[-0.0215, +0.0279]` |
| `Whole` (recomp., sec.) | Non-Canola *(post hoc)* | `36` (`20 / 31`) | `0.05555` | `+0.2632` | `+0.7187` | `+0.7102` | `+0.0085` | `[-0.0803, +0.0747]` (`0.452`) | `[-0.0610, +0.0921]` |
| `Whole` (recomp., sec.) | Canola only *(post hoc)* | `19` (`9 / 17`) | `0.10507` | `-0.1766` | `+0.8807` | `+0.8702` | `+0.0105` | `[+0.0000, +0.0608]` (`0.586`) | `[+0.0000, +0.0685]` |
| `PAI_TRUE` [m² m⁻²] | **All (with Canola)** | `48` (`28 / 42`) | `0.79773` | `+0.7234` | `+0.9174` | `+0.8935` | `+0.0239` | **`[-0.0334, +0.0766]`** (`0.158`) | `[-0.0275, +0.0752]` |
| `PAI_TRUE` [m² m⁻²] | Non-Canola *(post hoc)* | `30` (`19 / 25`) | `0.54047` | `+0.6568` | `+0.7888` | `+0.7568` | `+0.0320` | `[-0.1487, +0.2088]` (`0.325`) | `[-0.1310, +0.1871]` |
| `PAI_TRUE` [m² m⁻²] | Canola only *(post hoc)* | `18` (`9 / 17`) | `1.10007` | `+0.6447` | `+0.9463` | `+0.9298` | `+0.0165` | `[-0.0603, +0.0797]` (`0.394`) | `[-0.0692, +0.1087]` |

  - `Leaves` all (`n=55`, `29` fields) vs other indices (field bootstrap): `NDMI` `Δ=+0.0314 [-0.0112, +0.0972]`, `NDWI` `Δ=+0.0203 [-0.0046, +0.0594]`, `NDVI` `Δ=+0.0512 [-0.0242, +0.1345]` — **all cover zero**.
  - Side-by-side by `delta_days`: `|Δd|=0` all (`n=28`): `RMSE=0.04495, R²=-0.2353, sp=+0.8358` vs non-Canola (`n=17`): `RMSE=0.00895, R²=+0.2258, sp=+0.5956`; `|Δd|=2` all (`n=27`): `RMSE=0.01970, R²=+0.6150, sp=+0.8736` vs non-Canola (`n=19`): `RMSE=0.00706, R²=+0.8767, sp=+0.8246`.
- **Untouched holdout audit (`0` untouched GROUNDED EO matchup sites on disk):** `s2_l2a_matchups.csv` contains `72` sites (`4,160` valid rows) and **all `72/72` were evaluated by `ablate_f1.py`**. The `9` extra sites present only in `all_fiducial_reference_measurements.csv` (`DE-Tha`, `FR-FBn`, `NO-Hur`, `GUAN`, `Calperum`, `Cumberland`, `Karawatha`, `Whroo`, `Wombat`) have **no** S2 matchups in the archive and are `8` `evergreenForest` + `1` `shrubScrub` (`0` `CRO`/`GRA`). **Pre-registered truly untouched holdout (evaluate ONCE ONLY against hash-locked frozen S2A/S2B `St-5` artifacts):** new external data never loaded by `ablate_f1.py` — e.g., post-2022 NEON/GROUNDED EO S2 matchups, an independent public campaign (BelSAR / FRM4VEG / SMAPVEX12-15), or the future Khuzestan destructive leaf-vs-stalk campaign.
- **Physical root cause of Canola errors (`Leaves R² = -1.5445`):** ALL `8/8` largest errors occur on podding Canola (`BBCH 72–78`), where reproductive fruit/flower tissue holds substantial water invisible to a leaf-only harvest definition (`Leaves`). Comparing against recomputed `Leaves + Fruit/Flowers` jumps `R²` from `+0.1098` to `+0.6615` (all `n=55`) and Canola-only `R²` from `-1.5445` to `+0.1777` (`sp +0.5965 → +0.8175`). For example, site `206-3` (`2016-07-20`, `BBCH 78`): `Leaves=0.0382`, `Fruit=0.1366`, `Leaves+Fruit=0.1748` vs optical prediction `0.1877 g cm⁻²`.
- **What this does NOT support:**
  - Does **NOT** prove ranking superiority over `NDII`, `NDMI`, `NDWI`, or `NDVI`.
  - Does **NOT** provide an independent test of F1 (both SMAPVEX16 and GROUNDED EO were used in `v0..v6` selection).
  - Does **NOT** validate `sugarcane` canopy water or stalk/sheath water in Khuzestan.
  - Does **NOT** validate leaf-level `Cw` (`cm`) independently on real data (SMAPVEX16 provides `CWC` & `PAI_TRUE`, not direct `Cw` EWT).
  - Does **NOT** calibrate prediction uncertainty (raw ensemble SD is severely under-dispersed; see Experiment 14).
  - SMAPVEX16 reflectance uses Planetary Computer `PB 02.12/03.00` proxy COGs (not exact native 2016 Sen2Cor), and GROUNDED EO lacks a platform column.

## Data-QA Bug Fixed During Ablation
- Caught and fixed **54 raw unscaled DN cells** in the 6 cached 20 m bands (`B5, B6, B7, B8A, B11, B12`) of `20160620 T14UNV` in `resume_pc_smapvex16.py` cache + CSV (`B8` vs `B8A` correlation verified at `0.99331`; all 64 rows strictly in `(0, 1)`).
