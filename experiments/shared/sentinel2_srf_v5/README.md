# Sentinel-2 official SRF v5 (shared by experiments)

Official ESA Sentinel-2 MSI spectral response functions, archived here so
Experiments 01–03 use traceable curves instead of the pre-existing
pyspectral-mirrored CSVs.

## Source files (verbatim, in `source/`)

| File | SHA-256 | Provenance |
|------|---------|------------|
| `sentinel-2-spectral-response-functions-v5.xlsx` | `42be3ebd…cdc9e2` | ESA `[S2-SRF]` COPE-GSEG-EOPG-TN-15-0007, version **5.0**, workbook date 2026-08-04; average (`AV`) responses for S2A/S2B/S2C on 300–2600 nm (1 nm) |
| `sentinel-2-spectral-response-functions-per-detector-v1.zip` | `b34bc26d…bb043` | OPT-MPC per-detector ISRF V001 (file version 001, creation 2026-08-04); 12 detectors + `AV` per band, 400–2400 nm; contains S2A/S2B/S2C XML |

Full hashes and band-support checks are in `metadata.json`.

## Generated files

| File | Contents |
|------|----------|
| `srf_v5_s2{a,b,c}_msi.csv` | 10 experiment bands (B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12), long format `band,wavelength_nm,response`, 400–2400 nm grid |
| `isrf_per_detector_s2{a,b,c}_v1.npz` | `wavelength_nm`, `<band>_detectors` (12 × 2001), `<band>_avg` (2001), float32 |
| `metadata.json` | source hashes, processing grid, output hashes, xlsx-vs-xml validation |

Rebuild with the standard library only:

```bash
/home/mahdi/micromamba/envs/geo/bin/python -X utf8 build_srf_v5.py
```

## Validation against the pre-existing experiment CSVs

`validate_existing_srf.py` compares the pre-existing
`experiments/01_parameter_identifiability/data/srf_s2{a,b,c}_msi.csv`
(pyspectral RSR mirror) with the official V5 curves (area-normalised on the
common 1 nm grid; details in `validation_vs_existing.json`):

- structural checks pass for all three satellites (10 bands, monotonic
  wavelengths, response in [0, 1], non-zero integral, SHA-256 matches
  `.meta.json`);
- maximum normalised shape difference **0.00046 (S2A), 0.00076 (S2B),
  0.00088 (S2C)** — all in the red-edge B5/B6 region;
- maximum centroid difference **0.048 nm (S2A), 0.028 nm (S2B), 0.039 nm
  (S2C)**;
- the support windows of the existing files cover the official band supports
  (the old files simply stop at 2306–2323 nm, after every band has ended);
- a representative PROSAIL spectrum convolved with old vs V5 SRFs differs by
  at most **8.9e-5 in reflectance** (S2C B8).

Conclusion: the existing CSVs are numerically valid and effectively identical
to official V5 for the 10 experiment bands; the deliberate change is
provenance (official ESA files tracked in the repo, with per-detector curves
for the uncertainty analysis in Experiment 03).

## Use in experiments

Point the experiment CLI at these files, e.g.:

```bash
--srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv
```

Do not mix satellites; B2–B8/B8A keep their native band definitions and the
per-detector spread is available for the SRF-uncertainty component of
Experiment 03.
