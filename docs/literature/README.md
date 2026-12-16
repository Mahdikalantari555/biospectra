# CWC / PROSAIL Literature Research

Scope: optical remote-sensing retrieval of leaf equivalent water thickness (EWT / PROSPECT Cw), canopy water content (CWC), and leaf chlorophyll content (Cab), emphasizing physically constrained, computationally light inversion.

## Research decision

The first implementation should not be a deep neural network, Transformer, or large learned emulator. Recommended progression:

1. PROSAIL forward simulation and Sentinel-2 spectral-response convolution.
2. Sensitivity and identifiability analysis for Cw, Cab and nuisance parameters (especially LAI, Cm, N, leaf angle and soil background).
3. Deterministic baseline: constrained LUT inversion and/or bounded nonlinear least squares.
4. Lightweight improvements tested one at a time: parameter-range priors, correlated priors, robust spectral cost functions, multi-best-solution aggregation, band selection and variational/MAP regularization.
5. Only if justified, compare a small statistical learner as a secondary benchmark.

No field measurements are assumed to be available. Synthetic recovery is a diagnostic of identifiability under the selected forward model, not field validation.

## Current thesis alignment

The active thesis direction includes two distinct targets: local sugarcane leaf sheath moisture (LSM) and leaf equivalent water thickness (EWT/Cw). See ../research_plan_water_retrieval.md, ../prosail_guide.md and ../datasets_water_retrieval.md. The 2020 LSM field dataset in Hajeb et al. (2023) is available on request; LSM is not EWT validation. Temporal crop-trait archetypes are covered by Yin et al. (2025), and physics-constrained Sentinel-2 inversion by Zérah et al. (2024).

## Literature package

- Research synthesis: research_synthesis.md
- Method comparison matrix: method_matrix.csv
- Full-text access catalogue: full_text_catalog.md
- Physics-guided deep-learning / data-assimilation comparators: physics_guided_method_addendum.md
- BibTeX references: references.bib\n- Recent temporal, transfer and local LSM review: time_series_transfer_lsm_review.md

An interactive SciSpace table was also generated during this research session with extracted comparison columns.

## Terminology and scope

- Cw / EWT is a leaf-level quantity. CWC / CCWC is a canopy or ground-area quantity and is not interchangeable with EWT.
- A common approximation is CWC proportional to Cw multiplied by LAI. The numerical conversion depends on the Cw convention used by the selected PROSAIL implementation.
- Some PROSPECT implementations express Cw in cm of equivalent water thickness; others document mass-per-area units such as g cm-2. Verify the selected implementation's API and unit tests before interpreting outputs.
- Sentinel-2 does not sample the 970 nm liquid-water absorption feature directly. Its water retrieval relies on broader SWIR / NIR / red-edge response patterns and is therefore more vulnerable to parameter confounding than hyperspectral retrieval.
- The initial study is optical-only. Thermal variables, ET, LST and CWSI are out of scope.

## Full-text handling status

The catalogue links to publisher-hosted or institutional full text where verified. Some sources are open access; several IEEE / Elsevier records remain paywalled or have only an author-hosted copy. The current execution environment can inspect web-hosted PDFs and article text but cannot retrieve external binary PDF files into the repository. Therefore PDF binaries have not been vendored in this commit. No copyrighted paywalled full text has been copied. Add legally redistributable PDFs under docs/literature/papers/ only after confirming the applicable licence or author-accepted-manuscript terms.

## Evidence standard

Reported metrics are attributed to individual studies and should not be compared directly across crops, sensors, scales, units, validation designs or parameter definitions. The matrix distinguishes physical inversion, statistical regularization and learned retrieval.
