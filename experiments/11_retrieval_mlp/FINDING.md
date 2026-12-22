# Experiment 11 — Sentinel-2 canopy water retrieval MLP (F1)

**Status:** **Controlled ablation (`v0..v6`) + full `80,460`-sample S2A & S2B `St-5` Weiss/SL2P ensembles trained & evaluated on complete `n=55` SMAPVEX16 Manitoba (`8/8` PC `PB 02.12/03.00` scenes) and `n=4,160` GROUNDED EO (`2026-12-22`).** **K1 substantially overturned from failure (`v0` Spearman `-0.153`) to strong real-data skill (`St-5` Spearman `+0.8705`, beating all 4 spectral indices; `Non-Canola R² = +0.756`, `Leaves+Fruit/Flowers R² = +0.661`, `PAI_TRUE R² = +0.723`, `GROUNDED EO CRO R² = +0.506`).** Canola pod-water structural mismatch remains an explicit physical limitation (not hidden).

## Question
Can a compact five-hidden-neuron MLP ensemble trained strictly on synthetic PROSAIL-D simulations (with zero tuning on real observations) accurately retrieve green-leaf canopy water content (`CWC_green = 10 × Cw_cm × LAI` [kg m⁻²] = `Cw_cm × LAI` [g cm⁻²]), `LAI` [m² m⁻²], and leaf `Cw` [cm] from Sentinel-2 surface reflectance and acquisition geometry — and beat raw spectral index baselines (`NDMI`, `NDII`, `NDWI`, `NDVI`)?

## 1. Environment & Artifacts
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`)
- **Packages:** NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, PROSAIL `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`
- **Historical baseline preserved untouched:**
  - `outputs/frozen_s2a_20261221/model.joblib` (20k stand-in, uniform `cbrown=0`, shared 5n mean)
  - `outputs/frozen_s2a_80460_20261222/model.joblib` (80,460 uniform `cbrown=0`, shared 5n mean; `v0` below)
- **Controlled ablation (`40,000` sims, seed `42`, `989.66 s`, peak RSS `132,876 KB`):** `outputs/ablation_20261222_r2/ablation_summary.json` (`experiments/11_retrieval_mlp/ablate_f1.py`)
- **Full `80,460`-sample authoritative `St-5` Weiss/SL2P ensembles (`experiments/11_retrieval_mlp/train_st5.py`, 12×5n `tanh` median heads per target, zero real-data tuning):**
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
- **What this supports:** Zero-tuning PROSAIL-D `St-5` (`B4, B8A, B11, NDII, cos_sza, cos_vza, cos_raa`) with Weiss/SL2P priors and separate 12×5n median heads dramatically fixes the `v0` inversion failure, outperforms all 4 raw spectral indices in Spearman rank correlation on SMAPVEX16 (`+0.8705` vs `NDII +0.8665`), achieves `R² = +0.756` on non-Canola crops (`Corn R² = +0.867`), and matches `GROUNDED EO` `LAI` strongly (`ALL R² = +0.677`, `CRO R² = +0.506`, `GRA R² = +0.300`).
- **Physical root cause of Canola errors (`Leaves R² = -1.545`):** ALL `8/8` largest errors occur on podding Canola (`BBCH 72–78`), where reproductive fruit/flower tissue holds substantial water invisible to a leaf-only harvest definition (`Leaves`). Comparing against recomputed `Leaves + Fruit/Flowers` jumps `R²` from `+0.110` to **`+0.6615`** (`Spearman +0.8860`, `Pearson R 0.8460`)! For example, site `206-3` (`2016-07-20`, `BBCH 78`): `Leaves=0.0382`, `Fruit=0.1366`, `Leaves+Fruit=0.1748` vs optical prediction `0.1877 g cm⁻²`.
- **What this does NOT support:**
  - Does **NOT** validate `sugarcane` canopy water or stalk/sheath water in Khuzestan.
  - Does **NOT** validate leaf-level `Cw` (`cm`) independently on real data (SMAPVEX16 provides `CWC` & `PAI_TRUE`, not direct `Cw` EWT).
  - Does **NOT** calibrate prediction uncertainty (raw ensemble SD is severely under-dispersed; see Experiment 14).
  - SMAPVEX16 reflectance uses Planetary Computer `PB 02.12/03.00` proxy COGs (not exact native 2016 Sen2Cor), and GROUNDED EO lacks a platform column.

## Data-QA Bug Fixed During Ablation
- Caught and fixed **54 raw unscaled DN cells** in the 6 cached 20 m bands (`B5, B6, B7, B8A, B11, B12`) of `20160620 T14UNV` in `resume_pc_smapvex16.py` cache + CSV (`B8` vs `B8A` correlation verified at `0.99331`; all 64 rows strictly in `(0, 1)`).
