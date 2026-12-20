# Experiment 09 — Sentinel-2 L2A transfer

Prepare input paths and product metadata directly from a Sentinel-2 L2A SAFE product (no imagery is copied):

```bash
micromamba run -n geo python experiments/09_real_sentinel2/src/prepare_safe_inputs.py --safe /path/to/product.SAFE --out-dir /tmp/s2_inputs
```

The preparation tool discovers the 10 bands and optional SCL, extracts product ID, sensing time, platform, processing baseline, quantification value, per-band BOA offsets and available mean sun and per-band viewing angles. It refuses to assume zero offsets for processing baseline 04.00 or newer when the metadata offset list is missing. If the SAFE contains multiple granules, pass `--granule` with a unique granule-directory substring.

Run Experiment 08 first using its documented full synthetic design; the resulting `detector_bundle.npz` is the frozen deployable kNN domain detector. Input to the processing step is the generated band-path JSON, product metadata JSON, optional SCL raster, frozen Experiment 06 candidate/baseline and this Experiment 08 detector bundle. The B11 raster defines the native 20 m analysis grid. Other bands are warped once to that grid (bilinear; SCL nearest). BOA reflectance is calculated exactly once as (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE. Per Sentinel-2 product specification, DN=0 is always treated as NO_DATA even if a raster driver does not expose a nodata value.

Example:
```bash
micromamba run -n geo python experiments/09_real_sentinel2/src/experiment.py --bands-json bands.json --metadata product_metadata.json --scl SCL_20m.jp2 --detector detector_bundle.npz --out experiments/09_real_sentinel2/outputs/scene_<id>
```
Metadata must include product_id, sensing_time, platform (S2A/B/C), processing_baseline, quantification_value and offsets for every band. Outputs: CWC, domain score, NDMI, accepted mask and reason-code rasters plus run metadata. Inventory existing local inputs without processing with `micromamba run -n geo python experiments/09_real_sentinel2/src/experiment.py --inventory /path/to/data`. For S2A, the selected SRF hash must match the SRF used to train the Experiment 08 detector. S2B/S2C use their own platform SRF and remain exploratory transfers. Outputs are exploratory only; no CWC ground truth is assumed.

## Multi-scene and control-zone diagnostics

After producing separate immutable scene run directories, summarize their time series:

```bash
micromamba run -n geo python experiments/09_real_sentinel2/src/summarize_time_series.py \
  --runs experiments/09_real_sentinel2/outputs/scene_1 experiments/09_real_sentinel2/outputs/scene_2 \
  --zones-geojson zones.geojson \
  --out experiments/09_real_sentinel2/outputs/time_series_<unique>
```

The optional GeoJSON is interpreted as EPSG:4326 and should contain polygon features with `zone_id` and `zone_type` properties. Use `zone_type` values such as `bare_soil`, `non_crop`, `post_harvest`, `sparse_canopy` or `cloud_edge` for negative controls. Outputs include scene QA summaries, zone-level accepted-pixel summaries, and date-sorted first differences with acquisition gaps, and a temporal CWC-response plot when matplotlib is available. No interpolation is performed; adjacent pixels are not treated as independent samples; negative-control CWC values are diagnostic model responses, not ground truth. The summarizer reads rasters window-by-window and uses a deterministic, bounded random-priority reservoir (default 50,000 accepted pixels per zone) for approximate quantiles on large scenes; quantiles are exact when a zone has no more than the reservoir limit of accepted pixels.

## Radiometric convention

The implementation follows the [Copernicus Sentinel-2 MSI L2A Data Quality Report (April 2026, section 2.1)](https://sentiwiki.copernicus.eu/__attachments/1692737/OMPC.CS.DQR.002.03-2026%20-%20i96r0%20-%20S2%20MSI%20L2A%20-%20Data%20Quality%20Report.pdf): DN=0 is reserved for NO_DATA; for valid DN values, BOA reflectance is (DN + band-specific BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE. The offset was introduced at processing baseline 04.00. The implementation explicitly marks DN=0 as source nodata before bilinear warping so zero-valued pixels cannot contaminate neighboring 20 m reflectance; inputs declaring a different nonzero nodata value are rejected rather than silently mishandled. The parser reads offsets from product metadata and refuses to silently assume zero offsets for newer baselines.
