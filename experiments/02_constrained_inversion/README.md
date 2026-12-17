# Experiment 02 — Constrained PROSAIL Inversion of Cw from Sentinel-2 Bands

**Status:** complete (synthetic only). Companion to Experiment 01
(`experiments/01_parameter_identifiability`), which showed that Cw is not
identifiable from Sentinel-2 bands alone when LAI, canopy structure and soil
parameters vary (scenario C R² ≈ −0.45 across all three satellites).

## Research question

Can constrained inversion — Gaussian nuisance-parameter priors, profile
likelihoods, Fisher-information intervals, multi-start consistency and temporal
priors — make Cw (leaf equivalent water thickness) retrieval defensible from
Sentinel-2 MSI bands, and under which conditions?

This is a **synthetic inversion experiment**: PROSAIL-generated Sentinel-2
reflectance is inverted with known truth. No real Sentinel-2 images are
inverted, and no field-level claims are made.

## Method

Forward model: PROSAIL (PROSPECT-5 + 4SAIL) via the `prosail` package
(version 2.0.5), convolved to Sentinel-2 bands with the official spectral
response functions (S2A/S2B/S2C, converted from NPZ to CSV Long format with
provenance metadata; see Experiment 01). Experiment 02 **reuses Experiment 01's
forward-model utilities** (`load_srf`, `convolve_spectra`, `run_prosail`)
loaded from `experiments/01_parameter_identifiability/src/experiment.py`, so
both experiments share exactly one forward model.

Parameters (PROSAIL convention): Cw, Cab (targets); LAI, N, Cm, lidfa, hspot,
psoil (nuisance). Broad exploratory ranges from Experiment 01.

Inversion: bounded nonlinear least squares (`scipy.optimize.least_squares`,
TRF) with a MAP-style residual — spectral misfit stacked with standardized
Gaussian prior deviations for priored parameters. Uncertainty from the
Fisher-information matrix at the solution (JᵀJ)⁻¹ scaled by residual variance;
95% intervals as estimate ± 1.96·SE.

## Single-date cases

Identical synthetic observations (same LHS sample frame and noise draw) are
fed to every case for a fair comparison.

| Case | Free parameters | Fixed / constrained | Purpose |
|------|-----------------|---------------------|---------|
| **A** — Oracle LAI | Cw, Cab | LAI fixed at truth; remaining nuisance at nominal | Best case with perfect LAI |
| **B** — Noisy LAI | Cw, Cab | LAI fixed at truth×(1+noise), noise ∈ {5%, 10%, 20%} | LAI uncertainty impact |
| **C** — Constrained nuisance | all 8 | Gaussian priors on the 6 nuisance parameters (mu = nominal, sigma = strength × range; strength swept 0.05–1.00) | Do nuisance priors rescue identifiability? |
| **E** — Unconstrained | all 8 | none | Baseline; expected to fail |

## Case D — Temporal prior

T dates per field with a known Cw trajectory (one sine wave across the season,
LAI growing linearly). Joint inversion of Cw per date with a temporal
smoothness penalty √λ·ΔCw, compared against per-date independent inversion with
oracle per-date LAI. Answers: does temporal regularization improve recovery or
merely oversmooth the trajectory?

## Validation components

1. **Profile likelihood for Cw** — fix Cw on a grid, re-optimize the rest;
   95% interval from Δχ² ≤ 3.84 (one degree of freedom).
2. **Multiple independent seeds** — seed grid {42, 123} reported per case.
3. **Prior-strength sensitivity** — case C repeated at prior strengths
   0.05, 0.20, 0.50, 1.00 (fraction of nuisance range).
4. **Confidence-interval coverage** — Fisher-information 95% intervals;
   empirical coverage of the truth across synthetic cases.
5. **Multi-start consistency** — starts at nominal, lower bounds, upper bounds
   and random; agreement of Cw estimates across starts.
6. **Per-parameter recovery plots** — true vs estimated scatter for Cw/Cab.

## Run

Requires the `geo` environment and Experiment 01 present at
`experiments/01_parameter_identifiability/`.

```bash
cd experiments/02_constrained_inversion
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py --help
```

Single SRF, all single-date cases:

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py run \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv \
  --case all --samples 100 --seed 42 --out outputs/run_s2a
```

Cross-satellite comparison (S2A/S2B/S2C, shared observations per seed):

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py cross-satellite \
  --srf-a ../01_parameter_identifiability/data/srf_s2a_msi.csv \
  --srf-b ../01_parameter_identifiability/data/srf_s2b_msi.csv \
  --srf-c ../01_parameter_identifiability/data/srf_s2c_msi.csv \
  --out-root outputs/cross_satellite --seeds 42,123 --samples 60
```

Temporal case (D) and profile likelihood are separate subcommands
(`temporal`, `profile`); run `--demo-srf` for smoke tests that do not need the
converted SRFs.

## Outputs

All generated CSVs, NPY arrays, JSON metrics and plots live under `outputs/`
and `plots/`, which are gitignored (regenerable; see `.gitignore` at the repo
root). Committed files: source (`src/experiment.py`), tests (`tests/`),
`pyproject.toml`, `README.md`, `RESULTS.md`.

## Scientific status

Synthetic-only. Recovery metrics characterize the inversion under the chosen
forward model and parameter distributions; they do **not** establish accuracy
on real vegetation or on the real Sentinel-2 L2A images in `Data/s2_l2a/`.
See RESULTS.md for the numbers and conclusions.
