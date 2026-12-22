# Experiment 07 — Finding

**Status: EXECUTED (full 20-replicate protocol). Synthetic PROSAIL evidence only.**

Research question: Are selected sparse terms, coefficients, predictions and candidate-vs-NDMI performance stable across independent PROSAIL designs?

## Experimental design

- **Panel A — Repeated seeds:** 20 independent training seeds (`seed = 7007 + 1009*i`), shared independent validation (n=256) and locked test (n=512) partitions held fixed across all replicates. Frozen Experiment 06 NDMI affine calibration preserved.
- **Panel B — Independent triplets:** 20 independent train/validation/test triplets, each with its own seed (`seed = 200000 + 200000 + 1009*i` for train, +1 for validation, +2 for test). No unintended overlap; every random seed and partition identifier recorded in `replicate_metrics.csv`.
- **Panel C — Prior sensitivity:** 5 declared synthetic scenarios (reference_uniform, alternative_cw_lai_support, weak_positive_cw_lai_dependence rho=0.3, moderate_positive_cw_lai_dependence rho=0.6, dense_canopy_stress), one realization each. Each scenario uses a single train/validation/test draw. **Descriptive sensitivity analysis only — not a statistically reliable estimate of prior uncertainty** (one realization per scenario).
- Training-only feature scaling (StandardScaler on train) and validation-only alpha selection retained throughout.
- Candidate: frozen Experiment 06 sparse symbolic-basis CWC model (`symbolic_candidate.json`). NDMI: frozen affine calibration from `baseline_benchmark.csv` train row (intercept -0.1178, slope 3.3346).
- Target: green-leaf canopy CWC = 10 × Cw[cm] × one-sided green LAI, kg m⁻² ground. Excludes stem/sheath water.

## Actual execution configuration

Command:
```
micromamba run -n geo python -X utf8 experiments/07_stability/src/experiment.py \
  --replicates 20 --out experiments/07_stability/outputs/main_20261220_full
```
- seed 7007, n_train=512, n_validation=256, n_test=512, n_reference=512
- SRF: `experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv` (sha256 `6bbac657...faca0`)
- Candidate sha256: `3169ed4d...22f8626`; Baseline sha256: `b238de74...935c9e`
- Environment: micromamba `geo`, Python 3.11.18, Fedora 45, CPU-first, 20 cores
- Wall time: 478.7 s (~8 min); peak RSS: 369,404 KB (~361 MB)
- Git commit at execution: fdc545c

## Results and uncertainty

**Panel A (repeated seeds, fixed holdouts): 20/20 success, 0 failures.**
- Candidate locked-test RMSE: median 0.459 (IQR 0.445–0.477; range 0.404–0.492).
- NDMI frozen RMSE: constant 0.578 (calibration fixed).
- Candidate beats NDMI in all 20 replicates (win frequency 1.0); paired-bootstrap CI excludes zero in 100% of replicates (delta_rmse median -0.119).
- Prediction agreement across replicates is high but not perfect: pairwise prediction RMSE on the common reference design ranges ~0.025–0.28, median pairwise correlation ~0.98–0.99.
- Prediction spread on the reference design: mean per-sample SD ~0.07–0.12 kg m⁻² across CWC/LAI strata.

**Panel B (independent triplets): 20/20 optimizer-converged (`failed_replicates=0`, empty `failed_replicates.csv`), 2 converged-but-overfit tail explosions.**
- Candidate locked-test RMSE: median 0.389 (IQR 0.364–0.433, all 20; excluding reps 3 & 19: n=18, median 0.378, IQR 0.363–0.422, win freq 1.0), BUT two converged `alpha=0.0003` fits overfit catastrophically on locked test:
  - replicate 19 (seed 226178): candidate RMSE 1.37 vs NDMI 0.55 (delta +0.82, 56 terms, Spearman 0.945, MAE 0.342 — tail extrapolation)
  - replicate 3 (seed 210034): candidate RMSE 4.39 vs NDMI 0.54 (delta +3.85, 53 terms, Spearman 0.941, MAE 0.448 — tail extrapolation)
- Candidate beats NDMI in 18/20 (win frequency 0.90); paired-bootstrap CI excludes zero in 75% of replicates.
- These two outliers are **converged-but-overfit / unstable sparse-selection events** (53–56 active terms, alpha 0.0003, `dual_gap ~7.5e-5`; `alpha=0.0001` non-converged sweeps were excluded before selection) — NOT optimizer exceptions. They demonstrate that the candidate is not structurally stable across independent designs.

**Panel C (prior sensitivity, one realization each — descriptive only):**
- reference_uniform: candidate RMSE 0.338 vs NDMI 0.529 (delta -0.191)
- alternative_cw_lai_support: candidate RMSE 0.146 vs NDMI 0.428 (delta -0.282)
- weak_positive_cw_lai_dependence (rho=0.3): candidate RMSE 0.411 vs NDMI 0.570 (delta -0.159)
- moderate_positive_cw_lai_dependence (rho=0.6): candidate RMSE 0.453 vs NDMI 0.658 (delta -0.205)
- dense_canopy_stress: candidate RMSE 0.305 vs NDMI 0.494 (delta -0.189)
- All five scenarios favor the candidate over frozen NDMI, but each is a single realization — descriptive only.

**Term inclusion:** 115 distinct terms tracked across Panels A+B. Only 1 term (`sq(NDRE_B8A_B7)` in Panel B) is included at frequency 1.0. No term reaches frequency 1.0 in Panel A. High term turnover — selection is seed-dependent.

**Coefficient sign stability:** Several terms flip sign across replicates (sign_consistency = 0.50), e.g. `(NDMI_B8A_B11)/(NDVI_B8A_B4)` in both panels, `(NDRE_B8A_B5)*(NDRE_B8A_7)` in Panel B. Magnitudes vary widely (q025/q975 span wide ranges, often crossing zero).

**Structural vs predictive stability:** Predictive performance is reasonably stable *when the fit succeeds* (Panel A RMSE IQR narrow), but structural stability is weak: term selection, coefficient signs, and term counts vary substantially, and Panel B shows that independent designs can produce catastrophic overfit failures. **The candidate is predictively favorable on average but structurally unstable.**

## Comparison with frozen NDMI

Candidate beats frozen NDMI in 38/40 successful Panel A+B replicates (win frequency A=1.0, B=0.9). Median delta_rmse: Panel A -0.119, Panel B -0.147. However, the 2 Panel B failures reverse this dramatically (candidate far worse). NDMI is constant (fixed calibration) and never fails, but is less accurate when the candidate succeeds.

## Scientific interpretation

- The sparse symbolic candidate generally out-performs the frozen NDMI index on independent PROSAIL draws drawn from the same domain as training.
- But stability is not assured: term selection is unstable, coefficients flip sign, and ~10% of independent designs produce catastrophic overfit (candidate RMSE far above NDMI).
- This is **synthetic model-internal evidence** only. No field validation. Panel C results are single-realization descriptive sensitivities, not empirical crop priors.
- The frozen candidate should not be represented as stable or universally reliable across independent designs.

## Limitations and unresolved questions

- All labels are PROSAIL-generated; no independent measured CWC reference.
- Panel C has one realization per scenario — cannot estimate prior uncertainty statistically.
- The 2 Panel B failures warrant investigation (regularization path, alpha selection, term grammar) but are preserved as failed runs, not hidden.
- Prediction spread (~0.07–0.12 kg m⁻² per sample) quantifies seed-to-seed instability on a common reference.
- Does not address canopy vs leaf water, stem/sheath, or real-sensor transfer.

## Final conclusion

PASS (executed). The candidate beats frozen NDMI on average across 38/40 Panel A+B replicates (20/20 A, 18/20 B) but exhibits measurable structural instability (term turnover, sign flips, and 2/20 Panel B converged-but-overfit tail explosions; `failed_replicates.csv` is empty because no Python exceptions occurred). Predictive stability holds conditional on well-regularized fits; structural stability does not. All evidence is synthetic PROSAIL-only; no field-validation claim is made.

## Primary output paths

- `experiments/07_stability/outputs/main_20261220_full/replicate_metrics.csv`
- `experiments/07_stability/outputs/main_20261220_full/replicate_coefficients.csv`
- `experiments/07_stability/outputs/main_20261220_full/replicate_terms.csv`
- `experiments/07_stability/outputs/main_20261220_full/term_inclusion.csv`
- `experiments/07_stability/outputs/main_20261220_full/coefficient_stability.csv`
- `experiments/07_stability/outputs/main_20261220_full/performance_stability.csv`
- `experiments/07_stability/outputs/main_20261220_full/prior_scenario_metrics.csv`
- `experiments/07_stability/outputs/main_20261220_full/failed_replicates.csv`
- `experiments/07_stability/outputs/main_20261220_full/prediction_agreement.csv`
- `experiments/07_stability/outputs/main_20261220_full/prediction_spread_by_stratum.csv`
- `experiments/07_stability/outputs/main_20261220_full/reference_predictions.csv`
- `experiments/07_stability/outputs/main_20261220_full/term_collinearity.csv`
- `experiments/07_stability/outputs/main_20261220_full/alpha_sweep.csv`
- `experiments/07_stability/outputs/main_20261220_full/performance_stability.png`, `term_inclusion.png`
- `experiments/07_stability/outputs/main_20261220_full/summary.json`
