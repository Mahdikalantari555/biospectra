# PROSAIL experiments — follow-up scientific assessment

**Date:** 2026-12-17. **Scope:** Experiment 01 and the local, case-based design of Experiment 02. SugarcaneRTM is a side project, per the scope clarification; its structural-comparison gate is not evaluated here. The initial baseline was `ca829fa2705a564dc0184fa42a5ad04bd9664329`; follow-up source prior to these audit scripts was `30272f4`. Historical reports and model code remain unchanged. This is an evidence-based assessment, but **not a declaration that every original validation gate has passed**.

## Summary and classification

| Claim | Assessment | Evidence and limits |
|---|---|---|
| These experiments run PROSPECT-5 + FourSAIL and the ten selected SRF bands | **Verified for inspected source** | `experiments/01_parameter_identifiability/src/experiment.py:run_prosail` requests version `5`, SDR, fixed geometry and other fixed parameters. Experiment 02 reuses it. The separate backend's PROSPECT-D choice does not change the experiments. |
| Forward-model outputs obey physical constraints in tested cases | **Conditionally supported** | 48 sampled cases pass the invariant checks; FourSAIL outputs also agree in 24 tested cases with a separately maintained implementation. This is not an exhaustive domain proof or independent physical validation. |
| v4/v5 spectral convolution is consistent on selected test spectra | **Conditionally supported** | The earlier integration probe and new three-platform comparison pass within the cited scenarios; integrity with original ESA bytes is unverified. Results are not automatically valid for detector-specific SRFs or a product of another processing baseline. |
| Cw and Cab are retrievable from Sentinel-2 for real canopies | **Preliminary / conditional** | Synthetic performance changes materially with nuisance assumptions, LAI, priors, noise and structural mismatch. The measured-leaf diagnostic is not a Sentinel-2 canopy or independent model-validation experiment. |
| Nominal Wald uncertainty intervals are generally calibrated | **Unsupported** | A singular counterexample produces zero-width intervals; the small simulation has variable 90%/95% coverage. See D02. |
| Sugarcane field accuracy, LSM accuracy or geographic transfer | **Unsupported** | No independent local matched field observations; EWT, canopy water and sheath moisture are distinct quantities. |

The following are specific tested conditions, not general identifiability certificates. **Cw**: sometimes informative under the tested fixed model and nuisance priors; results deteriorate with the tested shifted structure, especially in the open-canopy scenario. **Cab**: informative in the tested synthetic configurations but also changes under mismatch; leaf-level measured-spectrum fits do not validate canopy retrieval. **LAI, N, Cm, lidfa, hspot, psoil**: jointly variable in the stress test; individual global identifiability is not established. Extra independent measurements or well-justified priors are needed when nuisance uncertainty is important. A numerical rank of eight is not proof of practical identifiability.

## A — Reproducibility and provenance

The [baseline record](01_reproducibility.md) and [SRF follow-up](04_srf_followup.md) give clean-checkout procedures, baseline failures, environments and checksums. The original planned commit is unavailable in the supplied shallow checkout and old experiment outputs used different unavailable input files. Thus the historical full experiments have not been reproduced. SRF files remain local and uncommitted by request; a clean checkout needs them supplied separately. This report is based on new computations at the source hashes recorded inside the result JSONs.

The Dropbox v5 workbook has Git blob SHA-1 `8af1ae77a30b11e2af878b6e5e247429af5280a6`, identical to a [public independent GitHub mirror at commit 4b116b5d73e9a5944122d0f1e0052102999af6f7](https://github.com/BhavyaFattania/prosail_simulation/blob/4b116b5d73e9a5944122d0f1e0052102999af6f7/src/data/sentinel-2-spectral-response-functions-v5.xlsx). The filename/description corresponds to the [ESA announcement](https://sentinels.copernicus.eu/-/sentinel-2-spectral-response-functions-update). Neither mirror is a direct official-byte comparison, so provenance remains **unverified at that level**; detector ZIP was not independently compared.

## B — Forward physics, units and domains

**Method.** `scripts/experiment_physics.py` samples 48 independent uniform points within Experiment 01's documented exploratory bounds, seed 9813. It checks 400–2500 nm PROSPECT-5 leaf R/T and coupled canopy SDR, LAI=0 soil limit, reciprocity for two zenith angles, and decomposition of the coupled output into separate calls to `run_prospect` and `run_sail`.

**Result.** Leaf R range 0.0154–0.6097, T range 0.0000078–0.5623, maximum R+T 0.9749; canopy SDR 0.0093–0.6907. Maximum LAI=0 soil and coupled/decomposed differences were zero; reciprocity maximum difference 3.33e-16. Full values are in [results/physics_and_srf.json](results/physics_and_srf.json). Both paths use the *same prosail package* and do not independently verify equations or external physical validity. Bounds are sampled ranges, not certified parameter limits. Units/target distinctions and real-data considerations are in [03_experiment_scales_fa.md](03_experiment_scales_fa.md). A separate solver comparison follows; primary-equation verification and independent PROSPECT-5 leaf reference cases remain outstanding.

### Separately maintained solver comparison

We also compared [pypro4sail](https://github.com/hectornieto/pypro4sail) commit `470bc26238dbce7a8e77746b5569036f1219f298` to prosail 2.0.5 in 24 sampled cases. For P5, the **same prosail-generated leaf spectra** and soil were supplied to both FourSAIL implementations; maximum SDR difference was 2.00e-15. For D with anthocyanin 15, maximum leaf reflectance/transmittance differences were 5.55e-16/6.66e-16, and FourSAIL SDR difference 6.66e-16. This checks a separately maintained implementation but not an independent P5 leaf implementation; common model equations, data and possible code ancestry limit independence. It is not field validation. Full evidence: [independent_solver.json](results/independent_solver.json); [script](scripts/independent_solver.py). The reference code is GPL-3.0 and is downloaded separately, not vendored here.

## C — Sensor operator

**Method.** For each of the 48 canopy spectra, convolve the supplied S2A/B/C v4 and v5 workbooks into ten bands. Inputs are on the 1 nm grid and response-weighted integration is normalized. The v4 workbook is an existing local input whose ESA provenance is unverified; its converted CSV filenames end in `_v5.csv` because the converter hard-codes the suffix even when `--workbook` selects v4 (C03). The filenames are misleading, **not** evidence that the underlying contents are v5. Do not use these outputs for operational analysis without renaming/version checks.

**Result.** Largest absolute difference between v5 and v4 simulated reflectance across the 48 cases and ten bands: S2A 4.54e-5 (B5), S2B 9.22e-5 (B5), S2C 1.38e-4 (B6). This is a limited forward-sensitivity calculation, not a retrieval sensitivity analysis, and it excludes detector variability. Earlier analytic constant/ramp tests check each v5 platform in the experiments; the SugarcaneRTM probe is a different operator. Real L2A scaling, mask/resampling, BRDF and atmospheric corrections were not tested because the experiments consume simulated spectra only.

## D — Objective, inference and uncertainty

Experiment 02's local design uses standardized reflectance residuals plus standardized Gaussian prior residuals. Case A fixes LAI to truth **and the other nuisance parameters at nominal values**, so it is not an all-nuisance oracle. C fits eight parameters with nuisance priors centered at nominal and prior σ equal to 0.05, 0.20 or 1.0 times each range in the test below; E fits eight parameters without priors. Fits use one nominal initial guess, at most 300 function evaluations. The intervals use a pseudoinverse of the joint data/prior Jacobian times residual variance, then ±1.96 SE; interpretation under prior constraints, bounds and singularity is not established (D02).

**Independent analytic counterexample.** `scripts/singular_covariance.py` replaces the forward function with ten bands identical to `0.2 + Cw + Cab/1000`. Truth `(0.020,35)` and nominal `(0.015,40)` produce exactly the same spectrum. The optimizer reports success and 0-width intervals at the wrong nominal estimate; condition number of JᵀJ is 2.43e21. The example is deliberately noiseless and rank deficient; it demonstrates a failure mode, not its frequency for actual PROSAIL inputs. Optimizer success and interval width alone do not establish identifiability.

**Local diagnostic.** Range-scaled eight-parameter Jacobian condition numbers at 40 sampled points ranged 618–10,609; all had numerical rank 8 at the implementation's machine-precision threshold. Fisher eigenvalues matched a separate NumPy matrix expression (absolute difference 0 in 48 points); this checks arithmetic, not statistical calibration. `jacobian_diagnostics` is local and does not resolve global uniqueness.

**Coverage.** A 90% normal interval is derived from the local 95% interval's standard error using z=1.64485; it inherits the same covariance limitations. For case C with prior strength 0.20, σ=0.001, n=20 independent scene draws per LAI regime, Cw 90% coverage was 16/20 (95% Wilson interval 0.584–0.919) for open same-model, and 12/20 (0.387–0.781) for dense same-model; shifted coverage was 19/20 and 18/20 respectively. These are small samples, broad confidence intervals, shared priors and paired designs across arms; no universal calibration conclusion follows. Coverage of shifted cases can be high simply because intervals widen. See full results for 95% coverage, Cab, failures and all settings.

## E — Perturbed-structure experiment and measured leaves

### Paired synthetic structural mismatch

**Protocol.** [experiment_transfer.py](scripts/experiment_transfer.py): seed 21597; 20 independent uniformly sampled parameter sets in each of two LAI regimes (0.4–2.0 and 4.0–6.0). Each truth is evaluated with (1) the same PROSPECT-5/FourSAIL model as the inverse and (2) PROSPECT-D with anthocyanin 15 µg/cm², solar zenith 40° instead of 30°, soil brightness 1.15 instead of 1, and 8% bare-soil reflectance mixing. The shifted scenario is an explicit compound model discrepancy; its individual contributors were **not** ablated. Both scenarios share the same Python prosail/FourSAIL package: this is **not an independent solver**, 3-D crop simulation, or field validation. Add independent Gaussian absolute reflectance noise σ=0.001 or 0.005, with paired noise across arms. S2A v5 is used, subject to provenance caveat. Priors and budgets match across paired observation arms; the case comparisons deliberately change prior information. No hyperparameter tuning is claimed.

**Result.** For case C, prior σ=0.20×range and noise σ=0.001:

| LAI regime | truth configuration | Cw RMSE (cm) | Cw bias (cm) | Cw R² | 90% coverage |
|---|---|---:|---:|---:|---:|
| Open | same model | 0.00387 | -0.00028 | 0.740 | 16/20 |
| Open | shifted | 0.00692 | -0.00392 | 0.168 | 19/20 |
| Dense | same model | 0.00164 | +0.00081 | 0.948 | 12/20 |
| Dense | shifted | 0.00555 | +0.00211 | 0.401 | 18/20 |

This is a sensitivity demonstration, not proof of the direction/magnitude of error in nature. Among 800 fits one unconstrained high-noise fit reached `max_nfev` (included in its group's metrics); aggregate counts and per-fit outcomes are in [results/transfer.json](results/transfer.json). At σ=0.001 open same-model Cw RMSE changed from 0.00384 (strong prior) to 0.00497 (weak) and 0.00556 (none). Stronger priors can help or bias depending on their correctness; these priors are centered at fixed nominal values, not measured field priors.

### Separate-implementation shifted truth

The [independent_solver.py](scripts/independent_solver.py) check additionally generates 24 shifted observations using pypro4sail's PROSPECT-D + FourSAIL: anthocyanin 15, solar zenith 40°, sensor zenith 5° or 15°, soil brightness 1.15, 8% bare-soil mixing, S2A v5 and independent σ=0.001 noise. The candidate inversion is the experiment's PROSPECT-5 configuration with nadir, solar zenith 30°, brightness 1, case C prior strength 0.20. Twelve cases each have low/high LAI; all 24 fits converged. Cw RMSE was 0.00696 cm (open, bias -0.00542) and 0.00443 cm (dense, bias +0.00169). There is no matched same-model control for this particular sample, so these numbers **must not** be interpreted as an estimated incremental penalty. The solver is separate, but it implements the same model family and selected structural perturbations; no independent field or full 3-D validation is implied.

### Measured leaf spectra: limited external-data check

**Protocol.** [lopex_leaf_check.py](scripts/lopex_leaf_check.py) evaluates the 66 leaf groups in the public [LOPEX93 mirror](https://github.com/ashiklom/spectra_db/tree/79f8c0213702a79790208829043a49eefe807356/lopex), with measured EWT in g/cm², five reflectance and five transmittance spectra averaged by group, 400–2400 nm. It fits N, Cab, Car, Cw and Cm (brown pigment fixed to zero) using bounded least squares and either mean R alone or mean R and T; no measured EWT is passed to the optimizer. PROSPECT-5 uses the same leaf model family as the experiment but this is **not the canopy/Sentinel-2 inversion**. LOPEX helped develop/calibrate PROSPECT models, so it is not a clean model-independent holdout; spectra within groups are related, the 66 groups do not represent 66 independent fields, uncertainty in measurement and mirror preprocessing were not independently assessed, and licensing of mirroring requires review.

**Result.** All 66 fits converged in each arm; 3 R-only and 2 R+T fits touched at least one bound. EWT RMSE was 0.00193 g/cm² (R only) and 0.00173 g/cm² (R+T); R² 0.918 and 0.934 respectively. These are unweighted, exploratory leaf-level fit metrics on this particular dataset, **not held-out generalization or sugarcane canopy accuracy**. [Summary and provenance](results/lopex_summary.json); source measurements are not copied into the repository. Results do not establish calibration of predictive intervals.

## Reproduction

See [04_srf_followup.md](04_srf_followup.md) for v5 conversion and package versions. The v4 conversion below intentionally creates misleading `_v5.csv` names because of C03; the directory and source identify v4. Do not place either workbook or detector archive in Git.

```bash
python experiments/01_parameter_identifiability/tools/convert_srf_v5.py --out-dir /tmp/biospectra-srf-v5
python experiments/01_parameter_identifiability/tools/convert_srf_v5.py --workbook sugercaneRTM/tools/data/s2_srf_v4.xlsx --out-dir /tmp/biospectra-srf-v4
python docs/scientific_audit/scripts/experiment_physics.py --v4-dir /tmp/biospectra-srf-v4 --v5-dir /tmp/biospectra-srf-v5 --samples 48 --seed 9813 --out /tmp/physics.json
python docs/scientific_audit/scripts/experiment_transfer.py --srf /tmp/biospectra-srf-v5/srf_s2a_msi_v5.csv --per-regime 20 --seed 21597 --out /tmp/transfer.json
python docs/scientific_audit/scripts/singular_covariance.py
# Download pinned public reference sources into temporary storage (not into Git).
# Use a separately cloned Git checkout at that commit; the script records it.
# pypro4sail imports Py6S 1.9.2 and pysolar 0.13 in the audited environment.
python docs/scientific_audit/scripts/independent_solver.py --reference-root /path/to/pypro4sail --srf /tmp/biospectra-srf-v5/srf_s2a_msi_v5.csv --samples 24 --seed 73281 --out /tmp/independent.json
# Obtain the public LOPEX mirror separately; verify commit 79f8c0213702a79790208829043a49eefe807356.
python docs/scientific_audit/scripts/lopex_leaf_check.py --dataset /path/to/spectra_db/lopex --out /tmp/lopex.json
```

Runs refuse to overwrite their output files. The 90% fields were calculated after the original transfer run from its stored 95%-interval widths and estimates using the same formula now embedded in the script. Result hashes: `physics_and_srf.json` SHA-256 `4811ae61b83fbdf7766dca8ef6c8b34155320f8034bafc4c15233955eac381bb`; `transfer.json` `fb10682e1c6585d93d2bb87483d83e7d8c81a68881e787c774e5c918daf54a50`; `lopex_summary.json` `cb3122459de2c89b99a54b8d28a6ff760411fc791fd1223eba85546473ebc363`; `independent_solver.json` `862fb41b22d81d241a3f943802b8931cc1a4b89fc735fd50e3761e88855cb8c9`. Timings may vary; Python/numerical library versions and input hashes are recorded in the artifacts.

## Remaining gates

The audit has generated an assessment and documented failures, but the original full plan is **not complete**: a direct ESA-byte provenance comparison, primary-equation and independent P5 leaf checks, independent-physics cross-model and measured canopy validation, prior/geometry/soil ablations across more regimes, adequately powered independent uncertainty coverage, and final expert review remain outstanding. Sugarcane-specific comparisons are deferred per current user scope. LOPEX cannot establish sugarcane canopy or local field performance. See [findings.csv](findings.csv) for required actions and verification criteria; do not check off unmet gates.
