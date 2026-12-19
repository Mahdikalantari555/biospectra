# BioSpectra — TODO

## Immediate workstation actions

- [ ] **Run Experiment 03 synthetic robustness pilot** (CPU; no real imagery required):
  `python experiments/03_robustness_benchmark/src/experiment.py --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --samples 24 --starts 3 --out experiments/03_robustness_benchmark/outputs/pilot_s2a`
- [ ] **Prepare one real Sentinel-2 L2A stack for Experiment 04**: co-register B2/B3/B4/B5/B6/B7/B8/B8A/B11/B12 to a common 20 m grid; convert to unitless BOA reflectance with product-specific offsets/quantification applied once; preserve nodata and cloud/shadow/invalid mask.
- [ ] **Prepare scene geometry JSON** with `tts`, `tto`, `psi` in degrees. Extract from product metadata using the PROSAIL relative-azimuth convention; if view geometry is unavailable, do not guess—resolve metadata or select another scene.
- [ ] **Run Experiment 04 pilot** after the above inputs exist:
  `python experiments/04_real_sentinel2/src/experiment.py --reflectance /path/to/boa_10band_20m.tif --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --geometry /path/to/geometry.json --max-pixels 1000 --starts 2 --out experiments/04_real_sentinel2/outputs/scene_pilot`
- [ ] Inspect Cw/LAI/CWC/uncertainty/spectral-fit maps and runtime. Only then consider `--max-pixels 0` for all valid pixels.
- [ ] Obtain independent local leaf EWT measurements (fresh/dry leaf mass + leaf area) and LAI for validation. Do not report retrieval RMSE without these.
- [ ] Resolve remaining scientific gates in [Experiment Design Index](docs/experiment_design_index.md).

## Experiment 04 — LUT vs MLP CPU benchmark

- [ ] Update local checkout to the merged `main` branch and install/check the benchmark dependencies (including SciPy).
- [ ] Run the focused LUT benchmark tests:
  `python -m pytest experiments/04_real_sentinel2/tests/test_lut_benchmark.py -q`
- [ ] Run the default benchmark (80,460 PROSAIL-D LUT entries; 5,000 independent synthetic holdout cases):
  `python experiments/04_real_sentinel2/src/lut_benchmark.py --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv --model experiments/04_real_sentinel2/models/cwc_surrogate.joblib --out experiments/04_real_sentinel2/outputs/lut_vs_mlp`
- [ ] Record LUT generation/build time, KD-tree lookup time and throughput, MLP inference time and throughput, peak memory/RAM if practical, and output file sizes. Keep LUT construction time separate from query time.
- [ ] Compare LUT and MLP CWC MAE, RMSE and R² on the same holdout cases; inspect nearest-neighbour distances and ensemble spread. Preserve the generated `benchmark.json` and `cwc_lut.npz` as experiment artifacts.
- [ ] Check that the LUT and MLP use identical input features, geometry conventions, SRF and target definition; investigate any unexpected metric differences or failed tests before interpreting results.
- [ ] Document CPU hardware, software versions, random seed, command, elapsed times and memory use so the benchmark is reproducible.
- [ ] Decide whether LUT remains a benchmark/reference method or merits a separate retrieval path. Do not replace the production MLP path based only on synthetic holdout results.
- [ ] Keep the scientific scope explicit: benchmark target is leaf-canopy CWC derived from PROSAIL leaf water and LAI; it excludes stem/sheath water and is not field validation or total-crop VWC.

## Current priority: Scientific Audit

The active design index and acceptance criteria are documented in
[docs/experiment_design_index.md](docs/experiment_design_index.md) and
[docs/scientific_audit/00_audit_plan.md](docs/scientific_audit/00_audit_plan.md).

- [ ] A — Reproducibility and clean-checkout run.
- [ ] B — Independent forward-physics verification and units.
- [ ] C — ESA SRF/ISRF provenance and observation-operator validation.
- [ ] D — Hierarchical inversion, prior sensitivity and uncertainty calibration.
- [ ] E — Cross-model, soil, geometry, detector and field validation.
- [ ] F — Final scientific assessment and supervisor review.

## Rules

- Preserve Experiment 01/02 baselines and their historical outputs.
- Do not equate leaf EWT/Cw, sheath moisture (LSM), and canopy water content (CWC).
- Same-model synthetic recovery is not independent validation.
- Do not claim local sugarcane accuracy without independent local reference data.
- Record evidence and verification criteria before closing scientific findings.
