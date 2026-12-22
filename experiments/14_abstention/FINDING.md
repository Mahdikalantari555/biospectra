# Experiment 14 — Validation-only abstention (F4)

**Status:** Executed locally in `micromamba geo` on 2026-12-22. **Synthetic controlled score-error evidence only** — empirical validation thresholding, NOT conformal prediction and NOT a finite-sample risk guarantee.

## Question
Can a novelty threshold selected strictly on validation data cap empirical retrieval error, and how does the held-out empirical risk behave when applied without retuning to a synthetic test set?

## Environment & Execution
- **Command:** `PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/14_abstention/run_synthetic.py`
- **Exit status:** `0`
- **Date:** `2026-12-22`
- **Git commit:** `6c044235bd20ba7abd71a37b3845ae205d51c1d2`
- **Interpreter:** `/home/mahdi/micromamba/envs/geo/bin/python` (Python `3.11.18`, NumPy `2.4.6`, SciPy `1.17.1`)
- **Seed:** `42`
- **Runtime / peak RSS (separate in-memory timing probe of identical code without overwriting `summary.json`):** `0.0686 s`, `33.10 MB` peak RSS
- **Warnings:** none emitted
- **Artifact:** `experiments/14_abstention/outputs/synthetic/summary.json` (freshly created; directory did not previously exist)

## Measured Synthetic Result
- **Evidence tag:** `synthetic_score_error_relation`
- **Data-generating process:** `n = 1,000` validation and `n = 1,000` independent test draws; `score ~ U(0, 1)`, `error = max(0, 0.02 + 0.55 * score^2 + N(0, 0.015^2))`.
- **Target cap / min accepted:** `maximum_empirical_risk = 0.08`, `minimum_accepted = 50`.
- **Calibration status:** `calibrated_on_validation_only`
- **Selected threshold:** `0.5871239405369806`
- **Validation coverage:** `0.584` (`584 / 1,000`)
- **Validation empirical risk:** `0.07973907046645264`
- **Held-out test coverage:** `0.600` (`600 / 1,000`)
- **Held-out test empirical risk:** **`0.0837191418059784`** (`+0.003719` above the `0.08` validation cap)
- **Test coverage-risk curve points:** `1,000`

## Interpretation & Limitations
- The observed test risk (`0.0837`) slightly exceeds the `0.08` cap purely due to finite-sample variability, illustrating directly why empirical validation thresholding provides **no finite-sample risk guarantee** and **is not conformal prediction** (or distribution-free risk control).
- The score–error relationship is synthetic, stationary, monotonic, and i.i.d.; real remote-sensing errors exhibit spatial/temporal autocorrelation, covariate shift, and non-monotonic tails.
- `calibrate_risk.py` (CLI wrapper for real validation NPZs) and `reason_codes.py` were not exercised on real retrieval outputs and remain blocked on accepted F1/F2/F3 outputs.
- This run does **NOT** establish F4 scientific acceptance or field readiness.

## Real-Data Empirical Abstention & OOD Evaluation (`2026-12-22`)

- **Scripts & Artifacts:**
  - `experiments/14_abstention/run_real_f4.py` → `experiments/14_abstention/outputs/real_f4_20261222_r2/` (exit `0`)
  - `experiments/14_abstention/run_real_f4_ood.py` → `experiments/14_abstention/outputs/real_f4_ood_20261222/summary.json` (exit `0`, `19 s`)
- **Evidence label:** `real_data_empirical_validation_only` (**NOT** conformal prediction; **NO** finite-sample risk guarantee).
- **Split:** strict **site-grouped 50/50** split of GROUNDED EO (`36` validation sites, `n = 2,145`; `36` unseen test sites, `n = 2,015`). Mahalanobis OOD distance in `St-5` feature space (`B4, B8A, B11, NDII, cos_sza, cos_vza, cos_raa`) was fitted strictly on the `36` validation sites (zero test leakage). Cross-dataset transfer evaluated on SMAPVEX16 `PAI_TRUE` (`n = 48`) and `Leaves CWC` (`n = 55`).

### 1. GROUNDED EO LAI — `ensemble_sd` vs `mahalanobis_ood_val_fit` across Risk Caps
- Global Spearman(`score`, `|error|`): `ensemble_sd` `val = -0.238`, `test = +0.042` (`CRO+GRA = -0.421`); `mahalanobis_ood_val_fit` `val = -0.107`, `test = -0.012`.

| Score | Target MAE cap | Threshold | Val cov (MAE) | Unseen-site Test cov (`n/2,015`) | Test accepted MAE (full `0.765`) | Error reduction |
|---|---:|---:|---|---:|---:|---:|
| `ensemble_sd` | `0.40` | none | 0.0% (—) | 0.0% (0) | — | — |
| `ensemble_sd` | `0.50` | `0.0330` | 12.7% (`0.496`) | 12.3% (247) | **`0.440`** | **`-42.5%`** |
| `ensemble_sd` | `0.60` | `0.0464` | 41.8% (`0.600`) | 48.1% (969) | **`0.614`** *(exceeds 0.60!)* | **`-19.7%`** |
| `ensemble_sd` | `0.70` | `0.4842` | 100.0% (`0.643`) | 99.9% (2,012) | `0.762` | `-0.4%` |
| `mahalanobis_ood_val_fit` | `0.40 / 0.50 / 0.60` | none | 0.0% (—) | 0.0% (0) | — | — |
| `mahalanobis_ood_val_fit` | `0.70` | `13.054` | 100.0% (`0.643`) | 99.9% (2,012) | `0.762` | `-0.4%` |

### 2. SMAPVEX16 Transfer & Canola Structural-Mismatch Diagnostic (Critical Negative Result)
- `PAI_TRUE` (`n = 48`): `ensemble_sd` Spearman = `+0.041`; `mahalanobis_ood` Spearman = `-0.145` (validation threshold `0.4842` accepts `48/48 = 100%`, MAE `0.400`).
- **`Leaves CWC` (`n = 55`):**
  - `ensemble_sd` Spearman vs `|err|`: **`-0.023`** (`non-Canola n=36`: `+0.105`).
  - `mahalanobis_ood` Spearman vs `|err|`: **`-0.193`** (`non-Canola n=36`: `-0.138`).
  - **Severe under-dispersion:** `Canola` MAE (`0.0423 g cm⁻²`) is **`28.8×`** mean ensemble SD (`0.00147 g cm⁻²`); `non-Canola` MAE (`0.00517 g cm⁻²`) is **`5.0×`** mean ensemble SD (`0.00104 g cm⁻²`).
  - **Input-space OOD blindness:** `Canola` mean Mahalanobis distance (`3.32`) is **lower** than `non-Canola` (`3.58`)!

### Interpretation & Limitations
- Low ensemble SD *can* selectively isolate low-error (generally low-LAI) observations at tight risk caps (`0.50` → `-42.5%` unseen-site test MAE at `12.3%` coverage), though `cap=0.60` empirically yielded `0.614` on test, reconfirming that empirical thresholding offers **no finite-sample risk guarantee**.
- Across the full range, **neither raw synthetic-manifold ensemble SD nor input-space Mahalanobis distance detects organ-level structural model mismatch** (such as podding canola reproductive water confounding leaf-only `CWC_green`). Operational uncertainty intervals **must** be calibrated empirically against independent field observations (e.g., conformal prediction / crop-phenology masking), never reported from raw MLP ensemble spread.
