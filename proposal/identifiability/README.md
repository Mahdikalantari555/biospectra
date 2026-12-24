# CWC Identifiability — Sentinel-2 / Sugarcane

**Status:** implementation committed; execution pending. The first release is a CPU-first, synthetic PROSAIL-D experiment. It does not claim field validation or calibrated real-scene accuracy.

## Research question

Under which combinations of canopy structure, soil background, and weed contamination can sugarcane green-leaf canopy water content (CWC) be distinguished and retrieved from Sentinel-2 MSI reflectance? When should a retrieval be flagged as unreliable?

This directory is intentionally independent of the numbered `experiments/` workstream. It does not modify or replace Experiments 01–16.

## Scientific target and units

- PROSAIL-D `Cw`: leaf equivalent water thickness, passed to the installed `prosail` implementation in **cm** (confirm against the installed package version).
- `LAI`: leaf area index, m² leaf m⁻² ground.
- Green leaf-canopy CWC: `CWC_kg_m2 = 10 * Cw_cm * LAI`, kg m⁻². This is the same unit convention used by the existing BioSpectra twin experiment.
- The target excludes stem, sheath, and below-ground water. It is not whole-plant water content.

## Workflow

1. **Physical sensitivity (E01):** sample PROSAIL-D parameters; calculate local finite-difference sensitivities of the Sentinel-2 bands to Cw, LAI, Cab, psoil and rsoil; calculate scaled-Jacobian rank, singular values, condition number, and delta-method local CWC uncertainty.
2. **Sentinel-2 observation operator (E02):** convolve the 400–2500 nm PROSAIL spectrum with the repository's committed S2A MSI v5 SRF file. The default uses the real SRF CSV, never Gaussian band-centre approximations.
3. **Soil background (E03):** vary PROSAIL's soil brightness (`rsoil`) and soil mixing parameter (`psoil`) jointly with canopy parameters. These are model controls, not measured soil spectra or a calibrated soil-moisture retrieval.
4. **Weed contamination (E04):** create a second generic vegetation spectrum with PROSAIL-D and linearly mix its Sentinel-2 band reflectance with the sugarcane canopy spectrum. This is a first-order areal-mixture stress test; it is not a multi-layer radiative-transfer model and the weed endmember is not claimed to represent a locally measured weed species.
5. **Retrieval benchmark (E05):** train a CPU ExtraTrees regressor on a stratified synthetic sample and report a held-out synthetic test split by scenario. This is a baseline diagnostic, not independent validation.
6. **Reliability (E06):** combine local Jacobian diagnostics with held-out scenario-wise error. No universal confidence threshold is hard-coded. Thresholds must be calibrated on independent observations before operational use.

## Scenarios

- `clean_reference`: nominal soil and no weed mixture.
- `soil_variation`: broad soil brightness / psoil variation.
- `weed_mixture`: weed fractions vary while soil stays near nominal.
- `combined_stress`: soil and weed effects vary together.

All scenarios also vary Cw and LAI; the nuisance parameter ranges are deliberately broad initial design ranges, not empirical sugarcane priors. Refine them using documented cultivar/phenology evidence before making crop-specific claims.

## Installation

Use the repository's `geo` environment where available:

```bash
micromamba run -n geo python --version
micromamba run -n geo python -m pip install -e "identifiability[test]"
```

The implementation expects NumPy, SciPy, pandas, scikit-learn, matplotlib and PROSAIL. It is designed for CPU execution and does not require PyTorch, CUDA or a Transformer.

## Run

From the repository root:

```bash
micromamba run -n geo python proposal/identifiability/src/identifiability.py run \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples-per-scenario 50 --seed 42 \
  --out proposal/identifiability/outputs/pilot_20261224
```

After reviewing the pilot and confirming runtime/memory:

```bash
micromamba run -n geo python proposal/identifiability/src/identifiability.py run \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples-per-scenario 500 --seed 42 \
  --out proposal/identifiability/outputs/main_001
```

Never overwrite an existing output directory. The script refuses to reuse a non-empty output path unless `--force` is explicitly supplied.

## Outputs

- `synthetic_samples.csv`: sampled physical parameters, weed fraction, scenario, S2 band reflectance and target CWC.
- `sensitivity.csv`: per-band local derivatives for the nominal sugarcane canopy.
- `identifiability.json`: scaled Jacobian, singular values, rank, condition number and local CWC uncertainty for each stress scenario.
- `retrieval_metrics.json` and `scenario_metrics.csv`: held-out synthetic retrieval metrics overall and per scenario.
- `run_metadata.json`: seed, configuration, SRF path/hash, versions, runtime and evidence label.
- `figures/`: sensitivity, retrieval error and stress-scenario diagnostics.

The first release does **not** create real-scene GeoTIFF maps. A synthetic scenario score is not a spatial map. GeoTIFF CWC / reliability products are a subsequent integration step requiring a documented real Sentinel-2 stack, harmonized reflectance, masks, and a frozen retrieval model.

## Interpretation rules

- A non-zero derivative means a band responds locally; it does not prove that CWC is identifiable jointly with LAI and nuisance parameters.
- Rank and condition number are local, scale-dependent diagnostics. They are not global proofs.
- Delta-method uncertainty from a local Jacobian is a model-based diagnostic, not an empirically calibrated prediction interval.
- Random held-out samples from the same synthetic generator measure within-generator recovery only. They do not measure transfer to real imagery.
- The weed mixture is linear in band reflectance and therefore omits multiple scattering between species and vertical canopy layering.
- Soil effects are represented through PROSAIL soil controls. They do not substitute for measured local soil spectra.
- Report failure, boundary effects, scenario degradation and uncertainty; do not hide them.
- No local field labels are assumed or fabricated.

## Experiment lifecycle

See [PROTOCOL.md](PROTOCOL.md) for hypotheses, factors, ranges, metrics and acceptance gates, and [FINDING.md](FINDING.md) for the version-controlled pending finding. Execution must be performed on the user's workstation; this remote implementation session cannot access the local `geo` environment or private local imagery.
