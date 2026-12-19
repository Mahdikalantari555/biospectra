# Experiment 06 — Scientific finding

**Status:** Core implementation committed; CI verification queued; local `micromamba geo` tests and PROSAIL execution pending.  
**Evidence class:** planned synthetic PROSAIL/MSI experiments; no results exist yet.  
**Primary target:** green-canopy CWC (kg m-2 ground).  
**Primary sensor:** Sentinel-2 MSI.  
**Method:** physics-informed feature analysis + constrained symbolic regression.  
**Protocol:** [Research program](../../docs/water_content_index_research_program.md).

## Research question

Can a compact, interpretable Sentinel-2 MSI index predict or track PROSAIL-derived green-canopy CWC more selectively and robustly than established vegetation-water indices, after accounting for LAI, leaf biochemical/structural properties, soil background, geometry and sensor response?

## Hypotheses

1. NIR–SWIR features contain information about CWC beyond greenness-only indices.
2. Established water indices are confounded by canopy amount and nuisance variables; structure-aware compensation may improve selectivity.
3. Constrained symbolic regression can discover compact expressions that generalize to independent synthetic parameter designs.
4. Any apparent improvement must survive noise, SRF/platform, soil, geometry, structure and out-of-domain tests.
5. The optimal expression may differ for EWT, CWC and normalized relative Cw/CWC.
6. Landsat 8/9 may improve temporal sampling but may not improve spectral specificity or transfer.

## Target definitions and invariants

Primary target:

\[
CWC_{green}=EWT_{leaf}\times LAI_{green}
\]

Under the conventional PROSAIL Cw-in-cm and one-sided LAI convention:

\[
CWC_{green}[kg\,m^{-2}]=10\times Cw[cm]\times LAI
\]

This conversion is **pending independent verification** against the exact pinned PROSAIL implementation and current repository code. No labels may be generated until the unit audit passes.

Secondary targets:
- leaf EWT / PROSAIL Cw, kept in its native verified unit;
- normalized relative Cw or CWC, with normalization range and reference population explicitly recorded.

True physiological RWC is excluded unless fresh, dry and turgid mass measurements (or an equivalent defensible reference) become available. Standard PROSAIL Cw is not physiological RWC. Current green-leaf CWC excludes stem and sheath water.

## Experimental design

### 06A — target, unit and SRF audit

- Verify PROSAIL version, Cw units, LAI convention and CWC conversion.
- Verify official Sentinel-2 MSI SRF provenance and wavelength integration.
- Unit-test all baseline formulas and sign conventions.
- Verify parameter ranges, valid reflectance domain and deterministic sampling.

**Gate:** no training or symbolic discovery before all critical invariants pass.

### 06B — baseline benchmark

Compare NDMI/NDII, clearly defined NDWI variants, MSI, GVMI, NMDI, NDVI and selected red-edge controls. Quantify target association and nuisance sensitivity by CWC and LAI strata. Distinguish duplicate formulas under different index names.

### 06C — sensitivity and feature screening

Estimate normalized sensitivity to Cw/CWC and nuisance parameters (LAI, Cab, Car, Cm, N, leaf-angle, soil and geometry). Use paired perturbations and conditional/ablation tests. Freeze a compact feature grammar before symbolic search.

### 06D — symbolic discovery

Search three candidate families:
1. direct spectral index;
2. structure-compensated water index;
3. context-conditioned residual index.

Use protected division, limited operators, complexity regularization and repeated seeds. Retain the Pareto frontier between accuracy and expression complexity. Fit all preprocessing and coefficients on training data only.

### 06E — robustness and falsification

Test reflectance noise, SRF/platform perturbation, soil mismatch, geometry mismatch, leaf-structure/Cab mismatch, altered LAI–Cw correlation, sparse canopy, missing/contaminated bands and out-of-domain target ranges. Report all failures and boundary cases.

### 06F — target comparison

Evaluate EWT, CWC and normalized relative Cw/CWC separately. Do not pool target units or call a normalized synthetic target RWC.

### 06G — Landsat extension

Only after Sentinel-2 discovery is stable, add official Landsat 8/9 OLI SRFs, sensor-specific feature mapping, harmonization checks and sensor-held-out transfer tests.

### 06H — real-scene plausibility

Apply a frozen candidate to screened Sentinel-2 time series. Use grouped farm/year splits, phenology/canopy context and negative controls (bare soil, non-crop, post-harvest and cloud/shadow edges). This is a plausibility/transfer assessment without field truth, not absolute CWC validation.

## Data splits

- Independent discovery, model-selection validation and locked final test designs.
- Split by latent parameter draws/design seeds, never by random noisy spectra.
- No repeated/noisy version of a latent spectrum may appear in multiple splits.
- All scaling, feature selection, symbolic search and coefficient fitting use training data only.
- Real imagery: grouped farm and year splits; no random neighboring-pixel leakage.

## Metrics

- CWC/EWT: bias, MAE, RMSE, R2 and normalized RMSE (with denominator stated).
- Secondary: Pearson/Spearman correlation, stratified metrics and bootstrap intervals.
- Physical selectivity: normalized sensitivity to target vs nuisance parameters.
- Robustness: paired metric differences, sign stability, out-of-domain degradation, failure/boundary rates.
- Expression: complexity, denominator stability, coefficient/expression stability across seeds.
- Resource use: wall time, peak memory, sample count, software versions and seed.

No single composite score will be used until its scaling and weighting are justified.

## Acceptance criteria

A candidate may be retained as a promising index within the tested synthetic domain only if:
1. target/unit/SRF and baseline audits pass;
2. it improves on the strongest baseline on a locked independent synthetic test by a predeclared practically meaningful margin;
3. paired uncertainty supports the improvement;
4. the gain persists across key nuisance strata and mismatch arms;
5. the gain is not merely a proxy for LAI or another nuisance variable;
6. expression and coefficients are stable across discovery seeds;
7. the expression is numerically stable, compact and interpretable;
8. all failed fits, exclusions and domain limits are reported.

If no candidate passes, the correct finding is that no new index was supported by this design; retain the strongest established baseline. Do not lower criteria after seeing test results.

## Reproducibility and environment

- Mandatory environment: `micromamba geo`.
- CPU-first; no GPU or large neural network.
- Small pilot and profiling before scaling.
- Deterministic seeds and immutable output directories.
- Raw data and bulk generated arrays stay outside Git.
- Exact commands, versions, hardware, runtime and memory must be recorded after implementation/execution.

## Implementation record

Implemented in `src/experiment.py`:
- 06A SRF structural audit with SHA-256; reuses shared PROSAIL forward model and CWC conversion.
- 06B established water indices and training-only affine baseline calibration reused on validation/locked test.
- 06C nuisance-conditioned partial correlations and paired local finite-difference reflectance sensitivities.
- 06D sparse symbolic-basis regression over an explicit feature grammar; only converged Lasso fits are eligible, validation selects alpha, and an accuracy-complexity Pareto frontier is reported. This is not unrestricted genetic programming. A paired bootstrap compares the frozen candidate with the baseline selected on validation.
- 06E frozen-model perturbations for reflectance noise, geometry, soil, leaf structure, Cw–LAI rank-correlation shift and available official S2B/S2C SRF curves.
- 06F separate EWT, CWC and relative-CWC target comparisons, each with a saved target-specific equation and held-out metrics. The relative-CWC reference is fitted on training only and reused on held-out splits.
- 06H windowed single-scene GeoTIFF application of a frozen candidate.

Added `tests/test_experiment.py` with unit tests for formulas, units, split leakage, feature grammar, partial correlation, symbolic fitting and one real PROSAIL/SRF forward call. Added `pyproject.toml`, output ignore rules and a GitHub Actions test step.

**Not implemented:** Landsat 8/9 OLI SRF ingestion and sensor-held-out transfer (06G); full real-scene time-series/farm-year holdouts, event association and negative-control reporting (06H follow-up).

## Execution record

**Pending.** No local `geo` test run or PROSAIL experiment run is claimed. GitHub Actions verification is queued; its result must be recorded separately.

## Results

No results yet.

## Limitations

Synthetic performance measures recovery within a selected forward-model domain. It does not prove that the discovered expression represents plant water independently of PROSAIL assumptions. Real Sentinel-2 imagery without compatible ground observations can support plausibility and temporal consistency only. Neither physiological RWC nor total sugarcane plant water is established by this experiment.
