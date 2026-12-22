# Experiment 04 — Finding & Provenance Audit

**Status: PARTIAL / CODE-ARTIFACT DESYNCHRONIZATION (existing outputs audited read-only; no independent field or satellite accuracy claim).**

- **Evidence labels:**
  - Surrogate training (`models/cwc_surrogate.training.json`) and LUT comparison (`outputs/lut_vs_mlp/benchmark.json`): **synthetic PROSAIL-D holdout only**.
  - Scene retrieval (`outputs/scene_full/cwc_retrieval.tif`): **exploratory real Sentinel-2B scene inference only** (no reference observations, missing viewing geometry, unrecorded SRF, legacy SCL mask contradicting output tags).
  - Current `src/experiment.py` (pixel-wise PROSAIL-D hierarchical retrieval): **not** the script that generated `outputs/scene_full/`; see Defect 4 below.

## Research question and target definition

Can a CPU-feasible PROSAIL-D retrieval workflow (either direct pixel-wise hierarchical nonlinear least squares or a lightweight synthetic-trained MLP ensemble / 1-NN LUT surrogate) run end-to-end on a real co-registered 10-band Sentinel-2 L2A reflectance stack and preserve physically consistent units, geometry, masking, and uncertainty caveats?

- **Target variable and units:**
  - Leaf equivalent water thickness (`cw` / EWT) in PROSAIL: `cm` (`= g cm⁻²`, assuming liquid water density `ρ_w = 1 g cm⁻³`).
  - **Leaf-canopy water content (CWC):** `CWC_leaf = 10 × Cw[cm] × LAI` in `kg m⁻² ground`, assuming one-sided green leaf area index (`1 g cm⁻² = 10 kg m⁻²`).
  - **Scope exclusion:** `CWC_leaf` represents **leaf canopy water only**; it excludes stem, sheath, and other non-leaf vegetation water. It is **not** total vegetation water content (VWC), relative water content (RWC), gravimetric leaf water content (LWC), or leaf water potential (Ψ).
  - Surrogate domain clipping in `src/surrogate.py:58` uses `[0.00005, 4.0]` kg m⁻², matching `BOUNDS` extremes `0.0001 × 0.05 × 10 = 0.00005` and `0.05 × 8.0 × 10 = 4.0` in `experiments/shared/retrieval_core.py:12-16`.

## Audit environment and commands

Audited at git HEAD `6c04423` (`6c044235bd20ba7abd71a37b3845ae205d51c1d2`) on 2026-12-22 (read-only against existing `models/`, `outputs/`, and raw imagery).

- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (`micromamba run -n geo python`)
- **Versions:** Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`, pandas `2.3.3`, scikit-learn `1.9.1`, PROSAIL `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`, matplotlib `3.11.2`, pytest `9.2.0`.

Focused test commands (run separately to avoid the `experiment` module-name collision across experiments):

```bash
PYTHONPATH=experiments/01_parameter_identifiability/src micromamba run -n geo python -m pytest -q experiments/01_parameter_identifiability/tests
# Exit 0: 5 passed (10 s wall)

micromamba run -n geo python -m pytest -q experiments/02_constrained_inversion/tests
# Exit 0: 18 passed (1m24s wall)

micromamba run -n geo python -m pytest -q experiments/04_real_sentinel2/tests
# Exit 2: 1 error during collection (40.99 s)
# experiments/04_real_sentinel2/tests/test_surrogate.py:9:
#   ImportError: cannot import name 'valid_mask' from 'experiment'

micromamba run -n geo python -m pytest -q experiments/04_real_sentinel2/tests/test_cwc.py experiments/04_real_sentinel2/tests/test_lut_benchmark.py
# Exit 0: 7 passed in 9.01s
```

`tests/test_surrogate.py` was **not** edited during this audit; see Defect 4 for the git-history proof that this is a merge regression rather than a stale import rename.

## Artifact provenance and checksums

No existing artifacts under `models/` or `outputs/` were modified or overwritten.

| Path | Bytes | Timestamp (local) | SHA-256 |
|---|---:|---|---|
| `outputs/boa_10band_20m.tif` | 12,490,853 | Dec 18 12:27 | `4815c42233d9a86c5c7580740fceb89d57ace41c40d7e33db370959c0390acdc` |
| `outputs/geometry.json` | 57 | Dec 18 12:27 | `f1c75347d69ac04d7b2debfe491196d34364fb0e4d446739a66aa8b479084b5c` |
| `outputs/geometry.notes.json` | 502 | Dec 18 12:27 | `36be63688c6fe5e86d1bdf61378ae12fc4204ae6450b22cf32bff979a495cca8` |
| `models/cwc_surrogate.joblib` | 60,118 | Dec 19 15:20 | `29e499c96e7956ef10e3e63ea038955d96593621399e40d0bc6d7fadb3bcc1d6` |
| `models/cwc_surrogate.training.json` | 750 | Dec 19 15:20 | `ae98bc1c839d08a8c955c9fa871197aeb3b8d0bf3a30d4df8d713e456156801a` |
| `outputs/scene_full/cwc_retrieval.tif` | 8,011,401 | Dec 19 16:01 | `ea04979872d3484d6b2abea8e72a31b929612fe49aaeb7036572b2b10dd28faa` |
| `outputs/scene_full/run_metadata.json` | 1,880 | Dec 19 16:01 | `38299a869644fbd716fbc058fc34b78c57699d7b246d3e97968540cfd1296792` |
| `outputs/lut_vs_mlp/benchmark.json` | 1,322 | Dec 19 15:24 | `461c9854761962006fd8f863c7d67c214bd7e25e895932a32dcac0a5c8201646` |
| `outputs/lut_vs_mlp/cwc_lut.npz` | 2,344,748 | Dec 19 15:24 | `f1dcc2e662f347050f013b4759c410b3644916337fe60e7788d5c4d86296c3b9` |

Reference ESA SRF v5 files present in `experiments/shared/sentinel2_srf_v5/` (source workbook `COPE-GSEG-EOPG-TN-15-0007 [S2-SRF]` v5.0, sha256 `42be3ebd...cdc9e2`):
- `srf_v5_s2a_msi.csv`: `6bbac6577272b5462e72f42305f15cec904d3d6bba8646d2c4dfada9f92faca0`
- `srf_v5_s2b_msi.csv`: `e9a73c4f6edae597008c87e12c43f729d41663d94317f93db73befa554e2f24a`

## Source scene metadata (verified directly)

- **Directory:** `/home/mahdi/RS/Thesis/Data/s2_l2a/sentinel_20200724_39RTQ_7T094453`
- **Product URI:** `S2B_MSIL2A_20200724T072619_N0212_R049_T39RTQ_20200817T094453.SAFE`
- **Platform / sensor / baseline:** `Sentinel-2B`, `msi`, L2A, processing baseline `02.12` (pre-04.00; no `BOA_ADD_OFFSET` shift expected or present).
- **Tile / orbit / datetime:** MGRS `39RTQ`, relative orbit `49` (descending), `2020-07-24T07:26:19.024000Z`, tile `eo:cloud_cover: 6.76417%`.
- **Grid:** `EPSG:32639`, `735 × 733` (`538,755` pixels) at 20 m (`transform = |20, 0, 233062.85; 0, -20, 3443247.58|`). 10 m bands (`blue`, `green`, `red`, `nir08`) have shape `1471 × 1466`; 20 m bands (`rededge05..07`, `nir08a`, `swir16`, `swir22`, `scl`) match `735 × 733`.
- **Raw DN check:** All 10 source bands are `uint16` with `nodata=None`, `n_zero=0`, `n_neg=0`, min DN `584–1233`, max DN `5536–7156`. On all `508,030` valid pixels, `max |boa_10band_20m[B5] - raw_rededge05 / 10000| = 0.00000000`, confirming quantification `10000.0` with offset `0` was applied once.
- **Local files present:** `MTL.json`, `scl.tif`, and the 10 band GeoTIFFs only. No `MTD_TL.xml` or angle raster exists in the directory (`MTL.json` lists `"granule-metadata"` etc. only as string names in `assets`).
- **Solar & view geometry in `MTL.json`:**
  - `properties["s2:mean_solar_zenith"] = 19.7313553793853` deg
  - `properties["s2:mean_solar_azimuth"] = 120.956051073745` deg
  - `METADATA.SUN_PARAMETERS`: `SUN_ELEVATION: null`, `SUN_AZIMUTH: null`
  - **No viewing zenith or viewing azimuth fields exist anywhere in `MTL.json`.**
  - `outputs/geometry.json` therefore stores `{"tts": 19.7313553793853, "tto": 0.0, "psi": 0.0}` (nominal near-nadir substitution noted in `outputs/geometry.notes.json`).

## Verified defects and provenance discrepancies

### 1. SCL masking contradiction and retained water pixels (verified)
- `outputs/boa_10band_20m.tif` (Dec 18 12:27) carries GeoTIFF tag `valid_scl_classes: '4,5,6'` and was written by the original `prepare_stack.py` (commit `2e24ad4`, which set `VALID_SCL = {4, 5, 6}`).
- Current `prepare_stack.py`, `src/experiment.py`, `README.md`, `outputs/scene_full/run_metadata.json`, and `outputs/scene_full/cwc_retrieval.tif` tag (`masking: 'No SCL exclusion; finite, nodata and reflectance-range checks only'`) state that SCL masking was **not** used. That contradicts the actual input raster:

| SCL class | Name | Full scene `scl.tif` (`n=538,755`) | `boa_10band_20m.tif` valid (`n=508,030`) | `cwc_retrieval.tif` valid (`n=508,030`) |
|---:|---|---:|---:|---:|
| 4 | VEGETATION | 258,864 (48.049%) | 258,864 (50.954%) | 258,864 (50.954%) |
| 5 | NOT_VEGETATED | 248,640 (46.151%) | 248,640 (48.942%) | 248,640 (48.942%) |
| 6 | **WATER** | **526 (0.098%)** | **526 (0.104%)** | **526 (0.104%)** |
| 7 | UNCLASSIFIED | 28,426 (5.276%) | 0 (excluded) | 0 (excluded) |
| 8 | CLOUD_MEDIUM_PROBABILITY | 2,241 (0.416%) | 0 (excluded) | 0 (excluded) |
| 9 | CLOUD_HIGH_PROBABILITY | 58 (0.011%) | 0 (excluded) | 0 (excluded) |

- All `30,725` SCL 7/8/9 pixels (`5.703%` of the scene) were already masked to `-9999.0` in `boa_10band_20m.tif`; cloud classes (8, 9) are therefore absent from `cwc_retrieval.tif`.
- The `526` SCL 6 (`WATER`) pixels **were retained** and received non-trivial leaf-CWC predictions (median `0.568`, p90 `0.719`, max `0.897 kg m⁻²`; NDVI median `0.400`, suggesting mixed/turbid edge pixels or SCL misclassification, though unverified without independent land-cover reference).
- `boa_valid` matches `cwc_valid` identically (`508,030` pixels); all `508,030` valid pixels are inside `[-0.1, 1.2]` across all 10 bands (zero negative reflectance values).

### 2. Missing SRF provenance and S2A-for-S2B mismatch risk (verified)
- The scene is **Sentinel-2B** (`02.12`), but neither `src/train_surrogate.py:75-84`, `models/cwc_surrogate.training.json`, `models/cwc_surrogate.joblib`, `outputs/scene_full/run_metadata.json`, `src/lut_benchmark.py:106-136`, nor `outputs/lut_vs_mlp/benchmark.json` records which SRF file, platform, or SHA-256 was used.
- Both pre-merge `README.md` (`8e1e1de:72-85`), current `README.md:38,61`, and `docs/experiment_design_index.md:94` specify `srf_v5_s2a_msi.csv` (Sentinel-2A). Whether the saved model and LUT were trained with S2A or S2B SRF is **unverifiable from the artifacts**; any S2A-to-S2B transfer error is unquantified here.

### 3. Nominal view geometry `(tto=0, psi=0)` (verified)
- Because `MTL.json` lacks viewing angles and `MTD_TL.xml` is absent, `outputs/geometry.json` substitutes `tto = 0.0`, `psi = 0.0` (so `cos_view_zenith = 1.0`, `cos_relative_azimuth = 1.0` for every pixel).
- Detector-level and pixel-level viewing geometry variation is not represented. (The later `prepare_stack.py` revision at `8e1e1de` changed to require explicit `--view-zenith` and `--relative-azimuth` flags, so `outputs/geometry.json` and `geometry.notes.json` also reflect legacy `2e24ad4`.)

### 4. Merge regression causing code–artifact–test desynchronization (verified)
Git chronology:
1. `2e24ad4` (Dec 18 14:12): initial `prepare_stack.py` with `VALID_SCL = {4, 5, 6}` (produced `boa_10band_20m.tif`, `geometry.json`, `geometry.notes.json`).
2. `ca01e7d` / `5616399` (Dec 18 21:55): pixel-wise PROSAIL-D retrieval + `prepare_stack.py` switched to no-SCL masking.
3. `8e1e1de` (Dec 19 09:42): redesigned `src/experiment.py`, `README.md`, `prepare_stack.py`, adding `src/surrogate.py`, `src/train_surrogate.py`, and `tests/test_surrogate.py` (`OUTPUT_BANDS = ("CWC_kg_m2_leaf", "CWC_ensemble_SD_kg_m2", "NDII", "MSI", "NDVI")`, defining `valid_mask`).
4. `f7f284f` (Dec 19 16:05): fixed `test_surrogate.py` (`cos(60°)=0.5`) and `experiment.py` entrypoint. `outputs/scene_full/` (Dec 19 16:01) was produced by the surrogate `src/experiment.py`; a 500-pixel reproduction check against `models/cwc_surrogate.joblib` and `outputs/geometry.json` matched exactly (`max |mean diff| = 0.0`, `max |sd diff| = 0.0`).
5. `1c04023` (Dec 19 17:11): merged `origin/perf/experiment-04-retrieval` (`7718eca`, branched before `8e1e1de`), **overwriting** `README.md`, `src/experiment.py`, and `tests/test_cwc.py` back to pixel-wise PROSAIL-D retrieval (`OUTPUT_BANDS = ("Cw_cm", "LAI", "CWC_kg_m2_leaf", "Cw_local_SE_cm", "Spectral_RMSE")`, writes `retrieval_maps.tif`), while leaving `src/surrogate.py`, `src/train_surrogate.py`, `src/lut_benchmark.py`, `tests/test_surrogate.py`, `tests/test_lut_benchmark.py`, `models/`, and `outputs/scene_full/` from the surrogate branch.

Consequence: `tests/test_surrogate.py` fails collection on `from experiment import OUTPUT_BANDS, valid_mask` (line 9), and even without `valid_mask` its `test_output_band_contract_is_cwc_and_proxy_indices` (line 63) would fail because `src/experiment.py` exposes the PROSAIL-D band tuple. Fixing this requires an explicit design choice (separate modules for surrogate vs pixel-wise PROSAIL-D, or restoring the surrogate `src/experiment.py` from `f7f284f`).

### 5. Metadata gaps and minor modeling caveats
- `outputs/scene_full/run_metadata.json` omits git commit, Python/package versions, SRF path/hash, input/model checksums, and pixel-level masking breakdown.
- `src/train_surrogate.py:53` suppresses `ConvergenceWarning` (though inspection of `models/cwc_surrogate.joblib` confirms none of the 12 MLPs reached `max_iter=300`; `n_iter_ = [117, 140, 159, 95, 206, 90, 167, 119, 124, 114, 116, 99]`, internal 10% early-stopping `best_validation_score_ = 0.73048–0.75908`, `best_loss_ = None`).
- The surrogate and LUT use only `B4`, `B8A`, `B11`, `NDII`, `cos(tts)`, `cos(tto)`, and `cos(psi)`; bands `B2, B3, B5, B6, B7, B8, B12` are unused.

## Measured metrics (strictly labeled)

### A. Synthetic PROSAIL-D surrogate training holdout (`models/cwc_surrogate.training.json`)
- **Design:** `80,460` LHS samples (`seed=42`, random angles `tts ∈ [5, 60]°`, `tto ∈ [0, 15]°`, `psi ∈ [0, 180]°`), split `53,640` train / `26,820` holdout. Ensemble of 12 `StandardScaler + MLPRegressor(hidden_layer_sizes=(5,), activation="tanh", solver="adam", alpha=1e-4, batch_size=256, learning_rate_init=0.003, max_iter=300, early_stopping=True, validation_fraction=0.1, n_iter_no_change=20)`. Training elapsed: `305.05 s`.
- **Synthetic holdout metrics (`n=26,820`):** `R² = 0.749168`, `RMSE = 0.440630 kg m⁻²`, `MAE = 0.303909 kg m⁻²`.
- **Interpretation:** Synthetic internal consistency only; **not** real-satellite or field accuracy.

### B. Synthetic CPU benchmark: 1-NN LUT vs MLP ensemble (`outputs/lut_vs_mlp/benchmark.json`)
- **Design:** Same 7 features, independent synthetic holdout `n=5,000` (`seed=100,045`). LUT built with `80,460` entries (`seed=42`, `2,574,720` raw bytes; note MLP trained on `53,640` rows of the same `seed=42` LHS draw). Single-worker `cKDTree` query vs 12-MLP ensemble inference. LUT generation wall time is not recorded in `benchmark.json`.

| Method | MAE (kg m⁻²) | RMSE (kg m⁻²) | R² | Query/predict time (s) | Throughput (px/s) | Extra |
|---|---:|---:|---:|---:|---:|---|
| 1-NN LUT (`80,460` entries) | 0.424055 | 0.629244 | 0.492181 | 0.046892 | 106,627 | build `0.087071 s`, mean std. NN dist `0.344197` |
| 12-MLP ensemble | 0.304214 | 0.440088 | 0.751601 | 0.012514 | 399,548 | mean ensemble SD `0.041926 kg m⁻²` |

- Note the **~10× gap** between mean between-MLP SD (`0.0419 kg m⁻²`) and synthetic holdout RMSE (`0.4401 kg m⁻²`): ensemble spread measures seed-to-seed variance of small networks on the same synthetic distribution, **not** calibrated prediction uncertainty.

### C. Exploratory real Sentinel-2B scene statistics (`outputs/scene_full/cwc_retrieval.tif`)
- `508,030` valid pixels written in `3.8 s` (`elapsed_seconds` in `run_metadata.json`). Recomputed `NDII`, `MSI`, and `NDVI` match `boa_10band_20m.tif` to `< 6e-8`.
- **Whole-scene valid distribution (`n=508,030`):**

| Band | min | p01 | p25 | median | p75 | p99 | max | mean | std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `CWC_kg_m2_leaf` | 0.111552 | 0.153958 | 0.211032 | 0.589176 | 0.837970 | 1.246548 | 1.508055 | 0.558779 | 0.334030 |
| `CWC_ensemble_SD_kg_m2` | 0.017958 | 0.040040 | 0.073393 | 0.088332 | 0.100536 | 0.220728 | 0.343005 | 0.088860 | 0.027916 |
| `NDII` | -0.168892 | -0.109182 | -0.042601 | 0.216427 | 0.314984 | 0.418970 | 0.463480 | 0.153736 | 0.178126 |
| `MSI` | 0.366605 | 0.409473 | 0.520931 | 0.644160 | 1.088992 | 1.245128 | 1.406426 | 0.777168 | 0.283981 |
| `NDVI` | -0.092041 | 0.069209 | 0.146053 | 0.457446 | 0.593124 | 0.699858 | 0.743811 | 0.382615 | 0.221179 |

- **Diagnostics by SCL class (exploratory only):**
  - `CWC_kg_m2_leaf` clipping hits: `0` at lower bound (`0.00005`), `0` at upper bound (`4.0`); `53,384` px `> 1.0 kg m⁻²`, `0` px `> 2.0 kg m⁻²`.
  - SCL 4 (`VEGETATION`, `n=258,864`): CWC median `0.820`, p90 `1.089`, max `1.508 kg m⁻²`; NDVI median `0.592`.
  - SCL 5 (`NOT_VEGETATED`, `n=248,640`): CWC median `0.210`, p90 `0.443`, max `1.422 kg m⁻²`; NDVI median `0.145`.
  - SCL 6 (`WATER`, `n=526`): CWC median `0.568`, p90 `0.719`, max `0.897 kg m⁻²`; NDVI median `0.400`.

## What this supports — and what it does not

- **Supports:**
  - The legacy stack has consistent `uint16 / 10000` BOA reflectance scaling (pre-04.00 baseline `02.12`, zero negative/nodata-confused pixels in the valid mask).
  - The saved `cwc_surrogate.joblib` deterministically reproduces `outputs/scene_full/cwc_retrieval.tif` (`3.8 s` full-scene inference) and beats standardized 1-NN LUT on the synthetic 7-feature PROSAIL-D holdout (`R² 0.752` vs `0.492`).
- **Does NOT support:**
  - Any claim of real-world Sentinel-2, sugarcane, Khuzestan, or field-level EWT/CWC accuracy (no independent field reference exists).
  - Any claim that `CWC_ensemble_SD_kg_m2` is a calibrated prediction interval or captures OOD/model-mismatch error.
  - Any claim that the scene retrieval excluded water pixels or used verified Sentinel-2B SRF and measured viewing angles.
  - Any claim that current `src/experiment.py` matches the saved `outputs/scene_full/` artifacts or passes `tests/test_surrogate.py`.

## Recommended next actions (not performed in this read-only audit)

1. Decide the canonical Experiment 04 entrypoint: either restore the surrogate `src/experiment.py` from `f7f284f` (moving pixel-wise PROSAIL-D inversion to a separate module such as `src/invert_prosail.py`) or keep both cleanly separated with matching tests and README.
2. Record SRF path, platform, SHA-256, git commit, Python/package versions, input/model SHA-256s, and masking breakdown in `train_surrogate.py`, `lut_benchmark.py`, and scene `run_metadata.json`.
3. Re-train and re-run on Sentinel-2B using `srf_v5_s2b_msi.csv` (or explicitly quantify S2A-vs-S2B discrepancy), obtain real `MTD_TL.xml` viewing geometry (`tto`, `psi`), and decide an explicit SCL masking policy (excluding SCL 6 water, clouds, shadows, and verifying non-vegetated pixels) into a **fresh** output directory without overwriting `outputs/scene_full/`.
