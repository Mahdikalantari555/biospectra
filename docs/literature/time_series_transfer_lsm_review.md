# Recent literature: temporal retrieval, transfer and local sugarcane LSM

## 1. Temporal crop-trait retrieval

### Yin et al. (2025) — Archetypal crop trait dynamics for enhanced retrieval of biophysical parameters from Sentinel-2 MSI

[Publisher open-access article](https://doi.org/10.1016/j.rse.2024.114510)

The method uses Sentinel-2 maize observations, a PROSAIL-based inverse operator, LAI double-logistic phenological synchronization and low-rank crop-trait archetypes. The archetypes are then applied to other cereal crops with a weighted nearest-neighbour ensemble and validated against field observations near Munich. The paper reports correlations above 0.8 for LAI and brown pigment, around 0.9 for Cab and canopy water content, and identifies early/late-season water retrieval as more difficult due to canopy structure and understory effects.

**Implication:** time-series constraints can reduce the effective dimensionality of a multi-parameter retrieval problem. A BioSpectra experiment should compare independent-date retrieval, post-retrieval smoothing and trajectory/archetype priors. This is precedent, not proof that the same archetypes transfer to sugarcane.

## 2. Physics-constrained Sentinel-2 inversion

### Zérah, Valero & Inglada (2024)

[Remote Sensing of Environment, 312, 114309](https://doi.org/10.1016/j.rse.2024.114309) · [Open manuscript](https://hal.science/hal-04345612/document)

This study embeds PROSAIL inversion in a probabilistic variational-autoencoder framework and exploits unlabeled Sentinel-2 observations. It reports evaluation against LAI and canopy chlorophyll measurements from four campaigns at three European sites. It is an important comparator for self-supervised and physics-constrained inversion, but it does not establish leaf EWT performance and is not required for the initial CPU-light implementation.

## 3. Local sugarcane LSM and validation opportunity

### Hajeb et al. (2023)

[Open article](https://pmc.ncbi.nlm.nih.gov/articles/PMC7614048/) · [DOI](https://doi.org/10.1016/j.jag.2022.103168)

The Amir Kabir, Khuzestan campaign reports 136 ESUs, eight dates between 15 May and 23 August 2020, five varieties and seven ratoons, sampled concurrently with Sentinel-2A. The paper measures LSM, LAI, leaf chlorophyll and leaf nitrogen. LSM is calculated from fresh and oven-dry sheath mass on a wet basis. The reported simultaneous BRANN LSM RMSE is 2.36 percentage points (% wb); the data availability statement says data are available on request.

**Implication:** this is the most directly relevant local validation route if the underlying ESU table, dates and coordinates can be obtained. Do not treat its LSM as EWT or use the published random-split metric as a directly comparable independent-farm benchmark.

## 4. Public EWT data for transfer experiments

- [Ruscalleda-Alvarez (2026), Dryad](https://doi.org/10.5061/dryad.4qrfj6qr3): FieldSpec4 spectra from 350–2500 nm paired with leaf EWT (g cm⁻²), LWC, RWC and water potential for native Western Australian species (2018–2019). Suitable for leaf-level PROSPECT and leave-species/campaign-out tests; not sugarcane canopy data.
- [Li et al. (2026), Zenodo](https://doi.org/10.5281/zenodo.20118175): PROSAIL/PROSCALE simulations and SHB hyperspectral field measurements, plus a separate canopy-reference EWT CSV. Inspect units and sample support before use; files are large and the dataset should not be described as globally representative based on metadata alone.
- [LOPEX / ANGERS](http://opticleaf.ipgp.fr/index.php?page=database): leaf reflectance/transmittance and EWT/LMA observations for PROSPECT studies.

## 5. What transfer should mean in BioSpectra

A defensible transfer evaluation holds out complete species, sites or campaigns. It should report zero-shot performance, performance after limited local adaptation, and uncertainty coverage. Spectral response convolution is necessary but not sufficient: leaf-to-canopy transfer also requires a canopy model and nuisance parameters such as LAI, leaf angle and soil background.

The recommended practical hierarchy is: local LSM replication if data are obtainable; otherwise public leaf EWT/PROSPECT experiments; then Sentinel-2 band aggregation; then PROSAIL canopy simulations; and only then temporal and cross-domain adaptation.
