# Experiment 05 — Independent EWT validation

**Status:** implementation and acquisition pipeline prepared; Dryad archive and Zenodo reference still require local download and scientific sample-linkage audit.

## Question

Can PROSPECT-D retrieve independently measured leaf EWT from measured leaf spectra, and how much information is lost when spectra are convolved to Sentinel-2 MSI bands?

Keep these evidence levels separate:
1. Leaf EWT: measured spectra paired to measured leaf EWT.
2. Canopy reference: e.g. SAIHANBA canopy EWT; never relabel as leaf EWT.
3. Hyperspectral-to-MSI convolution: sensor information-loss experiment, not real Sentinel-2 canopy validation.

## Data sources

| Source | Intended role | Download / caveat |
|---|---|---|
| [Dryad 10.5061/dryad.4qrfj6qr3](https://doi.org/10.5061/dryad.4qrfj6qr3) | Primary measured leaf spectra + physiological traits including EWT (g cm⁻²) | 1.47 GB ZIP. Verify sample linkage and five-scan averaging from campaign plant-order files. |
| [Zenodo 20118175](https://doi.org/10.5281/zenodo.20118175) | SAIHANBA canopy reference context | 131.2 KB CSV by default; canopy-scale, not leaf EWT. |
| LOPEX93 | Supplementary leaf-level diagnostic | Prior exploratory 66-group fit exists in `docs/scientific_audit/05_experiment_audit.md`; not an independent crop/canopy holdout. |

The two optional Zenodo simulated CSVs total approximately 4.2 GB and are not required. Do not download them by default.

## Run from repository root

Use `micromamba geo` (see root `AGENTS.md`):

```bash
micromamba run -n geo python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source all --include-dryad-archive
micromamba run -n geo python experiments/05_independent_ewt_validation/src/inspect_datasets.py
micromamba run -n geo python -m pytest experiments/05_independent_ewt_validation/tests -q
```

The archive is approximately 1.47 GB. Allow at least 3 GB free space for download, extracted working copy and derived outputs. Downloads are streamed and raw data are Git-ignored. Check available disk space first.

The intake scripts inventory archive members, CSV headers/sample rows, Excel sheets (when `openpyxl` is available), file size and SHA-256. Structural inventory is not proof of a valid sample-level join or scientific suitability.

## Scientific acceptance

See [FINDING.md](FINDING.md) and [DATA_ACQUISITION.md](DATA_ACQUISITION.md). The critical gate is a defensible join from the five technical spectral scans to the correct plant/campaign record containing measured EWT. Average technical scans only after verifying plant-order documentation. Do not substitute RWC/LWC/water potential for EWT. Never split technical scans from the same biological sample across train/test.

## Outputs

- `data/raw/acquisition_report.json`
- `data/processed/intake_report.json`
- `data/processed/intake_report.md`
- Additional processed paired spectra, sample manifests, predictions, metrics and figures must be added after the archive schema and joins have been verified.

## Interpretation

This is external measured **leaf-level** evidence from native Western Australian vegetation. It does not validate Khuzestan sugarcane canopy retrievals, Sentinel-2 atmospheric/pixel effects or Experiment 04 CWC maps.
