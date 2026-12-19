# Design: BioSpectra Studio

## Architecture
```text
TypeScript UI (Persian RTL, green/dark, debounced)
          | typed local API + progress events
Python API / orchestration / validation / persistence
          |
Scientific core: PROSPECT-D + 4SAIL adapter, SRF convolution,
parameter registry, LUT/global initialization, bounded local fit,
sensitivity, identifiability and uncertainty
          |
Geospatial services: raster I/O, masks, tiling, exports
          |
Local project manifests, logs, runs and artifacts
```

The frontend never implements physical equations. The backend is authoritative for model execution, retrieval, raster processing, and provenance.

## Repository Layout
```text
studio-app/
  backend/src/biospectra/{api,core,models,parameters,inversion,experiments,diagnostics,uncertainty,satellite,execution,exports,storage}/
  frontend/src/{app,components,features,i18n/fa,theme}/
  tests/{unit,integration,scientific}/
  docs/
  README.md
studio/  # historical snapshots; preserve unchanged
```
No new product modules belong at repository root.

## Scientific Contracts
- Canonical model: PROSPECT-D coupled with 4SAIL, isolated behind an adapter.
- Declare wavelength units (nm), reflectance convention, geometry convention, parameter units, and valid domains.
- Validate shapes, finite values, and physical output ranges; never silently clip invalid inputs.
- Convolve high-resolution spectra with validated, versioned tabulated sensor SRFs. Production retrieval must not substitute Gaussian approximations for authoritative SRFs.
- Record model and SRF versions/provenance; test adapter parity against a trusted reference.

## Parameters and Inversion
A single registry defines stable ID, label, unit, bounds, default, optimizer transform, mode, prior, and provenance. Fixed parameters are excluded from the free vector. Priors contribute explicit documented objective terms. Warn on weak identifiability.

Hybrid retrieval uses seeded LUT/global initialization followed by bounded local least-squares refinement. Report convergence, evaluations, residual metrics, objective components, active bounds, and warnings. Convergence is not proof of physical correctness.

## Experiments and Uncertainty
Support sweeps, Latin-hypercube designs, repeated noise realizations, multi-start, and algorithm comparisons. Persist seeds, noise assumptions, model/SRF versions, optimizer settings, software version, and inputs. Provide Jacobian/scaled sensitivity, rank/conditioning, correlations, multi-start dispersion, and profile likelihood. Label local covariance as a local approximation, not a posterior.

## Satellite Processing
Preserve CRS, affine transform, nodata, scale/offset, band metadata, masks, and provenance. Process large rasters in bounded-memory windows. Provide preview/sample execution and georeferenced parameter/quality/diagnostic outputs. Reject ambiguous band mappings.

## Execution and UI
Single-user local lifecycle: queued/running/succeeded/failed/cancelled, progress, structured logs, cooperative cancellation, persisted manifests. Persian RTL and green/dark by default. Debounce edits and discard stale responses. Clearly distinguish observations, simulations, residuals, masks, and uncertainty.

## Dependencies and Validation
Review licenses before copying historical code; avoid incompatible vendored code. Test registry/units, SRFs, physical invariants, model parity, synthetic recovery, optimizer failures, geospatial metadata, tiled equivalence, API/job lifecycle, RTL/debounce races, and full local workflow. Synthetic tests validate implementation, not real-world agronomic accuracy.
