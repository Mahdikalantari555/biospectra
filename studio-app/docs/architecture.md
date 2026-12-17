# Architecture

## Layers

```
Browser (Persian RTL, hash router, 6 views)
   │  fetch, relative URLs
Vite dev server  ──/api proxy──►  FastAPI (uvicorn :8765)
                                     │
              ┌──────────────────────┼──────────────────────┐
              ▼                      ▼                      ▼
        Science core           Execution layer         Persistence
   inversion/diagnostics/    JobManager (4 threads,   RunStore (data/runs)
   uncertainty/experiments/  progress, logs,          JSON records + artifacts
   satellite (pure)          cancellation)            (traversal-guarded)
```

- **Science core is pure**: no FastAPI imports. The API layer adapts request
  schemas (`api/schemas.py`) into science objects (`api/service.py`).
- **Two execution paths**: synchronous (`wait=true` → HTTP200 with a
  `succeeded` record) and job-based (background thread, polled via
  `/jobs/{id}` or SSE `/jobs/{id}/events`). Both funnel through the same
  `_execute_*` functions returning `{"result": …, "artifacts": […]}`.

## Forward model

`models/prosail_adapter.py` wraps **prosail 2.0.5** (`prospect_version="D"`):
inputs are registry settings (value + mode), output is a `Spectrum` with
2101 samples on the 400–2500 nm grid, reflectance in [0, 1]. SRF convolution
(`observation/srf.py`) resamples to band observations only; spectral
observations reject `srf_id`.

## Parameter modes

| mode      | payload fields           | handling                                   |
|-----------|--------------------------|--------------------------------------------|
| `fixed`   | value                    | excluded from the search space             |
| `free`    | value (initial guess)    | bounded by registry minimum/maximum        |
| `bounded` | value, lower, upper      | hard clip; validated `min ≤ lower ≤ v ≤ upper ≤ max` |
| `prior`   | value, prior_mean, prior_std | Gaussian penalty term, kept **separate** from the spectral SSR in the objective |

The objective is `weighted_ssr + prior_terms`; failed simulations are
replaced by a fixed penalty (1e3). Optimizers: `lut` (deterministic grid +
best-k), `local` (bounded refinement), `hybrid` (LUT → local), `de`,
`anneal`. Seeds are explicit everywhere.

## Diagnostics & uncertainty (honesty rules)

- Sensitivity/rank/conditioning/correlations are computed from the weighted
  Jacobian at the solution — labelled as **local, method-specific** results.
- Multi-start dispersion and profile-likelihood intervals are **not**
  posterior credible intervals; every payload carries Persian labels saying
  so (`labels.uncertainty`, `labels.interval`).
- Synthetic experiments set `claim_level: synthetic-recovery-software-test`;
  nothing in the API or UI claims synthetic-to-real validation.

## Experiments

Designs: `noise`, `lhs`, `algorithms`, `multistart`, `sweep` — all seeded
and parameterised. Each run persists a **manifest** (settings, design,
versions, SRF hashes, seeds); `POST /experiments/reconstruct` re-derives the
case grid and verifies the manifest is reconstructable in this environment.

## Satellite pipeline

1. `POST /raster/inspect` (or `/raster/upload`) → metadata: CRS, transform,
   bounds, nodata, scales/offsets, band descriptions, warnings.
2. Band mapping (UI select or order-based auto-map) + mask composition
   (nodata, NaN, optional per-band range) + valid-pixel selection.
3. Bounded-memory processing: image split into `tile_size` windows (plus an
   optional preview cap), each window → PROSAIL retrieval → written with
   rasterio into pre-allocated outputs. Per-pixel seed =
   `base_seed + row*width + col` (deterministic regardless of tiling).
4. Outputs: one GeoTIFF per parameter (float32, nodata −9999), optional
   `rmse.tif`, `status.tif` (−1 masked / 0 ok / 1 invalid / 2 error / 3
   skipped), and `raster_manifest.json` (source geospatial block, SRF
   authority, settings, counts, warnings). CRS/transform/nodata of the source
   are copied to every output — tested for tile ≡ single-window equivalence.

## Persistence & jobs

- `RunStore` writes `data/runs/{id}.json` (state machine, timestamps,
  progress, logs capped at 2000 entries, error, result, artifacts, manifest
  reference) and refuses path traversal outside the run directory.
- `JobManager`: 4 worker threads, `queued → running → succeeded | failed |
  cancelled`, cooperative cancellation at safe boundaries, restart recovery
  marks orphaned runs `failed` (`ProcessRestart`).

## Frontend

- Hash router (`#/workbench|synthetic|uncertainty|experiments|satellite|results`).
- `api/client.ts` — typed client; `waitForJob` polls with backoff and returns
  the terminal record; errors surface as Persian messages from the API.
- Race safety: the workbench simulation goes through `createSequencer(250ms)`
  — debounce + monotonically increasing sequence tokens; responses that are
  stale when they arrive are discarded without touching the DOM.
- Shared lab state (`app/state.ts`): the last observation/fingerprint and
  truth are shared between views (workbench → synthetic → uncertainty).
- All user-facing strings live in `i18n/fa.ts`; charts are inline SVG
  (no chart library).
