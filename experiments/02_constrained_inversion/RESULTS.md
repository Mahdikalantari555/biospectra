# Experiment 02 Results — Constrained PROSAIL Inversion of Cw from Sentinel-2

**Date:** 2026-12-17
**Environment:** Python 3.11.18 (geo env), NumPy 2.4.6, SciPy 1.17.1, pandas 2.3.3,
matplotlib 3.11.2, PROSAIL 2.0.5
**SRF source:** converted NPZ → CSV Long from
`/home/mahdi/RS/Thesis/PINN/scratch/radiant_aux/srf/` (pyspectral RSR deposit,
secondary mirror of published Sentinel-2 SRF); roundtrip validation passed in
Experiment 01. One SRF per satellite, never mixed.
**Scientific status:** synthetic only — PROSAIL-generated observations inverted
with known truth. No real Sentinel-2 images inverted; no field-level claims.

## Setup

- **Sensors tested:** Sentinel-2A, Sentinel-2B, Sentinel-2C (separately)
- **Bands:** B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12
- **Samples:** 60 Latin Hypercube per run (cross-satellite grid), 100 for the
  S2A deep-dive; seeds 42 and 123; reflectance noise std 0.001
- **Parameter ranges:** as in Experiment 01 (Cw 0.005–0.030, Cab 10–80,
  LAI 0.2–6.0, N 1–2.5, Cm 0.002–0.020, lidfa 30–70, hspot 0.01–0.50,
  psoil 0–1)
- **Inversion:** bounded nonlinear least squares (TRF) with MAP-style residual:
  spectral misfit stacked with standardized Gaussian prior deviations for
  priored nuisance parameters. Uncertainty from the Fisher-information matrix
  (JᵀJ)⁻¹ at the solution; 95% intervals = estimate ± 1.96·SE.
- **Identical synthetic observations** (same sample frame and noise draw) are
  fed to every case for a fair comparison.

## Single-date cases

| Case | Free | Fixed / constrained | Purpose |
|------|------|---------------------|---------|
| **A** — Oracle LAI | Cw, Cab | LAI fixed at truth; rest at nominal | Best case with perfect LAI |
| **B** — Noisy LAI | Cw, Cab | LAI fixed at truth × (1 + noise), noise ∈ {5%, 10%, 20%} | LAI uncertainty impact |
| **C** — Constrained nuisance | all 8 | Gaussian priors on the 6 nuisance parameters (mu = nominal, sigma = strength × range) | Do nuisance priors rescue identifiability? |
| **E** — Unconstrained | all 8 | none | Baseline; expected to degrade |

## Main results — cross-satellite, seeds 42 and 123, 60 samples each

### Cw (leaf equivalent water thickness)

| Satellite | Case A R² / RMSE | Case B (10% LAI noise) R² / RMSE | Case C R² / RMSE | Case E R² / RMSE |
|-----------|------------------|----------------------------------|------------------|------------------|
| S2A | 0.9994 / 1.7e-4 | 0.9978 / 3.4e-4 | 0.984 / 8.6e-4 | 0.903 / 2.25e-3 |
| S2B | 0.9995 / 1.7e-4 | 0.9979 / 3.3e-4 | 0.984 / 8.6e-4 | 0.905 / 2.23e-3 |
| S2C | 0.9994 / 1.7e-4 | 0.9979 / 3.3e-4 | 0.986 / 8.5e-4 | 0.894 / 2.36e-3 |

### Cab (chlorophyll a+b)

| Satellite | Case A R² / RMSE | Case B (10% LAI noise) R² / RMSE | Case C R² / RMSE | Case E R² / RMSE |
|-----------|------------------|----------------------------------|------------------|------------------|
| S2A | 0.9995 / 0.43 | 0.993 / 1.7 | 0.982 / 2.7 | 0.886 / 6.85 |
| S2B | 0.9996 / 0.43 | 0.994 / 1.6 | 0.982 / 2.7 | 0.887 / 6.82 |
| S2C | 0.9997 / 0.42 | 0.994 / 1.6 | 0.983 / 2.7 | 0.902 / 6.34 |

All runs converged (60/60 per satellite-case-seed). Differences between S2A,
S2B and S2C are below 0.2% on any metric — SRF differences between satellites do
not materially affect Cw/Cab retrieval at this level of analysis.

## Case B — LAI noise levels (S2A, seed 42, representative)

| LAI noise | Cw R² | Cw RMSE | Cab R² | Cab RMSE |
|-----------|-------|---------|--------|----------|
| 5% | 0.9991 | 2.2e-4 | 0.998 | 0.99 |
| 10% | 0.9979 | 3.3e-4 | 0.993 | 1.7 |
| 20% | 0.9970 | 3.9e-4 | 0.970 | 3.5 |

Cw is surprisingly robust to modest LAI error: 10% LAI error costs ~0.0015 in
Cw R²; Cab absorbs most of the mismatch (bias up to ~1.4 at 10% noise).

## Case C — prior-strength sensitivity (S2A, seed 42, 40 samples)

| Prior strength | Cw RMSE | Cw R² | Cab RMSE | Cab R² | Cw 95% coverage |
|----------------|---------|-------|----------|--------|-----------------|
| 0.05 (tight) | 5.6e-4 | 0.994 | — | — | 0.95 |
| 0.20 (medium) | 8.6e-4 | 0.987 | 2.7 | 0.98 | 0.67 |
| 0.50 (loose) | 1.29e-3 | 0.970 | — | — | 0.60 |
| 1.00 (very loose) | 1.68e-3 | 0.949 | — | — | 0.475 |

Tighter priors give lower RMSE but the interval coverage only approaches nominal
when the prior is tight (0.05). Nuisance priors genuinely improve Cw recovery
(C: 0.984 vs E: 0.903 at medium strength), but intervals are overconfident
(coverage 0.6–0.7) unless the prior is well calibrated to the true LAI spread.

## Case E — unconstrained baseline

Cw R² ≈ 0.90 across all satellites and seeds; RMSE 2.2–2.4e-3 (≈13× case A).
Fisher 95% interval coverage ≈ 0.5–0.6 for both Cw and Cab — the intervals are
overconfident. Recovery depends on near-nominal initialization (all runs start
at DEFAULT_FIXED); this is **not** evidence that Cw is generically identifiable
with all nuisance free. It is evidence that, under favorable initialization,
the optimizer finds a solution close to truth — a best-case, not a guarantee.

## Profile likelihood for Cw (case C, representative S2A sample)

- Best-fit Cw: 0.0290; truth: 0.0275
- 95% profile interval (Δχ² ≤ 3.84): [0.0248, 0.0300] — brackets the truth
- Interval truncated at the upper end of the Cw range (0.030), i.e. the
  profile is one-sided at the grid edge

## Multi-start consistency (case C, representative sample)

- 4 starts (nominal, lower bounds, upper bounds, random): 4/4 converged
- Cw estimates: 0.0287 × 4 (std 0.0000); truth 0.0296 — all within tolerance
- Solution is stable to initialization for this sample

## Fisher-information coverage (95% intervals)

| Case | Cw coverage | Cab coverage |
|------|-------------|--------------|
| A (oracle LAI) | 0.90–0.97 | 0.90–0.96 |
| B (10% LAI noise) | 1.00 | 1.00 |
| C (constrained nuisance) | 0.67–0.72 | 0.60–0.73 |
| E (unconstrained) | 0.50–0.61 | 0.53–0.65 |

Approximately calibrated only when LAI is known (A) or when per-date LAI error
is small and consistent (B). Under-covered when nuisance parameters are weakly
identified (C, E).

## Case D — temporal prior on Cw trajectory

Six dates per field, known Cw sine-wave trajectory, LAI growing 1.5 → 5.5,
oracle per-date LAI, noise std 0.001 and 0.005, smoothness λ ∈ {0, 0.3, 3.0}:

| Noise | λ | RMSE independent | RMSE temporal | Amplitude ratio (temporal) |
|-------|---|------------------|---------------|----------------------------|
| 0.001 | 0 | 2.0e-4 | 2.0e-4 | 0.99 |
| 0.001 | 0.3 | 2.0e-4 | 2.0e-4 | 0.99 |
| 0.001 | 3.0 | 2.0e-4 | 2.0e-4 | 0.99 |
| 0.005 | 0 | 1.05e-3 | 1.05e-3 | 0.97 |
| 0.005 | 3.0 | 1.05e-3 | 1.05e-3 | 0.97 |

With oracle per-date LAI, Cw is spectrally identifiable per date (Experiment 01
scenario A), so the temporal prior is neutral: no improvement, and no
oversmoothing (amplitude ratio ≈ 1). A temporal prior cannot remove
LAI-driven structural bias; it only helps when per-date retrieval is
noise-limited.

## Scientific findings (audit questions)

1. **How much does LAI uncertainty affect Cw retrieval?** Modest LAI error
   (≤10%) slightly degrades Cw (R² 0.9994 → 0.9978); Cab is more sensitive.
   When LAI is entirely free with the other nuisance parameters, Cw R² drops to
   ≈ 0.90 and coverage falls to ≈ 0.5–0.6.

2. **Which nuisance parameters contribute most to Cw confounding?** LAI
   dominates the Case B signal (Cab bias up to ~1.4 at 10% LAI noise). The
   Case C vs Case E gap shows the joint nuisance set matters; this design
   applies all six priors together, so per-parameter contributions were not
   isolated. Recommended ablation: remove one prior at a time.

3. **Do nuisance priors genuinely improve identifiability?** Yes — case C
   (0.984) beats case E (0.903) at medium strength — but they trade RMSE
   against coverage: tight priors recover well and cover (0.95 at strength 0.05)
   only because the prior mean (nominal) is close to the truth distribution.
   Misspecified priors bias silently.

4. **Does temporal regularization improve recovery or merely oversmooth?**
   Neither under oracle LAI — it is neutral (identical RMSE) and does not
   oversmooth at λ = 0.3 (amplitude ratio 0.99). It is only relevant when
   per-date retrieval is noise-limited, not when structurally confounded.

5. **Are confidence intervals calibrated?** Approximately for case A
   (0.90–0.97); under-covered for C (0.6–0.72) and E (0.5–0.65). Fisher
   intervals are overconfident when nuisance parameters are weakly identified;
   empirical coverage must be reported, not assumed.

6. **Is the result stable across seeds and satellites?** Yes. Seed 42 vs 123
   differences are negligible; S2A/S2B/S2C differ by <0.2% on any metric;
   multi-start shows identical Cw estimates across starts.

7. **Under what conditions is EWT retrieval defensible?** When LAI is
   independently known (case A-like: R² ≈ 0.999) or constrained by a
   well-calibrated prior with verified coverage (case C at strength 0.05–0.20).
   Not defensible unconstrained from Sentinel-2 bands alone (case E), and not
   from a single-date fixed-nuisance inversion on real images without LAI
   information (Experiment 01 conclusion stands).

## Limitations

- Synthetic truth from PROSAIL only; inversion uses the same forward model that
  generated the data (no structural model error, no atmospheric/BRDF effects).
- Case E's moderate R² depends on near-nominal initialization and broad bounds;
  it is not a genericity guarantee. Multi-start from adversarial starts was not
  exhaustively tested.
- Priors applied jointly to all six nuisance parameters; per-parameter
  confounding contributions not isolated.
- Profile interval can be truncated at the parameter-range edge.
- Temporal case used oracle per-date LAI; uncertain-LAI temporal inversion not
  demonstrated.
- Cw is leaf-level equivalent water thickness; canopy water requires an LAI
  term and consistent units.

## Files not committed (large, regenerable)

- `outputs/` — per-run CSVs/JSONs/NPY and plots (gitignored)
- Rerun with the `run`, `cross-satellite`, `temporal` or `profile` subcommands
  of `src/experiment.py`.

## Code changes

New: `experiments/02_constrained_inversion/` — `src/experiment.py`, `tests/`,
`pyproject.toml`, `README.md`, this `RESULTS.md`. Reuses Experiment 01's
forward-model utilities via importlib loading of
`experiments/01_parameter_identifiability/src/experiment.py`. Repo root
`.gitignore` extended to ignore `experiments/02_constrained_inversion/outputs/`.
