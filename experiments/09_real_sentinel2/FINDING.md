# Experiment 09 — Finding

**Status: NOT RUN for real Sentinel-2 imagery (no local SAFE products). Synthetic integration fixtures PASS; frozen-bundle inference pipeline verified on a synthetic scene. No real-scene validation claimed.**

Research question: Can the frozen Experiment 06 candidate and frozen Experiment 08 detector bundle be applied to Sentinel-2 L2A imagery in a QA-controlled, frozen-inference manner (no refitting, no threshold tuning)?

## Step 1 — Inventory before acquisition (completed)

Searched the local repository for Sentinel-2 SAFE products (`.SAFE`, `manifest.safe`, `MTD_MSIL2A.xml`, `.jp2`, `.tif`, `.tiff`) under `data/` and the whole repo.

Result: **no local Sentinel-2 SAFE products exist.** `data/sentinel2_srf` contains only SRF reference files; no imagery. Other `.tif` files found are Experiment 04 retrieval outputs and a backend upload fixture, not Sentinel-2 L2A products.

Per the protocol: no real imagery was processed; all existing synthetic integration fixtures were executed; no real-scene outputs fabricated.

## Step 2 — Radiometric and spatial checks

The implementation (verified by code inspection and the passing synthetic integration test) enforces:

- Locked band order: `B2 B3 B4 B5 B6 B7 B8 B8A B11 B12`.
- B11 defines the native 20 m analysis grid (verified: 20 m resolution, CRS required).
- Single documented resampling operation: bilinear once to B11 grid for reflectance; nearest-neighbour once for SCL.
- BOA reflectance = (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE, applied exactly once.
- DN=0 treated as NO_DATA explicitly before interpolation (source nodata=0); source rasters declaring a conflicting nonzero nodata are rejected.
- SCL cloud/shadow/snow/saturation masking with halo-aware cloud-edge buffer.
- Metadata requires product_id, sensing_time, platform (S2A/S2B/S2C), processing_baseline, quantification_value, and offsets for all ten bands; refuses to assume zero offsets for baseline 04.00+.
- Platform-specific SRF provenance: S2A SRF hash must match the detector-training SRF (S2B/S2C exploratory).
- Solar/viewing geometry recorded as provenance only, not corrected.

Synthetic integration test (`test_synthetic_scene_pipeline_masks_clouds_and_preserves_20m_grid`) PASS: 20 m grid, SCL masking, cloud-edge buffer, DN=0 nodata, reason codes, all confirmed.

## Step 3 — Frozen inference

No real scene was processed, so no frozen inference on real imagery was performed. The pipeline's frozen-inference contract was verified on a synthetic 32×32 scene:

- Experiment 08 detector bundle (`detector_bundle.npz`, version 1.0, kNN_10) loaded successfully.
- Bundle candidate_sha256 `3169ed4d...`, baseline_sha256 `b238de74...`, srf_sha256 `6bbac657...` matched the frozen Experiment 06 candidate and baseline — **hash verification passed, no refit/recalibration**.
- Feature schema contract (`s2_l2a_10band_8index_v1`, feature names/order) validated.
- Synthetic scene results: 1024 pixels; 16 invalid/nodata (10 m B2 zero-DN patch blended into 20 m grid correctly masked); 1 SCL cloud + 4 cloud-edge buffered; remaining valid flat-spectrum pixels abstained as OOD (reason 4) — expected, since flat spectra are outside the PROSAIL training domain, and this matches Experiment 08's finding that the detector accepts most non-invalid spectra.
- 0 pixels accepted (all non-invalid spectra OOD). No CWC values emitted on the synthetic scene.
- Outputs generated: CWC, domain_score, NDMI, reason, accepted rasters + run_metadata.json.

This verifies the pipeline mechanics and frozen-artifact contract, not real-scene performance.

## Step 4 — QA and diagnostics

Not applicable to real imagery (none processed). The synthetic run exercised: CWC/NDMI/domain-score/reason/accepted raster emission, reason-code precedence (invalid > SCL > cloud-edge > OOD > accepted), QA counts mutually exclusive and summing to pixel count, and run_metadata.json provenance (candidate/baseline/detector SRF hashes, input checksums optional via --skip-input-hashes).

Negative-control zone types (bare_soil, non_crop, sparse_canopy, post_harvest) are supported by the time-series summarizer but were not applied to any real scene.

## Step 5 — Scientific interpretation

No CWC estimates were produced on real imagery, so no leaf Cw / canopy CWC / RWC / total vegetation water distinction can be evaluated on real data. The documented conversion `CWC [kg m⁻²] = 10 × Cw [cm] × LAI` (one-sided green LAI, leaf-water-only) is the target definition inherited from Experiment 06; it excludes stem/sheath water and is not claimed as absolute accuracy without independent reference.

No absolute CWC accuracy claim is made — no independent measured reference data exists.

## Conclusion

PASS (synthetic verification only). Real-scene Experiment 09 is NOT RUN because no Sentinel-2 L2A SAFE product is available locally. The inventory returned empty. All synthetic integration fixtures pass (9 passed), and the frozen-inference pipeline was verified end-to-end on a synthetic scene with hash-matched Experiment 06 candidate and Experiment 08 detector bundle. **Do not describe this as Sentinel-2 validation.** Real-scene execution requires acquiring a Sentinel-2 L2A SAFE product and re-running `prepare_safe_inputs.py` + `experiment.py`.

## Primary output paths (synthetic verification, /tmp — not committed)

- `/tmp/biospectra/exp09_synthetic_scene/scene_output/` (CWC, domain_score, NDMI, reason, accepted rasters + run_metadata.json)
- `/tmp/biospectra/exp08_detector_for_09/detector_bundle.npz` (Experiment 08 bundle used for the load check)

Committed Experiment 09 outputs: none (no real scene). Synthetic fixtures live in `experiments/09_real_sentinel2/tests/test_experiment.py`.
