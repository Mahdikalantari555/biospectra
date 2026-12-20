# Paired Candidate-vs-NDMI Robustness Evaluation — Reproducibility

Experiment: `06_water_index_discovery`
Output: `outputs/robustness_paired_20261220/`
Purpose: resolve F-07 (apparent non-reproducibility of the saved `robustness.csv`)
and produce an authoritative, fully reproducible **paired** comparison of the frozen
CWC candidate against the frozen NDMI baseline on identical samples in every arm.

This is a **synthetic PROSAIL-domain** evaluation. It is not field validation and
makes no claim about real Sentinel-2 accuracy.

---

## 1. F-07 root cause and resolution

**Finding (F-07):** the previous audit reported that the saved
`outputs/main_s2a_20261219/robustness.csv` could not be reproduced from the
committed code, with systematic RMSE offsets of roughly +0.012 to +0.170 across arms.

**Resolution: the saved `robustness.csv` IS fully reproducible. F-07 is a false positive.**

Evidence (all from this output directory):

- Regenerating the original candidate-only `robustness.csv` with the **frozen**
  candidate (deserialized from `symbolic_candidate.json`) and the current
  `experiment.py`/`retrieval_core.py`, using the original robustness configuration
  (n=256, base seed 42 -> 40042), reproduces **all 10 saved rows to machine
  precision**: `max_abs_rmse_diff = 5.55e-17` (well below 1e-12).
  See `robustness_reproduction_check.csv` and `summary.json -> robustness_reproduction_check`.
- The deserialized model reproduces the original locked-test CWC RMSE
  (0.4056610308788072) to 1e-16 and has exactly 17 active terms, proving the
  reconstruction from per-active-term coefficients is faithful to the original
  in-memory fit (see the test
  `test_reconstruct_candidate_reproduces_saved_locked_test`).

**Cause of the prior mismatch:** the earlier verification did not perform a correct
end-to-end reproduction. It (a) reconstructed the candidate by hand-parsing term
strings with a fragile parser (one variant mis-split the `(left)*(right)` token and
raised `KeyError: 'NDRE_B8A_B5)'`), and/or (b) matched noise arms by
`perturbation` name only with `.iloc[0]`, always comparing every noise level against
the clean arm. Both produce spurious offsets. The authoritative reproduction
(use `robustness_test` with the sklearn model rebuilt from the stored
`mean`/`scale`/`coefficient` per active term, and match rows on
`(perturbation, level)`) reproduces the saved file exactly.

The saved `robustness.csv` is retained unchanged (it is the original locked output).
`robustness_paired_20261220` is the new authoritative, reproducible evaluation: it
adds the NDMI baseline on the same samples and paired bootstrap confidence intervals.

---

## 2. Exact reproduction command

From the repository root `/home/mahdi/RS/Thesis/biospectra`:

```bash
micromamba run -n geo python \
  experiments/06_water_index_discovery/src/paired_robustness.py \
  --out experiments/06_water_index_discovery/outputs/robustness_paired_20261220 \
  --n 256 --seed 42 --bootstrap-seed 20261220 --n-boot 2000
```

This writes `summary.json`, `arm_metrics.csv`, `paired_bootstrap.csv`,
`sample_predictions.csv`, `robustness_reproduction_check.csv`, and this file's
siblings into a **new** directory (the script refuses to overwrite an existing
`--out`). To regenerate into a fresh directory, change `--out` to a new path and
re-run; the recorded hashes (`sample_set_sha256`, `config_sha256`,
`script_sha256`, `candidate_json_sha256`) and `arm_metrics.csv` will match.

The evaluation does **not** modify, overwrite, or delete any existing experiment
output, including `outputs/main_s2a_20261219/`.

Runtime on the reference machine: ~14 s (n=256, 10 arms, 2000 bootstrap
replicates/arm, plus the F-07 reproduction check).

---

## 3. What the evaluation does (and does not do)

Frozen models, no fitting:

- **Candidate:** the frozen sparse symbolic basis, deserialized from
  `outputs/main_s2a_20261219/symbolic_candidate.json` (17 active terms, intercept
  1.0085966829692694). Coefficients, per-term means/scales are copied verbatim;
  inactive terms have exactly zero coefficient. No refitting, recalibration,
  feature selection, or coefficient optimization.
- **NDMI baseline:** the frozen affine calibration fitted on the ORIGINAL
  training split (slope 3.334610911215614, intercept -0.11779122925776292), read
  from `outputs/main_s2a_20261219/baseline_benchmark.csv` (train row
  `NDMI_B8A_B11`). Not refit on robustness arms.

Arms (10): clean reference; white reflectance noise sigma 0.001/0.003/0.005;
geometry shift (tts+8, tto+5, psi+25 deg); soil-background shift (rsoil*1.5,
psoil+0.2); leaf-structure shift (n+0.35, cm*1.5); Cw-Lai positive rank-correlation
shift (targets recomputed); official S2B SRF; official S2C SRF.

Each arm's observed spectrum is generated **once** and passed to **both** models,
so both models see identical samples and identical perturbations. Sample-level
predictions and errors are preserved in `sample_predictions.csv` with a shared
`sample_id` (0..n-1) and `arm_id` per arm.

Paired bootstrap: 2000 replicates; each replicate resamples sample indices with
replacement and applies the **same** indices to candidate and baseline (paired, not
independent). Per-arm bootstrap seed = master (20261220) + arm index. 95% CI =
2.5/97.5 percentiles of the replicate delta distributions.

Metrics: RMSE, MAE, bias, R2, Spearman on valid paired samples; `delta_rmse =
RMSE(candidate) - RMSE(NDMI)` and `delta_mae = MAE(candidate) - MAE(NDMI)`
(negative favours the candidate). Non-finite values are excluded per (arm, model)
and counted in `candidate_missing_invalid` / `ndmi_missing_invalid`; the bootstrap
uses the intersection of valid samples. In this run there are zero missing/invalid
samples (n=256 valid per arm per model).

---

## 4. Provenance (also in `summary.json`)

- Git commit: `1ad97f9ce1bb413f0645be499136306a3ff83b2a` (branch main). The new
  script `src/paired_robustness.py` and this output are uncommitted at generation
  time (working tree status recorded in `summary.json`).
- Python 3.11.18 (micromamba env `geo`), numpy 2.4.6, pandas 2.3.3,
  scikit-learn 1.9.1, scipy 1.17.1, prosail 2.0.5.
- RNG: `numpy.random.default_rng` (PCG64). Design base seed = 42 + 40000 = 40042;
  noise RNG = `default_rng(40042 + int(noise*1e7) + 71)`; bootstrap master seed
  20261220, per-arm = master + arm index.
- Hashes (SHA-256): `script_sha256`, `config_sha256`,
  `candidate_json_sha256` (= `symbolic_candidate.json`),
  `baseline_csv_sha256` (= `baseline_benchmark.csv`), `srf_sha256`,
  `sample_set_sha256` (hash of the sorted latent parameter matrix).
- Frozen candidate: 17 active terms, intercept 1.0085966829692694,
  `coefficients_match_saved = true`.
- NDMI baseline: frozen train calibration, intercept -0.1177912292577629,
  slope 3.334610911215614.

---

## 5. Output files

- `summary.json` — machine-readable metrics, per-arm summaries, paired deltas,
  bootstrap CIs, sample counts, missing/invalid counts, and all provenance.
- `arm_metrics.csv` — one row per arm per model-pair (candidate and NDMI metrics,
  deltas, 95% CIs, bootstrap seed, n_boot, n, valid/missing counts).
- `paired_bootstrap.csv` — paired bootstrap distributions: one row per
  (arm, replicate) with `delta_rmse` and `delta_mae` (2000 replicates/arm).
- `sample_predictions.csv` — sample-level `sample_id`, `arm_id`, `perturbation`,
  `level`, `reference_cwc_kg_m2`, `candidate_pred`, `ndmi_pred`, both errors, and
  a `valid` flag (identical validity for both models per arm).
- `robustness_reproduction_check.csv` — F-07 evidence: saved vs regenerated
  candidate-only robustness RMSE per arm and absolute differences.

---

## 6. How to verify

1. Re-run the command in section 2 into a fresh directory and compare
   `arm_metrics.csv` (should be identical) and the hashes in `summary.json`.
2. Run the focused test suite:
   ```bash
   micromamba run -n geo python -m pytest \
     experiments/06_water_index_discovery/tests/test_paired_robustness.py -v
   ```
   These cover: paired resampling uses the same indices (candidate==baseline gives
   exactly zero deltas), bootstrap determinism, correct sign when the candidate is
   strictly better, frozen-coefficient preservation, reproduction of the saved
   locked-test RMSE, F-07 reproduction of the saved `robustness.csv`, arm
   determinism, integration structure/metadata, and reproducibility from the
   recorded command and seed.
3. Confirm no fitting occurred: `summary.json -> frozen_candidate
   -> coefficients_match_saved` is `true`, and the deserialized model reproduces
   the saved locked-test RMSE (test
   `test_reconstruct_candidate_reproduces_saved_locked_test`).

---

## 7. Limitations

- Synthetic PROSAIL-D / SAIL forward model only; no real Sentinel-2 scenes, no
  atmospheric correction, no BRDF/adjacency residuals beyond the controlled
  geometry perturbation.
- The candidate is a sparse empirical retrieval expression fitted on a broad
  uniform LHS design; it is not a universal physical index and is not validated
  on sugarcane or any real canopy.
- The NDMI baseline uses a calibration fitted on a different (training) design
  applied to robustness samples, consistent with how baselines were applied to
  validation/test in the original experiment; it is frozen, not refit per arm.
- The Cw-Lai correlation shift is a distributional stress test, not a claim about
  field canopy structure.
