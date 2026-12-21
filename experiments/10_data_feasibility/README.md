# Experiment 10 — F0 data feasibility

Implements **only the F0 gate** in `docs/proposal/PROPOSAL_CWC_v0.3.md`.
It does not train models, tune parameters, or make scientific accuracy claims.

## Environment

Use the repository-mandated Fedora environment:

```bash
micromamba run -n geo python --version
micromamba run -n geo python -c "import sys; print(sys.executable)"
```

The script uses Python's standard library. No new dependency or environment is required.

## Run

Download the two GROUNDED EO CSVs and create an initial inventory:

```bash
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py \
  --out-dir experiments/10_data_feasibility/data/f0_$(date +%Y%m%d)
```

NSIDC downloads require an Earthdata bearer token. Set it in the shell; never put it in a file or command history:

```bash
export EARTHDATA_TOKEN='…'
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py \
  --download-nsidc --out-dir experiments/10_data_feasibility/data/f0_$(date +%Y%m%d)
```

The NSIDC option queries CMR by the DOI-backed collection IDs in `manifest.json`, downloads the advertised granules, and writes a source inventory. A token is not stored in logs or outputs.

Optional Sentinel-2 catalogue screening:

```bash
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py \
  --stac-screen --out-dir experiments/10_data_feasibility/data/f0_$(date +%Y%m%d)
```

STAC screening is attempted only when the downloaded SMAPVEX16 files expose usable date/latitude/longitude columns. It searches candidate L2A products in the +/-2-day window, checks whether each ground point lies inside the scene footprint, and records scene ID, acquisition time, platform, processing baseline, cloud-cover metadata and SCL asset presence in `s2_match_candidates.csv`. This is **not** pixel-level cloud-free match validation: the SCL raster must still be sampled at the ground footprint and exclusions recorded.

## Outputs

Each run writes a fresh directory containing:
- `f0_report.md`: source access, dataset inventory, schema/variable audit, CRO/GRA repeated-date screening and gate status.
- `f0_report.json`: machine-readable equivalent.
- `downloads/`: raw files (never commit).
- `source_inventory.json`: URLs, DOI, file sizes and checksums.

No raw data or run output belongs in Git. The repository-level ignore rules cover this experiment's data and outputs.

## Scientific safeguards

- GROUNDED EO's published S2 matchups are within +/-1 day; the F0 criterion remains >3 unique dates per site-year for CRO/GRA. Calendar-year grouping is a screening proxy, not a crop-season definition.
- SMAPVEX16 Manitoba in-situ vegetation and LAI are separate products. Iowa PALS is a separate aircraft product; do not infer Iowa in-situ LAI/vegetation ground truth from it.
- SMAPVEX VWC may include stems and other above-ground components. It must not be relabelled leaf-only CWC.
- AmeriFlux downloads require an account and intended-use declaration. Record the selected BASE/FLUXNET product, version, DOI and license.
- S2 STAC results are candidate scenes. An item containing an SCL asset does not prove that the matched ground pixel is cloud-free.
- ERA5-Land availability is a forcing check, not an independent CWC reference.
