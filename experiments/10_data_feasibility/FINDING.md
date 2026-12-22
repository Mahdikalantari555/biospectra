# Experiment 10 — F0 data feasibility

**Status:** **Real public data downloaded & MD5-verified (`2026-12-22`); F0 PARTIAL (NOT full PASS yet).** Offline tests: **20/20 passed** in `micromamba geo` (Python `3.11.18`, NumPy `2.4.6`, rasterio `1.4.4`). No Earthdata/API credentials are stored in Git, logs, or outputs.

## Research question

Can the exact public reference data and Sentinel-2 observations required by proposal v0.3 support the pre-registered H1–H7 tests without conflating leaf-only CWC, total vegetation water, LAI and ET?

## Verified execution (2026-12-22)

- **Output directory (gitignored):** `experiments/10_data_feasibility/data/f0_20261222/`
- **Checksums:**
  - **GROUNDED EO (Zenodo `10.5281/zenodo.14293472`):** 2/2 MD5 exact match:
    - `all_fiducial_reference_measurements.csv`: `7,424,650` bytes, MD5 `f103d80ab11761e0411ab9d8dfd4bbac`
    - `s2_l2a_matchups.csv`: `1,166,180` bytes, MD5 `b206bfd4e70580bf9e7204ddfa22ba9e`
  - **NSIDC SMAPVEX16:** **32/32 downloaded data files MD5 exact match** against their NSIDC `.xml` metadata (`SV16M_V` CSVs/KMZs, `SV16M_LAI` CSV/KMZ, `12/12` Manitoba PALS `.txt`, `12/12` Iowa PALS `.txt`). Only the redundant `SMAPVEX16_MB_v4.gdb.zip` file-geodatabase archive did not download (`missing_data_file`); all CSVs and KMZs are present.
  - **Security cleanup:** the pre-fix CMR `"data#"` substring filter matched `"metadata#"` links (including temporary `s3credentials` files). All 20 spurious metadata files (including all 4 `s3credentials` files) were deleted immediately after download, and `run_f0.py` was patched to require `rel.endswith("/data#")` and exclude `s3credentials` / `inherited` links.
- **Open-Meteo run status:** timed out during the initial 36m43s download run due to an uncaught `TimeoutError` (`run_f0.py` patched to catch `(urllib.error.URLError, TimeoutError, OSError)`). Live Open-Meteo forcing inventory remains **pending rerun**.

## Verified F0 Gate Table (2026-12-22)

| Gate | Status | Verified numeric evidence |
|---|---|---|
| `grounded_cro_gra_repeated_dates` | **pass (calendar-year proxy)** | `16,086` rows, `26` unique sites, `309` unique plots, `0` unparsed dates (`%d/%m/%Y`). `CRO=702`, `GRA=3,428` rows (typo `"woodyswetlands"` removed from `NLCD_GRA_CLASSES`). Eligible `>3` unique dates/year: **`116` site-years**, **`296` plot groups**. Crop-season boundaries not yet verified. |
| `grounded_s2_matchup_qa` | **pass** | `4,167` rows: **`4,160` `qa_valid`**, **`7` `qa_failed`** (`duplicate_matchup`). All `4,167` clear SCL (`4`: `2,770`, `5`: `1,397`), all `4,167` geometry-consistent, all `4,167` coordinate-joined (`1,537` unique plots). Categories: `CRO=162`, `GRA=1,067`, `other=2,938`. Bands: `min 0.0000–0.0556`, `max 0.4923–0.7772`. |
| `smapvex_reference_schema_and_units` | **partial (leaf-only rows found!)** | `SV16M_V_CropBiomass_Vers4.csv`: `1,400` rows, `312` sites, `13` dates (`2016-06-13` to `2016-07-21`). **Separate `PLANT_TYPE == "Leaves"` rows: `150`** (`Soybean=62`, `Canola=57`, `Corn=26`, `Black Bean=5`), `PLANT_WATER_CONTENT_AREA` `0.0076–2.3696` (median `0.336`; confirm units `kg m⁻²` from NSIDC user guide). **`148/150`** joined to `SV16M_V_FieldSites.kmz` (`800` sites, normalizing `14-2` ↔ `14-02`); **`137/150`** joined to same-day `SV16M_LAI_CropLAI_Vers3.csv` (`721` rows; `702` QC=1, `19` QC=2). `Whole` plant (`727` rows; `710` w/ coords; `648` w/ same-day LAI) and `Stems & Leaves` (`Wheat=113`, `Oat=30`) kept strictly separate. |
| `sentinel2_plus_minus_2_day_match` | **candidate_available (pixel SCL pending)** | CDSE STAC ±2-day query on the `148` coordinate-joined leaf-only samples returned **`168` candidate rows** matching **`113/148` unique leaf-only samples** across **`15` unique Sentinel-2A scenes** (`100%` `sentinel-2a`, **processing baseline `05.00`**, `168/168` have `SCL` asset). `delta_days`: `-2: 38`, `-1: 22`, `0: 44`, `+1: 17`, `+2: 47`. Saved to `s2_match_candidates_leaves.csv` (gitignored). **Pixel-level SCL raster sampling NOT yet run.** |
| `ameriflux_ne1_ne2_ne3` | **account_required** | DataCite DOI metadata verified `ok` for `US-Ne1` (`10.17190/AMF/1246084`), `US-Ne2` (`10.17190/AMF/1246085`), `US-Ne3` (`10.17190/AMF/1246086`), `publication_year=2016`; `download_status="account_required"` (no `AMERIFLUX_TOKEN`, downloader unimplemented). |
| `open_meteo_forcing_inventory` | **not_run (timeout)** | Timed out on live call; `TimeoutError` bug fixed in `run_f0.py`. Needs quick rerun. |
| `era5_land_site_forcing` | **optional_not_run** | Optional comparison/fallback only; Open-Meteo Archive is primary. |
| `direct_cwc_reference` | **candidate_identified** | SMAPVEX16 Manitoba `Vers4` separates `Leaves` (`n=150`) from `Stems` and `Whole` for Soybean/Canola/Corn/Black Bean (verify units + canola flowering exclusion against official user guide before H1). PALS (`12` MB + `12` IA) is 500 m aircraft microwave VWC, NOT leaf-only CWC. |
| `h1_testability` | **pending pixel QA & guide** | Potentially testable on SMAPVEX16 Manitoba `Leaves` (`113` footprint-matched S2A PB `05.00` candidates, plus `Whole` reported separately), pending user-guide unit confirmation, canola flowering filter, PB `05.00` `-1000` DN offset handling, and pixel-level SCL QA. |
| `h2_baseline_feasibility` | **feasible** | Verified on real MD5-checked GROUNDED EO matchups (`4,160` valid rows, `116` site-years, `296` plot groups). |

## Code fixes applied (2026-12-22)

1. `run_f0.py:182`: fixed CMR link filter (`rel.endswith("/data#")`, exclude `inherited` and `s3credentials`) so non-data metadata links are no longer downloaded.
2. `run_f0.py:446`: added `"site"` to `coord_mapping` (prevents `KeyError: 'site'` when `plot` is empty).
3. `run_f0.py:52`: removed `"woodyswetlands"` typo from `NLCD_GRA_CLASSES` (`"woodywetlands"` stays in `NLCD_OTHER_CLASSES`).
4. `run_f0.py:760`: caught `(urllib.error.URLError, TimeoutError, OSError)` in `fetch_open_meteo_daily`.
5. `scl_pixel_qa.py:43,57`: checked both `src.res[0]` and `src.res[1]`; switched `int()` to `math.floor()` for negative sub-pixel edge indices.
6. Added 2 regression tests in `tests/test_f0.py` (negative edge floor, missing `plot` coord join).

## Remaining static caveats (documented, not yet changed)

- `ameriflux_inventory` marks `gate_status="pass"` on DOI metadata reachability even when `download_status="account_required"` (downloader unimplemented).
- `h1_testable` in `build_report` still relies on column-alias presence rather than `PLANT_TYPE == "Leaves"` semantics.
- `infer_day_first_over_twelve` defaults ambiguous slash dates to `%m/%d/%Y`.
- `manifest.json` lists `era5_land` and `ameriflux_us_tw3`, whereas `run_f0.py` uses Open-Meteo and omits `US-Tw3`.
- Prior `STATUS.md` (`90dad7b`) falsely claimed `4167/4167` valid matchups (actual is `4,160` valid + `7` `duplicate_matchup` failures) and a Meeus check in F0 (does not exist in F0).

## Remaining F0 blockers before F1 full training

1. **Pixel-level SCL QA + PB `05.00` radiometry** on the 15 CDSE Sentinel-2A scenes for the `113` leaf-only SMAPVEX16 Manitoba matchups (note: PB `05.00` requires `-1000` DN `BOA_ADD_OFFSET`).
2. **Official SMAPVEX16 `SV16M_V` user guide check** to lock `PLANT_WATER_CONTENT_AREA` units (`kg m⁻²` vs `g cm⁻²` check) and canola-flowering exclusion rules.
3. **Open-Meteo live forcing rerun** (short timeout, representative CRO/GRA + Mead coordinates).
4. **AmeriFlux `US-Ne1/Ne2/Ne3` raw data download** (account/intended-use declaration required for H4/H5).
5. **Re-run GROUNDED EO screening** only if crop-season boundaries replace calendar-year grouping.

## Automated software verification

- **2026-12-22 (`micromamba run -n geo python -m unittest discover -s experiments/10_data_feasibility/tests -v`):**
  - Python `3.11.18`, NumPy `2.4.6`, rasterio `1.4.4`
  - **20 tests OK in 2.021 s** (1 rasterio `PendingDeprecationWarning`).
- **Artifacts (gitignored):** `experiments/10_data_feasibility/data/f0_20261222/{f0_verified_summary.json,s2_match_candidates_leaves.csv,grounded_matchup_qa.csv,downloads/,ameriflux/}`.
