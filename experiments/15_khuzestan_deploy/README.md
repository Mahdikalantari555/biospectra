# F5 input adapters — Sentinel-2 L2A + Open-Meteo

This directory contains the BioSpectra-side input adapter. It deliberately
reuses the interactive downloader in
`Mahdikalantari555/thesis_implementation/scripts/download_sentinel2_interactive.py`
and its GeoDataEngine/Microsoft Planetary Computer integration. It does not
introduce another STAC downloader.

## Data contract

- Sensor: Sentinel-2 MSI L2A, MPC collection `sentinel-2-l2a`.
- Required bands: blue, green, red, rededge05/06/07, nir08, nir08a, swir16,
  swir22, plus SCL.
- Common output grid: 20 m. Continuous reflectance is bilinear-resampled;
  SCL is nearest-neighbour only.
- GeoDataEngine writes source digital numbers without applying the Sentinel-2
  scale factor; its Sentinel mapping documents provider scale 0.0001. The
  adapter applies 0.0001 once by default. Verify source asset metadata before
  scientific release and prevent double scaling.
- SCL classes 4 and 5 are considered clear vegetation/bare-soil observations.
  Other classes are masked from retrieval input. The original SCL array is
  retained for audit.
- Meteorology: Open-Meteo Archive daily mean/min/max temperature, precipitation,
  FAO-56 ET0 and shortwave radiation. GDD is max(Tmean - base, 0), with base
  temperature explicit in metadata.
- Satellite and meteorology have separate time axes. Do not interpolate
  satellite observations into daily data.

## Execution

1. Install the GeoDataEngine checkout used by the thesis downloader and its
   dependencies in the same Python environment.
2. Run the existing interactive downloader from the thesis repository. Select
   the acquisitions needed for the study and use `--resolution 20`, requesting
   the ten bands plus `scl`. The downloader's default band list includes
   `qa60`; pass `--bands blue,green,red,rededge05,rededge06,rededge07,nir08,nir08a,swir16,swir22,scl`
   to keep the bundle minimal.
3. Install BioSpectra backend: `python -m pip install -e "studio-app/backend[test,raster,data]"`.
4. Build one bundle per farm (or homogeneous weather zone), using that farm's
   representative coordinate:

```bash
PYTHONPATH=studio-app/backend/src python experiments/15_khuzestan_deploy/prepare_inputs.py \
  --scene-root /path/to/s2_l2a_download \
  --latitude 30.0 --longitude 48.0 \
  --start 2020-01-01 --end 2025-12-31 \
  --out /path/to/farm_001_f5_inputs.npz
```

5. Inspect the adjacent metadata JSON and verify scene dates, CRS, union-grid
   transform/shape, scale, per-scene QA counts and weather coverage before
   running retrieval/assimilation. The NPZ contains grid CRS, affine transform,
   shape and resolution; do not discard these when exporting raster maps.

## Current limitations / next implementation work

- Each acquisition is warped to one deterministic 20 m union grid in the first
  scene's projected CRS. This preserves different clipped extents without
  inventing pixels; non-overlap is represented as NaN and invalid QA.
- Same-day overlapping tiles are currently rejected. Mosaic them explicitly
  before stacking rather than treating them as separate temporal observations.
- GeoDataEngine can produce slightly different per-band transforms from native
  10 m and 20 m assets. The adapter reprojects continuous bands with bilinear
  interpolation and SCL with nearest-neighbour; verify edge coverage and
  geolocation on the three real downloads.
- The downloader's scene-level cloud screen is separate from pixel-level SCL
  masking performed here.
- The 0.0001 scale is the common Sentinel-2 L2A DN convention; verify the source
  metadata/raster scales before scientific release and prevent double scaling.
- Solar geometry is read from MTL. View zenith/azimuth are read only when
  present in STAC properties retained by MTL; missing values are stored as NaN
  in `geometry_degrees` and flagged in metadata. The current downloader may
  not provide view azimuth. Do not impute nominal view geometry or run the
  physical retrieval until the geometry source is resolved.
- Open-Meteo coordinates are point forcing. For 32 farms, use farm centroids
  and retain each farm's own forcing file; do not reuse one coordinate for all
  farms without a spatial-sensitivity assessment.
- No CWC retrieval, Kalman assimilation, irrigation inference or scientific
  validation is performed by this input preparation step.

## Offline tests

```bash
PYTHONPATH=studio-app/backend/src pytest -q \
  studio-app/backend/tests/test_s2_meteorology_adapters.py
```

The Open-Meteo tests use synthetic fixtures and do not claim live API
verification. The Sentinel-2 raster adapter still requires integration tests
against the three already-downloaded scenes on the user's machine.


## Farm-boundary masking and GIS export

Pass `--farm-geojson /path/to/farms.geojson` to apply a farm polygon before the NPZ is written. A single-feature GeoJSON is accepted directly. For a FeatureCollection, also pass `--farm-id-field farm_id --farm-id KSC_01`. Input CRS defaults to EPSG:4326; override with `--farm-geojson-crs EPSG:32639` when needed. The geometry is reprojected to the analysis grid and rasterized with pixel-center inclusion (`all_touched=false`). The mask is applied to reflectance, SCL, QA and per-pixel angle layers; the NPZ retains `farm_mask` and the sidecar records the selection.

The module `gis_outputs.py` exposes `export_f5_gis_outputs(...)` for the downstream retrieval/assimilation arrays. Supply each variable as `(time, height, width)`, ascending dates, the bundle grid, farm mask, farm ID and units. It writes one multi-band GeoTIFF per variable (one date per band with date/unit tags), `farm_mask.tif`, `pixel_timeseries.csv` (projected and WGS84 pixel-center coordinates) and `gis_metadata.json` with SHA-256 checksums. Existing output directories are never overwritten.

The GIS exporter is an output component, not yet a full F5 retrieval/assimilation runner. Do not claim CWC maps until the frozen retrieval and F3 outputs are connected and validated.
