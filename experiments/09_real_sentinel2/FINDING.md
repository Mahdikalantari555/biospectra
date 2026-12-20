# Experiment 09 — Finding

**Status: implementation and synthetic raster integration tests pass in GitHub Actions; real-scene inventory and execution pending.**

The pipeline reads Sentinel-2 L2A BOA rasters in the locked band order, uses native B11 20 m as the analysis grid, applies band-specific BOA offsets and quantification once, aligns reflectance bands once, and optionally applies SCL cloud/shadow/snow/saturation masking with a halo-aware cloud-edge buffer. DN=0 is treated as NO_DATA regardless of raster-driver nodata metadata. It applies the frozen Experiment 06 candidate and hash-matched Experiment 08 kNN bundle, emitting CWC, NDMI, domain score, accepted mask and reason-code rasters.

The SAFE input preparation tool discovers standard zero-padded band filenames, extracts product metadata, per-band BOA offsets and available mean sun/per-band viewing angles, and refuses to assume zero offsets for processing baseline 04.00 or newer if the offset list is absent. A synthetic SAFE fixture tests band discovery and offset/geometry extraction. A synthetic raster integration test checks the 20 m output grid, SCL masking, cloud-edge buffer and DN=0 nodata behavior.

The multi-scene summarizer is windowed to bound memory, produces scene QA and optional GeoJSON zone summaries, and computes date-sorted temporal first differences without interpolation. Large-zone quantiles use a bounded random-priority reservoir; exact quantiles are retained below its capacity. It supports bare-soil, non-crop, post-harvest and sparse-canopy negative-control zones.

No real local scene inventory has been performed in this execution environment. No ground-truth CWC is available or assumed. Therefore there is no accuracy, crop-specific calibration or physiological stress claim. S2B/S2C transfer is exploratory because the frozen candidate was discovered with S2A SRF. Viewing geometry is recorded but not corrected. Negative-control CWC is a model response, not truth.


## Post-implementation QA correction

Static review identified that rejecting DN=0 only after WarpedVRT interpolation was insufficient: when source rasters omitted nodata metadata, bilinear resampling could blend reserved zero-DN samples into apparently valid reflectance. The warp now explicitly uses source nodata=0 before interpolation and rejects source rasters that declare a conflicting nonzero nodata value. A regression integration fixture uses 10 m B2 data with a zero-DN patch warped to the 20 m B11 grid. This correction passed the synthetic 10 m-to-20 m regression integration test and full GitHub Actions run 41 (16-test suite). The subsequent full suite and CPU smoke also passed on commit `15bbd97` (run 43). It does not change the frozen Experiment 06 candidate or scientific protocol.
