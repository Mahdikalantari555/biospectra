# Experiment 18 — Frozen `LUT_top40` Khuzestan Presentation Package (2020–2021)

**Evidence class:** `real_s2_l2a_unvalidated_l1_l2` + `synthetic_prosail_d_nominal_comparison`.  
**No local Khuzestan field truth exists — NO accuracy claims are made anywhere in this experiment.**

## Purpose

Finalize a reproducible, presentation-ready real-data package over `/home/mahdi/RS/Thesis/Data/s2_output/` (97 Sentinel-2 L2A directories, 96 unique dates, tile `39RTQ`, 2020–2021) and all 490 polygons in `/home/mahdi/RS/Thesis/Data/RoI/Farms.geojson` (all treated as active; `status` attribute never used):

1. Full read-only data verification report (scene counts, dates, gaps, platforms, processing baselines, duplicate `2021-12-26`, `2020-07-14` `cloud_fraction > 0.05`, missing bands/QA60, `cloud_mask_applied=False`, SCL breakdown, `reflectance > 1.0`, CRS & polygon geometry).
2. Exact frozen Experiment 17 `LUT_top40` (`main_20261224`) per-pixel inference for anchor **`CWC_green = 10·Cw·LAI` (`kg m⁻²`)** and secondary **`CCC = 0.01·Cab·LAI` (`g m⁻²`)**, inverse-distance weighted spreads, nearest-neighbor standardized spectral distance (`recon_rmse_std`), and abstention flags (`CWC_green_sd_lut > 0.2888 kg m⁻²`, `q90` of Exp 17 `test_id_sigma003`).
3. Per-farm × per-date statistics (`n = 490` polygons × `97` scenes), plus both farm-mean-based regional time series and pooled-pixel regional series (with `n` valid farms/pixels per date).
4. Four presentation-ready PNG figures (plus one compact visual table card if helpful) and compact CSV/Markdown summary tables.

## Run Command

```bash
micromamba run -n geo python experiments/18_khuzestan_cwc_presentation/src/run_experiment.py \
  --out experiments/18_khuzestan_cwc_presentation/outputs/main_20261225
```

Outputs are written under gitignored `outputs/main_20261225/`. Inputs outside `outputs/` are strictly read-only.

## Files

- `PROTOCOL.md` — frozen model, threshold derivations, masking rules, unit correction log, and flagged archive anomalies.
- `FINDING.md` — scientific finding (updated with measured outputs after execution).
- `src/run_experiment.py` — orchestrator (`verify`, `lut_per_pixel`, `aggregate`, `plots`, `tables`).
- `src/verify_data.py` — read-only scene, metadata, band, SCL, reflectance, and `Farms.geojson` audit.
- `src/frozen_lut.py` — bit-for-bit faithful reproduction of Exp 17 `LUT_top40` using exact `cKDTree` retrieval.
- `src/plots.py` — presentation-ready PNGs (`a` map, `b` time series, `c` 12-panel real vs nominal PROSAIL-D, `d` domain-gap summary for B4/B8A/B11).
- `tests/test_exp18.py` — unit & exact-reproduction regression tests.
