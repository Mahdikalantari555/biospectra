# BioSpectra CWC v0.3 — Implementation Status (2026-12-23)

> **Updated 2026-12-23** after honest F1 freeze audit (cluster bootstrap + Canola side-by-side + untouched-holdout check), F2 frozen `St-5` rerun with 50 mm stress-phase pulse and `Cw` seasonal-range risk check, H2 5-fold untuned LOOO vs linear interpolation baseline (converged k-fold command ready for owner execution), and Mead H4/H5 re-evaluation with `Kc(linLAI) × ET0` no-WB baseline and BADM crop-rotation check. Order changed: **no CUSUM detector, no Khuzestan deployment, and no uncertainty calibration until F1–H5 finish.** Verified in `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, numpy `2.4.6`, scipy `1.17.1`, pandas `2.3.3`, sklearn `1.9.1`, prosail `2.0.5`, rasterio `1.4.4`, joblib `1.6.0`).

## Primary Intent

Complete proposal phases F0–F6 with strict separation between synthetic, exploratory ungrounded satellite, selection-exposed evaluation data, and truly independent reference evidence (`docs/proposal/LOCAL_AGENT_RUNBOOK_CWC_v0.3.md`).

## Proposal v0.3 Phase Status (2026-12-23)

| Phase | Status | Evidence / Remaining Blockers |
|---|---|---|
| **F0** — Data Feasibility (`exp 10`) | ✅ **PUBLIC DATA VERIFIED (`CDSE PB 05.00` optional)** | Real downloads in gitignored `data/f0_20261222/`: GROUNDED EO **2/2 MD5 ok** (`16,086` rows, `116` site-years, `296` plot groups, `4,160` valid / `7` duplicate matchups); NSIDC SMAPVEX16 **32/32 XML MD5 ok** (`Vers4` bugs documented; `129/150` clean `Leaves` after BBCH `60–69` filter); PC `PB 02.12/03.00` proxy `8/8` scenes (`55` complete-geometry clean leaf-only matchups); Open-Meteo `7/7` PASS; AmeriFlux `US-Ne1/Ne2/Ne3` `BASE-BADM_20-5` archives (`2001–2025`, `94.4–94.9%` valid daily ET) on disk. |
| **F1 / H1** — Retrieval MLP (`exp 11`) | ⚠️ **FROZEN — H1: `CONDITIONAL PASS — model selected on evaluation data`** | `outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib` (SHA-256 `bada045b...f370`) & S2B (`087fbcec...45f6`). **`St-5` (`v2`) was selected among `v0..v6` using the SAME SMAPVEX16 (`n=55`) and GROUNDED EO (`n=4,160`, `72/72` sites) reported on; neither is an independent test, and `"zero real-data tuning"` is NOT accurate.** Cluster bootstrap (`eval_f1_honest.py`, `10,000` reps, `f1_honest_audit_20261223/`): `St-5 − NDII` Spearman 95% CI covers `0` on **all** subsets (Leaves all `n=55` / `29` fields: `+0.0040 [-0.0202, +0.0269]`; non-Canola post hoc `n=36` / `20` fields: `+0.0111 [-0.0715, +0.0764]`; Canola only `n=19`: `+0.0070 [+0.0000, +0.0499]`; `PAI_TRUE n=48`: `+0.0239 [-0.0334, +0.0766]`). **MLP does NOT beat `NDII` on ranking; value is physical units and attempted `LAI`/`Cw` separation only.** `0` untouched `s2_l2a_matchups.csv` sites remain on disk; future untouched holdout must be external data evaluated once only. |
| **F2 / K2** — PROSAIL Twin (`exp 12`) | ⚠️ **FROZEN `St-5` RERUN DONE — `K2 risk` on `Cw` separation** | Legacy 20k stand-in **dropped** from active F2. `outputs/f2_st5_20261223/summary.json` (`3.35 s`): 50 mm stress-phase pulse (`S: 0.298 → 0.604`, `108/120` `f_W>0`, `12/120` in stress) yields local **`irr_rank=2/2 (cond=112.3)`**; drydown-locked control stays `0/2`. **`7/8` scenarios have `Cw R² <= 0` (`weak=True`, K2 risk)**; `drydown_locked_ctrl` `|bias|/rng=0.96`, `RMSE/rng=1.14`; `σ=0.012` collapses `Cw R²` to `-7.91` / `-22.71`. `Cw` vs `LAI` separation claim is **weak**. **No CUSUM detector built.** |
| **F3 — H2** (`exp 13`) | ❌ **`H2 REJECTED` (pre-registered rule)** | Converged 5-fold CV (`h2_kfold_converged_20261223/`, `6,862 s`, `4/5` folds `status=0`, fold 3 `ABNORMAL`, folds `2–4` hit `cw_relaxation_days=25.0`). Primary Panel B interior `ALL` (`n=523`): `ΔRMSE(lin − smooth_looo) = -0.1239 [-0.2141, -0.0591]` (CI upper `< 0` → **REJECTED**). |
| **F3 — H3** (`exp 13`) | ⚠️ **BEATS `linInterp`, FAILS EQUIVALENCE** | Full SMAPVEX16 (`h3_smapvex16_full_20261223/`, `80.92 s`, `20` fields, `46` obs). With Canola: `ΔRMSE(lin − smooth_lodo) = +0.0079 [+0.0020, +0.0153]`, but TOST 90% CI `[-0.0110, +0.0061]` fails `±0.01 g cm⁻²`. Without Canola (`11` fields): `ΔRMSE = +0.0010 [-0.0086, +0.0103]`, worse than `single` (`-0.0064 [-0.0100, -0.0029]`). |
| **F3 — H4/H5** Mead (`exp 13`) | ❌ **H4 NOT SUPPORTED (uncalibrated WB); H5 `2020 Ne1 vs Ne3` CONFOUNDED** | `outputs/real_h4_mead_20261223/` (`43 s`). **`Kc(linLAI) × ET0` (NO water balance!) beats WB ET on RMSE in `6/6` site-years** (`ΔRMSE=-0.13` to `-0.83 mm d⁻¹` full; `-0.02` to `-1.33` Jul–Aug); baseline `r=0.798–0.859` proves WB `r=0.72–0.88` mainly reflects seasonal `ET0 × LAI` cycle. BADM confirms **`2020 US-Ne1` (maize) vs `US-Ne3` (soybean) (`+91.9%`) is CONFOUNDED and excluded**. Same-crop blind-forcing contrasts: `2017` maize `Ne1/Ne2 vs Ne3` `+16.1%/+32.5%`; `2020` soybean `Ne2 vs Ne3` `+41.3%`. **`S` is the model's latent storage** (NOT soil moisture; `r=-0.438..+0.321` vs SWC). |
| **F4** — Abstention (`exp 14`) | ⚠️ **REAL-DATA EMPIRICAL RUN DONE (deferred calibration)** | `outputs/real_f4_ood_20261222/`: strict site-grouped `36`/`36` split; `ensemble_sd` at `cap=0.50` cuts MAE `-42.5%` (`12.3%` cov) but `cap=0.60` breaks (`0.614`). Raw SD is `5.0×–28.8×` under-dispersed; Mahalanobis OOD misses podding Canola (`3.32` vs `3.58`). Conformal/uncertainty calibration deferred after F1–H5. |
| **F5** — Khuzestan Deploy (`15_khuzestan_deploy`) | ⏸️ **DEFERRED (3-scene exploratory QC only)** | Per-scene PB `04.00` offset + AWS `MTD_TL.xml` geometry fixed (`outputs/exploratory_s2b_st5_20261222/`, `27.47 s`, `3` S2B scenes, `0.00–0.69%` non-pos CWC). Dense `96/145`-scene stack deferred until after F1–H5 & F4. |
| **F6** — Write-up & Delivery | ⏳ **NOT STARTED** | Blocked behind F1–H5/F4/F5 gates. |

## Kill-Criteria Status (2026-12-23)

| Criterion | Status | One-line evidence |
|---|---|---|
| **K1** — Retrieval baseline vs `NDII` | ⚠️ **CONDITIONAL PASS** | `St-5` was selected on the same SMAPVEX16/GROUNDED EO data reported on; `St-5 − NDII` Spearman 95% cluster-bootstrap CI covers `0` on all subsets (`Leaves n=55`: `+0.0040 [-0.0202, +0.0269]`). |
| **K2** — `Cw`/`LAI` separation & state `S` | ⚠️ **WEAK (`Cw` risk; `S` ≠ soil moisture)** | In F2 frozen `St-5`, `7/8` scenarios have `Cw R² <= 0` (`drydown_locked_ctrl` `|bias|/rng=0.96`); at Mead, latent `S` correlates weakly/negatively with shallow SWC (`r=-0.438..+0.321`). |
| **K3** — Temporal smoother vs interpolation | ❌ **`H2 REJECTED`; `H3` mixed / fails equivalence** | H2 primary `ΔRMSE(lin − smooth_looo) = -0.1239 [-0.2141, -0.0591]` (**REJECTED**). H3 beats `linInterp` with Canola (`+0.0079 [+0.0020, +0.0153]`) but fails `±0.01 g cm⁻²` equivalence and loses to `single` without Canola (`-0.0064`). |
| **K4** — Uncertainty / abstention calibration | ⏳ **NOT RUN** | Deferred until after F1–H5; raw ensemble SD is `5.0×–28.8×` under-dispersed and no conformal calibration has been run yet. |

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
