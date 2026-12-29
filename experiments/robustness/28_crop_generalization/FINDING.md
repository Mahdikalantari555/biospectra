# Experiment 28 — Crop generalization candidates around Amirkabir

Executed 2026-12-29, priors-env Python 3.12.3, rasterio 1.5.2. Command:
`python experiments/robustness/28_crop_generalization/src/crop_generalization.py`
then `src/make_figures.py`. No commit/push/todo edit by this stream.

## Method
Existing Sentinel-2 scenes (9 dates in 2020: Jan, Feb, Mar, Apr, Jun, Jul,
Aug, Oct, Dec), 20 m grid, 100 m block medians. Sugarcane farm polygons
(490, dilated 40 m) excluded; farm union covers 56% of the cropped scene, so
outside-farm candidates lie mainly at scene edges. KMeans (k=7) on seasonal
NDVI profile + summer MNDWI + brightness. Classes are **phenology candidates,
not crop labels**. LUT v3.1 (Exp25, shape distance, 40 neighbours) applied to
block-median spectra on 2020-03-01, 04-05, 08-28, 10-17; flag from Exp25
expected-RMSE coefficients without the MLP-LUT disagreement term (documented
approximation). No field accuracy claim; no coordinates in figures.

## Calendar cross-check
Khuzestan wheat: planting Nov, peak greenness Feb-Mar, yellowing Apr, harvest
May; rice: planting May, peak Sep-Oct, harvest Nov (Shush County Sentinel-2
rotation study, Scientific Reports, doi:10.1038/s41598-026-57420-6, Table 2).
Candidate profiles match these calendars qualitatively.

## Candidate classes (100 m blocks, 1 block = 1 ha)
- Cluster 5 winter-cereal-like, 462 ha: NDVI Feb 0.56, Mar 0.52, Apr 0.44,
  Aug 0.17. Matches wheat/barley calendar; cannot separate wheat vs barley.
- Cluster 4 rice-like flooded summer, 725 ha: NDVI Jun 0.09 (flooded/bare),
  Aug 0.62, Oct 0.71, summer MNDWI 0.20 (highest). Matches rice calendar.
- Cluster 3 double-crop candidate, 401 ha: winter peak 0.55 (Feb) + summer
  peak 0.78 (Oct), Jun trough 0.09 — wheat-rice rotation-like.
- Cluster 1 sugarcane-like outside polygons, 603 ha: Aug NDVI 0.75, Oct 0.72,
  Dec 0.63; possibly other sugarcane/perennial, unlabelled.
- Cluster 6 summer crop, 518 ha: Aug 0.53, Oct 0.62, low MNDWI.
- Clusters 0/2 bare-bright and low-cover, 3070/1733 ha.

## Transfer test (median CWC kg/m2, spectral distance, uncertain share)
- Winter cereal candidate, 2020-04-05: CWC 0.253, CCC 0.476, distance 0.089
  (sugarcane ref 0.048), flag good/caution/uncertain 55/41/4%. Plausible
  magnitude, model knows it is less sure; senescence (Cbrown) is the risk.
- Rice-like candidate, 2020-08-28: CWC 0.783, CCC 0.477, distance 0.149
  (sugarcane 0.060), uncertain 68%. Flooded background is out-of-domain;
  flag correctly refuses confidence. Value must not be quoted as rice CWC.
- Double-crop candidate, 2020-08-28: CWC 0.774, distance 0.148, uncertain 69%.
- Sugarcane-like outside, 2020-08-28: CWC 1.264, distance 0.056, uncertain 82%
  (dense-canopy ill-posedness, same as farms 44% uncertain at peak).
- Bare/low-cover: CWC 0.01-0.04, mostly good flag — no false vegetation water.

## Verdict
Transfer is plausible for winter cereals at peak greenness with caution flag;
rice/flooded and double-crop summer spectra are out-of-domain and the
uncertainty layer detects it (distance 2.5x sugarcane, ~68% uncertain).
Next wave: add flooded-background endmember + cereal senescence prior to
synthetic training (multi-crop PGML), validate candidate labels against a
public land-cover product or user map knowledge, then re-test distance/flag.
