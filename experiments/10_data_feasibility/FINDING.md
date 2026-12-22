# Experiment 10 — F0 data feasibility

**Status:** **Real public data downloaded & MD5-verified (`2026-12-22`); Open-Meteo verified (`7/7`); NSIDC `SV16M_V` units, canola flowering & upstream CSV anomalies audited; Planetary Computer `PB 02.12/03.00` proxy pixel-level SCL QA completed (`57` clean leaf-only matchups). F0 PARTIAL (external credential gates remain: CDSE `PB 05.00` verification & AmeriFlux `US-Ne1/Ne2/Ne3` raw download).** No Earthdata/API credentials are stored in Git, logs, or outputs.

## Research question

Can the exact public reference data and Sentinel-2 observations required by proposal v0.3 support the pre-registered H1–H7 tests without conflating leaf-only CWC, total vegetation water, LAI and ET?

## Verified execution (2026-12-22)

- **Output directory (gitignored):** `experiments/10_data_feasibility/data/f0_20261222/`
- **Environment:** `/home/mahdi/micromamba/envs/geo/bin/python` — Python `3.11.18`, NumPy `2.4.6`, pandas `2.3.3`, rasterio `1.4.4`.
- **Checksums:**
  - **GROUNDED EO (Zenodo `10.5281/zenodo.14293472`):** 2/2 MD5 exact match:
    - `all_fiducial_reference_measurements.csv`: `7,424,650` bytes, MD5 `f103d80ab11761e0411ab9d8dfd4bbac`
    - `s2_l2a_matchups.csv`: `1,166,180` bytes, MD5 `b206bfd4e70580bf9e7204ddfa22ba9e`
  - **NSIDC SMAPVEX16:** **32/32 downloaded data files MD5 exact match** against their NSIDC `.xml` metadata (`SV16M_V` CSVs/KMZs, `SV16M_LAI` CSV/KMZ, `12/12` Manitoba PALS `.txt`, `12/12` Iowa PALS `.txt`). Only the redundant `SMAPVEX16_MB_v4.gdb.zip` file-geodatabase archive did not download (`missing_data_file`); all CSVs and KMZs are present.
  - **Security cleanup:** the pre-fix CMR `"data#"` substring filter matched `"metadata#"` links (including temporary `s3credentials` files). All 20 spurious metadata files (including all 4 `s3credentials` files) were deleted immediately after download, and `run_f0.py` was patched to require `rel.endswith("/data#")` and exclude `s3credentials` / `inherited` links.
- **Open-Meteo run status:** **PASS (`7/7`)** in `open_meteo_inventory_20261222_verified.json` (`open_meteo_20261222_verified/`, `1m17s`, `timeout=60.0` with retries). The earlier `20s` attempt (`open_meteo_inventory_20261222.json`) timed out on 8-year payloads (`0/8`).

## Verified F0 Gate Table (2026-12-22)

| Gate | Status | Verified numeric evidence |
|---|---|---|
| `grounded_cro_gra_repeated_dates` | **pass (calendar-year proxy)** | `16,086` rows, `26` unique sites, `309` unique plots, `0` unparsed dates (`%d/%m/%Y`). `CRO=702`, `GRA=3,428` rows (`woodyswetlands` typo fixed in both `NLCD_GRA_CLASSES` and `class_category()`). Eligible `>3` unique dates/year: **`116` site-years**, **`296` plot groups**. Crop-season boundaries not yet verified. |
| `grounded_s2_matchup_qa` | **pass** | `4,167` rows: **`4,160` `qa_valid`**, **`7` `qa_failed`** (`duplicate_matchup`). All `4,167` clear SCL (`4`: `2,770`, `5`: `1,397`), all `4,167` geometry-consistent, all `4,167` coordinate-joined (`1,537` unique plots). Categories: `CRO=162`, `GRA=1,067`, `other=2,938`. Bands: `min 0.0000–0.0556`, `max 0.4923–0.7772`. |
| `smapvex_reference_schema_and_units` | **pass w/ upstream errata** | Official NSIDC `SV16M_V` documentation (`10.5067/PP14EED9ZOE2`) confirms `PLANT_WATER_CONTENT_AREA`, `TOTAL_DRY_BIOMASS_AREA`, `TOTAL_WET_BIOMASS_AREA` are **`kg m⁻²`** (`1 g cm⁻² = 10 kg m⁻²`), weights are **`kg`**, and `GROWTH_STAGE` is **BBCH**. `SV16M_V_CropBiomass_Vers4.csv`: `1,400` rows, `312` sites, `13` dates (`2016-06-13`–`2016-07-21`). Separate `Leaves` rows: **`150`** (`Soybean=62`, `Canola=57`, `Corn=26`, `Black Bean=5`); **`148/150`** joined to `FieldSites.kmz` (`800` sites, normalizing `14-2` ↔ `14-02`); **`137/150`** w/ same-day `SV16M_LAI_CropLAI_Vers3.csv`. **Two upstream NSIDC CSV bugs detected** (see section below); after excluding `2` corrupted `r`-site `Leaves` rows (`202r-3`, `202r-4`) and `19` additional Canola flowering rows (`BBCH 60–69`), **`129` clean `Leaves` rows** remain (`Soybean=62`, `Canola=36`, `Corn=26`, `Black Bean=5`). |
| `sentinel2_plus_minus_2_day_match` | **proxy pixel QA done (PB 02.12/03.00); CDSE PB 05.00 pending creds** | CDSE STAC ±2d: `168` candidate rows, `113/148` unique leaf-only samples, `15` S2A `PB 05.00` scenes (download requires CDSE S3 credentials). **Planetary Computer COG proxy** (`pc_proxy_scl_pixel_qa.csv`, `pc_proxy_scl_pixel_qa_summary.json`, `58.13 s`): `15/15` matched (`PB 02.12`: `161` rows; `PB 03.00`: `7` rows; `granule-metadata` present on `15/15`). Categorical 20 m pixel SCL: `3:1`, **`4:34`, `5:31`**, `7:1`, `8:41`, `9:52`, `10:4`, `11:1` (summer snow/ice false positive on cloudy `236-2`), `outside_scene:3` (`82-2`/`82-3` past `T14UNA` row 5490, covered by `T14UNV`). **`65/168` clear rows → `58/113` unique clear samples → `57` clean leaf-only matchups** after excluding `1` clear Canola flowering row (`224-3`, `2016-06-28`, `BBCH 63`; `0` bad-formula rows clear). |
| `ameriflux_ne1_ne2_ne3` | **account_required** | DataCite DOIs verified `ok` with exact Mead coordinates: `US-Ne1` (`10.17190/AMF/1246084`, `41.1651, -96.4766`), `US-Ne2` (`10.17190/AMF/1246085`, `41.1649, -96.4701`), `US-Ne3` (`10.17190/AMF/1246086`, `41.1797, -96.4397`), `publication_year=2016`, `rightsList=[]` in DataCite JSON (`CC-BY-4.0` per AmeriFlux site pages/manifest). Gate fixed to `metadata_ok_account_required` / `account_required` (raw download unimplemented, no `AMERIFLUX_TOKEN`). |
| `open_meteo_forcing_inventory` | **pass (7/7 verified)** | `open_meteo_inventory_20261222_verified.json` (`1m17s`, `timeout=60.0`): exact expected units (`°C`, `mm`, `MJ/m²`), contiguous UTC dates, zero NaNs, `tmin<=tmean<=tmax`, non-negative `P/ET0/Rs`, SHA-256 checksums. Multi-year `2016–2023` (`2,922` d) verified for `CRO_NEON_BLAN` (`P=8394.0`, `ET0=8496.8`, `GDD=17543.6`) & `US-Ne1` (`P=6641.9`, `ET0=9503.6`, `GDD=16987.7`); `2016` (`366` d) verified for `GRA_NEON_CPER` (`P=372.7`, `ET0=1329.7`), `CRO_NEON_KONA` (`P=947.6`, `ET0=1330.7`), `SMAPVEX16_MB` (`P=786.0`, `ET0=823.2`), `US-Ne2` (`P=1025.9`, `ET0=1173.6`), `US-Ne3` (`P=1025.9`, `ET0=1165.9`; identical `P` reflects shared ERA5 grid cell). |
| `era5_land_site_forcing` | **optional_not_run** | Optional comparison/fallback only; Open-Meteo Archive is primary. |
| `direct_cwc_reference` | **verified_leaf_subset_with_caveats** | `57` clean clear SMAPVEX16 Manitoba `Leaves` matchups (`Soybean=23`, `Canola=21`, `Corn=11`, `Black Bean=2`), `50/57` w/ same-day `PAI_TRUE` (`QC=1: 49`, `QC=2: 1`; `0` LAI duplicates). `PWC_AREA` (`n=57`): `0.0076–1.5736 kg m⁻²` (median `0.1445`, mean `0.3168`, Q1 `0.0467`, Q3 `0.4955`), i.e. **`0.00076–0.1574 g cm⁻²`** (median `0.0145`). PALS (`12` MB + `12` IA) is 500 m aircraft microwave VWC, NOT leaf-only CWC. |
| `h1_testability` | **conditionally_testable (small early-season n=57)** | Testable on `n=57` clean `Leaves` matchups using PC `PB 02.12/03.00` COGs + `granule-metadata` (no `-1000` DN offset) OR CDSE `PB 05.00` once credentials are provided (with `-1000` DN offset). **Key limitations:** `48/57` (`84.2%`) cluster in June 13–20 (July 5/11/12 are 100% clouded out; `PAI_TRUE` median `0.74`, IQR `0.32–2.10`, max `8.02`); `min \|delta_days\|`: `0d=30, 1d=1, 2d=26`. Must report `n=57`, date clustering, and `PB` provenance explicitly. |
| `h2_baseline_feasibility` | **feasible** | Verified on real MD5-checked GROUNDED EO matchups (`4,160` valid rows, `116` site-years, `296` plot groups). |

## Upstream NSIDC `SV16M_V_CropBiomass_Vers4.csv` audit findings (2026-12-22)

Independent formula verification (`|PLANT_WATER_CONTENT_AREA - (TOTAL_WET_BIOMASS_AREA - TOTAL_DRY_BIOMASS_AREA)| > 0.002 kg m⁻²`) uncovered **two systemic defects** in the released NSIDC `Vers4` CSV (also present in `Vers3`):

1. **`Whole` rows overwrite `PLANT_WATER_CONTENT_AREA` with wet biomass (do NOT use `Whole` directly!):**
   - `296/727` (`40.7%`) `Whole` rows fail the water-mass balance (max error `1.9727 kg m⁻²`; `Wheat=118`, `Soybean=61`, `Canola=57`, `Oat=30`, `Corn=25`, `Black Bean=5`).
   - Across `293` `Whole` rows with separated sub-organ rows, **`280/293`** have `Whole.PLANT_WATER_CONTENT_AREA == sum(part.TOTAL_WET_BIOMASS_AREA)` (forgetting to subtract dry biomass — e.g. `14-3 Corn 2016/07/17`: `2.7220` vs `sum(part PWC)=2.3797 kg m⁻²`, `+14.4%` upward bias); only `3/293` equal `sum(part.PLANT_WATER_CONTENT_AREA)`.
   - `310/727` `Whole` rows also have `TOTAL_DRY_BIOMASS_AREA ≈ TOTAL_DRY_BIOMASS_WEIGHT × (1 - OVEN_DRY_COR)` instead of dividing by the sampling area.
   - **Rule for F1/H1:** if reporting `Whole`-plant VWC separately alongside `Leaves`, recompute `sum(part.PLANT_WATER_CONTENT_AREA)` or `WET_AREA - DRY_AREA` for clean rows — NEVER use `Whole.PLANT_WATER_CONTENT_AREA` raw.
2. **Corrupted `2.0 - DRY_AREA` formula on 3 `r`-replicate site-dates (8 non-`Whole` rows):**
   - `105r-4` (`2016/07/11`, Wheat: `Heads`, `Stems & Leaves`), `202r-3` (`2016/06/13`, Canola: `Stems`, `Leaves`), and `202r-4` (`2016/07/11`, Canola: `Flowers`, `Fruit`, `Stems`, `Leaves`) all satisfy `PLANT_WATER_CONTENT_AREA == 2.0000 - TOTAL_DRY_BIOMASS_AREA` to machine precision (`max |diff| = 2.22e-16`), and several have `WET_WEIGHT < DRY_WEIGHT`.
   - None of `105r-4`, `202r-3`, `202r-4` appear in `SV16M_V_FieldSites.kmz`, so `0` enter the `148` coord-joined or `57` clean clear matchups, but they **must remain explicitly excluded**.
3. **Canola BBCH flowering (`60–69`) & `Vers3` vs `Vers4`:**
   - `Vers4` `Leaves` Canola (`n=57`): `28` pre-flowering (`<60`, incl. `1` corrupted `202r-3`), **`20` overlapping flowering `60–69`** (incl. `1` corrupted `202r-4`), `9` post-flowering (`>69`).
   - Only `1` Canola flowering row (`224-3`, `2016-06-28`, `BBCH 63`, `PWC_AREA=0.3942 kg m⁻²`) survived pixel SCL QA and is excluded per proposal v0.3.
   - `Vers3` (`154` `Leaves`) vs `Vers4` (`150` `Leaves`): `Vers4` dropped `202r-06`, `211-3`, `236-3`, `41-3` and renamed `202r-03`/`202r-04` to `202r-3`/`202r-4`.

## Code fixes applied (2026-12-22)

1. `run_f0.py:182`: fixed CMR link filter (`rel.endswith("/data#")`, exclude `inherited` and `s3credentials`) so non-data metadata links are no longer downloaded.
2. `run_f0.py:446`: added `"site"` to `coord_mapping` (prevents `KeyError: 'site'` when `plot` is empty).
3. `run_f0.py:52,279`: removed `"woodyswetlands"` typo from `NLCD_GRA_CLASSES` and wired `class_category()` directly to `NLCD_CRO_CLASSES` / `NLCD_GRA_CLASSES` (`woodyWetlands` stays in `NLCD_OTHER_CLASSES`).
4. `run_f0.py:760`: caught `(urllib.error.URLError, TimeoutError, OSError)` in `fetch_open_meteo_daily`.
5. `run_f0.py:898,964`: fixed `ameriflux_inventory` to return `"metadata_ok_account_required"` (not `"pass"`) when metadata is reachable without raw downloads, and kept `build_report` `ameriflux_ne1_ne2_ne3` as `"account_required"` with `metadata_status` recorded.
6. `scl_pixel_qa.py:43,57`: checked both `src.res[0]` and `src.res[1]`; switched `int()` to `math.floor()` for negative sub-pixel edge indices.
7. Regression tests updated/added in `tests/test_f0.py` (negative edge floor, missing `plot` coord join, `woodyswetlands` exclusion, AmeriFlux gate status).

## Remaining static caveats (documented, not yet changed)

- `h1_testable` in `build_report` still relies on column-alias presence rather than `PLANT_TYPE == "Leaves"` semantics.
- `infer_day_first_over_twelve` defaults ambiguous slash dates to `%m/%d/%Y`.
- `manifest.json` lists `era5_land` and `ameriflux_us_tw3`, whereas `run_f0.py` uses Open-Meteo and omits `US-Tw3`.
- Prior `STATUS.md` (`90dad7b`) falsely claimed `4167/4167` valid matchups (actual is `4,160` valid + `7` `duplicate_matchup` failures) and a Meeus check in F0 (does not exist in F0).

## Remaining external credential gates (NOT blocking initial F1 synthetic training)

1. **CDSE `PB 05.00` pixel-level verification** (requires CDSE account S3 keys; note PB `05.00` requires `-1000` DN `BOA_ADD_OFFSET`). Alternatively, F1/H1 may proceed explicitly using the public Planetary Computer `PB 02.12/03.00` COGs + `granule-metadata` (`15/15` verified available, no `-1000` DN offset) with processing baseline recorded.
2. **AmeriFlux `US-Ne1/Ne2/Ne3` raw BASE/FLUXNET download** (account + intended-use declaration required for F3 H4/H5, NOT required for F1 H1).
3. **Crop-season boundary verification** for GROUNDED EO (before final F3 H2).

## Automated software verification

- **2026-12-22 (`micromamba run -n geo python -m unittest discover -s experiments/10_data_feasibility/tests -v`):**
  - Python `3.11.18`, NumPy `2.4.6`, pandas `2.3.3`, rasterio `1.4.4`
  - **20 tests OK in 0.757 s** (1 rasterio `PendingDeprecationWarning`).
- **Artifacts (gitignored):** `experiments/10_data_feasibility/data/f0_20261222/{f0_verified_summary.json,s2_match_candidates_leaves.csv,grounded_matchup_qa.csv,pc_proxy_scl_pixel_qa.csv,pc_proxy_scl_pixel_qa_summary.json,open_meteo_inventory_20261222_verified.json,open_meteo_20261222_verified/,downloads/,ameriflux/}`.
- **Reference docs:** NSIDC `SV16M_V` (`10.5067/PP14EED9ZOE2`, https://nsidc.org/data/sv16m_v/versions/1) and `SV16M_LAI` (`10.5067/RY8S17GF8ZUH`); Zenodo GROUNDED EO (`10.5281/zenodo.14293472`); AmeriFlux Mead DOIs (`10.17190/AMF/1246084`, `1246085`, `1246086`).
