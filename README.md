# BioSpectra

PROSPECT-D + 4SAIL (PROSAIL) radiative-transfer modelling, inversion, and
Sentinel-2 raster processing for local, auditable research.

- **`studio-app/`** — the current application: FastAPI science backend,
  Persian RTL web UI, tests and docs. Start here: [`studio-app/README.md`](studio-app/README.md).
- **`openspec/`** — active change proposals and capability specs.
- **`docs/`** — development plan, implementation status, engine decision,
  and [water retrieval / relative water-status methods review](docs/water_retrieval_and_relative_status_methods.md).

## Fresh-clone quick start

```bash
# Backend (Python 3.11+)
cd studio-app/backend
python -m venv .venv
.venv/bin/pip install -e ".[science,raster,test]"
.venv/bin/pip install prosail==2.0.5
.venv/bin/uvicorn biospectra.api.app:app --host 0.0.0.0 --port 8765

# Frontend (second terminal; dev server proxies /api → :8765)
cd studio-app/frontend
npm install
npm run dev        # open http://localhost:5173
```

## Tests

```bash
cd studio-app/backend
.venv/bin/pytest -q                    # 112 backend tests
.venv/bin/python -m pytest ../tests -q  # 13 integration + scientific tests
```

## Notes

- `prosail==2.0.5` is GPLv3 — see
  [`docs/prosail_engine_decision.md`](docs/prosail_engine_decision.md) before
  distributing.
- The studio-app's built-in Sentinel-2 SRF is an **exploratory** Gaussian
  approximation for demos/tests only. The experiments (06–09, 17–20) instead
  convolve with the official ESA Sentinel-2 SRF v5 curves archived in
  [`experiments/shared/sentinel2_srf_v5/`](experiments/shared/sentinel2_srf_v5/README.md)
  (COPE-GSEG-EOPG-TN-15-0007 v5.0, with source hashes and validation).
