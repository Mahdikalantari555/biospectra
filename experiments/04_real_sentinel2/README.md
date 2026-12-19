# Experiment 04 — Real Sentinel-2 retrieval

Pixel-wise PROSAIL-D retrieval from a prepared 10-band Sentinel-2 L2A BOA
reflectance GeoTIFF. The experiment supports a small end-to-end smoke run and
parallel processing of the selected valid pixels.

## Input contract

- One co-registered 10-band GeoTIFF in this exact order:
  B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12.
- Unitless BOA surface reflectance. Apply product-specific L2A quantification
  and BOA_ADD_OFFSET exactly once before creating the stack.
- Common 20 m grid, same CRS/transform/extent.
- SCL is deliberately not used for masking. Pixels are excluded only for
  source NoData, non-finite values, or reflectance outside [-0.1, 1.2].
- Geometry JSON with `tts`, `tto`, `psi` (degrees) using the PROSAIL
  relative-azimuth convention. Missing view geometry must not be guessed.

Example geometry file:

```json
{"tts": 32.0, "tto": 5.0, "psi": 120.0}
```

## Install

```bash
python -m pip install -e ".[test]"
```

## Smoke run

Run a complete pipeline check on at most 12 deterministically sampled valid
pixels. It uses the same inversion and output-writing code as the regular run.

```bash
python src/experiment.py --reflectance /path/to/boa_10band_20m.tif \
  --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --geometry /path/to/geometry.json --smoke --workers 8 \
  --out outputs/scene_smoke
```

The command validates the GeoTIFF band count/descriptions, CRS and transform,
and checks that the metadata and quick-look files were written successfully.
A successful smoke run verifies software execution, not retrieval accuracy.

## Full run

Process every valid pixel with eight workers by setting `--max-pixels 0`.
Progress logs include completed pixels, percentage, successful optimizer
solutions, processing rate, elapsed time and estimated remaining time (ETA).
The worker queue is bounded (at most two tasks per worker are pending), so a
full scene does not allocate one Future per batch. The default batch size is
128 pixels. The fixed Sentinel-2 SRF integration operator is precomputed once
per worker and reused across optimizer evaluations. Tune workers and batch
size with a representative 1,000-pixel pilot; CPU saturation does not imply
that adding more workers will improve throughput.

```bash
python src/experiment.py --reflectance /path/to/boa_10band_20m.tif \
  --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --geometry /path/to/geometry.json --max-pixels 0 --workers 8 --batch-size 128 \
  --out outputs/scene_full
```

For a bounded non-smoke pilot, retain the default `--max-pixels 1000` or set
another positive cap. Output directories must not already exist.

## Outputs and interpretation

The five-band GeoTIFF contains Cw (cm), LAI, derived leaf CWC (kg m-2), local
Cw standard error, and spectral-fit RMSE, plus quick-look PNGs and
`run_metadata.json`. Spectral-fit RMSE is not Cw retrieval RMSE. CWC uses
`Cw_cm * LAI * 10` and represents leaf water only; it excludes stems and
sheaths. No accuracy claim is supported without independent field EWT/CWC
reference measurements.
