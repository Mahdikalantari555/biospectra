# Experiment 04 — Real Sentinel-2 retrieval

Pixel-wise PROSAIL-D retrieval from a prepared 10-band Sentinel-2 L2A BOA
reflectance GeoTIFF. This code is implemented; the real-data run is intentionally
left to the workstation TODO because it requires local scenes and preprocessing.

## Input contract

- One co-registered 10-band GeoTIFF, in this exact order:
  B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12.
- Unitless BOA surface reflectance. Apply product-specific L2A quantification
  and BOA_ADD_OFFSET exactly once before creating the stack; do not reapply here.
- Common 20 m grid, same CRS/transform/extent, and a defensible cloud/shadow/
  snow/saturation/invalid-pixel mask. Invalid pixels should be nodata.
- Geometry JSON with `tts`, `tto`, `psi` (degrees) for the scene and the
  PROSAIL relative-azimuth convention. Missing view geometry must not be guessed.

Example geometry file:
```json
{"tts": 32.0, "tto": 5.0, "psi": 120.0}
```

## Run

```bash
python -m pip install -e ".[test]"
python src/experiment.py --reflectance /path/to/boa_10band_20m.tif \
  --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --geometry /path/to/geometry.json --max-pixels 1000 --starts 2 \
  --out outputs/scene_pilot
```

Set `--max-pixels 0` only after a successful pilot to process every valid pixel.
Outputs are a five-band GeoTIFF (Cw cm, LAI, derived leaf CWC kg m-2, local Cw
SE, spectral fit RMSE) plus quick-look PNGs and metadata. Spectral fit RMSE is
not Cw retrieval RMSE. Without independent field EWT/CWC references, no
accuracy/RMSE claim is supported.
