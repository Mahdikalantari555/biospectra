# Experiment 10 — F0 data feasibility

**Status:** Implemented; execution pending on the user's Fedora `micromamba geo` workstation.

## Research question

Can the exact public reference data and Sentinel-2 observations required by proposal v0.3 support the pre-registered H1–H7 tests without conflating leaf-only CWC, total vegetation water, LAI and ET?

## F0 scope

- Download and checksum the two GROUNDED EO CSVs from Zenodo record 14293472.
- Download the specified SMAPVEX16 Manitoba vegetation and LAI products, plus Manitoba and Iowa PALS products, through CMR/NSIDC using the user's Earthdata token.
- Inventory actual CSV schemas, dates, locations and available VWC/LAI fields.
- Screen GROUNDED EO CRO/GRA sites for more than three unique observations per site-year. Calendar-year grouping is explicitly provisional until the crop-season boundaries are verified.
- Query CDSE Sentinel-2 L2A STAC candidates within +/-2 days of available SMAPVEX16 sample dates and record whether an SCL asset is advertised.
- Record AmeriFlux and ERA5-Land access requirements and exact products to be downloaded in the subsequent F0 run.

## Pre-registered acceptance checks

1. Reproducible sample-to-Sentinel-2 match table with dates, coordinates, scene IDs, platform, processing baseline, cloud/SCL status and exclusion reasons.
2. Verified SMAPVEX field definitions and units; leaf-only versus stem-inclusive water variables remain separate.
3. Enough usable independent observations to evaluate the H1 retrieval and its uncertainty; no minimum sample count is fabricated here.
4. US-Ne1/Ne2/Ne3 flux/met access overlaps Sentinel-2 period, and ERA5-Land forcing variables are available for the relevant sites/dates.

## Known limitations before execution

- The GROUNDED EO publication record reports 81 sites and >16,000 measurements for 2013–2022; its S2 matchup CSV is reported as contemporaneous within one day. The code must still verify CRO/GRA repeated dates from the downloaded rows.
- NSIDC data access requires NASA Earthdata Login. Iowa PALS is not interchangeable with Manitoba in-situ vegetation/LAI data.
- AmeriFlux downloads require an account and intended-use declaration. Site catalogue availability is not equivalent to a completed local download.
- A STAC item with an SCL asset is not proof of a cloud-free pixel at the ground sample.
- ET tower data are functional evidence only; they do not measure CWC.
- No run, data download, match count, or scientific result is claimed in this pre-execution finding.

## Run command

```bash
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py \
  --out-dir experiments/10_data_feasibility/data/f0_$(date +%Y%m%d) \
  --download-nsidc --stac-screen
```

**Execution result:** NOT RUN in this agent session. This session has GitHub repository access but no shell access to the user's Fedora machine or Earthdata/AmeriFlux/CDS credentials.


## Automated software verification

- GitHub Actions run [50738012255](https://github.com/Mahdikalantari555/biospectra/actions/runs/50738012255), commit `ee1d2c602dfd859ddbc30c38a50f2b7021e5b7a8`: **12/12 standard-library tests passed** on Python 3.11.18; manifest JSON validation passed.
- Tests cover schema alias resolution, date parsing, CRO/GRA repeated-date screening, fail-closed schema behavior, pinned Zenodo MD5 selection, ZIP CSV extraction/path-traversal rejection, site-year de-duplication, point-in-polygon holes, and mocked STAC temporal/footprint matching.
- This is offline software verification only. No external dataset was downloaded, no remote service/authentication was tested, and F0 has **not** passed.
