# API reference (`/api/v1`)

Error shape (all failures): `{error, message, details, detail}` with an
appropriate HTTP status (`validation_error` 422, `not_found` 404,
`conflict` 409, `forbidden` 403, `model_unavailable` 503, …). The `detail`
field mirrors `message` for backward compatibility.

## Core

| Method | Path | Purpose |
|---|---|---|
| GET  | `/health` | versions (app, `prospect-d-4sail`, `prosail-upstream-2.0.5`, registry), dependency versions, data dir |
| GET  | `/parameters` | unit-aware registry: id, symbol, Persian labels, min/max/default, group, mode rules |
| POST | `/forward` | simulate a spectrum. Body: `{settings, srf_id?, allow_exploratory?}` → `{model_id, model_version, wavelength_nm[2101], reflectance}` |
| GET  | `/srf` | SRF catalog: id, authority, version, n_bands, curve hashes |
| POST | `/srf/import` | register an SRF CSV from an allowed local path |
| POST | `/srf/upload` | multipart SRF CSV upload → registers + persists sidecar |

`settings` maps parameter id → `{value, mode, lower?, upper?, prior_mean?, prior_std?}`.
Mode-specific fields are rejected outside their mode; bounds must satisfy
`min ≤ lower ≤ value ≤ upper ≤ max`.

## Science

| Method | Path | Purpose |
|---|---|---|
| POST | `/synthetic` | seeded synthetic observation `{kind, noise_sigma, seed, label}` → values, weights, fingerprint, metadata |
| POST | `/inversions` | retrieval. Body: `{observation, settings, srf_id?, allow_exploratory?, optimizer?, wait?, compute_diagnostics?, title?}` → estimates, diagnostics, series, provenance, artifacts |
| POST | `/diagnostics` | sensitivity/rank/conditioning/correlations at given estimates |
| POST | `/uncertainty` | `analyses: ["multistart","profile"]` + their configs → dispersion and profile intervals with honesty labels |
| POST | `/experiments` | seeded design (`noise`/`lhs`/`algorithms`/`multistart`/`sweep`) → design, summary, cases, manifest, claim level |
| POST | `/experiments/reconstruct` | re-derive case grid from a manifest → `{reconstructable, missing[], expected_cases}` |

`wait=true` (default for science endpoints except experiments/raster) runs
synchronously and returns a `succeeded` record; otherwise a job record is
returned for polling.

## Jobs & runs

| Method | Path | Purpose |
|---|---|---|
| GET  | `/jobs` | active job records |
| GET  | `/jobs/{id}` | job record (state, progress, message, logs) |
| GET  | `/jobs/{id}/events` | Server-Sent Events stream of state changes |
| POST | `/jobs/{id}/cancel` | cooperative cancel (idempotent on terminal jobs) |
| GET  | `/runs` | run catalogue (`{runs: [...]}`) |
| GET  | `/runs/{id}` | full persisted record incl. result + artifacts |
| GET  | `/runs/{id}/exports` | artifact list `{name, size}` |
| GET  | `/runs/{id}/exports/{name}` | raw artifact bytes (CSV/JSON/Markdown/GeoTIFF) |

States: `queued → running → succeeded | failed | cancelled`.

## Satellite

| Method | Path | Purpose |
|---|---|---|
| POST | `/raster/inspect` | metadata for `{path}`: CRS, transform, bounds, nodata, scales/offsets, band info, warnings |
| POST | `/raster/upload` | multipart GeoTIFF/JP2 → stored under `data/uploads/` + metadata |
| POST | `/raster/process` | tiled retrieval. Body: `{raster_path, srf_id, bands, settings, optimizer?, mask?, tile_size?, preview?, outputs?, include_rmse?, allow_exploratory?, wait?, title?}` |

Process result: `{counts: {processed, masked, failed, skipped}, outputs:
{params: {id: filename}, rmse?, status, manifest}, warnings}`. Default is a
background job (exclusive per raster path); `wait=true` runs inline.
Outputs keep the source CRS/transform and use nodata −9999; status codes
−1 masked / 0 ok / 1 invalid / 2 error / 3 skipped; `raster_manifest.json`
records source geospatial metadata, SRF authority, settings and counts.

## Experiment artifacts

`parameters.csv`, `spectrum.csv`, `cases.csv`, `summary.csv`, `manifest.json`,
`report.md` — per-run under `data/runs/{id}/`.