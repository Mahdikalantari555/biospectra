# BioSpectra

Research workspace for physically based retrieval of vegetation optical and biochemical traits from spectroscopy and Sentinel-2.

## BioSpectra Studio

The active application is being implemented as a local-first TypeScript frontend backed by a Python scientific engine. The approved forward model is PROSPECT-D + 4SAIL.

- [Studio development plan](docs/studio_development_plan.md)
- [Studio implementation status](docs/studio_implementation_status.md)
- [Backend setup](backend/README.md)
- [Frontend setup](frontend/README.md)
- [PROSAIL dependency and licensing decision](docs/prosail_engine_decision.md)

### Run locally

Start the backend in one terminal:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
uvicorn biospectra.api.app:app --host 127.0.0.1 --port 8765
```

Start the frontend in another terminal:

```bash
cd frontend
npm install
npm run dev
```

The PROSAIL package remains an optional dependency until the GPLv3 distribution implications are reviewed. The API and parameter registry can be explored without it; the physical forward simulation requires the pinned upstream engine.

## Current research direction

The active line is **leaf/canopy water retrieval**, with two distinct target tracks:
- **LSM:** sugarcane leaf sheath moisture (% wet basis), using local Khuzestan field observations if the 2020 data can be obtained.
- **EWT / Cw:** leaf equivalent water thickness, using PROSPECT/PROSAIL and public hyperspectral datasets.

LSM and EWT are not interchangeable.

## Research documentation
- [Research plan: LSM, EWT, time series and transfer](docs/research_plan_water_retrieval.md)
- [PROSPECT / PROSAIL practical guide](docs/prosail_guide.md)
- [Dataset catalogue](docs/datasets_water_retrieval.md)
- [Literature synthesis](docs/literature/research_synthesis.md)
- [Full-text catalogue](docs/literature/full_text_catalog.md)
- [Bibliography](docs/literature/references.bib)

## Experiments
- [01 — Sentinel-2 parameter identifiability](experiments/01_parameter_identifiability/README.md)
- [02 — Constrained inversion](experiments/02_constrained_inversion/README.md)

## GitHub Pages
The project overview is [index.html](index.html); a copy is also published from docs/index.html for repositories configured to publish from the docs folder.

## Research principles
1. Separate leaf-level, sheath-level and canopy-level water variables.
2. Treat PROSAIL as a forward model; inversion is a separate estimation problem.
3. Use official Sentinel-2 spectral response functions.
4. Test identifiability before building complex models.
5. Keep synthetic recovery, cross-domain transfer and local field validation separate.
