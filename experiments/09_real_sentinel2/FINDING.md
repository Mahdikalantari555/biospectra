# Experiment 09 — Finding

**Status: implementation and synthetic raster integration tests pass in GitHub Actions; real-scene inventory and execution pending.**

The pipeline reads Sentinel-2 L2A BOA rasters in the locked band order, uses native B11 20 m as the analysis grid, applies band-specific BOA offsets and quantification once, aligns reflectance bands once, and optionally applies SCL cloud/shadow/snow/saturation masking with a halo-aware cloud-edge buffer. It applies the frozen Experiment 06 candidate and hash-matched Experiment 08 kNN bundle, emitting CWC, NDMI, domain score, accepted mask and reason-code rasters.

A synthetic raster integration test checks the 20 m output grid, SCL masking and cloud-edge buffer. The multi-scene summarizer is windowed to bound memory, produces scene QA and optional GeoJSON zone summaries, and computes date-sorted temporal first differences without interpolation. Large-zone quantiles use a bounded random-priority reservoir; exact quantiles are retained below its capacity. It supports bare-soil, non-crop, post-harvest and sparse-canopy negative-control zones.

No real local scene inventory has been performed in this execution environment. No ground-truth CWC is available or assumed. Therefore there is no accuracy, crop-specific calibration or physiological stress claim. S2B/S2C transfer is exploratory because the frozen candidate was discovered with S2A SRF. Viewing geometry is recorded but not corrected. Negative-control CWC is a model response, not truth.
