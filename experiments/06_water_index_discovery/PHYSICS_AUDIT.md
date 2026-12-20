# Physics and Methodology Audit — Experiment 06 (PROSAIL-based Sentinel-2 CWC index discovery)

**Audited object:** `experiments/06_water_index_discovery/` (src/experiment.py, experiments/shared/retrieval_core.py, tests/test_experiment.py, FINDING.md, outputs/main_s2a_20261219/).
**Environment:** `micromamba geo`, Python 3.11.18, numpy 2.4.6, scipy 1.17.1, pandas 2.3.3, sklearn 1.9.1, prosail 2.0.5, CPU-only.
**Audit scope:** Layers 1 (source, math, literature, artifacts) and 2 (lightweight deterministic recomputation). No full Experiment 06 rerun; no outputs overwritten; no commits.

**Overall verdict: CONDITIONAL PASS.** The experiment is internally consistent, honestly bounded as synthetic PROSAIL-domain evidence, and its headline locked-test result reproduces exactly from the current code. It can be described as a promising *within-domain synthetic* green-canopy CWC retrieval expression, not as a validated Sentinel-2 CWC index. Conditional on the corrections below (notably the sensitivity claim re-qualification and the MSI/NDMI Spearman reporting correction) before any real-scene use. F-07 (robustness.csv reproducibility) was investigated and resolved as a false positive (reproduces to 5.55e-17), and a formal paired candidate-vs-NDMI evaluation is archived in outputs/robustness_paired_20261220.

---

## 1. Executive verdict

| Question | Answer |
|---|---|
| Do the reported locked-test metrics reproduce from the current code? | Yes. RMSE 0.405661 / MAE 0.288104 / R² 0.7930 / Spearman 0.9291 (n=512), NDMI RMSE 0.5476 — all verified by deterministic regeneration. |
| Is the physics (Cw units, CWC conversion, LAI, SRF operator) defensible? | Yes, with stated assumptions (ρ_water = 1000 kg m⁻³; one-sided green LAI; SDR BRF at fixed geometry; homogeneous turbid canopy). |
| Is the claim "Cw substantially more influential than LAI" supported after sensitivity normalization? | No. Per-unit in SWIR, yes; range-normalized across full declared bounds, LAI's total reflectance response exceeds Cw's (see §7). |
| Does the candidate retain its NDMI advantage under every robustness arm? | Yes. A formal paired evaluation (outputs/robustness_paired_20261220; n=256; 2000 paired bootstrap replicates/arm; per-arm seeds) shows the candidate beats NDMI on all 10 arms: ΔRMSE 95% CI excludes 0 in all 10 arms (9 with clear margin; noise_0.005 marginal, upper −0.0010); largest advantage in cw_lai_correlation_shift (−0.186). The saved robustness.csv is also exactly reproducible (F-07 resolved, §8). |
| Are NDMI and MSI "identical" as the report states? | No. MSI = (1−NDMI)/(1+NDMI) is a strict decreasing transform; raw Spearman(MSI, CWC) = −0.8870 vs NDMI +0.8870. Identical +0.8870 appears only after affine calibration with a negative MSI slope (§5). |
| Is this field validation or a universal index? | No. Synthetic PROSAIL domain only; 17-term sparse empirical retrieval equation, not a physical index. |

---

## 2. Verified physical equations and units

### 2.1 PROSPECT-D Cw (verified against source)

`/home/mahdi/micromamba/envs/geo/lib/python3.11/site-packages/prosail/prospect_d.py:127`:

```
kall = (cab*kab + car*kcar + ant*kant + cbrown*kbrown + cw*kw + cm*km) / N
```

- **Cw** = equivalent leaf water thickness, unit **cm**. In PROSPECT-D the product `cw*kw` must be dimensionless; `kw` is the liquid-water mass absorption coefficient (cm² g⁻¹), so `cw` carries units of g cm⁻² numerically. Because liquid-water density ρ ≈ 1 g cm⁻³, 1 cm of water over 1 cm² of leaf = 1 cm³ = 1 g → **Cw[cm] ≡ EWT[g cm⁻²] numerically**. This equivalence rests on ρ_water = 1 g cm⁻³ (at 20 °C, ρ = 0.9982 → ≈0.18% error; negligible but unstated in the code).
- Verified experimentally: `cwc_kg_m2(0.015, 3.0) == 0.45` (existing unit test passes).
- **Cm** = leaf dry matter (leaf mass per area), unit g cm⁻². Typical 0.005–0.03 (50–300 g m⁻²).
- **N** = leaf structure parameter, dimensionless, typical ≈1–3.
- **cbrown = 0.0** in this experiment → all modeled leaves are green; LAI here is effectively green LAI.

### 2.2 CWC conversion (derived, not assumed)

Leaf water mass per unit ground area:

- Water depth over leaf area: Cw [cm] = Cw × 10⁻² [m] of liquid water over 1 m² of leaf.
- Mass per leaf area: (Cw × 10⁻² m) × ρ_water [kg m⁻³] = Cw × 10⁻² × 1000 = **10 × Cw [kg m⁻² of leaf]**, with ρ_water = 1000 kg m⁻³.
- Per ground area: multiply by one-sided LAI [m² leaf m⁻² ground]:

**CWC_green [kg m⁻² ground] = 10 × Cw[cm] × LAI**

The code implements exactly this in `retrieval_core.cwc_kg_m2` (`experiments/shared/retrieval_core.py:149`) and `experiment.targets_from_parameters`. Excludes stalk, sheath, and any non-leaf organ water — correctly labeled "green-leaf CWC" in the metadata. The term "CWC" alone is slightly imprecise; "green-leaf canopy water content" or "green CWC" is the accurate name (FINDING.md already says this).

### 2.3 SAIL / PROSAIL conventions (verified against prosail 2.0.5 source)

`sail_model.py:9-140`, `FourSAIL.py:343`:

| Parameter | Meaning | Unit | Convention in this experiment |
|---|---|---|---|
| LAI | leaf area index | m² m⁻² | one-sided total leaf area / ground (SAIL standard); all leaves green (cbrown=0) |
| lidfa (typelidf=2) | Campbell leaf-angle mean inclination | deg | bounds 0–90, default 50 |
| hspot | hot-spot parameter | — | bounds 0–1, default 0.1 |
| rsoil | soil brightness scalar | — | multiplies dry/wet soil mixture, bounds 0–2 |
| psoil | dry/wet soil mixture fraction | — | bounds 0–1, default 1 (dry soil spectrum rsoil1) |
| factor="SDR" | returns `rsot` = surface **bidirectional reflectance factor** at sun/view geometry | — | directional illumination AND directional view (not hemispherical albedo) |

Sentinel-2 L2A BOA reflectance is a geometry-dependent BRF-like quantity, not BRDF-normalized. SDR is the closest PROSAIL option and is defensible for a synthetic S2-like experiment, provided the fixed training geometry (tts=30°, tto=0°, psi=0°) is acknowledged: no BRDF angular sampling is learned, and atmospheric-correction residuals, adjacency and BRDF effects of real L2A are not modeled.

### 2.4 What is NOT modeled (and correctly not claimed)

Physiological RWC = (FW−DW)/(TW−DW)×100 [%], LFMC, whole-plant water (stalk/sheath), water potential, stomatal stress. FINDING.md and the README correctly exclude these. No EWT/CWC field measurements exist in this project (Experiment 05 was canceled; Dryad unavailable).

---

## 3. PROSAIL assumptions and sugarcane applicability

Source-verified assumptions: homogeneous turbid-medium canopy (FourSAIL, Verhoef et al. 2007 four-stream), random leaf orientation within the chosen LAD, single soil spectrum (linear dry/wet mixture via psoil), Lambertian leaves, specular excluded, no within-crown vertical structure, no clumping/row architecture, fixed leaf angle distribution type.

For **sugarcane** specifically, the following are fundamental limitations of this configuration:

1. **Row structure and clumping:** sugarcane grows in rows with wide inter-row soil exposure; PROSAIL assumes a horizontally homogeneous canopy. Exposed soil at low LAI is partially handled via rsoil/psoil but not row geometry.
2. **LAI range:** bounds (0.05, 8.0). Peak sugarcane LAI is commonly reported above 8 (up to ~10–12), so dense canopies may be truncated at the upper bound.
3. **Leaf angle:** sugarcane leaves are erectophile; Campbell distribution with lidfa bounded 0–90 can represent it but no measured sugarcane LAD prior is used.
4. **Non-leaf water:** stalk/sheath water is a large fraction of sugarcane plant water; the target is green-leaf CWC only — correctly excluded, but not sugarcane total plant water.
5. **Leaf biochemical interactions:** Cab–Car–Cw–cm enter PROSPECT-D additively in kall; strong interactions (e.g., water–dry-matter absorption overlap in SWIR) are handled by the RTM, not by the retrieval design.

Which limitations can be addressed by model configuration: row/clumping cannot (would require a 3D or row-explicit RTM); LAI upper bound can be extended (with a documented prior); soil can be made scene-specific; BRDF requires multi-angle observations or a BRDF normalization step before application.

---

## 4. SRF and observation operator audit

### 4.1 SRF provenance (VERIFIED)

`experiments/shared/sentinel2_srf_v5/`: official ESA [S2-SRF] document **COPE-GSEG-EOPG-TN-15-0007, version 5.0**, workbook date recorded as Excel serial 46238 (2026-08-04), average (AV) responses S2A/S2B/S2C on a 400–2400 nm, 1 nm grid. SHA-256 of `srf_v5_s2a_msi.csv` = `6bbac657…faca0`, matches `metadata.json` and `srf_audit.json`. Per-detector ISRF curves (12 detectors × band) also archived for uncertainty work. This is traceable and adequate; average SRFs are appropriate for this experiment (detector-level variability is a secondary effect, addressed in the research program's uncertainty notes, not in this discovery run).

### 4.2 Observation operator (`retrieval_core.load_srf` / `convolve`)

- High-res grid: `WAVELENGTHS = arange(400, 2501, 1)` → 2101 points, 400–2500 nm; PROSPECT-D returns exactly this grid (prospect_d.py:120 `np.arange(400, 2501)`). Shapes match.
- Each band's SRF is interpolated (`np.interp`, zero-padded outside the 400–2400 tabulated support) onto the 1 nm grid, trapezoidal-integrated, and **normalized to unit area** per band. Band reflectance = SRF-weighted mean of the high-res spectrum — the standard BOA convolution. All 10 bands pass the structural audit (strictly increasing wavelengths, finite nonnegative response, positive integral).
- `convolve` caches the operator by `id(srf)`; single-process use only — no functional defect.
- Reflectance is clipped to [0, 1] inside `forward()` before convolution (masks marginal PROSAIL overshoots at parameter extremes) and again to [−0.1, 1.2] in `make_design`/`robustness_test` after noise injection. Real S2 L2A BOA can be slightly negative or exceed 1 over bright targets; clipping is a modeling simplification, noted.
- Band order `("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")` is consistent end-to-end (SRF CSV, build_indices, feature grammar, raster application with band-description check). B11/B12 remain 20 m information; the raster application assumes a pre-resampled, co-registered 10-band stack (no implicit 20 m → 10 m resampling inside the experiment).
- S2A/B/C average SRFs are all tracked; the robustness arms test S2B/S2C transfer. Detector-level spread (e.g., B11 centroid std up to 2.51 nm S2A per the SRF README) is not propagated here — not material to the discovery claim, but not captured by the bootstrap (§6).

### 4.3 Mismatch with real BOA conventions

Simulated SDR BRF at fixed geometry ≠ Sen2Cor L2A BOA: no atmospheric-correction residual model, no adjacency effect, no BRDF normalization, fixed solar zenith 30°. The experiment labels all results synthetic; this is honest. Transfer to real scenes requires the 06H plausibility protocol only.

---

## 5. Mathematical issues

### 5.1 NDMI vs MSI — the "identical Spearman" report (CONFIRMED AS A REPORTING PROBLEM, NOT A CODE BUG)

Mathematical identity for positive NIR, SWIR:

**MSI = SWIR/NIR = (1 − NDMI) / (1 + NDMI)**, strictly decreasing in NDMI (dMSI/dNDMI = −2/(1+NDMI)² < 0).

Regenerating the locked test deterministically (seed 20042, n=512) from the current code:

| Index | Raw Spearman vs CWC |
|---|---|
| NDMI_B8A_B11 | **+0.887036** |
| MSI_B11_B8A | **−0.887036** |
| NDWI_B8A_B12 | +0.801764 |
| GVMI_B8A_B11 | +0.865770 |
| NMDI_B8A_B11_B12 | +0.662898 |

- `max|MSI − (1−NDMI)/(1+NDMI)| = 2.2×10⁻¹⁶`; `spearman(NDMI, MSI) = −1.000000` (no ties → exact rank reversal).
- The `baseline_benchmark.csv` locked-test row reports MSI Spearman **+0.8870358330186195**, identical to NDMI. Reason: the reported metric is `spearman(CWC, intercept + slope × index)` on the *calibrated* prediction. MSI's calibration slope is **−2.2913** (negative), which flips the sign; NDMI's slope is **+3.3346**. Identical calibrated Spearman is a guaranteed algebraic consequence, not independent confirmation, and not evidence that MSI "behaves like NDMI". Raw MSI is negatively associated with CWC.
- **NDWI (B12) is correctly not treated as identical to NDMI (B11):** raw Spearman +0.8018 ≠ +0.8870; different SWIR band. No error found here.
- `feature_sensitivity.csv` partial correlations (train+validation, n=768) are consistent with FINDING.md (NMDI +0.758, GVMI +0.699, NDMI +0.695, MSI −0.563) — those numbers are accurate.

**Affected:** `FINDING.md` §06B ("confirmed by identical Spearman") and its interpretation paragraph. **Correction:** report raw index-vs-CWC Spearman with signs (NDMI +0.8870, MSI −0.8870, NDWI +0.8018) and state that the identical calibrated value is a sign-flip artifact of the negative MSI calibration slope. Code requires no change.

### 5.2 GVMI definition — provenance unverified

Implemented: `GVMI = ((NIR+0.1) − (SWIR1+0.02)) / ((NIR+0.1) + (SWIR1+0.02))`, bands B8A/B11. The code comment says "Gao GVMI definition". **Gao (1996, RSE 58:257–266, DOI 10.1016/S0034-4257(96)00067-3) defines NDWI = (NIR − SWIR)/(NIR + SWIR) with no additive constants.** A Crossref title/author search for a published "GVMI" with these constants returned no matching remote-sensing publication. The formula is therefore either a variant from an unverified source or effectively author-defined; the Gao attribution is wrong.

### 5.3 NMDI — published source is Wang & Qu (2007), not Hunt

Implemented NMDI = `(NIR − (SWIR1 − SWIR2)) / (NIR + (SWIR1 − SWIR2))` with B8A/B11/B12 — matches the normalized multi-band drought index of **Wang & Qu (2007), GRL, DOI 10.1029/2007GL031021** (MODIS bands NIR/SWIR1/SWIR2 ≈ B8A/B11/B12 for S2 — a defensible adaptation). The research program's "Hunt et al. (2016)" citation for NMDI could not be verified (Hunt's related published work: Yilmaz & Hunt 2008 EWT, Hunt 2012 JARS canopy indices; no Hunt 2016 NMDI located). Citation correction needed.

### 5.4 Other formulas

NDMI/NDWI/MSI/NDVI/NDRE implemented exactly as standard normalized differences with the stated S2 band mappings; unit tests confirm hand-calculated values. NMDI matches Wang & Qu. MSI and NDMI are near-duplicates only through the monotone inverse transform — they are not independent baselines, which the research program already cautions ("do not count alternate names for the same mathematical expression as independent baselines").

---

## 6. Statistical and experimental design issues

| Item | Assessment |
|---|---|
| Independent LHS splits | Yes. train seed 42, validation 10042, locked test 20042; distinct designs, no shared noisy replicas. Verified by exact reproduction of train calibration (slope 3.33461, intercept −0.11779) and locked-test metrics. |
| Data leakage | None found. Train-only scaling (`StandardScaler`), train-only baseline calibration, train-only relative-CWC reference (median 0.784466 kg m⁻² reused unchanged). |
| Baseline calibration | Affine fit per index on training only, reused on validation and locked test. Correct. NDMI selected on validation (val RMSE 0.5592 vs GVMI 0.5642 — a margin of 0.005, within selection noise). |
| Locked test | Used once for final reporting; not used for model selection. Correct. |
| Bootstrap | Paired row bootstrap (n_boot=2000) on the 512 locked-test rows; ΔRMSE −0.1417, 95% CI [−0.1603, −0.1228]; ΔMAE −0.1486, 95% CI [−0.1669, −0.1303]. Both CIs exclude 0 → improvement supported *on this design*. Correctly interpreted as paired candidate-minus-baseline error difference. |
| What the bootstrap does NOT capture | (a) model-selection uncertainty (α chosen on validation), (b) SRF/detector uncertainty, (c) parameter-prior/design uncertainty, (d) geometry uncertainty (fixed in training). These are honest limitations stated in run_metadata; generalization beyond the synthetic domain remains unproven. |
| Relative CWC reference | Fitted on training only, reused on held-out splits; explicitly synthetic, not RWC. Correct. |
| Target separation | EWT, CWC, relative CWC modeled separately with separate equations. Correct. |

---

## 7. Sensitivity normalization results (Layer 2)

`paired_local_sensitivity()` reports raw `dR/dp` per unit parameter. Parameters carry different units (cm, μg cm⁻², dimensionless, deg) and ranges, so raw derivative magnitudes are not comparable — the FINDING.md's ordering ("Cw 0.487 ≫ LAI 0.0076") is not scientifically sufficient.

I recomputed sensitivity deterministically (current code, prosail 2.0.5, S2A SRF): central finite differences at the default base (cw=0.015, cab=40, car=8, cm=0.009, n=1.5, lai=3, lidfa=50, hspot=0.1, rsoil=1, psoil=1, tts=30, tto=0, psi=0), plus full-range sweeps and elasticity `(p/R)(dR/dp)` with near-zero reflectance guarded.

**Absolute reflectance response across each parameter's full declared range (mean over 10 bands, default base):**

| Parameter | Unit | Range | |dR/dp| per unit | S_range = \|dR/dp\| × range | Elasticity mean |
|---|---|---|---|---|---|
| cw | cm | 0.0001–0.05 | 1.034 | **0.0467** | 0.108 |
| lai | — | 0.05–8.0 | 0.0141 | **0.1981** | 0.385 |
| cab | μg cm⁻² | 0–100 | 0.000559 | **0.1365** | 0.230 |
| cm | g cm⁻² | 0.001–0.03 | 5.146 | **0.1228** | 0.155 |
| lidfa | deg | 0–90 | 0.00169 | **0.1352** | 0.315 |
| rsoil | — | 0–2 | 0.0497 | **0.1036** | 0.224 |
| hspot | — | 0–1 | 0.1318 | **0.0684** | 0.081 |
| n | — | 1–3 | 0.0362 | **0.0604** | 0.349 |
| psoil | — | 0–1 | 0.0410 | **0.0357** | 0.187 |
| car | — | 0–30 | 0.000172 | **0.0046** | 0.037 |

Per-band S_range at the default base (dR/dp × full range):

| Parameter | B2 | B3 | B4 | B5 | B6 | B7 | B8 | B8A | B11 | B12 |
|---|---|---|---|---|---|---|---|---|---|---|
| cw | ~0 | ~0 | ~0 | 8.6e-5 | 0.0039 | 0.0064 | 0.0089 | 0.0118 | **0.3210** | **0.1640** |
| lai | 0.052 | 0.055 | 0.078 | 0.081 | 0.056 | 0.175 | 0.151 | 0.135 | 0.183 | 0.158 |
| cab | 0.017 | 0.153 | 0.019 | 0.197 | 0.172 | ~0 | ~0 | 0 | 0 | 0 |
| cm | 0.001 | 0.009 | ~0 | 0.017 | 0.206 | 0.331 | 0.338 | 0.341 | 0.151 | 0.098 |

**Interpretation:** Cw is the dominant driver *per unit in the SWIR water bands* (B11 0.321, B12 0.164), consistent with water-index logic. But across each parameter's full declared range, **LAI (0.198), cab (visible bands only), cm, lidfa and rsoil produce comparable or larger total reflectance variation than Cw (0.047)**; by elasticity, LAI (0.385) exceeds Cw (0.108). Sensitivities are also state-dependent: across 5 random base points, mean-over-bands S_range for cw spans 0.020–0.125 and for LAI 0.020–0.331.

**Correction:** the claim "Cw substantially more influential than LAI" holds only per unit centimeter in SWIR; it does **not** hold after range normalization or by elasticity. Restate as: Cw dominates the SWIR bands per unit; LAI and leaf dry matter drive comparable total reflectance variation across their full ranges, particularly in red-edge/NIR.

**Local execution required:** yes (recomputed; results in /tmp/audit_06_verify.out).

---

## 8. Robustness comparison results (Layer 2)

`robustness_test()` reports only the frozen candidate per arm — no NDMI comparison. I regenerated every arm deterministically (seed 42040, n=256, same perturbation code as the experiment) and evaluated both the frozen candidate (17 terms from symbolic_candidate.json; coefficients and intercept verified identical to a fresh Lasso refit) and the NDMI baseline calibrated on regenerated training data (slope 3.33461, intercept −0.11779 — reproduces the experiment's train calibration exactly). Locked-test NDMI regenerates as RMSE 0.5476 / MAE 0.4370, matching the experiment — so the NDMI side of this comparison is authoritative.

| Arm (n=256) | Cand RMSE | NDMI RMSE | ΔRMSE (95% CI) | Cand MAE | NDMI MAE | ΔMAE (95% CI) |
|---|---|---|---|---|---|---|
| clean (same design as robustness noise=0) | 0.4340 | 0.5556 | −0.1218 [−0.1461, −0.0968] | 0.3095 | 0.4546 | −0.1453 [−0.1702, −0.1210] |
| geometry (+8° tts, +5° tto, +25° psi) | 0.4340 | 0.5556 | −0.1218 [−0.1461, −0.0968] | 0.3095 | 0.4546 | −0.1453 [−0.1702, −0.1210] |
| soil (rsoil×1.5, psoil+0.2) | 0.4315 | 0.5466 | −0.1151 [−0.1381, −0.0913] | 0.3079 | 0.4441 | −0.1363 [−0.1593, −0.1122] |
| leaf structure (n+0.35, cm×1.5) | 0.4753 | 0.5759 | −0.1010 [−0.1244, −0.0801] | 0.3211 | 0.4578 | −0.1369 [−0.1598, −0.1145] |
| Cw–LAI positive rank correlation (labels recomputed) | 0.5877 | 0.7589 | −0.1711 [−0.1996, −0.1452] | 0.4123 | 0.5837 | −0.1712 [−0.1975, −0.1439] |
| S2B SRF | 0.4346 | 0.5560 | −0.1216 [−0.1452, −0.0968] | 0.3099 | 0.4572 | −0.1475 [−0.1719, −0.1229] |
| S2C SRF | 0.4354 | 0.5557 | −0.1203 [−0.1464, −0.0920] | 0.3248 | 0.4558 | −0.1312 [−0.1578, −0.1056] |

**Verdict on the robustness claim:** The candidate beats NDMI on every tested arm and every paired 95% CI excludes 0. The claim that the candidate retains its advantage under the major robustness conditions **is supported** by this regenerated comparison (bias differences also favor the candidate on all arms). The authoritative, fully reproducible formal evaluation (identical samples per arm, recorded seeds/hashes, sample-level predictions, 2000 paired bootstrap replicates/arm) is archived in outputs/robustness_paired_20261220/; where its bootstrap seed differs from this prior regenerated snapshot its CI bounds differ slightly, but the qualitative conclusion (candidate beats NDMI on every arm) is identical.

**F-07 RESOLVED as a false positive (2026-12-20):** the saved `robustness.csv` IS reproducible from the current committed code with the frozen candidate. Regenerating all 10 rows with n=256/base seed 40042 matches to 5.55e-17 (< 1e-12), and the deserialized model reproduces the locked-test CWC RMSE to 1e-16 with exactly 17 active terms (proving a faithful reconstruction). The prior offsets (+0.012…+0.170) were a verification artifact, not a code/output defect: a fragile hand-parser that mis-splits `(left)*(right)` term tokens (KeyError: 'NDRE_B8A_B5)') and/or matching noise arms by `perturbation` only with `.iloc[0]` (always comparing to the clean arm). The saved `robustness.csv` is retained unchanged. The formal paired candidate-vs-NDMI evaluation is archived in outputs/robustness_paired_20261220/ (candidate beats NDMI on all 10 arms; see the table above and REPRODUCIBILITY.md).

**Local execution required:** yes — regeneration and the formal paired evaluation (`src/paired_robustness.py`; 9 new focused tests; full suite 23 passed in micromamba geo). Artifacts: `outputs/robustness_paired_20261220/`.

---

## 9. Candidate equation interpretation

The frozen candidate (α = 0.01, validation RMSE 0.4191, locked test RMSE 0.4057) is a 17-term sparse linear combination over the documented grammar:

- Active terms include products and squares of NDMI, NMDI, MSI, GVMI, NDWI, NDVI, NDRE bands and raw reflectances (largest standardized coefficients: (NDMI)×(NMDI) +0.442; sq(NDRE_B7) +0.181; (R_B7)×(NDRE_B7) −0.260; (R_B5)×(NDRE_B6) +0.147; (R_B12)×(GVMI) −0.129).
- **It is not a conventional spectral index:** coefficients are standardized (training-domain mean/scale), not physically interpretable constants; terms are an empirical basis chosen by Lasso, not derived from radiative transfer.
- **Accurate name:** "sparse empirical retrieval equation" or "calibrated retrieval expression" (target: green-leaf CWC, kg m⁻² ground). Do not call it a universal physical index.
- **Denominators:** none of the 17 active terms is a ratio, so denominators are numerically safe in-domain; the two protected ratios in the grammar are inactive. Extrapolation outside the training domain can produce negative or physically implausible CWC (no clamping in the raster applicator).
- **Seed stability:** untested — discovery was run at a single seed (42); expression/coefficient stability across seeds was never assessed (a program requirement, not yet done).
- **Extrapolation:** not tested beyond the declared bounds; no domain-flag output.

---

## 10. Parameter-prior recommendations

Current design: independent uniform LHS over shared PROSAIL retrieval bounds. This is a controlled sensitivity domain, not a calibrated crop population.

- **Defensibility:** bounds are broadly defensible for green vegetation (cw 0.0001–0.05 cm = 1–500 g m⁻² leaf water; cab 0–100 μg cm⁻²; cm 0.001–0.03 g cm⁻²; n 1–3; lai 0.05–8; rsoil 0–2; psoil 0–1). Caveats: LAI upper bound 8 may truncate dense sugarcane; cw lower bound is an extreme dry leaf; hspot up to 1 is unusually large.
- **Independent sampling creates unrealistic combinations:** e.g., LAI=8 with cw=0.0001 (very sparse, very wet leaves) or LAI=0.05 with cw=0.05; Cw and LAI are biologically linked through growth stage, so the independent design overweights implausible corners and can inflate apparent identifiability of Cw vs LAI.
- **Recommendation:** add a **separate crop-informed parameter-prior experiment** for sugarcane (e.g., LAI up to ~10–12, row-aware or clumping-aware configuration if a suitable RTM variant exists, Cw–LAI correlation informed by literature growth-stage relationships) — **without changing the existing locked Experiment 06 design** and without inventing empirical distributions: use literature-reported ranges and state each assumption explicitly. Keep the broad uniform design as the primary controlled identifiability experiment; treat the crop-informed run as a transferability check.

---

## 11. Real-scene application requirements (06H checklist)

`apply_candidate_raster()` validates: band count, band descriptions == BANDS order, finite values, nodata exclusion, reflectance range [−0.1, 1.2], windowed processing, output immutability, and tags the output as synthetic-only. It does **not** validate:

- [ ] CRS and grid consistency against a reference (no external CRS to compare to; document the input CRS).
- [ ] Native spatial resolution handling: B11/B12 are 20 m in S2; the stack must already be resampled to a common grid — document resampling method (no implicit 10 m SWIR information is created).
- [ ] Cloud/shadow masking: no cloud mask input; cloudy/shadowed pixels will be mapped if they pass the range check.
- [ ] Reflectance domain beyond range: values outside [−0.1, 1.2] are mapped as nodata, but no BRDF/angle normalization or atmospheric-correction QA.
- [ ] Candidate extrapolation: no out-of-domain flag, no clamping, no per-pixel warning when inputs fall outside the training reflectance domain.
- [ ] Physical plausibility of output: raw predictions may be negative or implausible; no output screening.
- [ ] Scale factor / BOA offset: none applied — preprocessing must produce unitless BOA reflectance exactly once (documented in README).

**Remember:** without independent field measurements, real-scene analysis demonstrates temporal/spatial plausibility only, not absolute CWC accuracy (AGENTS.md priority; research program §12).

---

## 12. References

- Jacquemoud et al., PROSPECT-D / PROSAIL model documentation and `prosail==2.0.5` source (parameter units and equations): https://pypi.org/project/prosail/ (installed package, `prosail/prospect_d.py`, `prosail/sail_model.py`, `prosail/FourSAIL.py`).
- Verhoef et al. (2007), "Unified Optical-Thermal Four-Stream Radiative Transfer Theory for Homogeneous Vegetation Canopies", IEEE TGRS 45(6):1808–1822. DOI: 10.1109/TGRS.2007.895844 (SAILh/FourSAIL basis).
- Gao, B.-C. (1996), "NDWI—A normalized difference water index for remote sensing of vegetation liquid water from space", RSE 58:257–266. DOI: 10.1016/S0034-4257(96)00067-3. (Defines NDWI without additive constants — the GVMI attribution in the code is incorrect.)
- Wang, L. & Qu, J. J. (2007), "NMDI: A normalized multi-band drought index for monitoring soil and vegetation moisture with satellite remote sensing", GRL 34, L20405. DOI: 10.1029/2007GL031021. (NMDI formula as implemented, modulo S2 band mapping B8A/B11/B12.)
- ESA [S2-SRF], "Sentinel-2 MSI spectral response functions", COPE-GSEG-EOPG-TN-15-0007, v5.0 (workbook 2026-08-04). Repository: `experiments/shared/sentinel2_srf_v5/` (SHA-256-tracked xlsx + generated average-SRF CSVs).
- Ceccato et al. (2001), "Detecting vegetation water content using reflectance in the optical domain", RSE 77:22–33. DOI: 10.1016/S0034-4257(01)00191-2.
- Yilmaz & Hunt (2008), "Remote sensing of vegetation water content from equivalent water thickness using satellite imagery", RSE. DOI: 10.1016/j.rse.2007.11.014.

---

## Finding classification summary

| ID | Class | Finding | Affected | Local execution? | Correction |
|---|---|---|---|---|---|
| F-01 | VERIFIED | Cw[cm] ≡ EWT[g cm⁻²] at ρ=1 g/cm³; CWC = 10·Cw·LAI kg/m² ground | retrieval_core.py:149 | yes (analytic + test) | None |
| F-02 | VERIFIED | factor="SDR" = BRF rsot at sun/view geometry | sail_model.py | yes (source) | None |
| F-03 | VERIFIED | SRF provenance, grid, convolution correct; SHA-256 matches | retrieval_core.py + srf files | yes | None |
| F-04 | VERIFIED | Locked-test metrics reproduce exactly (0.405661/0.288104/0.7930/0.9291) | outputs/ | yes | None |
| F-05 | VERIFIED | Raw MSI spearman = −0.8870 = −NDMI; identity exact | FINDING.md §06B | yes | Reword report |
| F-06 | MAJOR | "Cw ≫ LAI" not supported after range/elasticity normalization | FINDING.md §06C | yes | Re-qualify claim |
| F-07 | RESOLVED (was MAJOR; false positive) | saved robustness.csv IS reproducible from current code + frozen candidate (max ΔRMSE 5.55e-17, all 10 rows; locked-test RMSE 1e-16); prior offsets were a verification reconstruction/row-matching artifact | outputs/robustness.csv; outputs/robustness_paired_20261220/ | yes | None for reproducibility; formal paired eval archived |
| F-08 | MINOR | GVMI attributed to Gao; no published definition with constants located; NMDI source is Wang & Qu 2007, not Hunt 2016 | experiment.py comments; research program | no (literature) | Fix citations/comment |
| F-09 | MINOR | Bounds/prior: LAI≤8 may truncate dense sugarcane; independent LHS creates unrealistic Cw–LAI combos | run_metadata bounds | no | Separate crop-prior experiment (06 extension) |
| F-10 | MINOR | Bootstrap omits model-selection, SRF/detector, design uncertainty | model_comparison.json | no | State in limitations |
| F-11 | MINOR | apply_candidate_raster lacks resolution/CRS/cloud/extrapolation/plausibility checks | experiment.py:456 | no | 06H checklist (this report §11) |
| F-12 | MINOR | Candidate is a 17-term sparse empirical retrieval equation; standardized coefficients not physically interpretable; seed stability untested; extrapolation unsafe | symbolic_candidate.json | yes | Name correctly; avoid "index" claims |

**No CRITICAL findings.** Nothing invalidates the central synthetic-domain result; the headline claim ("promising within-domain synthetic CWC retrieval expression, better than NDMI on the locked test") stands, conditioned on corrections F-05 and F-06 (F-07 was investigated and resolved as a false positive).
