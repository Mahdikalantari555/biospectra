# Implementation Tasks

## Phase 0 — Reconnaissance and contracts
- [ ] Inspect repository tree, branch/worktree, README, AGENTS.md, licenses, CI, tests, and six snapshots.
- [ ] Review dependency and license compatibility before reusing code.
- [ ] Create `studio-app/` scaffold; preserve `studio/`.
- [ ] Define API schemas, units, wavelength/reflectance conventions, and error taxonomy.

## Phase 1 — Scientific foundation
- [ ] Implement PROSPECT-D + 4SAIL adapter and pin/document dependency.
- [ ] Add authoritative SRF ingestion, validation, convolution, and provenance.
- [ ] Add model parity and physical-invariant tests.
- [ ] Implement unit-aware registry with active/fixed/prior modes.

## Phase 2 — Inversion
- [ ] Implement weighted spectral objective and explicit prior terms.
- [ ] Implement deterministic LUT/global initialization and bounded local refinement.
- [ ] Add hybrid orchestration, diagnostics, and full result manifests.
- [ ] Test identifiable synthetic recovery, noise, bounds, and failure modes.

## Phase 3 — Experiments and uncertainty
- [ ] Implement seeded sweeps, Latin-hypercube, noise repetitions, and algorithm comparisons.
- [ ] Implement Jacobian/scaled sensitivity, rank/conditioning, and correlation.
- [ ] Implement multi-start and profile-likelihood analysis.
- [ ] Document assumptions and limitations of uncertainty estimates.

## Phase 4 — Satellite processing
- [ ] Implement raster metadata inspection, band mapping, and mask composition.
- [ ] Implement bounded-memory tiled processing and preview workflow.
- [ ] Export parameter, quality, mask, and diagnostic GeoTIFFs with provenance.
- [ ] Test nodata, scale/offset, CRS, affine transforms, and tile equivalence.

## Phase 5 — Application
- [ ] Implement Python local API, typed TypeScript client, and local persistence.
- [ ] Implement simple job lifecycle, progress, cancellation, and logs.
- [ ] Build Persian RTL green/dark UI and debounced parameter workbench.
- [ ] Implement inversion, experiment, uncertainty, satellite, visualization, and export flows.

## Phase 6 — Hardening
- [ ] Add end-to-end local launch and synthetic workflow tests.
- [ ] Document installation, assumptions, SRF provenance, workflows, and limitations.
- [ ] Run format, lint, type, unit, integration, scientific, and frontend checks.
- [ ] Review security, licenses, CPU/memory behavior, and failure recovery.
- [ ] Review full diff; commit related implementation atomically and push.

## Definition of Done
- [ ] Requirements are implemented and tested.
- [ ] Synthetic experiment is reproducible from its manifest.
- [ ] Raster outputs preserve geospatial metadata and tile equivalence.
- [ ] UI is Persian RTL, green/dark, and race-safe under debounced updates.
- [ ] Local setup is documented and verified.
- [ ] No synthetic-to-real validation claims; historical snapshots retained.
