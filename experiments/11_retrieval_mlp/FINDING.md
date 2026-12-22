# Experiment 11 — Synthetic PROSAIL MLP retrieval (F1)

**Status:** **Full `80,460`-sample S2A training EXECUTED (`2026-12-22`); real-data GROUNDED EO (`n=4,160`) & partial SMAPVEX16 H1 (`n=41`, `3/8` cached PC `PB 02.12` scenes) REVIEWED — K1 FAIL / OPEN (strong negative ranking vs `NDMI`).** Remaining `5/8` PC scenes timed out on Azure Blob (`TIFFFillTile`); per-band cache preserved in gitignored `pc_scene_cache/`.

## Question
Can a compact five-hidden-neuron MLP ensemble retrieve LAI and leaf Cw (and derived `CWC_green = 10 × Cw_cm × LAI`) from Sentinel-2 band reflectances and acquisition geometry simulated with PROSAIL-D?

## Executed runs (`2026-12-21` / `2026-12-22`, gitignored `outputs/`)

- **Environment:** `/home/mahdi/micromamba/envs/geo/bin/python` — Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, scikit-learn `1.9.1`, PROSAIL `2.0.5`, joblib `1.6.0`.
- **Legacy 20k stand-in (`outputs/frozen_s2a_20261221/model.joblib`):** `20,000` samples (`14k/3k/3k`), `max_iter=300`, `93.28 s`, locked-test LAI R² `0.643` / RMSE `1.381`, Cw R² `0.718` / RMSE `0.00764 cm`. Preserved untouched.
- **Full S2A run (`outputs/frozen_s2a_80460_20261222/model.joblib`):**
  - Command: `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/11_retrieval_mlp/train.py --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --out experiments/11_retrieval_mlp/outputs/frozen_s2a_80460_20261222/model.joblib --samples 80460 --models 12 --max-iter 500 --seed 42`
  - SRF SHA-256: `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`
  - Runtime: **`458.39 s`**, peak RSS **`136,708 KB`**, split `56,322 / 12,069 / 12,069`
  - Convergence: **`11/12` converged**, `1` hit `max_iter=500` (`[500, 256, 219, 294, 253, 206, 159, 385, 391, 350, 236, 359]`)
  - **Synthetic locked test (`n=12,069`, 12-member mean; median nearly identical):**
    - `LAI`: RMSE `1.326`, MAE `1.056`, R² **`0.667`**, bias `-0.016`
    - `Cw_cm`: RMSE `0.00722 cm`, MAE `0.00541 cm`, R² **`0.744`**, bias `+0.00010 cm`
    - `CWC_green_kg_m2`: RMSE **`0.409 kg m⁻²`** (`0.0409 g cm⁻²`), MAE `0.290`, R² **`0.784`**, bias `+0.022`
    - `physical_valid_fraction`: `0.9843` (`1.57%` negative predictions)

## Real-data evaluation (`2026-12-22`, `frozen_s2a_80460_20261222/model.joblib`)

1. **GROUNDED EO single-date LAI baseline (`grounded_eo_lai_baseline.json`; platform column absent so S2A SRF applied to all rows; LAI only, NOT CWC):**
   | Subset | n | RMSE | MAE | R² | Bias | Spearman | `phys_valid` | True LAI med / max |
   |---|---:|---:|---:|---:|---:|---:|---:|---:|
   | `ALL_valid` | 4,160 | 1.277 | 0.913 | **0.472** | -0.416 | 0.780 | 0.878 | 0.87 / 8.7 |
   | `CRO` | 162 | 0.839 | 0.643 | **0.022** | +0.369 | 0.511 | 0.907 | 0.158 / 3.74 |
   | `GRA` | 1,067 | 0.669 | 0.507 | **0.003** | +0.124 | 0.528 | 0.828 | 0.262 / 6.0 |
   | `other` (mostly forest) | 2,931 | 1.453 | 1.076 | 0.380 | -0.656 | 0.763 | 0.895 | 2.04 / 8.7 |

2. **SMAPVEX16 Manitoba leaf-only H1 — partial `3/8` cached scenes (`h1_smapvex16_cached44_20261222.json`, Planetary Computer `PB 02.12`: `20160613 T14UNA+T14UNV`, `20160620 T14UNA`):**
   - `44` cached rows (`0` band nodata) → `2` dropped (`202-2`, `203-2` had `NaN` `vza_deg`/`raa_deg` from detector-edge `NaN` inside 5 km lattice interpolation) → **`n=41` unique samples** (`Soybean=17, Canola=15, Corn=8, Black Bean=1`; dates `2016-06-13: 8, 06-15: 13, 06-18: 7, 06-20: 13`; `|delta_days|`: `0:21, 2:20`).
   - **`CWC_green` vs `Leaves PWC_AREA` (`n=41`):** RMSE **`0.0472 g cm⁻²`** (`0.472 kg m⁻²`), MAE `0.0275 g cm⁻²`, **`R² = -0.711`**, bias `-0.0208 g cm⁻²`, **`Spearman = -0.389`**. True range `0.00076–0.1574 g cm⁻²` (median `0.00651`); predicted range **`[-0.0441, +0.0218] g cm⁻²`** (`phys_valid_frac = 80.5%`).
   - **`LAI` vs same-day `PAI_TRUE` (`n=35`):** RMSE `1.204`, MAE `0.804`, **`R² = -1.585`**, bias `-0.486`, **`Spearman = -0.647`** (true median `0.44`, max `2.75`).
   - **Baseline comparison on identical `n=41`:** raw **`NDMI = (B8 - B11)/(B8 + B11)` Spearman = `+0.810`**.

## Root-cause diagnosis (`2026-12-22`)

Real Sentinel-2 Manitoba reflectance is physically consistent (`NDVI` correlates `+0.775` with `PWC_AREA`, `+0.819` with `NDMI`):
- `LOW PWC` quartile (`med=0.021 kg m⁻²`): `NDVI=0.323`, `NDMI=-0.235`, `B4=0.089`, `B8=0.172`, `B11=0.281`, `B12=0.229` → MLP predicts `lai=+0.54`, `cw=0.0155 cm`.
- `HI PWC` quartile (`med=0.613 kg m⁻²`): `NDVI=0.684`, `NDMI=+0.224`, `B4=0.054`, `B8=0.313`, `B11=0.188`, `B12=0.109` → MLP predicts **`lai=-0.10`**, **`cw=0.0343 cm`**.
- **Synthetic sanity check:** on in-manifold `PROSAIL` (`rsoil=0.2`, `lai=0.2 → 2.5`), the same MLP increases `LAI` (`1.53 → 3.65`, still biased `+1.33` at `lai=0.2`) and decreases `Cw` (`0.0279 → 0.0196`).
- **Conclusion (K1 NOT passed — do NOT advance F2/F3 claims yet):** **RMSE alone (`0.0472 g cm⁻²`) is dangerously misleading** because early-season values are small. On real Manitoba pixels, `PROSAIL-D` with **`cbrown=0.0`**, **`ant=0.0`**, generic soil (`rsoil`, `psoil`), broad independent uniform `LAI ~ U(0.05, 8.0)` priors, and a shared 5-neuron (`82`-param) bottleneck suffers severe manifold/prior mismatch: real `B4`/`B12` (`0.054 / 0.109`) exceed the simulated green-canopy baseline (`0.018 / 0.061`), causing `lai_pred` to invert (`Spearman -0.513` vs `NDVI`, `-0.647` vs `PAI_TRUE`) while absorbing canopy greenness into inflated `cw_pred` (`+0.531` vs `NDVI`).
- **Side finding (`studio-app/backend/src/biospectra/satellite/geometry.py`):** L223 hardcodes `"EPSG:32639"`, L141 averages azimuth linearly instead of circularly, and L164 breaks before reading `ROW_STEP`.

## Next actions
1. Resume the remaining `5/8` scenes in `experiments/10_data_feasibility/data/f0_20261222/pc_scene_cache/` (starting from `20160620 T14UNV`, `31` band files already cached) to complete `n=57`.
2. Reconcile against `Ma et al. (RSE 2025)` full text: separate single-output heads (`CWC`, `LAI`, `Cw`), band selection, `cbrown > 0`, empirical soil library (OSSL / Biospectra), realistic correlated/TRY priors, and noise augmentation — evaluating against `NDMI` and `SNAP` on `n=57` + `GROUNDED EO` (`CRO`/`GRA`) before training S2B or claiming K1 resolved.
3. Fix the 3 `geometry.py` defects before any multi-tile or Khuzestan angle extraction.

## Code changes (`2026-12-22`)
- `experiments/11_retrieval_mlp/train.py`: added `srf_sha256`, overwrite protection, per-member `n_iter_` / `members_hitting_max_iter`, `CWC_green_kg_m2` metrics (`mean` & `median`), peak RSS, and Python/package versions. No prior, bound, split, or architecture change.
