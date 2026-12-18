# Experiment 05 — Data acquisition and inspection protocol

**Current state:** scripts and manifest are committed; the user's datasets have not yet been downloaded.

## Zenodo record 20118175
Landing page: https://zenodo.org/records/20118175  
DOI: https://doi.org/10.5281/zenodo.20118175

Public file listing:
- SAIHANBA_canopy_ref_EWT.csv (~131 KB): default selection; canopy-scale reference, not leaf EWT.
- PROSAIL_Simulated_Data_5w-LHS+PPF.csv (~2.1 GB): synthetic; opt-in.
- PROSCALE_Simulated_Data_5w-LHS+PPF.csv (~2.1 GB): synthetic; opt-in.
- Companion logs and quality report.

The record description mentions field-measured SHB hyperspectral data, but the visible file listing does not clearly identify a separate measured-spectrum file. The acquisition script records the live inventory. Do not assume it is downloadable until confirmed.

## Dryad candidate
Landing page: https://datadryad.org/dataset/doi:10.5061/dryad.4qrfj6qr3  
DOI: https://doi.org/10.5061/dryad.4qrfj6qr3

Public description: 1.47 GB ZIP, FieldSpec4 leaf spectra (350–2500 nm), thermal and physiological measurements for native Western Australian vegetation (2018–2019). Description mentions water potential and RWC but does not explicitly establish paired EWT. It is a candidate, not confirmed EWT ground truth.

The script queries Dryad's documented v2 metadata endpoint. Archive download is opt-in. If the endpoint returns 401/403, use official Dryad authorization; do not bypass access controls.

## LOPEX / ANGERS
http://opticleaf.ipgp.fr/index.php?page=database

Manual acquisition only after reviewing terms and file descriptions. Record filename, version, licence, wavelength units, reflectance/transmittance convention and sample IDs. No automated downloader is included because current portal access/file contract has not been verified.

## LOPEX93 — leaf-level external reference

JRC report: [Leaf Optical Properties Experiment 93](https://data.ecosis.org/dataset/13aef0ce-dd6f-4b35-91d9-28932e506c41/resource/4029b5d3-2b84-46e3-8fd8-c801d86cf6f1/download/leaf-optical-properties-experiment-93-lopex93.pdf)  
Data portal: http://opticleaf.ipgp.fr/index.php?page=database

The JRC report describes approximately 70 leaf samples from more than 50 species. Reflectance and transmittance were measured on fresh and dried material. The auxiliary schema `SPEC_AUX.DAT` records spectrum number, spectrum type, sample state, sample type, spectrum block, average leaf thickness, fresh weight, dry weight and leaf area. The report's schema uses -1 for measurements not made or not applicable.

For a valid fresh-leaf record with a defensible spectrum/sample join and all three mass/area values:

`EWT (g cm-2) = (FW_g - DW_g) / leaf_area_cm2`

Do not calculate EWT for dried samples, missing values, invalid areas or ambiguous joins. Retain the original spectrum ID and record the derivation.

The PROSPECT package distributes four LOPEX-derived subsets: `LOPEX_FRESH_CAL`, `LOPEX_FRESH_VAL`, `LOPEX_DRY_CAL` and `LOPEX_DRY_VAL`. They include directional-hemispherical reflectance/transmittance and measured traits including EWT and LMA. Preserve the supplied split initially; verify sample identity and overlap before treating VAL as independent. Do not tune the inversion on VAL.

**Scope:** LOPEX supports external leaf-level model/spectral and EWT tests. It does not validate 4SAIL canopy retrievals, local sugarcane maps or Sentinel-2 field accuracy.

## Commands
From repository root:
```bash
# Small Zenodo canopy reference only
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source zenodo
# Explicitly include ~4.2 GB simulation tables
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source zenodo --include-simulated
# Dryad metadata only
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source dryad
# Explicitly attempt ~1.47 GB archive
python experiments/05_independent_ewt_validation/src/acquire_datasets.py --source dryad --include-dryad-archive
# Inspect all downloaded files
python experiments/05_independent_ewt_validation/src/inspect_datasets.py
```

Downloads stream to disk and verify provider size/checksum when available. Existing files are retained only if valid. Inspection outputs are data/processed/intake_report.json and intake_report.md. The inspector inventories ZIP members, CSV headers/sample rows, Excel sheets (if openpyxl is installed), text previews, file size and SHA-256; it does not extract or rewrite source data.

## Scientific acceptance checklist
- [ ] Biological sample ID and replicate identity.
- [ ] Species/cultivar, site, campaign/date and leaf position/age.
- [ ] Exact target variable (EWT/Cw, LWC, RWC, water potential, LMA or canopy EWT).
- [ ] EWT definition and unit; verify leaf-area denominator and one-sided convention.
- [ ] Defensible join key between each spectrum and the same sample's target.
- [ ] Reflectance/transmittance, wavelength range/interval, instrument and geometry.
- [ ] Reference panel, protocol, missing values, duplicates and repeated scans.
- [ ] Licence, citation, version and checksum.
- [ ] Measured vs simulated and leaf vs canopy scale.

Reject as independent leaf EWT validation if EWT is absent, unit is unclear, or spectrum-to-EWT linkage is not defensible. Repeated scans from one leaf must stay in one split. Prefer leave-one-species/campaign/site-out; keep final test data untouched.

## Decision after intake
1. Zenodo canopy CSV supports canopy-context analysis only; simulation files support controlled synthetic tests.
2. Dryad is eligible for leaf EWT validation only if paired EWT and spectra are confirmed.
3. RWC or water potential must not be relabelled EWT.
4. If neither source has paired leaf EWT, obtain another dataset before claiming independent EWT accuracy.
