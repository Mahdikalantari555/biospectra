# Experiment 36 — Landsat SRF + PGML stress-detection feasibility

Executed 2026-12-29, priors-env Python 3.12.3, numpy 2.5.5, sklearn 1.10.0,
prosail 2.0.5, seed 20261229, runtime 326 s. Tests 2/2 passed.
No field accuracy claimed; no stress-cause claim; Hajeb untouched;
no masking; no commit/push/todo edit (per task scope).

## SRF source and verification
Official USGS Spectral Characteristics Viewer workbooks downloaded to
`data/srf/landsat/` (`L8_OLI_RSR.xlsx`, `L9_OLI2_RSR.xlsx`, SHA-256 and
URLs in that folder's README) and converted to tidy CSVs. All 9 bands
present, peak response 1.0. Centroids match USGS nominal values, e.g.
L8 B5 NIR 864.6 nm (FWHM 27), B6 SWIR1 1609.1 (84), B7 SWIR2 2201.2 (186);
L9 nearly identical (864.6 / 1608.4 / 2201.1). Sentinel-2A comparison:
B8 broad NIR centroid 832.8 FWHM 104, B8A narrow 864.7 FWHM 19,
red-edge B5/B6/B7 present, B11 1613.7, B12 2202.4.

## Paired synthetic (same 20k PROSAIL hyperspectral spectra, v3.1 params)
Band differences pure canopy: Landsat NIR vs S2 B8A RMSE diff 0.0001
(centroids coincide), vs S2 broad B8 0.0058; SWIR1 diff 0.0020, SWIR2
0.0010; blue largest 0.0058 (Landsat B2 centroid 482.6 vs S2 492.7).
L8 vs L9 NIR identical to 4 decimals.
Quick PGML-style MLP (spectra+indices, aux Cw/Cab/LAI, weak augmentation,
4-seed ensemble, 0.25 analytic blend), 15k/5k split:
- Sentinel-2 clean CWC/CCC RMSE 0.129/0.271, stress 0.189/0.388
- Landsat-8 clean 0.135/0.340, stress 0.198/0.476
- Landsat-9 clean 0.133/0.345
Verdict: CWC transfers with only ~4% synthetic penalty (SWIR water bands
nearly identical); CCC pays ~25% because Landsat has no red-edge.
Landsat is a CWC/stress sensor for us, not a CCC sensor.
Approximation: Landsat observation-model endmembers mapped from S2 pool
bands by nearest equivalent band; fractions/shadow/dust shared.

## Real archive sample (490 farms, August dates 2015/2018/2020/2023/2025)
Farm zonal medians, qa_pixel clear, reflectance 0.0000275*DN-0.2,
LST 0.00341802*DN+149-273.15. Median CWC 0.62-0.98 kg/m2, NDVI 0.52-0.69,
LST 39.7-43.7 C — plausible August magnitudes, but CWC sits above the
Sentinel-2 peak-season farm mean (~0.83) and CCC 1.15-1.60 g/m2 is
clearly high vs S2 (~0.80): do not quote Landsat CCC absolutes.
Uncertainty flag with S2 coefficients marks 49-75% uncertain — the flag
needs Landsat-specific recalibration before use; nothing was masked.

## Stress-detection design (next step)
Per farm, harmonised Landsat 2013-2026 + Sentinel-2 2020-21 series:
score = uncertainty-weighted CWC drop vs farm phenology archetype
(Exp23) + LST anomaly vs same-date farm population (thermal adds the
water-stress signal optical lacks; Landsat-only asset). Output is
field-visit priority, not stress cause. Prerequisites: Landsat flag
recalibration on paired synthetic, cross-sensor CWC bias correction on
near-coincident 2020-21 dates, 30 m mixed-pixel erosion of farm polygons,
synthetic-injection AUC validation like Exp23 before any real claim.
