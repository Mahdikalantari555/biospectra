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


## Read-only real-data blocker audit — 2026-12-22

**Scope:** Read-only inspection of `/home/mahdi/RS/Thesis/Data/s2_l2a/` and `/home/mahdi/RS/Thesis/Data/RoI/` in `micromamba geo` (Python `3.11.18`, NumPy `2.4.6`, pandas `2.3.3`, rasterio `1.4.4`, git commit `6c044235bd20ba7abd71a37b3845ae205d51c1d2`). **NO F5 deployment, retrieval, or assimilation was run** (blocked by F1–F4 gates and the real-data blockers documented below). No raw GeoJSON or imagery was copied or committed.

### 1. Screening manifest & scene inventory (`/home/mahdi/RS/Thesis/Data/s2_l2a/`)
- `screening_report.csv`: 145 tile-`39RTQ` scenes screened (`2020-01-01` to `2021-12-31`, 73 Sentinel-2A + 72 Sentinel-2B, `status = ok` for all 145). Because `run_summary.json` set `scl_cloud_limit_fraction = 0.0` (0% cloud over the `301,808`-pixel 10 m RoI window), only **3 scenes** qualified and were downloaded (`cloud_mask_applied = false`). For context, `93/145` have `cloud_fraction <= 0.01` and `96/145` have `<= 0.05`.
- All 3 downloaded scenes are **Sentinel-2B** (`R049_T39RTQ`, descending orbit):
  - `sentinel_20200106_39RTQ_2T234503` — baseline `02.12`, STAC cloud `0.157%`, `s2:mean_solar_zenith = 56.276°`, `s2:mean_solar_azimuth = 160.278°`, `s2:reflectance_conversion_factor = 1.034310`
  - `sentinel_20200724_39RTQ_7T094453` — baseline `02.12`, STAC cloud `6.764%`, `s2:mean_solar_zenith = 19.731°`, `s2:mean_solar_azimuth = 120.956°`, `s2:reflectance_conversion_factor = 0.968569`
  - `sentinel_20211226_39RTQ_8T121313` — baseline **`04.00`** (reprocessed `2023-01-28`), STAC cloud `0.019%`, `s2:mean_solar_zenith = 56.701°`, `s2:mean_solar_azimuth = 161.888°`, `s2:reflectance_conversion_factor = 1.033586`
- Band files present in each scene: `blue`, `green`, `red`, `nir08` (`1471×1466`, `uint16`, 10 m), `rededge05/06/07`, `nir08a`, `swir16`, `swir22` (`735×733`, `uint16`, 20 m), `scl.tif` (`735×733`, `uint8`, 20 m), and `MTL.json`. All share `EPSG:32639` and origin `(233062.8546325174, 3443247.5766905327)` (non-integer 20 m grid offset; 10 m bands extend 10 m farther south than 20 m bands). `20211226` also has GDAL sidecars `blue.tif.aux.xml` and `swir22.tif.aux.xml`.
- `qa60` is listed in `run_summary.json` `bands`, but `qa60.tif` is absent from all 3 scene directories and from `download_manifest.csv` `bands`.

### 2. CRITICAL BLOCKER — Baseline `04.00` `+1000` radiometric offset (`2021-12-26`)
- GeoTIFF metadata on **all 3 scenes** report `scales = (1.0,)`, `offsets = (0.0,)`, tags `{'AREA_OR_POINT': 'Area'}` — **no `BOA_ADD_OFFSET` tag exists in GeoTIFFs or `MTL.json`**.
- `02.12` scenes (`2020-01-06`, `2020-07-24`) have `nodata = None`; `04.00` scene (`2021-12-26`) has `nodata = 0.0`. All bands are `uint16`, so negative DN values cannot appear (`neg = 0`, `zero = 0`).
- **Median DN comparison proves the PB 04.00 `+1000` offset is baked into `2021-12-26`:** vs winter `2020-01-06`, `2021-12-26` medians shift by `+1198` (`blue`: 544→1742, min 1042), `+1105` (`green`: 951→2056, min 1115), `+1250` (`red`: 1122→2372, min 1096), `+1028` (`rededge05`: 1559→2587, min 1117), `+534` (`rededge06`: min 916, 9 px ≤1000), `+446` (`rededge07`: min 923, 5 px ≤1000), `+508` (`nir08`: min 1040), `+437` (`nir08a`: min 876, 14 px ≤1000), `+1156` (`swir16`: min 989, 32 px ≤1000), `+1349` (`swir22`: min 1009).
- In `2020-01-06`, a few pixels exceed `10000` DN (3–19 px/band; max `16184` in `nir08`); `2020-07-24` and `2021-12-26` have `0` pixels `> 10000`.
- **Impact:** `biospectra/satellite/sentinel2.py` multiplies raw DN by `0.0001` without subtracting `1000` for `s2:processing_baseline >= "04.00"`, which would inject a **+0.10 reflectance bias** into every band of `2021-12-26`. The adapter must read `s2:processing_baseline` (or official `BOA_ADD_OFFSET` from `MTD_MSIL2A.xml`) and apply `(DN - 1000) * 0.0001` for PB ≥ 04.00 (and verify nodata=0 handling before offset subtraction).

### 3. CRITICAL BLOCKER — Missing view geometry (`tto`, `psi`) AND unparsed solar geometry
- Zero `MTD_TL.xml` or `granule_metadata.xml` files exist anywhere under `/home/mahdi/RS/Thesis/Data/` (only GDAL `.aux.xml` stats files were found).
- All 3 `MTL.json` files have `view:sun_elevation: null`, `view:sun_azimuth: null`, `METADATA.SUN_PARAMETERS: {null, null}`, and **no** `view:off_nadir` / `view:incidence_angle` / `view:azimuth` fields anywhere.
- **Additional adapter gap discovered:** `biospectra/satellite/geometry.py` (`scene_geometry`, lines 294–296) does **not** fall back to `properties["s2:mean_solar_zenith"]` or `properties["s2:mean_solar_azimuth"]` (which ARE populated in all 3 `MTL.json` files). Consequently, on all 3 scenes the adapter returns **all-NaN** for solar, view, and relative azimuth (`geometry_source = "missing"`, `geometry_complete = False`).

### 4. SCL class distributions (20 m, 538,755 pixels per scene)
- `2020-01-06`: `{2: 2713, 3: 199, 4: 220661, 5: 285897, 6: 7116, 7: 21737, 8: 428, 9: 4}` — clear `4+5` = `506,558` (`94.02%`); water `6` = `7,116`.
- `2020-07-24`: `{4: 258864, 5: 248640, 6: 526, 7: 28426, 8: 2241, 9: 58}` — clear `4+5` = `507,504` (`94.18%`); water `6` = `526`.
- `2021-12-26`: `{4: 72884, 5: 454902, 6: 10969}` — clear `4+5` = `527,786` (`97.96%`); water `6` = `10,969`.
- Note: `0.0` cloud fraction in `download_manifest.csv` reflects only the `301,808`-pixel 10 m RoI mask, not the full `735×733` chip.

### 5. RoI GeoJSON audit (`/home/mahdi/RS/Thesis/Data/RoI/`)
- **`Farms.geojson`:** `FeatureCollection`, **`crs = None`** (undeclared; 3D lon/lat coords), `490` `Polygon` features, `0` empty, `0` invalid. Projected area (EPSG:32639): min `2.273`, p25 `24.728`, median `25.204`, p75 `25.687`, max `34.633`, total `12,070.627 ha`. Unique `Farm` IDs `490/490`, unique `OGC_FID` `490/490`. Property keys: `Farm`, `OGC_FID`, `age` (403/490), `area`, `block` (20 blocks), `croptype` (`'نیشکر'`, sugarcane, 490/490), `cultivated`, `furrow_cou` (0/490), `management` (2), `office` (4), `shape_fact` (0/490), `status` (`402` `'داشت'` active, `87` `'آیش'` fallow, `1` `None`), `variete` (403/490, 8 varieties).
- **`Farms_subset.geojson`:** `FeatureCollection`, `crs = urn:ogc:def:crs:EPSG::4979` (3D WGS84), `32` `Polygon` features (all `32/32` `Farm` IDs match `Farms.geojson`; single block `'R11'`), `0` empty, `0` invalid. Projected area (EPSG:32639): min `23.195`, p25 `25.102`, median `25.559`, p75 `25.981`, max `26.695`, total `814.101 ha`. `status`: `26` active (`'داشت'`), `6` fallow (`'آیش'`); `age`/`variete` non-null `26/32` (4 varieties); `furrow_cou`/`shape_fact` `0/32`. (`3farms-dev.geojson` also exists with `3` features.)
- **Schema notes:** `prepare_inputs.py` defaults `--farm-geojson-crs EPSG:4326`; verify explicit 3D Z-stripping / CRS handling before masking.

### 6. Platform / SRF mismatch & F1–F4 gate blockers
- **Sentinel-2B vs Sentinel-2A SRF:** all 3 downloaded scenes are **Sentinel-2B**, whereas the only existing Exp 11/12 retrieval artifact (`frozen_s2a_20261221/model.joblib`) uses **Sentinel-2A** SRF (and is an underpowered 20k stand-in, not accepted F1). A Sentinel-2B SRF model (plus S2A model for the 73 S2A scenes in a full time series) is required.
- **Temporal density:** 3 scenes across 2 years is insufficient for F3 daily assimilation or H7 seasonal trajectories.
- **Upstream gates:** F1 (full training blocked pending F0/proposal gate), F2 (needs accepted F1), F3 (blocked by newly discovered `pipeline.py` defects in `fit_process_parameters`, `two_way_block_bootstrap_delta_rmse`, and `h2_evaluation` — see `experiments/13_kalman_smoother/FINDING.md`), and F4 (synthetic-only) all remain open.

## Per-Scene PB 04.00 Offset Fix & Exploratory S2B `St-5` Plausibility Check (`2026-12-22`)

- **Code & tests:**
  - Added `--boa-add-offset-pb04 FLOAT` in `experiments/15_khuzestan_deploy/prepare_inputs.py` so explicit DN offsets (e.g. `-1000.0`) are applied **per scene only where `s2:processing_baseline >= 4.0`** (preventing corruption of pre-PB04 `02.12` scenes in mixed series; omitting the flag still fails closed on PB ≥ `04.00`).
  - Added `test_boa_add_offset_pb04_applies_only_to_pb04_and_newer` in `experiments/15_khuzestan_deploy/tests/test_prepare_inputs.py`.
  - Regression test run: `/home/mahdi/micromamba/envs/geo/bin/python -m pytest -q experiments/15_khuzestan_deploy/tests experiments/13_kalman_smoother/tests studio-app/backend/tests/test_s2_meteorology_adapters.py` → **`39 passed, 107 warnings in 6.78 s`** (exit `0`).
- **Official angle metadata retrieved (gitignored):** downloaded AWS Earth Search `granule_metadata` (`MTD_TL.xml`) for the 3 local S2B `39RTQ` scenes to `experiments/15_khuzestan_deploy/data/angle_xml_20261222/`:
  - `sentinel_20200106_39RTQ_2T234503` ← `S2B_39RTQ_20200106_0_L2A` (`pb=02.13`, `471,952 B`)
  - `sentinel_20200724_39RTQ_7T094453` ← `S2B_39RTQ_20200724_0_L2A` (`pb=02.14`, `471,812 B`)
  - `sentinel_20211226_39RTQ_8T121313` ← `S2B_39RTQ_20211226_1_L2A` (`pb=05.00`, `466,664 B`)
- **Exploratory run (NO Khuzestan ground truth; NOT H7 seasonal acceptance):**
  - **Command:** `/home/mahdi/micromamba/envs/geo/bin/python experiments/15_khuzestan_deploy/run_exploratory_f5.py --out-dir experiments/15_khuzestan_deploy/outputs/exploratory_s2b_st5_20261222`
  - **Exit status / runtime:** `0` / `27.47 s`
  - **Model:** frozen S2B-matched `f1_st5_weiss_s2b_80460_20261222/model.joblib` (SHA-256 `087fbcecb8bd062a09370830668474baccaf59d9e6e41a8ba819df12c26c45f6`)
  - **RoI:** `Farms_subset.geojson` (`32` polygons, `EPSG::4979` Z-stripped to `EPSG:4326` → `EPSG:32639`; grid `737 × 734`, `20 m`)
  - **Artifacts:** `experiments/15_khuzestan_deploy/outputs/exploratory_s2b_st5_20261222/{summary.json,farms_subset_s2b_st5_exploratory.csv}`

### Scene Radiometric & Geometry QC (offset fix verified live!)
| Date | Local PB | Offset applied | QA-valid px | Geom-complete px | SZA / VZA / RAA [°] | `B4` med | `B8A` med | `B11` med |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| `2020-01-06` | `2.12` | `None` | 506,558 | **540,958 (100%)** | 56.24 / 6.71 / 133.57 | 0.1182 | 0.2886 | 0.2261 |
| `2020-07-24` | `2.12` | `None` | 507,504 | **540,958 (100%)** | 19.79 / 6.69 / 173.15 | 0.1284 | 0.3422 | 0.2195 |
| `2021-12-26` | `4.00` | **`-1000.0`** | 527,786 | **540,958 (100%)** | 56.66 / 6.78 / 131.92 | **0.1429** | 0.2270 | **0.2356** |

### Exploratory Farm-Median `St-5` S2B Retrievals (`n=26` `'داشت'`, `n=6` `'آیش'`)
| Date | Static `status` | `CWC_green` [kg m⁻²] (IQR) | `LAI` | `Cw` [cm] | `NDVI` | `NDII` | Non-pos CWC frac |
|---|---|---:|---:|---:|---:|---:|---:|
| `2020-01-06` | `'داشت'` (`n=26`) | `0.333` (`0.216`) | `1.01` | `0.0337` | `0.620` | `0.240` | `0.01%` |
| `2020-01-06` | `'آیش'` (`n=6`) | `0.207` (`0.030`) | `0.74` | `0.0291` | `0.561` | `0.144` | `0.00%` |
| `2020-07-24` | `'داشت'` (`n=26`) | `0.584` (`0.116`) | `1.50` | `0.0417` | `0.547` | `0.291` | `0.00%` |
| `2020-07-24` | `'آیش'` (`n=6`) | `0.674` (`0.398`) | `1.83` | `0.0418` | `0.593` | `0.339` | `0.00%` |
| `2021-12-26` | `'داشت'` (`n=26`) | `0.098` (`0.216`) | `0.19` | `0.0331` | `0.252` | `-0.011` | `0.69%` |
| `2021-12-26` | `'آیش'` (`n=6`) | `0.044` (`0.144`) | `0.12` | `0.0258` | `0.257` | `-0.092` | `0.69%` |

### Interpretation & Remaining Blockers
- **Software & radiometry PASS:** per-scene PB `04.00` offset removes the `+0.10` bias (`2021-12-26` `B4=0.143`, `B11=0.236` match winter `2020-01-06`), official `MTD_TL.xml` geometry covers `100%` of pixels, and non-positive CWC fraction is `0.00%–0.69%`.
- **Two important scientific caveats:**
  1. Static shapefile `status` (`'داشت'`/`'آیش'`) appears snapshot-dated: by `2020-07-24`, polygons labeled `'آیش'` actually show higher `NDVI` (`0.593 vs 0.547`) and `NDII` (`0.339 vs 0.291`) than `'داشت'`, consistent with crop-rotation/harvest-date mismatch vs shapefile creation date.
  2. Retrieved `Cw` (`0.026–0.042 cm`) approaches the upper region of the Weiss/SL2P leaf prior — thick-leaf sugarcane water content requires independent local Khuzestan field measurements (leaves vs stalks/sheaths separated!) before claiming transferability.
- **Strictly NOT H7 acceptance:** `3` scenes across `2` years cannot drive daily EKF/RTS assimilation or verify seasonal trajectories, irrigation timing, or field accuracy. Next concrete step: relax `scl_cloud_limit_fraction` (e.g., `<= 0.05` yields `96/145` scenes in `2020–2021`!) with per-pixel SCL masking to build a dense Khuzestan season, and pair with local field reference data.
