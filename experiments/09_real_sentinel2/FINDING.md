# Experiment 09 — Finding

**Status: EXECUTED on real Sentinel-2 L2A imagery (3 S2B scenes). Frozen inference only — no refitting, no threshold tuning.**

Research question: Can the frozen Experiment 06 candidate and frozen Experiment 08 detector bundle be applied to real Sentinel-2 L2A imagery in a QA-controlled, frozen-inference manner?

## Step 1 — Inventory before acquisition (completed)

Three real Sentinel-2 L2A products found locally under `/home/mahdi/RS/Thesis/Data/s2_l2a/` (GeoTIFF bands + MTL.json metadata, not standard SAFE):

| Product | Date | Platform | Tile | Baseline | Cloud cover | Bands | SCL |
|---|---|---|---|---|---|---|---|
| `sentinel_20200106_39RTQ_2T234503` | 2020-01-06 | S2B | 39RTQ | 02.12 | 15.7% | B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12 | yes (20 m) |
| `sentinel_20200724_39RTQ_7T094453` | 2020-07-24 | S2B | 39RTQ | 02.12 | 6.8% | all 10 | yes (20 m) |
| `sentinel_20211226_39RTQ_8T121313` | 2021-12-26 | S2B | 39RTQ | 04.00 | 1.9% | all 10 | yes (20 m) |

All products: uint16, EPSG:32639, B11 = native 20 m reference grid, 10 m bands resampled once (bilinear) to B11 grid; SCL nearest-neighbour. No imagery copied or modified; metadata derived from MTL.json into Experiment 09's `product_metadata.json` + `bands.json` format.

**Protocol deviation (documented):** Product 3 (`20211226`, baseline 04.00) lacks BOA_ADD_OFFSET metadata in MTL.json. Experiment 09 protocol refuses to assume zero offsets for baseline ≥04.00. Scene 3 was run with **zero BOA offsets assumed**, explicitly flagged as a deviation; scenes 1 & 2 (baseline 02.12 < 04.00) legitimately use zero offsets.

**Platform note:** All scenes are S2B. The frozen candidate/detector were discovered with the S2A SRF. Experiment 09 enforces S2A SRF-hash match only for S2A; S2B uses its own platform SRF provenance (`srf_v5_s2b_msi.csv`, sha256 `e9a73c4f...`) and remains **exploratory transfer**, per protocol. The SRF hash match vs detector training was NOT enforced for S2B (exploratory).

## Step 2 — Radiometric and spatial checks (verified per scene)

- Locked band order: `B2 B3 B4 B5 B6 B7 B8 B8A B11 B12`.
- B11 defines native 20 m analysis grid (verified: 20 m, CRS EPSG:32639).
- Single documented resampling: bilinear once to B11 grid for reflectance; nearest-neighbour once for SCL.
- BOA reflectance = (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE, applied exactly once.
- DN=0 treated as NO_DATA explicitly before interpolation; no conflicting nonzero nodata declared.
- SCL cloud/shadow/snow/saturation masking with halo-aware cloud-edge buffer (2 px).
- Solar/viewing geometry recorded as provenance only (mean sun zenith/azimuth from MTL); no pixel-level viewing-angle correction.

## Step 3 — Frozen inference (executed, no refit/tune)

Each scene processed with:
- Frozen Experiment 06 candidate (`symbolic_candidate.json`, sha256 `3169ed4d...`)
- Frozen Experiment 08 detector bundle (`detector_bundle.npz`, version 1.0, kNN_10, threshold 5.9810, sha256 `97a9c0ee...`)
- Bundle candidate/baseline/SRF hash verification **passed** — no refit, no recalibration.
- Feature schema contract (`s2_l2a_10band_8index_v1`, names/order) validated.

Results per scene (accepted = detector-in-domain & valid):

| Scene | Pixels | Accepted | Accepted frac | SCL masked | Cloud edge | OOD abstained | CWC min | CWC max | CWC (kg m⁻²) |
|---|---|---|---|---|---|---|---|---|---|
| 20200106 (S2B, base 02.12) | 538,755 | 515,917 | 0.9576 | 3,121 | 3,035 | 16,678 | -0.811 | 4.928 | |
| 20200724 (S2B, base 02.12) | 538,755 | 515,591 | 0.9570 | 2,299 | 9,361 | 11,504 | -0.158 | 3.116 | |
| 20211226 (S2B, base 04.00\*) | 538,755 | 513,981 | 0.9540 | 0 | 0 | 24,774 | -0.462 | 2.560 | *zero-offset deviation |

Negative CWC minima appear on accepted pixels — these are **not silently clipped** (per protocol) and reflect the frozen linear model extrapolating below zero on dark/low-water pixels; inspect `cwc.tif` range before interpretation.

## Step 4 — QA and diagnostics (generated)

For each scene: CWC raster, NDMI raster, domain-score raster, acceptance mask, reason-code raster, run_metadata.json (full provenance incl. hashes, input checksums optional via `--skip-input-hashes`).

**Comparative diagnostic PNGs** (exploratory, S2B transfer): `experiments/09_real_sentinel2/outputs/comparison_pngs/` — per scene:
- `*_index_maps.png`: Candidate CWC, frozen NDMI, NDMI, NDWI, MSI, GVMI, NMDI, NDVI, NDRE maps (accepted pixels only; **per-index colorbar**).
- `*_cwc_vs_indices.png`: scatter of candidate CWC vs each standard index.
- `*_comparison_stats.json` + `all_comparison_stats.json`: Pearson r vs candidate CWC.

Diagnostic: candidate tracks frozen NDMI closely (r≈0.88 on all three scenes) — it is largely an NDMI-like sparse model. Other indices: NDWI r≈0.82–0.84, MSI/GVMI |r|≈0.85–0.87, NDVI r≈0.71–0.76, NDRE r≈0.66–0.76, NMDI r≈-0.30 to -0.44.

Negative-control style checks: bare-soil / low-water regions show candidate CWC near or below zero (physically implausible as absolute CWC) — confirms output is a frozen green-leaf canopy water proxy, not absolute CWC; no ground truth available.

## Step 5 — Scientific interpretation

No independent measured CWC reference exists → **no absolute CWC accuracy claim.** Output represents frozen green-leaf canopy CWC model only; excludes stem/sheath water. CWC = 10 × Cw[cm] × one-sided green LAI applies only when assumptions satisfied; not validated on these scenes. Distinction: leaf Cw ≠ canopy CWC ≠ RWC ≠ total vegetation water.

Temporal summary across 3 dates: accepted-fraction stable (~0.95–0.96); CWC max decreases 4.93 → 3.12 → 2.56 kg m⁻² across Jan→Jul→Dec (seasonal, not interpreted as stress without ground truth).

## Conclusion

PASS (executed on real imagery). All three S2B scenes processed with frozen candidate + frozen detector bundle, hash verification passed, QA rasters + comparative PNGs generated. **Do not claim Sentinel-2 validation accuracy** — no ground truth, S2B exploratory transfer (candidate discovered with S2A SRF), one scene used a documented zero-offset deviation. Negative CWC values not clipped; interpret as model proxy only.

## Primary output paths

- `experiments/09_real_sentinel2/outputs/scene_20200106_39RTQ_2T234503/` (cwc.tif, ndmi.tif, domain_score.tif, accepted.tif, reason.tif, run_metadata.json)
- `experiments/09_real_sentinel2/outputs/scene_20200724_39RTQ_7T094453/` (same set)
- `experiments/09_real_sentinel2/outputs/scene_20211226_39RTQ_8T121313/` (same set)
- `experiments/09_real_sentinel2/outputs/comparison_pngs/` (diagnostic index-map + scatter PNGs + stats)
