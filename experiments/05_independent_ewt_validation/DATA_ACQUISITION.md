# Experiment 05 — Data acquisition and inspection protocol

## Primary measured dataset: Dryad

Landing page: https://datadryad.org/dataset/doi:10.5061/dryad.4qrfj6qr3  
DOI: https://doi.org/10.5061/dryad.4qrfj6qr3  
Archive: `Tracking_plant_condition_Dryad.zip`, approximately **1.47 GB**.

The public dataset description explicitly lists these physiological spreadsheet variables:
- `ewt`: equivalent water thickness (g cm⁻²);
- `lwc`: leaf water content (g g⁻¹);
- `rwc`: relative water content (%);
- `fresh weight`, `dry weight`, `area`, plant code, date and campaign-related fields.

It also documents ASD FieldSpec4 leaf reflectance from 350–2500 nm, text exports at 1 nm resolution, campaign-specific plant-order CSV files and five technical spectral measurements per sample. The physiological spreadsheets and plant-order tables are essential for matching the correct EWT to each spectral sample.

**Important:** EWT is documented in the archive metadata. What remains to be verified locally is the exact workbook schema, campaign-to-folder mapping, scan ordering, duplicate/missing records and sample-level join. Do not mark the dataset validated until this join audit passes.

## Zenodo record 20118175

Landing page: https://zenodo.org/records/20118175  
DOI: https://doi.org/10.5281/zenodo.20118175

| File | Approximate size | Policy |
|---|---:|---|
| `SAIHANBA_canopy_ref_EWT.csv` | 131.2 KB | Default download; canopy-scale reference only |
| `PROSAIL_Simulated_Data_5w-LHS+PPF.csv` | 2.1 GB | Optional synthetic data; skip by default |
| `PROSCALE_Simulated_Data_5w-LHS+PPF.csv` | 2.1 GB | Optional synthetic data; skip by default |
| Companion logs / quality report | negligible | Only needed with optional simulations |

The two simulation CSVs add approximately **4.2 GB** and are not needed for measured-leaf validation. The canopy CSV must not be relabelled as leaf EWT.

## Storage budget

- Recommended download: approximately **1.47 GB Dryad + 131.2 KB Zenodo**.
- Allow at least **3 GB free disk space** for the compressed archive, extracted working copy and derived artifacts. 4 GB is safer if retaining intermediate copies.
- Do not download the optional 4.2 GB simulation files unless a separate, justified synthetic comparison is approved.
- Inspect free disk space before download; stream downloads; preserve checksums and source versions; never commit raw data.

## Existing LOPEX evidence

A 66-group exploratory LOPEX93 leaf inversion is already documented in `docs/scientific_audit/05_experiment_audit.md` with source commit and metrics. It is not a clean model-independent holdout because LOPEX informed PROSPECT development. Reproduce only if the local source copy is missing or a new controlled analysis requires it.

## Commands

From repository root:
```bash
# Small Zenodo canopy reference + Dryad metadata and archive
micromamba run -n geo python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source all --include-dryad-archive

# Inspect downloaded archive and source files
micromamba run -n geo python experiments/05_independent_ewt_validation/src/inspect_datasets.py

# Run intake tests
micromamba run -n geo python -m pytest experiments/05_independent_ewt_validation/tests -q
```

The acquisition script records the live provider inventory, download sizes and checksums when supplied. If Dryad requires a browser-mediated download or rejects the API request, record the exact HTTP status and use the dataset's official landing page; do not use an unverified mirror.

## Required sample-linkage audit

1. Read the archive README and list all physiological workbooks and campaign folders.
2. Extract plant-order tables and map each date/campaign to its spectral folder.
3. Verify that each plant-order row corresponds to five technical spectral scans in documented order.
4. Join plant code + campaign/date to the physiology row with EWT and area.
5. Detect duplicate plant IDs, missing scans, unmatched physiology rows and ambiguous order; write an explicit exclusion table.
6. Average five scans only for verified samples. Keep raw scan IDs and averaged spectrum provenance.
7. Compare reported EWT with `(fresh_weight - dry_weight) / area` only after confirming compatible units and definitions; do not silently replace the reported field.
8. Verify 350–2500 nm wavelength grid, text encoding, reflectance range, splice regions and missing values.
9. Save an immutable source manifest with SHA-256, sample join table, exclusion report and processed spectra outside Git.

## Scientific acceptance checklist

- [ ] Biological sample ID, species, campaign/date and replicate identity.
- [ ] Measured EWT field and unit (g cm⁻²), confirmed from the workbook and README.
- [ ] Defensible join between the five technical scans and the same plant's EWT record.
- [ ] Fresh/dry mass and area units and EWT consistency check.
- [ ] Reflectance wavelength grid, units, instrument and splice metadata.
- [ ] Duplicates, missing values, exclusions and repeated scans documented.
- [ ] License, citation, archive version and checksum recorded.
- [ ] Grouped split by biological sample/campaign; never split technical scans across folds.

Reject a sample if EWT is absent/nonfinite, units are ambiguous, or the spectrum-to-plant join is not defensible. RWC, LWC and water potential are not substitutes for EWT.

## Interpretation boundary

Dryad data are from native Western Australian vegetation. They support an external leaf-level optical/EWT test only. They do not validate local sugarcane, canopy architecture, Sentinel-2 atmosphere, mixed pixels or canopy CWC.
