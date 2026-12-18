# Implementation Tasks

## Phase 0 — Reconnaissance and contracts
- [x] Inspect repository tree, branch/worktree, README, AGENTS.md, licenses, CI, tests, and six snapshots.
- [x] Review dependency and license compatibility before reusing code.
- [x] Create `studio-app/` scaffold; preserve `studio/`.
- [x] Define API schemas, units, wavelength/reflectance conventions, and error taxonomy.

## Phase 1 — Scientific foundation
- [x] Implement PROSPECT-D + 4SAIL adapter and pin/document dependency.
- [x] Add authoritative SRF ingestion, validation, convolution, and provenance.
- [x] Add model parity and physical-invariant tests.
- [x] Implement unit-aware registry with active/fixed/prior modes.

## Phase 2 — Inversion
- [x] Implement weighted spectral objective and explicit prior terms.
- [x] Implement deterministic LUT/global initialization and bounded local refinement.
- [x] Add hybrid orchestration, diagnostics, and full result manifests.
- [x] Test identifiable synthetic recovery, noise, bounds, and failure modes.

## Phase 3 — Experiments and uncertainty
- [x] Implement seeded sweeps, Latin-hypercube, noise repetitions, and algorithm comparisons.
- [x] Implement Jacobian/scaled sensitivity, rank/conditioning, and correlation.
- [x] Implement multi-start and profile-likelihood analysis.
- [x] Document assumptions and limitations of uncertainty estimates.

## Phase 4 — Satellite processing
- [x] Implement raster metadata inspection, band mapping, and mask composition.
- [x] Implement bounded-memory tiled processing and preview workflow.
- [x] Export parameter, quality, mask, and diagnostic GeoTIFFs with provenance.
- [x] Test nodata, scale/offset, CRS, affine transforms, and tile equivalence.

## Phase 5 — Application
- [x] Implement Python local API, typed TypeScript client, and local persistence.
- [x] Implement simple job lifecycle, progress, cancellation, and logs.
- [x] Build Persian RTL green/dark UI and debounced parameter workbench.
- [x] Implement inversion, experiment, uncertainty, satellite, visualization, and export flows.

## Phase 6 — Hardening
- [x] Add end-to-end local launch and synthetic workflow tests.
- [x] Document installation, assumptions, SRF provenance, workflows, and limitations.
- [x] Run format, lint, type, unit, integration, scientific, and frontend checks.
- [x] Review security, licenses, CPU/memory behavior, and failure recovery.
- [x] Review full diff; commit related implementation atomically and push.

## Definition of Done
- [x] Requirements are implemented and tested.
- [x] Synthetic experiment is reproducible from its manifest.
- [x] Raster outputs preserve geospatial metadata and tile equivalence.
- [x] UI is Persian RTL, green/dark, and race-safe under debounced updates.
- [x] Local setup is documented and verified.
- [x] No synthetic-to-real validation claims; historical snapshots retained.
