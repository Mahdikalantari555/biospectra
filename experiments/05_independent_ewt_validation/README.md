# Experiment 05 — Independent EWT validation

**Status:** registered; data acquisition and structural inspection implemented. No raw dataset has been downloaded by this commit.

## Question
Can PROSPECT-D retrieve leaf EWT from independently measured leaf spectra, and how much information is lost when those spectra are convolved to Sentinel-2 MSI bands?

Keep three targets distinct:
1. Leaf EWT: measured leaf spectra paired with independently measured EWT.
2. Canopy reference: e.g. SAIHANBA canopy EWT; never relabel as leaf EWT.
3. Hyperspectral-to-MSI convolution: sensor information-loss experiment, not real Sentinel-2 validation.

## Data gates
| Source | Role | Caveat |
|---|---|---|
| Zenodo 20118175 | SAIHANBA canopy reference + synthetic simulations | Default download is only the ~131 KB canopy CSV. Two ~2.1 GB simulation CSVs are opt-in. Canopy data are not leaf EWT. |
| Dryad 10.5061/dryad.4qrfj6qr3 | Candidate FieldSpec4 leaf spectra / physiology | Public description does not explicitly confirm paired EWT. Treat as candidate until archive inspection confirms variable, units and sample join. |
| LOPEX / ANGERS | Leaf optical reference | Manual acquisition and variable-level audit required. |

Acceptance criterion: explicit measured leaf EWT with units and a defensible sample-level join to leaf reflectance (preferably transmittance too). Otherwise, no EWT accuracy claim.

## Run from repository root
```bash
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source zenodo
python experiments/05_independent_ewt_validation/src/inspect_datasets.py
```

Optional multi-GB Zenodo simulations:
```bash
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source zenodo --include-simulated
```

Dryad metadata, then explicit opt-in to the ~1.47 GB archive:
```bash
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source dryad
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source dryad --include-dryad-archive
```

Raw files and generated intake reports are Git-ignored. Intake reports describe structure only; they do not certify EWT, units or scientific suitability. Split by biological sample/species/campaign, not repeated scans. Non-sugarcane leaf data cannot validate local sugarcane canopy maps.
