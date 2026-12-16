# Dataset catalogue for water-content retrieval

Public landing pages do not guarantee that data are directly comparable. Verify licence, variables, units, sample support and file structure before pooling.

## Priority datasets

| Dataset | Contents | Use | Limitation |
|---|---|---|---|
| [Dryad 2026 — Spectral, thermal and physiological data](https://doi.org/10.5061/dryad.4qrfj6qr3) | FieldSpec4 spectra 350–2500 nm and leaf EWT (g cm⁻²), LWC, RWC, water potential; native Western Australian species, 2018–19; 1.47 GB | Leaf-level PROSPECT calibration and cross-species tests | Not sugarcane; leaf scale, not canopy/Sentinel-2 |
| [Zenodo 2026 — Leaf-level EWT retrieval datasets](https://doi.org/10.5281/zenodo.20118175) | PROSAIL/PROSCALE simulation files (~2.1 GB each), SHB measured hyperspectral data and SAIHANBA canopy reference EWT CSV | Benchmark EWT retrieval; inspect file-level reference definitions first | Large; metadata does not establish global representativeness; do not confuse canopy and leaf reference |
| [LOPEX / ANGERS database](http://opticleaf.ipgp.fr/index.php?page=database) | Leaf reflectance/transmittance, 400–2500 nm, EWT and leaf mass per area | PROSPECT calibration/validation | Hyperspectral leaf scale, not crop canopy |
| [Hajeb et al. (2023), sugarcane Sentinel-2 LSM](https://pmc.ncbi.nlm.nih.gov/articles/PMC7614048/) | 136 ESUs, eight dates in 2020, Amir Kabir / Khuzestan; LSM, LAI, LCC, LNC | Most relevant local LSM reproduction path | Data available on request; no public point-level download identified |
| [Copernicus Data Space](https://dataspace.copernicus.eu/) | Sentinel-2 L1C/L2A satellite products | Main optical time series | Satellite imagery is not field ground truth |
| [ESA Sentinel-2 SRF / SentiWiki](https://sentiwiki.copernicus.eu/web/s2-documents) | Official MSI response curves; SRF V5.0 covers S2A/B/C | Required to convolve PROSAIL spectra to actual bands | Select platform/version consistent with acquisition and product baseline |

## Additional sources

- [TRY Plant Trait Database](https://www.try-db.org/): trait distributions and prior ranges; not a substitute for paired spectra and EWT labels.
- [NEON data portal](https://www.neonscience.org/data): possible supplementary vegetation/structure traits; verify target and paired spectral availability per product.
- [PROSAIL Python implementation](https://github.com/jgomezdans/prosail): simulation software, not observed ground truth.

## Match datasets to the question

- **Leaf EWT / PROSPECT:** begin with Dryad 2026 and LOPEX/ANGERS. Hold out entire species/campaigns for transfer tests. Confirm units and leaf-area conventions before pooling.
- **Canopy water / PROSAIL:** use Zenodo simulations for controlled benchmarking, then create crop-informed simulations. Use independent canopy ground observations for field validation.
- **Local sugarcane LSM:** contact authors/data owner of Hajeb et al. (2023). Request ESU coordinates, dates, FW/DW or LSM, field IDs, variety/ratoon and protocol.

## Harmonization checklist

- Keep EWT, LWC, RWC, LSM and CWC as separate variables.
- Preserve original values and document every unit conversion.
- Record species, cultivar, site, date, campaign, instrument, geometry and sample ID.
- Do not split replicate spectra from one leaf/plant across train and test.
- Match field date and footprint to satellite acquisitions.
- Record reflectance scaling, platform, SRF version and atmospheric correction baseline.
- Distinguish simulated samples, measured leaf samples and satellite pixels.

A public dataset may support algorithm development without supporting a local accuracy claim. Cross-domain transfer needs held-out sites/species and ideally independent Khuzestan ground observations.
