# Experiment 15 — Khuzestan deployment input preparation (F5)

**Status:** Input adapter implemented; automated CI PASS (9 tests, Python 3.11.18). Real scene integration on the owner's three downloaded Sentinel-2 acquisitions is NOT RUN in this agent session. No CWC retrieval or field validation is claimed.

## Owner-selected data sources

For this implementation the owner selected:
- Sentinel-2 MSI L2A from Microsoft Planetary Computer, downloaded by the existing interactive CLI in `Mahdikalantari555/thesis_implementation` through GeoDataEngine.
- Open-Meteo Archive daily data for mean/min/max temperature, precipitation, FAO-56 ET0 and shortwave radiation.

This replaces HLS/ERA5-Land as the primary F5 input sources. It does not change the proposal's scientific hypotheses, target definition or acceptance gates. ERA5-Land may be used for a separately documented comparison.

## Implemented code

- `biospectra.satellite.sentinel2.harmonize_scene`: reads ten Sentinel-2 bands plus SCL; applies the documented 0.0001 DN-to-reflectance scale once; warps continuous reflectance bilinearly and categorical SCL with nearest-neighbour to 20 m.
- `load_scene_series`: builds a deterministic 20 m union grid in the first scene's projected CRS, aligns different acquisition extents, retains uncovered pixels as NaN/invalid, sorts acquisitions by date and rejects duplicate dates (same-day tiles must be mosaicked first).
- `biospectra.temporal.meteorology.normalize_daily` and `fetch_daily`: validates complete UTC daily records, units, temperature consistency and non-negative precipitation/ET0/radiation; derives GDD from mean temperature and explicit base temperature.
- `experiments/15_khuzestan_deploy/prepare_inputs.py`: builds a non-overwriting NPZ bundle and JSON provenance sidecar. Satellite acquisition dates and daily weather dates remain separate. The bundle preserves CRS, affine transform, grid dimensions/resolution, SCL, QA validity, reflectance, forcing arrays, and acquisition geometry.
- View geometry is only populated when retained STAC properties contain view zenith/off-nadir and view azimuth. Missing view values remain NaN and are flagged; no nominal angles are silently substituted.

## Offline verification

- Synthetic raster fixtures cover native 10 m/20 m bands, SCL nearest-neighbour QA, different scene extents and duplicate-date rejection.
- Open-Meteo fixtures cover unit validation, GDD, missing dates and inconsistent temperature fields.
- F5 bundle fixture checks grid CRS/transform metadata, separate time axes, geometry missingness and overwrite protection.
- GitHub Actions run [50743529376](https://github.com/Mahdikalantari555/biospectra/actions/runs/50743529376), workflow `F5 input adapters`, commit `c9b158f7c9ee09fbdc397aa69846a0f375e07d6e`: **9 passed** on Python 3.11.18. The tests use synthetic raster/weather fixtures; 70 Rasterio PendingDeprecationWarnings were emitted. This verifies adapter contracts, not live MPC/Open-Meteo or real-scene correctness.

## Execution

Run the downloader from the thesis repository with the ten bands plus SCL and 20 m output. Then install the backend raster/data extras and execute:

```bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python \
  experiments/15_khuzestan_deploy/prepare_inputs.py \
  --scene-root /path/to/sentinel2_download \
  --latitude FARM_LAT --longitude FARM_LON \
  --start YYYY-MM-DD --end YYYY-MM-DD \
  --out /path/to/fresh/farm_f5_inputs.npz
```

Use one weather coordinate per farm (or justified homogeneous zone), not one arbitrary coordinate for all 32 farms.

## Scientific / integration blockers

1. Run the adapter against the owner's three already-downloaded scenes. Verify their actual band filenames, CRS, transforms, reflectance value range, SCL values and MTL metadata. The automated fixtures are synthetic and do not establish this.
2. Confirm STAC view zenith and azimuth availability. The current retrieval feature contract requires solar zenith, view zenith and relative azimuth. If view azimuth is absent, do not train/infer with invented geometry; obtain the official angle-grid metadata or revise and validate the observation operator.
3. Validate the 0.0001 scale against the exact MPC asset raster metadata and GeoDataEngine implementation version used for the download.
4. Same-day overlapping tiles are rejected rather than mosaicked. Add a deterministic same-day mosaic step if any farm intersects multiple tiles.
5. The union grid is based on downloaded scene extents, not a separately supplied farm raster grid. Before GeoTIFF map export, crop/mask to the exact farm polygon and preserve CRS/transform.
6. This is input preparation only. Retrieval inference, OOD/reason codes, daily EKF/RTS assimilation, irrigation inference, uncertainty calibration, raster export and H7 plausibility reporting remain to be integrated.
7. No local F5 data run or scientific acceptance has been performed. Open-Meteo live API access has not been tested in this agent session.

## Interpretation

This adapter is a reusable data-ingestion boundary, not a validated CWC product. Between-model spread remains uncalibrated. A successful CI run verifies software contracts only; it does not pass F5 or H7.


## GIS hardening addendum (2026-12-21)

Farm-boundary masking and a standard GIS export interface have been implemented. F5 optionally accepts one GeoJSON Polygon/MultiPolygon (or selects one feature by property/value), reprojects it to the Sentinel-2 analysis CRS and rasterizes it on the exact 20 m grid. Pixel-center inclusion is the default (`all_touched=false`). The mask is applied to reflectance, SCL, QA validity and per-pixel geometry before bundle serialization.

The GIS exporter writes one multi-band GeoTIFF per time-varying variable (ascending dates in band order, with date/variable/unit tags, CRS, affine transform and explicit float NoData), a farm-mask GeoTIFF, a tidy pixel/date CSV with projected and WGS84 pixel-center coordinates, and checksummed metadata. Output publication is staged and atomic; existing directories are not overwritten.

These are software/format contracts tested on synthetic fixtures only. No real Khuzestan farm polygon or CWC/uncertainty retrieval was processed; this does not establish H7 accuracy or complete the F5 assimilation runner.


### Automated verification update — 2026-12-21

- GitHub Actions run 50829171397: 10/10 S2/meteorology adapter tests and 11/11 F5 bundle/GIS tests passed on Python 3.11.18.
- The tests exercise exact-grid polygon rasterization in projected and WGS84 input CRS, explicit feature selection, masking of reflectance/SCL/QA/angle arrays, GeoTIFF CRS/Affine/date/unit/NoData contracts, and pixel-center CSV coordinates.
- During the audit, the serialized grid transform was confirmed to be Affine coefficient order `(a,b,c,d,e,f)`, not GDAL geotransform order. The GIS implementation was corrected to use `Affine(*transform)` consistently.
- This remains synthetic software verification. No actual Khuzestan farm polygon or Sentinel-2 bundle has been processed.
