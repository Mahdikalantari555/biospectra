# Experiment 01 — Sentinel-2 Identifiability of Leaf Water and Chlorophyll

**Status:** synthetic experiments; v5 SRF files supplied through Dropbox are available for new runs. Official-byte provenance and independent validation remain open; historical results used different inputs.

## Research question

Can Sentinel-2 multispectral reflectance distinguish leaf equivalent water thickness (**Cw**) from leaf chlorophyll content (**Cab**) when canopy and leaf nuisance parameters vary?

This is a *synthetic identifiability experiment*, not a validation against field measurements. No ground truth or real satellite observations are required for the initial experiment.

## Hypotheses

- H1: at least some Sentinel-2 bands respond measurably to Cw.
- H2: at least some Sentinel-2 bands respond measurably to Cab.
- H3: the spectral effects of Cw and Cab remain distinguishable after accounting for nuisance parameters (especially LAI).

H1/H2 do not imply H3. A parameter can affect reflectance but still be non-identifiable jointly with another parameter.

## Scope

Targets:
- `Cw`: PROSAIL leaf equivalent water thickness (commonly represented in cm in PROSPECT implementations; confirm the selected implementation/version).
- `Cab`: leaf chlorophyll a+b content (commonly µg cm⁻²).

Nuisance parameters considered:
- `LAI`, `N`, `Cm`, `ALA/lidfa`, `hspot`, soil brightness and soil moisture/shape parameter.

The first controlled run fixes nuisance parameters. Subsequent runs vary LAI, then vary the full nuisance set. The ranges in the default configuration are deliberately broad starting ranges, not crop-specific empirical distributions. They must be justified/refined from PROSAIL documentation and crop literature before interpreting crop-specific results.

## Workflow

1. Sample PROSAIL parameters with a reproducible Latin-hypercube design.
2. Run PROSAIL to obtain 400–2500 nm canopy reflectance.
3. Convolve simulated spectra with Sentinel-2 spectral response functions (SRFs).
4. Calculate local finite-difference sensitivities for Cw and Cab.
5. Calculate normalized sensitivity-vector correlation and singular-value/condition diagnostics.
6. Run a synthetic retrieval benchmark on held-out parameter combinations.
7. Repeat with reflectance noise and nuisance-parameter variation.
8. Export machine-readable metrics and a concise report.

## Sentinel-2 bands

The default band set is B2, B3, B4, B5, B6, B7, B8, B8A, B11 and B12. Band centers are **not** a substitute for the official spectral response functions. Supply an SRF CSV with columns:

`band,wavelength_nm,response`

Each band must have multiple wavelength samples and a non-negative response curve. Normalize/integrate response weights in the code. Obtain the SRF for the relevant Sentinel-2 platform/instrument from an official ESA source and record its version/platform in the experiment metadata.

A center/FWHM Gaussian approximation is available only through the explicit `--demo-srf` flag. Results from it are exploratory software smoke tests and must not be used as the main scientific result.

## Install

Python 3.10+ is recommended.

```bash
cd experiments/01_parameter_identifiability
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test,prosail]"
```

The `prosail` package is required for forward simulations. The core utilities and tests do not require PROSAIL to be installed.

## Run

With an official SRF CSV:

```bash
python src/experiment.py run --srf data/sentinel2_srf.csv --samples 500 --seed 42 --out outputs/run_001
```

Software smoke test using approximate Gaussian SRFs:

```bash
python src/experiment.py run --demo-srf --samples 30 --seed 42 --out outputs/demo
```

The demo option is not a substitute for official SRFs. PROSAIL is still required.

Outputs:
- `synthetic_samples.csv`: sampled parameters and simulated Sentinel-2 reflectance.
- `sensitivity.csv`: per-band local finite-difference sensitivities.
- `identifiability.json`: sensitivity-vector correlation and normalized-Jacobian diagnostics.
- `retrieval_metrics.json`: held-out synthetic retrieval metrics.
- `run_metadata.json`: seed, sample count, SRF mode and software context.

## Supplied Sentinel-2 v5 SRFs

The v5 workbook and detector archive are supplied separately and must be placed in
[`data/sentinel2_srf/`](../../data/sentinel2_srf/); they are not committed.
That directory documents provenance and checksums.
The converter uses only the workbook's **average** 10 retrieval bands for S2A,
S2B and S2C; the detector ZIP is not used by the experiments. It keeps the
original response values on the PROSAIL 400–2500 nm grid, checks for any
non-zero response outside that grid, and refuses to overwrite an existing CSV.
`load_srf` and `convolve_spectra` integrate the responses; output columns follow
`load_srf`'s band-key order, so use band names rather than assumed positions.

From `experiments/01_parameter_identifiability`:

```bash
# First obtain the workbook separately and place it under data/sentinel2_srf/.
pip install -e ".[test,prosail,srf]"
python tools/convert_srf_v5.py --out-dir data/generated-v5
python src/experiment.py run --srf data/generated-v5/srf_s2a_msi_v5.csv \
  --samples 8 --seed 42 --out outputs/v5_s2a_smoke
```

For a new experiment directory use a fresh output name. The original workbook
is not modified; generated files under `data/` and run output under `outputs/`
are gitignored. To use the same S2A file with Experiment 02, its top-level
`--srf` argument must precede `run`:

```bash
cd ../02_constrained_inversion
python src/experiment.py --srf ../01_parameter_identifiability/data/generated-v5/srf_s2a_msi_v5.csv \
  run --case A --samples 8 --seed 42 --out outputs/v5_s2a_smoke
```

The v5 workbook was transferred intact from Dropbox; matching its bytes to a
primary ESA download and verifying redistribution terms remain outstanding.
Select the SRF version according to the platform and product processing
baseline. These eight-case same-model smoke tests are not field validation and
cannot reproduce older runs that used different input SRFs.

## Experimental scenarios

- **A — controlled:** only Cw and Cab vary; nuisance parameters are fixed.
- **B — LAI confounding:** Cw, Cab and LAI vary; retrieval initially estimates Cw/Cab while nuisance parameters are held at nominal values. This intentionally tests model mismatch/confounding.
- **C — full nuisance variation:** all configured nuisance parameters vary. Interpret results as a stress test of two-target retrieval, not as proof that all nuisance effects have been solved.

The current implementation generates the selected synthetic design and directly inverts every spectrum using a fixed-nuisance inverse model. This is a baseline diagnostic, not a learned model or final inversion algorithm. A follow-up should compare fixed-nuisance, constrained nuisance profiling and independent LAI information.

## Interpretation and limitations

- Synthetic holdout accuracy measures recovery under the chosen forward model and parameter distributions. It does **not** establish accuracy on real vegetation.
- Spectral reconstruction is not independent validation when the same forward model generated the data.
- A low sensitivity correlation alone does not prove global identifiability. Use the full Jacobian, singular values, profile loss and held-out retrieval tests together.
- Condition numbers depend on parameter scaling. This implementation scales Jacobian columns by parameter ranges before calculating diagnostics.
- Noise is added in reflectance space as a simple stress test. It is not a complete Sentinel-2 atmospheric, adjacency, BRDF, calibration or cloud error model.
- PROSAIL structural mismatch, cultivar effects, canopy architecture, mixed pixels and soil background may dominate real retrieval error.
- No field data are available in this experiment. Do not describe synthetic metrics as field accuracy or claim validated Cw/Cab products.
- Cw is a leaf-level equivalent water thickness. Canopy water content requires an LAI term and consistent units; it is not the direct output of this experiment.

## Decision rule

Do not choose an arbitrary universal MAE/RMSE threshold. Before the final run, define acceptable errors relative to the parameter ranges, intended application and uncertainty in the forward model. A joint retrieval should proceed only if:
1. both targets have measurable sensitivity in the selected bands;
2. normalized Jacobian diagnostics are not severely degenerate across the tested parameter space;
3. held-out retrieval remains stable under plausible nuisance variation and reflectance noise; and
4. uncertainty intervals have appropriate empirical coverage on synthetic holdout data.

If these conditions fail, reduce the number of free targets, constrain nuisance parameters with independent information, or report only the identifiable parameter(s).

## Reproducibility

Every run records a seed and writes all sampled parameters and outputs. Do not overwrite a prior result directory. Preserve the SRF source, platform and version alongside the run.
