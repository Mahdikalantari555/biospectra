# BioSpectra Studio implementation status

**Current milestone:** Phase 1 — scientific backend foundation and first UI shell.

## Implemented

- Python package skeleton and local FastAPI application.
- Typed 15-parameter PROSPECT-D + 4SAIL registry with units, default values, model groups,
  physical guardrails and `free` / `fixed` / `bounded` / `prior` modes.
- Lazy adapter targeting upstream `prosail==2.0.5` with explicit PROSPECT-D selection.
- Spectral-response-function CSV loader and weighted band convolution.
- Health, parameter-registry and forward-model API endpoints.
- TypeScript/Vite Persian RTL interface with green/black theme, parameter sliders,
  220 ms debounced updates, connection state and spectrum plot.
- Tests for registry validation, SRF convolution, API contracts and mocked model adapter.

## Important limitations

- The upstream `prosail` package declares GPLv3. It is an optional dependency and is not
  vendored. Distribution compatibility has not been approved; see `prosail_engine_decision.md`.
- No official Sentinel-2 SRF file has yet been added. The SRF loader accepts the documented
  `band,wavelength_nm,response` format but scientific convolution awaits official curves.
- The real upstream PROSAIL package was not installed in the implementation environment.
  Adapter behavior was tested with a mocked module; a real forward-model integration test is
  still required after the dependency/license decision.
- Raster processing, inversion algorithms, uncertainty diagnostics and automated experiments
  are not implemented yet.

## Verification (initial implementation pass)

- Backend: `PYTHONPATH=src pytest -q` — **15 passed**.
- Backend syntax: `python -m compileall -q src tests` — **passed**.
- Frontend: `tsc --noEmit` — **passed** with TypeScript 5.8.3.
- Vite production build — **not run**; frontend npm dependencies have not been installed in this environment.
- Real PROSAIL execution — **not run**; only the adapter contract was verified with a mocked `prosail` module.
