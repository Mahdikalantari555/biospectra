# Experiment 02 — Constrained PROSAIL Inversion of Cw from Sentinel-2 Bands

**Status:** complete (synthetic only). Companion to Experiment 01
(`experiments/01_parameter_identifiability`), which showed that Cw is not
identifiable from Sentinel-2 bands alone when LAI, canopy structure and soil
parameters vary (scenario C R² ≈ −0.45 across all three satellites).

This experiment asks which constraints rescue Cw retrieval: nuisance-parameter
priors, profile likelihoods, Fisher-information intervals, multi-start
consistency and temporal priors. Two complementary designs live in this
directory:

* **Local design (`run`, `batch`, `temporal`, `profile`, `sweep` subcommands):**
  case-based MAP inversion over cases A (oracle LAI), B (noisy LAI:
  5%/10%/20%), C (constrained nuisance, prior-strength sweep) and E
  (unconstrained), plus Cw profile likelihood, multi-start consistency,
  Fisher-information confidence intervals with empirical coverage, a temporal
  Cw-only case and a cross-satellite batch over S2A/S2B/S2C.
* **origin/main design (no subcommand):** LHS over all 8 PROSAIL parameters,
  per-parameter relative Gaussian priors, multistart best-of, scaled-Jacobian
  and Fisher-eigenvalue identifiability diagnostics at the median design point,
  and a joint temporal inversion of Cw/Cab/LAI with a noisy LAI prior.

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

## Single-date cases (local design)

Identical synthetic observations (same LHS sample frame and noise draw) are
fed to every case for a fair comparison.

| Case | Free parameters | Fixed / constrained | Purpose |
|------|-----------------|---------------------|---------|
| **A** — Oracle LAI | Cw, Cab | LAI fixed at truth; remaining nuisance at nominal | Best case with perfect LAI |
| **B** — Noisy LAI | Cw, Cab | LAI fixed at truth×(1+noise), noise ∈ {5%, 10%, 20%} | LAI uncertainty impact |
| **C** — Constrained nuisance | all 8 | Gaussian priors on the 6 nuisance parameters (mu = nominal, sigma = strength × range; strength swept 0.05–1.00) | Do nuisance priors rescue identifiability? |
| **E** — Unconstrained | all 8 | none | Baseline; expected to degrade |

## Case D — temporal prior (local design)

T dates per field with a known Cw trajectory (one sine wave across the season,
LAI growing linearly). Joint inversion of Cw per date with a temporal
smoothness penalty √λ·ΔCw, compared against per-date independent inversion with
oracle per-date LAI.

## Run

For portable v5 SRF conversion and a tested smoke command, see the
[Experiment 01 SRF instructions](../01_parameter_identifiability/README.md#supplied-sentinel-2-v5-srfs).
In the `run`, `temporal`, and `profile` commands the top-level `--srf` must
precede the subcommand; old examples below do not reflect this parser detail.
These v5 inputs are not the same as the inputs of the historical results.

The historical commands below require the `geo` environment and Experiment 01 present at
`experiments/01_parameter_identifiability/`.

```bash
cd experiments/02_constrained_inversion
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py --help
```

Default flow (origin/main design), one SRF, writes `results.json` and
`parameter_design.csv`:

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv \
  --samples 80 --seed 42 --out outputs/run_s2a
```

Local-design single SRF, all single-date cases:

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py run \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv \
  --case all --samples 100 --seed 42 --out outputs/run_s2a_local
```

Cross-satellite comparison (S2A/S2B/S2C, shared observations per seed):

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py batch \
  --srf-a ../01_parameter_identifiability/data/srf_s2a_msi.csv \
  --srf-b ../01_parameter_identifiability/data/srf_s2b_msi.csv \
  --srf-c ../01_parameter_identifiability/data/srf_s2c_msi.csv \
  --out-root outputs/cross_satellite --seeds 42,123 --samples 60
```

Prior-strength sweep, Cw profile likelihood and temporal case:

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py sweep \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv --out outputs/sweep
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py profile \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv --out outputs/profile
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 src/experiment.py temporal \
  --srf ../01_parameter_identifiability/data/srf_s2a_msi.csv --out outputs/temporal
```

Use `--demo-srf` for smoke tests that do not need the converted SRFs.

## Outputs

All generated CSVs, NPY arrays, JSON metrics and plots live under `outputs/`
and `plots/`, which are gitignored (regenerable; see `.gitignore` at the repo
root and `experiments/02_constrained_inversion/.gitignore`). Committed files:
source (`src/experiment.py`), tests (`tests/`), `pyproject.toml`, `README.md`,
`RESULTS.md`.

## Scientific status

Synthetic-only. Recovery metrics characterize the inversion under the chosen
forward model and parameter distributions; they do **not** establish accuracy
on real vegetation or on the real Sentinel-2 L2A images in `Data/s2_l2a/`.
See RESULTS.md for the numbers and conclusions.
