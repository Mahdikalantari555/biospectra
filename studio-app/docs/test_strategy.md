# Test strategy

Three suites, one command each (backend venv is the runner for all):

```bash
cd studio-app/backend
.venv/bin/pytest -q                    # unit + API + jobs + science + raster (13 modules)
.venv/bin/python -m pytest ../tests -q  # integration + scientific (2 modules)
```

## Backend (`backend/tests/`, 112 tests)

| Area | Modules | What is proven |
|---|---|---|
| Registry & modes | `test_parameters.py` | units, defaults, mode validation (bounded interval, prior mean/std), unknown ids rejected |
| SRF | `test_srf_catalog.py`, parts of `test_api_v2.py` | convolution correctness, authority labels, import/upload, exploratory gating, curve hashes |
| Forward/synthetic | `test_api.py`, `test_api_v2.py` | physical spectrum (2101 pts, [0,1]), deterministic seeded synthetic, structured validation errors |
| Inversion | `test_truth.py`, `test_retrieval.py` | identifiable synthetic recovery, noise degradation, bounds respected, fixed-parameter handling, failure penalties |
| Uncertainty | `test_uncertainty.py` | sensitivity/rank/conditioning, multi-start dispersion, profile intervals + honesty labels |
| Experiments | `test_experiments.py` | all five designs, seeded repeatability, summary stats, manifest reconstruction |
| Raster | `test_raster.py` | metadata inspection, mask composition, nodata/scale/offset, CRS/transform preserved, **tile ≡ single-window**, status codes |
| Jobs | `test_jobs.py` | state machine, progress, logs, cooperative cancellation, exclusivity, restart → failed |
| API v2 contracts | `test_api_v2.py` | every endpoint's request/response shape, sync vs job paths, exports, error taxonomy |
| Storage/exports | `test_storage_exports.py` | run persistence, artifact lists, traversal guard, CSV/JSON/Markdown contents |

## Integration (`studio-app/tests/integration/`)

`test_local_workflow.py` — one continuous flow against the real FastAPI app:
health → registry → forward → synthetic (seeded) → inversion (recovery
asserted) → exports (parameters/spectrum/report/manifest) → diagnostics →
experiment (with manifest reconstruct check) → observation reconstruction →
run catalogue, plus the uncertainty-labelling assertions (no posterior
claims).

## Scientific (`studio-app/tests/scientific/`)

`test_synthetic_recovery.py` — engine-level honesty and determinism:

- adapter output is **bitwise identical** to direct `prosail.run_prosail`;
- same seed → identical synthetic observation and identical inversion result;
- physical invariants (bounded reflectance, finite spectra);
- multi-scenario recovery within tolerance, noise-driven degradation order;
- exploratory-SRF band inversions are flagged with Persian warnings.

## Frontend

`tsc -b` (strict) + `vite build` are part of `npm run build`; no runtime
test framework is used — API-level guarantees are covered by the suites
above, and race-safety is enforced structurally by `createSequencer`
(debounce + sequence tokens that discard stale responses).

## Determinism rules

- No wall-clock or unseeded randomness anywhere in science paths.
- Per-pixel raster seeds derive from `base_seed + row*width + col`.
- Tests avoid timing assertions; job tests use events/latches, not sleeps.
