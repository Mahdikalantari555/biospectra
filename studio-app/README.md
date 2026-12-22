# BioSpectra Studio (`studio-app/`)

Local, auditable PROSPECT-D + 4SAIL radiative-transfer workspace: forward
simulation, synthetic inversion, uncertainty/experiment labs, and tiled
satellite raster processing — with a Persian RTL green/dark web UI.

The six historical snapshots previously kept in `../studio/` have been removed
from `HEAD` (recoverable from Git history; see [`../studio/README.md`](../studio/README.md)).
All product code lives here.

## Quick start (fresh clone)

```bash
# 1) Backend
cd studio-app/backend
python -m venv .venv
.venv/bin/pip install -e ".[science,raster,test]"
.venv/bin/pip install prosail==2.0.5            # GPLv3 — see docs/prosail_engine_decision.md
.venv/bin/uvicorn biospectra.api.app:app --host 0.0.0.0 --port 8765

# 2) Frontend (second terminal)
cd studio-app/frontend
npm install
npm run dev                                      # http://localhost:5173  (proxies /api → :8765)
```

Production build: `npm run build` (outputs `frontend/dist/`, served by any
static server with an `/api` reverse proxy to the backend).

## Tests

```bash
cd studio-app/backend
.venv/bin/pytest -q                    # 112 backend tests
.venv/bin/python -m pytest ../tests -q  # 13 integration + scientific tests
```

Deterministic synthetic recovery, adapter parity (bitwise vs direct
`prosail.run_prosail`), raster tile-equivalence, experiment manifest
reconstruction and the full local workflow are all covered.

## Layout

```
studio-app/
├── backend/            FastAPI app + biospectra science packages
│   ├── src/biospectra/
│   │   ├── api/        routes, schemas, deps, service
│   │   ├── core/       config, errors, provenance
│   │   ├── models/     PROSPECT-D + 4SAIL adapter (prosail 2.0.5)
│   │   ├── observation/ spectral responses (SRF) + convolution
│   │   ├── parameters/ unit-aware registry (free/fixed/bounded/prior)
│   │   ├── inversion/  objective, optimizers, diagnostics, synthetic
│   │   ├── uncertainty/ sensitivity, multi-start, profile likelihood
│   │   ├── experiments/ designs, runner, reconstruct, labels
│   │   ├── satellite/  mask, tiled GeoTIFF processing, manifests
│   │   ├── execution/  job manager (queued/running/succeeded/failed/cancelled)
│   │   ├── exports/    CSV/JSON/Markdown/GeoTIFF artifacts
│   │   └── storage/    run records (data/runs/*.json) + artifacts
│   └── tests/          13 test modules (API, jobs, science, raster, SRF)
├── frontend/           Vite + vanilla TypeScript, hash router, 6 views
│   └── src/            api client, i18n (fa), components, features, app shell
├── tests/              integration/ + scientific/ suites (run with backend venv)
└── docs/               architecture, endpoints, usage, test strategy
```

## Key properties

- **Traceability** — every result carries provenance: software versions,
  `prospect-d-4sail` / `prosail-upstream-2.0.5`, registry version, SRF id +
  authority (`authoritative` | `exploratory`), seeds, timestamps.
- **Honest labels** — local covariance/interval outputs are labelled as
  method-specific diagnostics, never a posterior; synthetic experiments carry
  `claim_level: synthetic-recovery-software-test`.
- **Jobs** — `queued → running → succeeded | failed | cancelled`, with
  progress, logs, cooperative cancellation and persisted run records.
- **Geospatial safety** — tiled processing preserves CRS/transform/nodata on
  every output and is bit-equivalent to single-window processing (tested).
- **Race safety** — UI requests are debounced and sequenced; stale responses
  are discarded before touching the UI.
