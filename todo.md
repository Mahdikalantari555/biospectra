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
