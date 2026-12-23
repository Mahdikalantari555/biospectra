# External research data

Local, unprocessed research datasets collected for BioSpectra. They were moved from
`/home/mahdi/Desktop/data/` into this repository's `data/` directory on 2026-12-23,
and all ZIP/RAR archives were extracted in place to make the files ready for
downstream processing. **Nothing has been cleaned, filtered, joined or analysed yet.**

The bulk data is intentionally **untracked** (see root `.gitignore`); only this
description is committed. Some source archives are kept alongside their extracted
directories for provenance; none of the archives have been deleted.

## Layout and inventory

Total ≈ 470 MB after extraction (≈ 130 MB as compressed archives).

| Path | Contents | Source / status |
|---|---|---|
| `catboostsugarcane_yield_prediction_regularized.csv` | 308 KB tabular sugarcane dataset: 1,500 rows × 17 cols (leaf traits, soil, climate, irrigation, yield / predicted yield) | Unzipped already; single CSV |
| `SUGARCANE-SP-23-25/` (+ `SUGARCANE-SP-23-25.zip`) | 22 `BL_*` sample folders from São Paulo, 2023–25; each has ESRI shapefile (`samples_*.shp/.dbf/.prj/.shx/.cpg`) plus QGIS `.qmd` metadata | Extracted; `__MACOSX`/`.DS_Store` excluded |
| `githuball/` (+ `githuball.zip`) | Crop/leaf spectral signatures, 7 CSVs named by instrument (`2200.csv`, `F750.csv`, `nirscan_nano.csv`, `R1_1700.csv`, `R2_1700.csv`, `R3_1700.csv`, `Scio.csv`) | Extracted |
| `zenodo_24381238/` (+ `zenodo_dataset.zip`) | Zenodo 24381238 — UAV multispectral indices and topsoil moisture in commercial sugarcane (Iracemápolis, SP, 2026). Contains `README.md`, `data/` (point×campaign, soil, weather CSVs) and `scripts/` (4 Python analysis scripts) | Extracted |
| `ecofi_cirad/` (+ `doi-10.18167-dvn1-1gcl8f.zip`) | EcoFi sugarcane database (CIRAD, DOI 10.18167/dvn1/1gcl8f): 24 tab-delimited tables (sites, trials, plots, varieties, soil, plant/soil observations, weather, irrigation, rainfall) | Extracted |
| `Ameriflux/` | Eddy-covariance / flux-tower datasets; see below | Archives kept, all extracted |
| `CROPSPECK/` | CROPSPECPK crop spectral library (Raza et al., BMC Plant Biology 2026, 26:561; 300–1100 nm). Paper PDF, growth-stage docx, raw and smoothed RAR archives, and extracted `Crops_reflectance_curves_raw/` (23 JPGs), `Crops_reflectance_curves_spline/` (23 JPGs, contents of the "smoothed" RAR) | RARs extracted with `unar` |
| `sentinel2_srf/` | Sentinel-2 v5 spectral response functions (separate dataset with its own tracked README/ignore) | Pre-existing, unchanged |

### `Ameriflux/`

| Path | Contents |
|---|---|
| `AMF_US-SuM_BASE-BADM_2-5/` (+ `.zip`) | US-SuM Maui Sugarcane Middle — half-hourly BASE CSV + BIF xlsx |
| `AMF_US-SuS_BASE-BADM_2-5/` (+ `.zip`) | US-SuS Maui Sugarcane Lee/Sheltered — half-hourly BASE CSV + BIF xlsx |
| `AMF_US-SuW_BASE-BADM_2-5/` (+ `.zip`) | US-SuW Maui Sugarcane Windy — half-hourly BASE CSV + BIF xlsx |
| `AMF_CR-Fsc_FLUXNET_2015-2018_v1.3_r1/` (+ `.zip`) | FLUXNET/ONEFlux site CR-Fsc (Costa Rica, 2015–2018): FLUXMET and ERA5 (1981–2024) at HH/DD/WW/MM/YY + BIFVARINFO + README + license |
| `maui_25126868/` (+ `25126868.zip`) | Nested bundle of the three Maui BASE files: extracted into `SuS/`, `SuW/`, `SuM/` (each wraps the corresponding site archive and metadata) |
| `AMF_AA-Flx_BIF_CCBY4_20261204.xlsx`, `AMF_AA-Net_BIF_CCBY4_20261204.xlsx` | AmeriFlux network BIF metadata (Argentina sites / network) |

## SHA-256 of source files

```
09a0472d0783e99196cdb1c0b669c34cbe836a8292d6016ae0dc789d8a6de143  doi-10.18167-dvn1-1gcl8f.zip
5e91f43e07fcba1fcaab77fb3152135fcd378c82f64958cf03c7cff54344172e  githuball.zip
cec12e263478925f9c9cc0005b348b28a937791de87ed4d00654545b2fca44d9  SUGARCANE-SP-23-25.zip
f14fb5056ab02a1474fa208e0e67ccaa457e96b20bb587694a4010cd58fc34fe  zenodo_dataset.zip
e29f88c12fc95dcc72542dbb2ff2d3ce3adbbf699af2272f005a257e4c844f2b  catboostsugarcane_yield_prediction_regularized.csv
cb5475f37d38f879c3867740b4c669add1c3a0c222f01df3b10b2dd122e714db  Ameriflux/25126868.zip
126604a4223d52e44843cbf93d5a6db5778caad603c67caf786d70e046c4d069  Ameriflux/AMF_CR-Fsc_FLUXNET_2015-2018_v1.3_r1.zip
a78ef01a790b71098312b384d0dbcd8a1a5a9ca4458279edd161a49db3768744  Ameriflux/AMF_US-SuM_BASE-BADM_2-5.zip
3039567eea2abccd65bc6800ebc0319b64ddd096b632035d3c258becf934e526  Ameriflux/AMF_US-SuS_BASE-BADM_2-5.zip
37b4a2c6e89052b5af9afa9d836fe2b0927eee10a77a7c3c98e0eabcbc16c72b  Ameriflux/AMF_US-SuW_BASE-BADM_2-5.zip
5597eda3087173f251899d5f3916e1ed3aa2c9289464244e7c1b0743f47160a7  Ameriflux/AMF_AA-Flx_BIF_CCBY4_20261204.xlsx
fe80906e799f2061251b6b584045cb9b2e0bff20aed0a356469e9ec4d864807f  Ameriflux/AMF_AA-Net_BIF_CCBY4_20261204.xlsx
788d812f32d7f3907541cff1ba667611294afcb50043d36dd39e232a8305158c  CROPSPECK/Crops_reflectance_curves_raw.rar
093d6f5bb31aaf8684fb461391cd4085b596b9d4d6cfc388d74cf9146fedb4e9  CROPSPECK/Crops_reflectance_curves_smoothed.rar
46430991392ccb6f2a7a02020fac597428ba4b18552ef0b36ac58d281f90cc5e  CROPSPECK/s12870-026-08387-z.pdf
4e5fbdda125cacffd14d8533b6ff774d9e11cd724d55709fb22420774057d688  CROPSPECK/Data Collection Months.docx
```

## Notes for later processing

- This is an uncurated staging area. Before scientific use, verify each dataset's
  licence, citation/DOI, units and spatial/temporal support.
- Do not treat the different sources as interchangeable reference observations.
  They cover different sensors, organs, scales and geographies (leaf spectra,
  sample locations, field trials, eddy covariance, UAV indices).
- `data/sentinel2_srf/` is unrelated to the datasets above and has its own
  `README.md` / `.gitignore`.
- The dataset directories remain ignored by Git until a specific analysis needs
  them committed. If committing derived artefacts later, exclude bulky raw files.
