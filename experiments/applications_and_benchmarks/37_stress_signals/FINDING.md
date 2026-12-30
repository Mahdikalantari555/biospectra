# Experiment 37 — Stress-signal methods, Landsat 8/9 unified + thermal

Executed 2026-12-29, priors-env Python 3.12.3, seed 20261229.
Claim boundary (user decision): application chapter only. Output is
anomaly / field-visit priority. No stress-type distinction, no cause
diagnosis, no ground-data claim. Hajeb untouched, no masking,
no commit/push/todo (task scope).

## Setup
Landsat 8/9 treated as one sensor (Exp36 SRFs nearly identical):
paired synthetic L8+L9 pooled for PGML-style CWC retrieval; uncertainty
flag recalibrated on Landsat synthetic (coef [0.513, 0, 0.087, 0],
90% interval coverage 0.92 synthetic, CWC RMSE 0.135).
Real farm series: 490 farms, 330,952 farm-dates, 746 dates
2013-04-04..2026-12-15 archive, QA_PIXEL clear bit, farm medians.
Flag shares good/caution/uncertain = 46.6/23.7/29.8% (vs 49-75%
uncertain with Sentinel-2 coefficients in Exp36).

Reuse from thesis_implementation
(`cropstress_agent/backend/app/detection/methods.py`):
`robust_zscore`, `isolation_forest_scores`,
`causal_temporal_deviation_scores` imported directly, not reinvented.
Growth-anomaly detectors there informed the baseline set.

Validation: synthetic injection on real series — 800 growing-season
farm-dates, 2 consecutive observations, CWC -0.25 kg/m2, LST +3 C,
NDVI -0.15, NDWI -0.12, EVI -0.10. AUC vs growing-season population;
detection = share above base 95th-percentile threshold.

## Ranking (AUC / detect obs1)
1. combined_temporal (CWC drop vs prev-3 median, uncertainty-weighted
   + LST rise vs prev-3): 0.897 / 56%
2. cwc_temporal alone: 0.874 / 52%
3. lst_temporal: 0.771 / 8%
4. lst_pop (same-date population anomaly): 0.765
5. cwsi_like: 0.765
6. combined archetype+population: 0.755
7. robust z-score (thesis_implementation): 0.700
8. NDVI deviation: 0.683; NDWI: 0.681; isolation forest (TI): 0.680
9. EVI deviation: 0.627
10. CWC drop vs own phenology archetype: 0.562 — weak; farm phenology
    shifts across ratoon cycles make own-archetype residuals noisy.
11. causal temporal deviation (TI, all-history baseline): 0.408 —
    worse than chance here; injected drop moves CWC toward the
    all-history median, so it looks *less* anomalous. Honest negative:
    that baseline design does not transfer to strongly seasonal CWC.

## What thermal adds
Temporal CWC alone 0.874 -> +LST temporal 0.897 and detection
52% -> 56% at first observation. LST population/CWSI-like alone
0.765. Thermal is a real second signal, not decoration; it is also
the Landsat-only asset vs Sentinel-2.

## Recommendation
Application-chapter method: uncertainty-weighted temporal CWC drop
(prev-3 median) + temporal LST rise, percentile-ranked per date as
visit priority, flag shown alongside, nothing masked. Next:
dust-day false-alarm check on S2 dust date cross-sensor, injection
magnitude sweep (smaller drops), and per-farm baseline restricted to
same ratoon phase. No stress-type claim at any stage.
