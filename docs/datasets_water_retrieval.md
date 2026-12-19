# Dataset catalogue for water-content retrieval

Public landing pages do not guarantee that data are directly comparable. Verify variables, units, sample support, licence and file structure before pooling.

## Priority datasets

| Dataset | Publicly described contents | Appropriate use | Limitation |
|---|---|---|---|
| [Dryad 2026 — Spectral, thermal and physiological data](https://doi.org/10.5061/dryad.4qrfj6qr3) | FieldSpec4 leaf spectra (350–2500 nm), thermal imagery and physiological measurements from native Western Australian vegetation, 2018–19; 1.47 GB ZIP | Candidate leaf spectral / physiological analysis | Public description mentions water potential and RWC but does **not explicitly establish paired EWT**. Not confirmed EWT ground truth. |
| [Zenodo 2026 — EWT retrieval datasets](https://doi.org/10.5281/zenodo.20118175) | PROSAIL/PROSCALE simulations (~2.1 GB each), SAIHANBA canopy reference EWT CSV (~131 KB); record description mentions SHB measured hyperspectral data | Canopy-scale contextual analysis and synthetic benchmarking | SAIHANBA is canopy-scale, not leaf EWT. Visible file listing does not clearly identify a separate SHB measured-spectrum file. |
| [LOPEX93 / ANGERS](http://opticleaf.ipgp.fr/index.php?page=database) | LOPEX93: ~70 leaf samples from >50 species; leaf reflectance/transmittance and auxiliary data. `SPEC_AUX.DAT` links spectrum IDs with fresh/dry state, FW, DW and leaf area where measured. PROSPECT package provides LOPEX_FRESH/DRY_CAL/VAL subsets with R/T and traits including EWT/LMA. | External leaf-level PROSPECT-D spectral and EWT evaluation; hyperspectral-to-MSI information-loss tests | Not Khuzestan-specific and not canopy/Sentinel-2 field validation. Audit sample joins, units, licence and CAL/VAL overlap before use. |
| [Hajeb et al. (2023), sugarcane Sentinel-2 LSM](https://pmc.ncbi.nlm.nih.gov/articles/PMC7614048/) | 136 ESUs, eight dates in 2020, Amir Kabir / Khuzestan; LSM, LAI, LCC, LNC | Local sugarcane LSM reproduction path | LSM is not automatically EWT; data reported available on request. |
| [Copernicus Data Space](https://dataspace.copernicus.eu/) | Sentinel-2 L1C/L2A | Optical time series | Imagery is not field ground truth. |
| [ESA Sentinel-2 SRF](https://sentiwiki.copernicus.eu/web/s2-documents) | Official MSI response curves; SRF V5 covers S2A/B/C | Sensor convolution | Match platform/version to acquisition. |

## Dataset-to-question mapping

- **Leaf EWT / PROSPECT:** use paired leaf spectra and independently measured EWT with explicit units and sample identity. LOPEX93 is a suitable external leaf-level source; derive EWT from FW/DW/area only where all linked values are valid. Dryad remains a candidate, not confirmed.
- **Canopy water:** SAIHANBA may support canopy-level analysis after checking definition and footprint. Never relabel as leaf EWT.
- **Synthetic retrieval:** Zenodo simulations support controlled tests, not independent validation.
- **Local sugarcane LSM:** contact authors/data owner of Hajeb et al. (2023) for ESU coordinates, dates, FW/DW or LSM, field IDs, variety/ratoon and protocol.

## Harmonization checklist

- Keep EWT, LWC, RWC, LSM and CWC separate.
- Preserve original values and document unit conversions.
- Record species, cultivar, site, date, campaign, instrument, geometry and sample ID.
- Keep repeated spectra from one biological sample in one split.
- Match field date and footprint to satellite acquisition.
- Record reflectance scaling, platform, SRF version and atmospheric correction baseline.
- Distinguish simulated samples, measured leaf samples and satellite pixels.

A public dataset may support algorithm development without supporting a local accuracy claim. Cross-domain transfer needs held-out sites/species and ideally independent Khuzestan ground observations.


## No-local-ground-measurement policy

No local ground observations are currently available for Khuzestan sugarcane, wheat, rice or rapeseed. Treat those crops as regional application domains, not as EWT reference data. Sentinel-2 reflectance, crop labels, LAI, LSM, RWC, water potential, weather agreement and spectral-fit residuals must not be relabelled as measured leaf EWT.

Use LOPEX93 for leaf-level external evaluation only. Synthetic PROSAIL/4SAIL runs support controlled algorithm tests; hyperspectral-to-Sentinel-2 convolution supports sensor information-loss analysis. Real Khuzestan EWT/CWC maps remain exploratory until compatible independent field/canopy references are available.

See [validation strategy without local field measurements](validation_strategy_without_local_ground_truth.md) for acceptance criteria and experiment sequence.
