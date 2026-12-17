# Build BioSpectra Studio

## Why
The repository contains six historical implementations that should remain available as references while a single coherent, scientifically auditable application is developed. The product must combine a Python scientific core with a TypeScript interface and support PROSPECT-D + 4SAIL, constrained retrieval, experiments, uncertainty analysis, and satellite raster processing.

## What Changes
- Place all new product code under `studio-app/`; keep `studio/` as preserved historical snapshots.
- Establish Python backend and TypeScript frontend boundaries with typed local APIs.
- Use PROSPECT-D + 4SAIL as the canonical forward model through a tested adapter.
- Add a unit-aware parameter registry with active, fixed, and prior-constrained modes.
- Add debounced live simulation, hybrid LUT/global-to-local inversion, automated experiments, advanced uncertainty diagnostics, and satellite processing.
- Provide simple local job management, scientific exports, Persian RTL UI, and green/dark theme.

## Capabilities
- `physical-model`: canonical forward model, spectral conventions, SRF convolution.
- `parameter-registry`: parameter metadata, units, bounds, modes, validation.
- `inversion`: reproducible hybrid retrieval and fit diagnostics.
- `experiments`: designed, seeded, repeatable experiments.
- `uncertainty`: sensitivity, identifiability, multi-start, profile likelihood.
- `satellite-processing`: raster ingestion, masks, tiling, georeferenced outputs.
- `execution-management`: local job lifecycle, progress, cancellation, persistence.
- `studio-ui`: Persian RTL workbench, debounced controls, visualizations.
- `exports`: scientific and GIS outputs with provenance.

## Non-Goals
Cloud execution, multi-user collaboration, unsupported claims of parameter identifiability, synthetic results presented as field validation, or deletion of historical snapshots.

## Acceptance
The local app is documented and runnable; deterministic synthetic forward/inversion tests pass; SRFs and model versions are traceable; tiled raster outputs preserve geospatial metadata; manifests reproduce experiment configurations; and all historical snapshots remain intact.
