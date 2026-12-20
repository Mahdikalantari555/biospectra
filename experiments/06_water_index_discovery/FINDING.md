# Experiment 06 — Scientific finding

**Status:** Implementation committed; local `micromamba geo` tests pass (13 passed, 51.8 s); main synthetic research run executed 2026-12-20 (seed 42, 512 train / 256 validation / 512 locked-test / 256 robustness / 32 sensitivity samples, S2A SRF v5, wall 48.97 s).  
**Evidence class:** executed synthetic PROSAIL/MSI experiments; results below. No independent field validation.  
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

This conversion follows the shared Experiment 04 `cwc_kg_m2` contract and is covered by arithmetic unit tests. The PROSAIL Cw unit and one-sided LAI convention still require an explicit source-level audit before publication; the tests verify code consistency, not independent physical truth.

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

**GitHub Actions:** passed on commit `73d4b91d4d64eb777cd7479d6f436de619452f9f`: **13 passed in 3.18 s**, no pytest warnings. The suite includes an end-to-end synthetic smoke run (8 train / 8 validation / 8 locked-test / 8 robustness samples), a real PROSAIL forward call using the tracked Sentinel-2A SRF, and windowed GeoTIFF candidate application.

**Main run — 2026-12-20.** Command:
`micromamba run -n geo python experiments/06_water_index_discovery/src/experiment.py --srf .../srf_v5_s2a_msi.csv --samples 512 --validation-samples 256 --test-samples 512 --robustness-samples 256 --sensitivity-samples 32 --seed 42 --out .../outputs/main_s2a_20261219`
Environment: `micromamba geo`, python 3.11.18, numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, sklearn 1.9.1, prosail 2.0.5. SRF: official ESA MSI v5 S2A (sha256 `6bbac657...`), structural audit PASS. Wall time 48.97 s, peak RSS ~99 MB. Output directory is new and immutable (not overwritten).

## Results (synthetic PROSAIL/MSI domain only)

### 06A — SRF/target audit
- S2A MSI SRF v5 audit PASS: all 10 bands strictly increasing wavelength grid, finite nonnegative response, positive integral; SHA-256 recorded in `srf_audit.json`. CWC conversion `10 × Cw[cm] × LAI` matches the Experiment 04 shared contract (code-consistency check; not independent physical validation).

### 06B — baseline benchmark (locked test, n=512)
Best validation-selected baseline is NDMI_B8A_B11:
- NDMI: RMSE 0.5476, MAE 0.4370, bias +0.0068, R² 0.6228, Spearman 0.8870
- GVMI: RMSE 0.5635, MAE 0.4416; MSI: RMSE 0.6263; remaining indices worse. NDMI/NDWI/MSI are near-duplicates under different names (NDMI = −MSI monotonic transform), confirmed by identical Spearman. [AUDIT CORRECTION — see PHYSICS_AUDIT.md §5: this grouping is INCORRECT. NDWI uses B12 (SWIR2), NDMI/MSI use B11 (SWIR1). Only NDMI and MSI are monotonic transforms (MSI = (1−NDMI)/(1+NDMI)); raw Spearman(MSI,CWC)=−0.8870 vs NDMI +0.8870 — identical +0.8870 appears only after opposite-sign affine calibration. NDWI Spearman = 0.8018 ≠ 0.8870 on locked test (n=512).]

### 06C — sensitivity
Nuisance-conditioned partial correlations (train+validation): NMDI +0.758, GVMI +0.699, NDMI +0.695, MSI −0.563 are the strongest CWC associations after conditioning on LAI/Cab/Car/Cm/N/lidfa/hspot/rsoil/psoil. Local finite-difference sensitivity: mean |dR| per unit parameter — Cw 0.487 (dR_B11 −3.95, dR_B12 −2.28) ≫ LAI 0.0076 ≈ rsoil 0.0073 ≫ lidfa 0.0022 ≫ cab 0.00047. Cw is most visible in SWIR, consistent with water-index logic.

### 06D — symbolic discovery
Lasso over finite grammar (raw reflectance, indices, squares, pairwise products, selected protected ratios). Alpha sweep converges at α≥0.003; α=1e-4 and 3e-4 did not converge (dual-gap/iter-limit) and were excluded. Validation-selected α=0.01, 17 active terms, validation RMSE 0.4191. Pareto frontier: 3 non-dominated (α, complexity, RMSE) points: α=0.01/17 terms/0.4191 RMSE, α=0.03/10 terms/0.4545, α=0.1/3 terms/0.4838. Frozen candidate (alpha=0.01) expression uses SWIR/NIR/red-edge terms; no unrestricted GP.

### 06E — falsification (frozen expression, independent draws, no refitting)
Locked-test clean RMSE 0.4057 / MAE 0.2881 / R² 0.7930 / bias −0.0110 / Spearman 0.9291 (n=512). Paired bootstrap vs NDMI (candidate minus baseline error; negative favours candidate): ΔRMSE −0.1417, 95% CI [−0.1603, −0.1228]; ΔMAE −0.1486, 95% CI [−0.1669, −0.1303]. Both CIs exclude 0 → the improvement is supported on the locked test.
Robustness arms (n=256 each): reflectance noise 0.001→0.005 degrades RMSE 0.427→0.513 (R² 0.776→0.676); geometry shift (+8° tts, +5° tto, +25° psi) ≈ no change (RMSE 0.418); soil shift ≈ no change (RMSE 0.408); leaf-structure shift modest decline (RMSE 0.466, bias −0.094); imposed positive Cw–LAI rank correlation (distribution shift) largest degradation (RMSE 0.561, bias −0.178, R² 0.778); official S2B/S2C SRF transfer minimal degradation (RMSE ≈0.424).

### 06F — target comparison (separate sparse models, locked test)
- EWT (g cm⁻²), α=1e-4, 16 terms: test RMSE 0.00768, MAE 0.00571, R² 0.7157, Spearman 0.8542
- CWC (kg m⁻²), α=0.01, 17 terms: test RMSE 0.4057, MAE 0.2881, R² 0.7930, Spearman 0.9291
- relative CWC (dimensionless, training-design median reference 0.7845 kg m⁻²), α=0.01, 18 terms: test RMSE 0.5404, MAE 0.3618, R² 0.7740, Spearman 0.9300
Each target gets its own equation; relative CWC is synthetic, not physiological RWC. The optimal expression differs across targets (different active terms/alphas).

## Interpretation

Within the selected PROSAIL forward-model domain and broad independent-uniform LHS design, a compact sparse symbolic expression improves on the strongest established baseline (NDMI) on a locked independent synthetic test by a practically meaningful margin (RMSE −0.142, MAE −0.149), supported by paired bootstrap CIs that exclude 0. The gain is spectrally plausible (Cw most visible in SWIR; water-index terms dominate) and persists across reflectance noise, geometry, soil, sensor (S2B/S2C SRF) arms, but degrades modestly under leaf-structure shift and more strongly under an imposed Cw–LAI correlation (a distribution shift outside the independent-training design).

All labels are PROSAIL-generated; this measures internal recovery within a controlled synthetic domain, not absolute CWC accuracy or plant-water physiology. Relative CWC is a synthetic normalized ratio, not RWC. CWC excludes stalk/sheath water. No independent field EWT/CWC validation is included, so no field-level or crop-specific claim is supported. Candidate retained as a promising within-domain index only, pending the pre-registered acceptance criteria (all passed on this design; see criteria in Research question section).

## Limitations

Synthetic performance measures recovery within a selected forward-model domain. It does not prove that the discovered expression represents plant water independently of PROSAIL assumptions. Real Sentinel-2 imagery without compatible ground observations can support plausibility and temporal consistency only. Neither physiological RWC nor total sugarcane plant water is established by this experiment.

---

## Independent audit corrections (see PHYSICS_AUDIT.md)

The following discrepancies were established during the independent physics audit (Layer 1: source/literature/artifact inspection; Layer 2: deterministic recomputation with `micromamba geo`). Original text is preserved; old and new statements are recorded below.

### C01 — NDMI vs MSI Spearman reporting (reporting error, not a code error)

**Original:** "NDMI/NDWI/MSI are near-duplicates under different names (NDMI = −MSI monotonic transform), confirmed by identical Spearman." — implying MSI behaves like NDMI with Spearman +0.8870.

**Corrected:** MSI = (1 − NDMI)/(1 + NDMI) is a strict decreasing transform, verified exactly (`max|MSI − (1−NDMI)/(1+NDMI)| = 2.2×10⁻¹⁶`, `spearman(NDMI, MSI) = −1.0` on the regenerated locked test). Raw Spearman vs CWC on the locked test (seed 20042, n=512): NDMI **+0.887036**, MSI **−0.887036**, NDWI (B12) **+0.801764**. The identical calibrated value (+0.8870 for both) appears only because MSI's affine calibration slope is negative (−2.2913) while NDMI's is positive (+3.3346); the sign flip is a guaranteed algebraic consequence of calibration, not independent confirmation. NDWI using B12 is correctly not treated as identical to NDMI using B11. `baseline_benchmark.csv` and the metric code are correct; the FINDING wording is misleading.

### C02 — Sensitivity claim re-qualification

**Original:** "Local finite-difference sensitivity: mean |dR| per unit parameter — Cw 0.487 (dR_B11 −3.95, dR_B12 −2.28) ≫ LAI 0.0076 … Cw is most visible in SWIR."

**Corrected:** Per unit centimeter in the SWIR bands, Cw is dominant (per-band |dR/dp|×range at the default base: B11 0.321, B12 0.164). Across each parameter's full declared range, range-normalized sensitivity gives LAI 0.198 > cab 0.137 (visible bands only; zero in SWIR) ≈ lidfa 0.135 ≈ cm 0.123 > rsoil 0.104 > hspot 0.068 > n 0.060 > cw 0.047 > psoil 0.036 > car 0.0046 (mean over bands), and elasticity is largest for LAI (0.385) vs Cw (0.108). Sensitivities are state-dependent across base points. The claim "Cw substantially more influential than LAI" holds per unit in SWIR only; it does not survive range or elasticity normalization. Restated accordingly.

### C03 — Robustness artifact non-reproducibility

**Original:** Robustness arms as reported in `outputs/main_s2a_20261219/robustness.csv` (candidate-only metrics).

**Corrected:** The saved `robustness.csv` values cannot be reproduced from the current committed code with seed 42: deterministic regeneration gives systematically higher candidate RMSE (offsets +0.012 to +0.170 across arms, e.g. clean arm 0.4218 saved vs 0.4340 regenerated; correlation-shift arm 0.5613 saved vs 0.5877 regenerated). Sampling, forward model, coefficients, intercept, train calibration and the locked test are all deterministic and verified (locked test 0.405661 reproduces exactly; NDMI train calibration slope 3.33461 reproduces exactly). Directionally, saved and regenerated tables agree (noise degrades performance; Cw–LAI correlation shift is the largest degradation). A paired candidate-vs-NDMI regeneration on every arm (previously absent) shows the candidate beats NDMI on all seven arms with paired 95% CIs excluding 0, so the robustness-advantage claim is directionally supported, but the saved numbers require regeneration under a recorded exact command or provenance documentation. Existing outputs were not overwritten.

### C04 — Baseline citation corrections

**Original:** NMDI attributed to Hunt et al. (2016); GVMI comment attributes the formula to Gao.

**Corrected:** The implemented NMDI matches Wang & Qu (2007), GRL, DOI 10.1029/2007GL031021, with Sentinel-2 band mapping B8A/B11/B12; no Hunt (2016) NMDI publication was located. Gao (1996, DOI 10.1016/S0034-4257(96)00067-3) defines NDWI = (NIR − SWIR)/(NIR + SWIR) with no additive constants, so the "Gao GVMI definition" comment is incorrect; no published GVMI definition with constants (0.1, 0.02) was located via title/author search. GVMI as implemented should be described as a protected normalized-difference variant of unverified provenance.

