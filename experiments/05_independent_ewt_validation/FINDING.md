# Experiment 05 — Scientific finding

**Status: CANCELLED 2026-12-19 by user decision.** Dryad account access will not permit downloads for approximately three weeks; no leaf data were acquired. Intake tests pass; model evaluation was not started.  
**Environment:** mandatory `micromamba geo` (see repository `AGENTS.md`).  
**Evidence class intended:** measured leaf-level EWT and hyperspectral reflectance; not canopy or satellite field validation.

## Research question

Can PROSPECT-D retrieve independently measured leaf equivalent water thickness (EWT) from measured leaf reflectance spectra, and how much retrieval information is lost when the measured hyperspectral spectra are convolved to Sentinel-2 MSI bands?

## Key dataset correction

The Dryad dataset `10.5061/dryad.4qrfj6qr3` explicitly documents an `ewt` field in its physiological spreadsheets, in addition to fresh weight, dry weight, leaf area, RWC, LWC and plant code. Its 1.47 GB ZIP contains:
- FieldSpec4 leaf spectra (350–2500 nm), with five repeated measurements per sample;
- date/campaign-specific plant-order CSV files needed to map spectra to plant codes;
- physiological spreadsheets with plant code, EWT (g cm⁻²), leaf area and mass measurements.

Therefore EWT is documented in the dataset; the remaining critical gate is to verify the sample-level join and replicate averaging from the actual archive. Do not continue describing EWT as absent or unconfirmed after verifying this metadata.

Dataset: [Dryad DOI 10.5061/dryad.4qrfj6qr3](https://doi.org/10.5061/dryad.4qrfj6qr3).

## Data sources and roles

1. **Dryad plant-condition dataset** — primary measured leaf-level validation candidate. EWT is explicitly present in metadata, but each spectrum must be defensibly linked to the same plant/campaign/replicate. Average the five technical spectral scans only after verifying their order and the matching plant-order table. Keep biological replicates and campaigns identifiable.
2. **LOPEX93** — an additional measured leaf optical/EWT diagnostic. The repository already contains an exploratory 66-group PROSPECT-5 fit in `docs/scientific_audit/05_experiment_audit.md` and `docs/scientific_audit/results/lopex_summary.json`. This is not a clean model-independent holdout because LOPEX informed PROSPECT development; do not count it as independent sugarcane or canopy validation.
3. **Zenodo record 20118175** — `SAIHANBA_canopy_ref_EWT.csv` is a canopy-scale reference, not leaf EWT. It may be used only in a separate canopy-scale contextual analysis if its target definition, units, support and dates are verified. The optional PROSAIL/PROSCALE simulation tables are synthetic and not required for the measured-leaf experiment.

## Download and storage plan

Recommended measured-data run:
- Dryad archive: approximately **1.47 GB** download.
- Zenodo SAIHANBA canopy CSV: approximately **131.2 KB** download.
- Total expected download: approximately **1.47 GB** (plus small metadata and reports).
- Allow at least **3 GB free disk space** for the ZIP, extracted working copy and derived artifacts; more if retaining multiple extracted copies.
- Do **not** download the two optional Zenodo simulation CSVs by default: they add approximately **4.2 GB** and do not provide independent measured validation.
- The LOPEX mirror is already represented by a previous audit result; do not redownload it unless its local source copy is absent and the run needs reproduction.

The agent must inspect available disk space before downloading, stream downloads, verify provider checksums when supplied and never commit raw datasets.

## Acquisition status (2026-12-19)

- Dryad API metadata retrieved: dataset v6 (published 2026-01-08), CC0-1.0,
  `storageSize` 1,474,946,082 bytes (~1.47 GB). The landing page lists
  `README.md` (7.40 KB) and `Tracking_plant_condition_Dryad.zip` (1.47 GB).
  The page states downloads require login; the API `/download` endpoint
  returned **HTTP 401 Unauthorized** on HEAD, ranged GET and a browser-like
  GET. `acquire_datasets.py --source all --include-dryad-archive` recorded
  `download_status: "authorization_required_http_401"` and downloaded nothing.
- Zenodo record 20118175: `SAIHANBA_canopy_ref_EWT.csv` is present
  (131,212 bytes, SHA-256 `ceea79b3…94da1`): 17 samples, 634 columns,
  canopy EWT 0.0719–0.2724 kg m⁻², coniferous/broadleaf/mixed forest.
  This is canopy-scale, **not leaf EWT**, and is contextual only.
- Intake: `inspect_datasets.py` inspected 2 files (the acquisition report and
  the Zenodo CSV); `pytest experiments/05_independent_ewt_validation/tests -q`
  → 3 passed.
- Disk: 310 GB free on `/home`; the documented ~3 GB budget is sufficient.
- To unblock: log in to Dryad, download `README.md` and
  `Tracking_plant_condition_Dryad.zip` from the dataset landing page, place
  them in `experiments/05_independent_ewt_validation/data/raw/dryad_4qrfj6qr3/`
  (keep the zip name), then rerun `inspect_datasets.py` and the intake tests.
  The Dryad description documents the archive structure: `Physiological_for_dryad`
  Excel sheets with `ewt` (g cm⁻²), `lwc`, `rwc`, `lwp`, fresh/full-turgor/dry
  weight, `area` (cm²), plant code, date and thermal timestamps;
  `Spectral_for_dryad` ASD FieldSpec4 `.asd.sco`/txt files (350–2500 nm, 1 nm,
  five scans per sample, per-date `plant_order` CSVs, rounds Sept 2018–Dec 2019);
  `Thermal_for_dryad` (not needed for leaf EWT spectroscopy). The optional
  Zenodo PROSAIL/PROSCALE CSVs (~4.2 GB) were not downloaded, and LOPEX93 was
  not redownloaded.

## Scientific processing protocol

1. Download Dryad archive and Zenodo canopy CSV; inventory archive without loading large files wholly into memory.
2. Read Dryad README and all campaign-specific plant-order tables and physiology spreadsheets.
3. Build an explicit, auditable key: campaign/date + plant code + technical scan order. Verify counts, duplicates, missing rows and one-to-many/many-to-one joins.
4. Average the five technical reflectance scans for each biological sample only when the source's ordering documentation supports the mapping. Preserve scan-level records and record excluded/ambiguous samples.
5. Use the measured `ewt` field (g cm⁻²) as the primary reference if present and finite. Independently recompute `(fresh_weight - dry_weight) / leaf_area` only as a consistency check; confirm units and area convention before comparing. Never substitute RWC, LWC or water potential for EWT.
6. Verify wavelengths, instrument splice regions, reflectance units, missing values, measurement geometry and sample dates. Use only supported spectral ranges and disclose any resampling/interpolation.
7. Fit the declared PROSPECT-D configuration to reflectance only as the primary arm. A reflectance+transmittance arm is permitted only if paired measured transmittance exists for the same samples; do not fabricate it.
8. Convolve measured hyperspectral spectra with the matching Sentinel-2 SRF (S2A first; S2B/C only if their SRF inputs are present and provenance is documented). Run the same retrieval protocol on the MSI bands and quantify information loss against the same EWT references.
9. Split by biological plant/sample and preferably campaign/species, never by individual technical scans. If sample count permits, use grouped cross-validation or leave-one-campaign-out; reserve a final holdout before tuning. If the dataset is too small or grouping makes a split impossible, report descriptive fit diagnostics rather than pretending to have independent predictive validation.
10. Report model convergence, boundary hits, residuals, uncertainty, sample exclusions and per-group results.

## Required comparisons and metrics

- PROSPECT-D leaf inversion using full measured hyperspectral reflectance.
- Same physical inversion using measured spectra convolved to Sentinel-2 MSI bands.
- Optional baseline regression only as a clearly labelled comparator, not as the physical model.
- Bias, MAE, RMSE, R², sample count, grouped split definition and confidence intervals.
- Error by species, campaign, EWT range and spectral signal quality where sample size permits.
- Difference between hyperspectral and MSI performance; do not call this difference “Sentinel-2 accuracy” because atmospheric, canopy, soil and pixel-mixing effects are absent.
- Report whether fitted Cw and measured EWT use compatible definitions and units; if not, resolve conversion before scoring.

## Acceptance criteria

- Sample-to-spectrum join is documented and independently checked; no ambiguous records silently included.
- Measured EWT units and leaf-area convention are verified.
- No technical scan leaks across train/test groups.
- Hyperspectral and MSI comparisons use identical biological samples and held-out splits.
- All metrics reconcile with per-sample predictions and exclusions.
- Report conclusions distinguish measured leaf-level evidence from canopy/satellite performance.

## Results and cancellation decision

The user cancelled this experiment on 2026-12-19 because Dryad will not enable
account downloads for approximately three weeks. The acquisition attempt
returned HTTP 401 and no Dryad archive was downloaded. The only available
external data are the Zenodo canopy-scale CSV (17 forest samples; not leaf
EWT) and intake reports. No sample-level join, PROSPECT-D inversion, MSI
convolution or validation metric was run. Intake tests pass (3/3).

This is a **cancelled experiment**, not a negative scientific result and not
a completed validation. Preserve the code, metadata and this finding as an
audit trail. Do not substitute canopy-scale Zenodo data for leaf-level EWT or
resume acquisition/execution unless the user explicitly reopens the work.

## Limitations

Dryad plants are native Western Australian vegetation, not sugarcane from Khuzestan. Leaf-level spectra do not contain canopy architecture, soil background, atmospheric effects, mixed pixels or Sentinel-2 acquisition geometry. This experiment can externally test leaf optical inversion and spectral-resolution loss, but cannot validate Experiment 04's real Sentinel-2 canopy CWC maps.
