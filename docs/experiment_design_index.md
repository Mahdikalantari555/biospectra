# BioSpectra — Experiment Design & Pre-Implementation Index

**Status:** Experiments 03–05 registered; E03/E05 local execution and scientific gates are tracked in their FINDING.md files.
**Model:** PROSPECT-D + 4SAIL, upstream `prosail==2.0.5`; Sentinel-2 MSI ten-band observation operator.
**Primary retrieved quantity:** leaf equivalent water thickness `Cw/EWT` (cm under the selected PROSPECT convention).
**Derived quantity:** canopy leaf water content `CWC ≈ Cw[cm] × LAI × 10 kg m⁻²`; excludes stem/sheath water and depends on one-sided LAI consistency.

## 1. Decision record

| Design item | Current decision | Status / caveat |
|---|---|---|
| Forward model | PROSPECT-D + 4SAIL | Implemented through pinned upstream package; independent equation audit remains open |
| Sensor operator | ESA Sentinel-2 SRF V5 average; per-detector ISRF V1 as perturbation | Files are already present; detector curves are relative-shape perturbations, not additive noise |
| Targets | Retrieve Cw first; derive CWC using retrieved LAI | Fixed |
| Free parameters | Progressive hierarchical release | Fixed design; exact stage table below |
| Uncertainty | Multi-start + local MAP/Jacobian covariance + empirical synthetic coverage | Implemented as diagnostics; not a calibrated posterior |
| CPU policy | Small pilot first; deterministic seeds; cap real-image pixels | Fixed |
| Experiments | 03 synthetic robustness; 04 MLP real-image retrieval + LUT benchmark | MLP remains the fast production path; LUT is an isolated CPU benchmark |

## 2. Hierarchical parameter release

| Stage | Free parameters | Remaining parameters |
|---|---|---|
| 1 | Cw | Fixed at documented nominal/scene values |
| 2 | Cw, Cab, Car, Cm, N | Canopy, soil and geometry fixed |
| 3 | Previous + LAI, LIDFa, hspot | Soil fixed; geometry fixed/observed |
| 4 | Previous + rsoil, psoil | Geometry remains observed/fixed |

The nuisance stabilizer is a weak Gaussian penalty centred on current nominal values.
Its scale is an experimental hyperparameter, not a field-calibrated prior. Report
prior sensitivity and do not call the MAP solution unbiased.

## 3. Experiment 03 — synthetic robustness benchmark

**Question:** under what observation/model conditions can Sentinel-2 bands recover
Cw when nuisance parameters are progressively released?

Arms:
1. Matched PROSPECT-D truth/inversion.
2. Geometry mismatch (truth geometry differs from inversion geometry).
3. Soil mismatch (brightness and soil-mixture perturbation).
4. Cross-model mismatch (PROSPECT-5 truth vs PROSPECT-D inverse).
5. Combined structural mismatch.

Noise is currently independent Gaussian absolute reflectance noise; default sigma
0.001. This is a declared controlled perturbation, not a universal Sentinel-2 noise
model. Optional detector analysis runs detector-specific SRFs on a reproducible
subset. The published AV curve must not be replaced by the raw mean of peak-
normalized detector curves.

Primary outputs:
- Per-case Cw/CWC truth and retrieval, bias, MAE, RMSE, R², success rate.
- Spectral-fit RMSE, local SE, multi-start dispersion.
- Cw recovery scatter, error distributions, per-detector sensitivity.
- Machine-readable CSV/JSON and run settings.

**Interpretation:** same-model synthetic recovery measures internal consistency.
Cross-model perturbations measure sensitivity to selected structural mismatch;
neither establishes field accuracy. Coverage estimates require more independent
cases and confidence intervals before strong claims.

## 4. Experiment 04 — fast real Sentinel-2 L2A CWC retrieval

**Current implemented production path:** a compact ensemble of twelve
one-hidden-layer MLP regressors (five hidden neurons each), trained once on
synthetic PROSAIL-D spectra convolved with Sentinel-2 MSI SRF. The model uses
B4, B8A, B11, NDII and acquisition-angle cosine features. Full-scene inference
is vectorized by raster block; PROSAIL is not called per real-image pixel.

**Target:** leaf-canopy CWC (kg m⁻²), calculated from synthetic leaf Cw and LAI
as Cw[cm] × LAI × 10. This is foliage water only; stalk and sheath water are
excluded. The output is not a direct independent measurement of total crop
water.

**Input contract:** ten bands B2/B3/B4/B5/B6/B7/B8/B8A/B11/B12, unitless BOA
reflectance, common 20 m grid, co-registration, validity checks and scene
geometry. Product-specific quantification and BOA offsets must be applied
exactly once upstream. View zenith and relative azimuth are required; they are
not silently set to zero.

**Parallel benchmark branch:** `experiments/04_real_sentinel2/src/lut_benchmark.py`
builds a CPU 1-nearest-neighbour LUT with **80,460 PROSAIL-D entries** by
default. It uses standardized seven-dimensional feature space and evaluates
LUT and the trained MLP on the same independent 5,000-case synthetic holdout.
It reports MAE/RMSE/R², index-build and lookup time, MLP prediction throughput,
mean neighbour distance and LUT storage size. Outputs are `cwc_lut.npz` and
`benchmark.json`. This is a controlled synthetic benchmark, not field or
real-satellite validation.

**Run command:**

```bash
python src/lut_benchmark.py \
  --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --model models/cwc_surrogate.joblib \
  --out outputs/lut_vs_mlp
```

No quantitative real-scene accuracy claim is permitted without independent
reference CWC at compatible spatial and temporal support. Synthetic holdout
metrics measure internal consistency with PROSAIL-D, not retrieval accuracy
against vegetation measurements.

## 5. Remaining design questions (documented, not silently assumed)

1. **Scene selection:** which Sentinel-2 dates, tiles, farms and platforms are the
   primary analysis set? Select after inventorying cloud, shadow, acquisition
   geometry, growth stage and usable SWIR coverage.
2. **Geometry source:** are solar/view zenith and relative azimuth available per
   scene? If not, determine whether metadata supplies them or exclude that scene;
   never invent view geometry.
3. **Reflectance preprocessing:** which processor/product baseline created each
   L2A image? Confirm BOA offsets, quantification, resampling, co-registration,
   BRDF/adjacency caveats and nodata conventions.
4. **Masking:** define SCL/QA/cloud probability, cloud shadow, cirrus, snow,
   saturation, edge and mixed-pixel policy; preserve a mask provenance layer.
5. **Spatial support:** 20 m common grid is the default; document resampling
   kernel and ensure no artificial 10 m detail is claimed.
6. **Prior calibration:** replace nominal-centred nuisance priors only if supported
   by local field/crop literature or independent measurements; run prior-scale
   sensitivity (e.g. weak/medium/strong).
7. **Cw/CWC validation:** obtain leaf area + fresh/dry mass for EWT and compatible
   canopy/LAI measurements for CWC. If unavailable, results remain exploratory
   retrieval maps.
8. **Temporal consistency:** decide whether dates are inverted independently or
   a temporal prior/smoother is added. Do not impose smoothness across harvest,
   lodging, irrigation or senescence discontinuities without evidence.
9. **Generalization split:** if validation samples become available, hold out whole
   fields/dates/campaigns; do not random-split adjacent pixels or repeated leaves.
10. **Detector/platform:** choose S2A/B/C per scene; only compare detector
    perturbations where platform-specific archive and acquisition metadata agree.
11. **Uncertainty reporting:** set minimum independent case count, confidence
    intervals for empirical coverage, convergence/failure accounting and criteria
    for excluding boundary-hitting solutions.
12. **CWC interpretation:** confirm one-sided LAI convention and whether the
    thesis intends leaf-only CWC or total above-ground vegetation water (which
    would require stems/sheaths and a different validation protocol).

## 6. Pre-implementation / pre-claim experiments and gates

These checks must precede any claim that the real retrieval is quantitatively valid:

- [ ] **P0 — Units & forward contract:** confirm PROSPECT-D `cw` unit and
  `cm` convention against the pinned package docs/source; verify CWC formula
  and LAI one-sided convention with an independent unit test.
- [ ] **P1 — Forward reference cases:** compare selected PROSPECT-D leaf R/T
  and 4SAIL canopy outputs against independent published/reference cases,
  including physical limits and parameter domains.
- [ ] **P2 — Sensor operator:** validate every official SRF integration on
  analytic constant/ramp spectra; check wavelength support, normalization,
  platform labels and AV-vs-detector convention.
- [ ] **P3 — Hierarchical identifiability:** run each release stage separately;
  calculate scaled Jacobian rank/condition, parameter correlation, profile
  likelihood and boundary-hit rates across LAI regimes.
- [ ] **P4 — Prior sensitivity:** repeat weak/medium/strong nuisance priors and
  compare bias, RMSE, convergence and coverage; do not select strength on test
  outcomes.
- [ ] **P5 — Error ablations:** isolate geometry, soil, cross-model, spectral
  noise, correlated noise and detector-shape effects; current combined arm is
  not a substitute for one-factor-at-a-time attribution.
- [ ] **P6 — Uncertainty calibration:** compare multi-start dispersion and local
  covariance intervals with empirical errors; increase independent synthetic
  repetitions and report Wilson/binomial intervals for coverage.
- [ ] **P7 — Real-data radiometry:** independently verify BOA offsets/quantification,
  band order, grid alignment, nodata and quality mask on one known scene.
- [ ] **P8 — Field validation:** obtain contemporaneous leaf EWT (fresh/dry mass
  and leaf area) and LAI; record sampling footprint, GPS uncertainty, replicates,
  cultivar/ratoon and time offset. CWC validation needs compatible canopy support.
- [ ] **P9 — External validation:** LOPEX leaf spectra can test leaf-level model
  behavior but cannot validate sugarcane canopy Cw/CWC or local Sentinel-2 maps.
- [ ] **P10 — Robustness/temporal:** test multiple scenes, crop stages, platforms,
  spatial holdouts and harvest/irrigation discontinuities before adding temporal
  regularization.

## 7. Recommended run sequence

1. Run existing Experiments 01–02 tests and preserve their baselines.
2. Run Experiment 03 with 12–24 samples, then increase samples/seeds only if
   convergence and runtime are acceptable.
3. Run detector sensitivity on a small subset; do not overinterpret 12 detectors
   as 12 independent samples.
4. Prepare one carefully checked 20 m L2A stack and geometry JSON.
5. Run Experiment 04 with `--max-pixels 1000`; inspect maps, fit residuals,
   masks and runtime before attempting all valid pixels.
6. Only after independent field reference exists, calculate retrieval MAE/RMSE,
   bias, R² and uncertainty coverage at matched support.

## 8. Implementation references

- [Experiment 03 README](../experiments/03_robustness_benchmark/README.md)
- [Experiment 04 README](../experiments/04_real_sentinel2/README.md)
- [Scientific audit](scientific_audit/05_experiment_audit.md)
- [Water retrieval research plan](research_plan_water_retrieval.md)


## 9. Experiment 05 — independent EWT validation and data intake

**Question:** how much independent evidence supports PROSPECT-D leaf EWT retrieval, and how much information is lost when measured hyperspectral leaf spectra are convolved to Sentinel-2 MSI bands?

**Status:** registered; source manifest, selective acquisition script, structural inspection script and intake protocol are in `experiments/05_independent_ewt_validation/`. No raw data are committed or downloaded by this change.

Keep leaf EWT and canopy EWT separate. Zenodo 20118175's SAIHANBA reference is canopy-scale. Dryad 10.5061/dryad.4qrfj6qr3 is a candidate: public metadata confirms leaf spectra and physiological measurements but does not explicitly confirm paired EWT. Hyperspectral-to-MSI convolution is an information-loss experiment, not real satellite validation.

References:
- [Experiment 05 README](../experiments/05_independent_ewt_validation/README.md)
- [Data acquisition protocol](../experiments/05_independent_ewt_validation/DATA_ACQUISITION.md)
- [Dataset manifest](../experiments/05_independent_ewt_validation/data_manifest.json)


## 10. Validation strategy without local field measurements

**Decision:** no local field EWT/LAI measurements are currently available for Khuzestan crops. The project therefore separates external leaf-level validation, synthetic tests, sensor information-loss analysis and exploratory regional satellite application. No real-scene EWT accuracy claim is permitted without compatible independent reference observations.

- LOPEX93 is the primary external leaf-level reference: measured leaf reflectance/transmittance can be paired with auxiliary fresh weight, dry weight and leaf area to derive EWT where all values and identifiers are valid.
- LOPEX cannot validate local sugarcane canopy retrievals or Sentinel-2 maps.
- Wheat, rice and rapeseed in Khuzestan are application domains, not ground truth. They enter quantitative EWT validation only if public measured leaf spectra are paired with independently measured EWT and sample IDs.
- Sentinel-2 spectral fit, synthetic recovery, phenological consistency and weather agreement are diagnostics/plausibility checks, not independent validation.
- Keep leaf EWT separate from canopy CWC; derive CWC only with compatible LAI definition/units.

Detailed protocol: [Validation strategy without local field measurements](validation_strategy_without_local_ground_truth.md).
