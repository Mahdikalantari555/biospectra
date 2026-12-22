# BioSpectra Studio implementation status

**Current milestone:** Complete — all phases of
`openspec/changes/build-biospectra-studio` implemented, tested and documented.

## What exists today

- **`studio-app/backend/`** — FastAPI application (`/api/v1`) with the full
  science stack: PROSPECT-D + 4SAIL adapter (`prosail==2.0.5`, pinned),
  unit-aware 15-parameter registry (`free`/`fixed`/`bounded`/`prior`),
  SRF ingestion/validation/convolution with authority labels, weighted
  inversion (LUT/local/hybrid/DE/anneal) with diagnostics, uncertainty lab
  (sensitivity, conditioning, correlations, multi-start, profile likelihood),
  seeded experiment designs (noise/LHS/algorithms/multistart/sweep) with
  reproducible manifests, tiled GeoTIFF processing with masks/preview/status
  outputs, job lifecycle
  (`queued/running/succeeded/failed/cancelled` with progress, logs,
  cooperative cancel), run persistence and artifact exports.
- **`studio-app/frontend/`** — Vite + strict TypeScript, Persian RTL
  green/dark UI, hash router with six views (workbench, synthetic,
  uncertainty, experiments, satellite, results), registry-driven parameter
  controls with mode-specific constraints, inline-SVG charts, 250 ms
  debounce with sequence-token race safety, job progress/logs, artifact
  downloads.
- **`studio-app/tests/`** — integration workflow + scientific synthetic
  recovery suites (13 tests) in addition to the 112 backend tests.
- **`studio-app/docs/`** — architecture, endpoint reference, Persian usage
  guide, test strategy; `studio-app/README.md` quick start.

## Verification (final pass)

- `studio-app/backend/.venv/bin/pytest -q` → **112 passed**
- `.venv/bin/python -m pytest ../tests -q` → **13 passed**
- `studio-app/frontend`: `tsc -b` (strict, no errors) + `vite build` ✓
- Live smoke through the Vite proxy: health → forward → synthetic →
  inversion (recovery cab 55.09 / lai 4.46 vs truth 55 / 4.5) → exports →
  diagnostics → multi-start → experiment + manifest reconstruction; raster
  upload → inspect → tiled process (preview cap honoured, masked pixel
  counted) → manifest with source CRS/transform → output GeoTIFF verified
  (EPSG:32639, 10 m transform, nodata −9999, 32×32).

## Standing limitations (unchanged)

- The upstream `prosail` package declares **GPLv3**; it is an optional,
  non-vendored dependency pinned at 2.0.5. Distribution compatibility is
  still undecided — see `prosail_engine_decision.md`.
- The only built-in SRF is the **exploratory** Gaussian Sentinel-2
  approximation (`sentinel2-gaussian-exploratory`); production retrievals
  must import official tabulated SRFs. Outputs derived from exploratory SRFs
  carry warnings and `authority: exploratory` in their manifests.
- Synthetic recovery is a **software test only**
  (`claim_level: synthetic-recovery-software-test`); uncertainty outputs are
  method-specific local diagnostics, never a posterior. No synthetic-to-real
  validation is claimed anywhere.
- The six historical snapshots previously under `studio/` were removed from
  `HEAD` after `studio-app/` superseded them (recoverable from Git history at
  `1cddd39`; see `studio/README.md`).
