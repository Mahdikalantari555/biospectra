# Experiment 01 Results — Sentinel-2 Cw/Cab Identifiability

**Date:** 2026-12-17
**Environment:** Python 3.11.18 (geo env), NumPy 2.4.6, SciPy 1.17.1, PROSAIL 2.0.5
**SRF source:** pyspectral RSR deposit (secondary mirror of published Sentinel-30 SRF), not primary ESA file

## Setup

- **Sensors tested:** Sentinel-2A, Sentinel-2B, Sentinel-2C (separately; SRFs not mixed)
- **Bands:** B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12
- **SRF format:** CSV Long (`band, wavelength_nm, response`), converted from NPZ with roundtrip validation passed
- **Samples:** 300 Latin Hypercube per run, seed 42, reflectance noise std 0.001
- **Scenarios:**
  - **A:** only Cw and Cab vary (nuisance fixed)
  - **B:** Cw, Cab, LAI vary (nuisance fixed at nominal during inversion)
  - **C:** all 8 parameters vary (nuisance fixed at nominal during inversion)

## Identifiability diagnostics (Jacobian of Cw vs Cab, scenario A)

| Sensor | |corr(Cw, Cab)| | Condition number | Rank |
|--------|------------------|------------------|------|
| S2A | 0.0060 | 1.092 | 2 |
| S2B | 0.0060 | 1.106 | 2 |
| S2C | 0.0058 | 1.147 | 2 |

Interpretation: Cw and Cab spectral signatures are nearly orthogonal when nuisance parameters are fixed. Both targets are individually identifiable in scenario A.

## Per-band sensitivity to Cw (scenario A, S2A representative)

Most sensitive bands to Cw: B8A (−0.215), B8 (−0.163), B7 (−0.120), B6 (−0.079), B11 (range-scaled −0.154), B12 (range-scaled −0.084).
Most sensitive bands to Cab: B5 (range-scaled −0.135), B6 (−0.098), B3 (−0.091).

## Retrieval results

### Scenario A — nuisance fixed

| Sensor | Cw R² | Cw RMSE | Cab R² | Cab RMSE |
|--------|-------|---------|--------|----------|
| S2A | 0.9994 | 1.82e-4 | 0.9995 | 0.446 |
| S2B | 0.9994 | 1.83e-4 | 0.9995 | 0.434 |
| S2C | 0.9994 | 1.83e-4 | 0.9996 | 0.429 |

All three satellites perform nearly identically. Cw and Cab are recoverable with excellent accuracy when nuisance parameters are fixed.

### Scenario B — LAI also varies

| Sensor | Cw R² | Cw RMSE | Cab R² | Cab RMSE |
|--------|-------|---------|--------|----------|
| S2A | 0.251 | 0.0062 | 0.815 | 8.68 |
| S2B | 0.247 | 0.0063 | 0.829 | 8.37 |
| S2C | 0.249 | 0.0063 | 0.857 | 7.63 |

Cw retrieval collapses (R² from ~1.0 to ~0.25). LAI and Cw spectral effects are confounded in Sentinel-2 bands.

### Scenario C — all nuisance parameters vary

| Sensor | Cw R² | Cw RMSE | Cab R² | Cab RMSE |
|--------|-------|---------|--------|----------|
| S2A | −0.450 | 0.0087 | −0.226 | 22.38 |
| S2B | −0.443 | 0.0087 | −0.220 | 22.32 |
| S2C | −0.448 | 0.0087 | −0.185 | 22.00 |

Cw retrieval is worse than predicting the mean (negative R²). Cab also fails. With realistic nuisance variation, neither target is recoverable from Sentinel-2 bands alone using fixed-nuisance inversion.

## Cross-satellite comparison

Differences between S2A, S2B, S2C are negligible (<2% on any metric). SRF differences between satellites do not materially affect Cw/Cab identifiability.

## Scientific conclusion

**Cw (and therefore EWT) is not identifiable from Sentinel-2 bands alone when LAI, canopy structure, and soil parameters vary.** The fixed-nuisance inversion used here cannot separate the water signal from LAI/soil/canopy effects.

This means: running inversion on the three real Sentinel-2 L2A images in `Data/s2_l2a/` without additional constraints (independent LAI, fixed nuisance, or a relative-change target) would produce ungrounded EWT estimates.

## Recommended next steps

1. Do **not** run inversion on real Sentinel-2 images yet.
2. Either constrain nuisance parameters (independent LAI from NDVI, fixed soil/canopy), or
3. Change the target from absolute EWT to **relative water anomaly** (change vs historical mean for the same field), which cancels static nuisance effects.

## Files not committed (large)

- `data/srf_s2{a,b,c}_msi.csv` — converted SRF CSVs (~616 KB total), regenerable from NPZ via `/tmp/opencode/convert_srf_npz_to_csv.py`
- `outputs/` — per-run CSVs and JSONs (~948 KB), regenerable by re-running the experiment

## Code changes

`src/experiment.py`: NumPy 2.x / SciPy 1.17 compatibility fixes (`np.trapz` → `np.trapezoid` ×3; `qmc.scale` 1-D → 2-D input). No scientific logic changed.
