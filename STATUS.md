# BioSpectra CWC v0.3 — Implementation Status (2026-12-22)

> **Updated 2026-12-22** after fixing audited code defects, executing real F0 data intake (GROUNDED EO + SMAPVEX16 + CDSE STAC + AmeriFlux DOI metadata), and verifying tests in `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, numpy `2.4.6`, scipy `1.17.1`, pandas `2.3.3`, sklearn `1.9.1`, prosail `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`).

## Primary Intent

Complete proposal phases F0–F6 in strict order per `docs/proposal/LOCAL_AGENT_RUNBOOK_CWC_v0.3.md`, keeping synthetic, exploratory ungrounded satellite, and independent reference evidence strictly separated.

## Proposal v0.3 Phase Status (2026-12-22)

| Phase | Status | Evidence / Remaining Blockers |
|---|---|---|
| **F0** — Data Feasibility (`exp 10`) | ⚠️ **PARTIAL (PROXY PIXEL SCL + OPEN-METEO 7/7 + NSIDC AUDIT DONE)** | Real downloads in gitignored `data/f0_20261222/`: GROUNDED EO **2/2 MD5 ok** (`16,086` rows, `116` site-years, `296` plot groups, `4,160` valid / `7` duplicate matchups → **H2 feasible**); NSIDC SMAPVEX16 **32/32 XML MD5 ok** (`kg m⁻²` & BBCH confirmed; **upstream `Vers4` bugs found**: `296/727` `Whole` rows store wet biomass in `PWC_AREA`, plus `8` non-`Whole` `r`-site rows = `2.0 - DRY_AREA` absent from KMZ; `129/150` clean `Leaves` after BBCH `60–69` filter); **PC `PB 02.12/03.00` proxy pixel SCL QA**: `15/15` scenes, `65/168` clear → **`57` clean leaf-only matchups** (`50/57` w/ same-day `PAI_TRUE`, `48/57` June 13–20); **Open-Meteo `7/7` PASS** (`1m17s`); AmeriFlux `US-Ne1/Ne2/Ne3` DataCite DOIs & coords ok (`metadata_ok_account_required` / `account_required`). **External creds still pending:** CDSE `PB 05.00` S3 keys (optional if F1 uses PC `PB 02.12/03.00` proxy) & AmeriFlux raw download (for F3 H4/H5). |
| **F1** — Retrieval MLP (`exp 11`) | ❌ **FULL 80,460 S2A TRAINED; K1 FAIL / OPEN** | `outputs/frozen_s2a_80460_20261222/model.joblib` (`458.39 s`, `136.7 MB` RSS, `11/12` converged, synthetic locked-test LAI R² `0.667`, Cw R² `0.744`, CWC R² `0.784`). **Real data fails ranking:** GROUNDED EO (`n=4,160`) `ALL R²=0.472`, **`CRO R²=0.022`**, **`GRA R²=0.003`**; SMAPVEX16 `Leaves` (`3/8` cached PC `PB 02.12` scenes, `n=41`) CWC RMSE `0.0472 g cm⁻²` **but `R²=-0.711`, `Spearman=-0.389` vs `NDMI +0.810`**; `LAI` vs `PAI_TRUE` (`n=35`): **`R²=-1.585`, `Spearman=-0.647`**. Diagnosed `cbrown=0`/soil/uniform-prior/shared-5-neuron OOD inversion; `5/8` PC scenes pending retry. Legacy 20k `frozen_s2a_20261221` preserved untouched. |
| **F2** — PROSAIL-rendered Twin (`exp 12`) | ⚠️ **SYNTHETIC FULL RUN EXECUTED** | `outputs/f2_full_20261222/` (10 scenarios, `121.90 s`, `112.90 MB` RSS, seed `42`). Aggregate `K2_CWC_ONLY_FALLBACK_PARTIAL` (`no_growth_negative_control` fallback: state rank 2/3, proc rank 3/9). Irrigation scenarios: `irr_rank=0` (`days f_W>0 = 0/151`). Uses underpowered 20k stand-in — **NOT accepted F1**. |
| **F3** — EKF/RTS Smoother (`exp 13`) | ✅ **CODE BUGS FIXED; SYNTHETIC ONLY** | Fixed all **4** defects in `pipeline.py` (`fit_process_parameters` undefined `initial`/`lower`/`upper` + `pixel_indices` slicing + `smoothed_state` axis; `two_way_block_bootstrap_delta_rmse` indexing; `h2_evaluation` inverted sign/interpretation + default `site_ids` 2-D broadcast). **14/14** pytest pass (`2.78 s`). Real-data H2–H5 evaluation still pending F0/F1. |
| **F4** — Abstention (`exp 14`) | ⚠️ **SYNTHETIC RUN EXECUTED** | `outputs/synthetic/summary.json` (`0.0686 s`, `33.10 MB` RSS, seed `42`). Threshold `0.587124`; val cov `0.584` / risk `0.0797` (cap `0.08`); test cov `0.600` / risk `0.0837` (+`0.0037` over cap). **Empirical validation threshold only — NOT conformal prediction.** |
| **F5** — Khuzestan Deploy (`15_khuzestan_deploy`) | ⛔ **HARDENED; REAL DEPLOY BLOCKED** | Fixed `geometry.py` (`s2:mean_solar_zenith/azimuth` solar-only fallback, `geometry_complete` uses `all()`) and `sentinel2.py` (explicit `boa_add_offset`, PB `>= 04.00` fail-closed guard, `geometry_complete` uses `all()`). Backend + F5 + shared: **161 passed (`92.20 s`)**. Remaining real-data blockers: missing `MTD_TL.xml` / `tto` / `psi`, all 3 scenes S2B vs S2A model, `Farms.geojson` `crs=None`, and upstream F1–F4 gates. |
| **F6** — Write-up & Delivery | ⏳ **NOT STARTED** | Blocked behind F0–F5 gates. |

## Experiments 01–09 & Legacy 15 Summary (2026-12-22)

| Experiment | Status | Verified details |
|---|---|---|
| **01** Param identifiability | Tested | `micromamba geo`: **5 passed** (`10 s`, run separately due to `experiment` module collision). |
| **02** Constrained inversion | Tested | `micromamba geo`: **18 passed** (`1m24s`). |
| **03** Robustness benchmark | Executed & audited (synthetic only) | `outputs/agent_main_20261219_r3/` (120 fits) + fresh `outputs/audit_20261222/` (now gitignored), `src/audit.py`, `tests/test_audit.py` (**9 passed, 28 s**). `DEFAULTS` off-center prior explains negative Cw bias (`BOUNDS_MIDPOINTS` cuts bias 67× to `+0.00004 cm`); AR(1) `ρ=0.6` drops reduced-χ² Cov95 to `0.708`; both r3 failed fits converge at `max_nfev=400`; Jacobian rank/condition & confounding documented; profile likelihood 1/100 failed & 65/100 bound hits; S2A detector-vs-average mismatch ~24× spread over matched-detector. |
| **04** Real Sentinel-2 (legacy) | Regression fixed & audited (`FINDING.md`) | Restored surrogate `src/experiment.py` & `tests/test_cwc.py` (`f7f284f`) + `README.md` (`36a9bfc`); added `srf_path`/`srf_sha256` provenance in `train_surrogate.py` & `lut_benchmark.py`; kept `NODATA` unscaled in `prepare_stack.py`. **10/10 pytest pass (`11.03 s`).** Historical `outputs/scene_full/` retains `526` SCL 6 water px and nominal `(0,0)` view geometry on S2B scene `20200724` (no accuracy claim). |
| **05** Independent leaf EWT | Cancelled (2026-12-19) | Dryad HTTP 401; Zenodo SAIHANBA CSV retained as canopy context only. |
| **06** Water-index discovery | Executed (synthetic) | `outputs/main_s2a_20261219/` + `outputs/robustness_paired_20261220/` committed; **23 passed**. |
| **07** Stability | Executed (synthetic) | `outputs/main_20261220_full/` (`478.70 s`, `369,404 KB` RSS, `failed_replicates=0`). `FINDING.md` updated: Panel B reps 3 (`4.393`) & 19 (`1.371`) are **converged-but-overfit** fits (`alpha=0.0003`), NOT optimizer exceptions. |
| **08** Applicability domain | Executed (synthetic) | `outputs/main_20261220_full/` (`n=512`, `21.56 s`). Honest negative result: kNN AUROC `0.540`. |
| **09** Real Sentinel-2 L2A | Executed (exploratory S2B) | 3 S2B scenes processed (`comparison_pngs/`). No ground truth; scene 3 missing `BOA_ADD_OFFSET`. |
| **15** Legacy `15_unknown_irrigation` | Executed (synthetic) | `outputs/synthetic/summary.json` (now gitignored; `0.0225 s`, `26.42 MB` RSS, seed `42`). Rank 2/2, cond `38.05`. |

## Scientific Audit (`docs/scientific_audit/findings.csv`)

- **Fixed in code:** `A04`, `A03` (`srf.py:30-34` uses `hasattr(np, "trapezoid")`; NumPy 1.26 not tested here).
- **Partially stale evidence:** `A07` (JS `package-lock.json` files exist; Python lockfiles still absent).
- **Still open:** `A01`, `A02`, `A05`, `A06`, `B01`, `C01`, `C02`, `C03`, `D01`, `D02`, `D03`, `E01`, `F01`.

## Scientific Safeguards (Unchanged)

- Never invent view geometry, ground truth, results, or uncertainty. Never store tokens/credentials in Git or logs.
- SCL is categorical (no interpolation); classes `4,5` clear valid; water/cloud/shadow/nodata explicitly tracked.
- `CWC_green = 10 × Cw_cm × LAI` kg m⁻² ground (leaf-green only; excludes stems/sheaths; distinct from leaf Cw/EWT, VWC, RWC, LWC, Ψ).
- EKF covariance is Gaussian model covariance (uncalibrated); ensemble SD is uncalibrated dispersion; empirical validation abstention threshold is NOT conformal prediction.
