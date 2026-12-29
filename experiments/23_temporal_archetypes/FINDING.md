# Experiment 23 — Temporal archetypes and phenology-matched synthetic time series

Status: **executed and reviewed, 2026-12-27 night** (overnight stream 3).
Seed 20261227. Command:
`N_SYN=200 ~/workspace/RS/Thesis/data/priors-env/bin/python experiments/23_temporal_archetypes/src/run_temporal.py`
(priors-env Python 3.12.3, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1,
sklearn 1.10.0, prosail 2.0.5; geo env unavailable on this machine).
Runtime 148 s wall under parallel-stream CPU contention; exit 0.
Tests: `tests/test_temporal.py` 3 passed.
Outputs in `outputs/` (summary.json, archetypes.csv,
farm_year_phenology.csv, synthetic_trajectories.csv, seasonal_band_bias.csv,
spectral_distance_by_season.csv, variability_decomposition.csv,
regional_jumps.csv, farm_date_temporal.csv, anomaly_scores.csv);
Persian figures fig1–fig4 in `figures/`, visually checked.

## Real archetypes (490 farms × 96 dates, 980 farm-years)
KMeans on monthly NDVI profile + phenology metrics; k=3 by silhouette
(0.337 vs 0.327/0.304/0.273 for k=4/5/6):
- **Low-cover / late growth (22%)**: mean NDVI 0.17, Aug NDVI 0.08, weak
  late rise to Nov 0.20 — fallow, newly planted or long-bare farm-years.
- **Full season, autumn peak (42%)**: trough DOY 66, SOS 138, peak NDVI
  0.73 at DOY 291, still 0.62 in Nov.
- **Summer peak, autumn decline (36%)**: trough DOY 46, SOS 127, peak
  0.69 at DOY 221, EOS 295, Nov NDVI 0.38 — earlier cycle / autumn harvest.
Overall phenology medians: trough DOY 65 (IQR 50–95), SOS 137 (127–152),
peak 265 (236–296), peak NDVI 0.70, amplitude 0.52, largest ≤25-day NDVI
drop median −0.28. Farms are strongly asynchronous: a single seasonal
curve does not describe the population.
Variability: red-edge/NIR variance is mostly seasonal (53–55% date-mean
share), while visible/SWIR variance is mostly residual farm×date
(58–66%) with ~19–23% between-farm — soil/brightness heterogeneity
dominates visible/SWIR, canopy phenology dominates NIR.
Largest regional NDVI drop is the dust day 2020-09-02 (median ΔNDVI
−0.159, B2 median 0.096), ahead of harvest-period drops.

## Phenology-matched generator
200 synthetic farms × 20 dates. Archetype mixture (22/42/36) with
previous-season carryover, logistic growth/senescence, occasional harvest
drop; correlated LAI/Cab/Cw trajectories, Cm rising, Cbrown rising in
senescence, Car=Cab/ratio, soil-mixing fraction falling as canopy closes
(median ~0.67 early → ~0.42 peak; farm-mean spectra are mixtures),
wet-soil-darkened local bare-soil spectra, shadow darkening, seasonal sun
geometry, spectral noise, occasional blue-decaying haze. PROSAIL-D +
S2A SRF v5 via Exp17 ident utilities with precomputed SRF matrix.
Calibration iterations were needed: pure-canopy parameters are far too
green (peak NDVI bias +0.16) until archetype mixture + large soil
fraction + lower Cab are included — the same observation-model lesson
as Exp20, now in the time domain.

Validation vs real (seasonal medians): NDVI bias +0.047 early,
−0.064 growth, −0.030 peak, −0.029 late. B8 bias +0.006/−0.065/
−0.038/−0.005 (NIR still low in growth/peak — row structure/shadow
not fully captured). B11 bias within ±0.021. Shape spectral distance
to nearest real same-season spectrum: synthetic 0.070–0.083 by season
(mean 0.076) vs previous i.i.d. LUT synthetic 0.105–0.148 (mean 0.121)
vs real-to-real baseline 0.026–0.040 (mean 0.031). Phenology timing:
synthetic SOS median DOY 153 vs real 137, peak 249 vs 265, peak NDVI
0.61 vs 0.70, amplitude 0.32 vs 0.52 — timing close, amplitude still
compressed. Synthetic true CWC (area-weighted by soil fraction) peaks
at median ~0.32 kg/m², below the Exp20 retrieval scale; the generator
matches spectra better than it matches the CWC target definition, so
it is a trajectory/spectral prior, not yet a training set for absolute
CWC without reconciling the target convention.

## Temporal uncertainty + anomaly prototype
Farm-date Exp20 retrieval: median |ΔCWC| between consecutive dates
0.048 kg/m², p95 0.241; flag shares good/caution/uncertain
57/35/8% overall but 20/42/38% on the dust day (median expected RMSE
0.172 vs 0.107 overall). Median |ΔCWC| by flag: good 0.024, caution
0.081, uncertain 0.067; corr(|ΔCWC|, expected RMSE)=0.24 — uncertainty
tracks jumpiness, imperfectly.
Uncertainty-weighted anomaly score (negative deviation from farm
rolling median, divided by sqrt(expected-RMSE² + local MAD²)):
synthetic −35% two-date dip injection (240 injected farm-dates,
Jul–Oct) AUC 0.926 vs 0.909 for raw CWC deviation. The dust day is
**not** caught by the dip score (CWC does not dip; median score ~0) —
it is caught by the uncertainty flag instead. That division of labour
is the honest design: flag = "don't trust this date", score = "this
farm deviates from its own trajectory", and only the second links to
the original stress-anomaly topic. No stress ground truth is claimed;
injection is synthetic and the dust event is a known artefact.

## Limits / next step
Satellite-level + synthetic evidence only; no field accuracy, SL2P not
truth, Hajeb/Landsat untouched. Next: reconcile synthetic CWC target
convention with Exp20, add row-structure NIR brightening to close the
growth-season B8 gap, then use archetype-conditioned trajectories as
temporal prior/features for the hybrid MLP and stress-anomaly score.
