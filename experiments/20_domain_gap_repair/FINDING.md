# Experiment 20 — Domain-gap repair: soil-mixing observation model + SL2P audit

Status: **executed and reviewed, 2026-12-26 night**. Seed 20261227,
n_train 40000/arm, LUT_top40, S2A SRF, Python 3.12.3
(`~/workspace/RS/Thesis/data/priors-env`). Real protocol unchanged:
490 farms × 96 dates (2020–2021), farm-mean spectra, SCL vegetation/bare
soil, compared with existing fastsl2p farm means. SL2P is a model, not
ground truth; no Khuzestan accuracy is claimed.

## SL2P audit (why it reads higher, and what not to copy)
SL2P is a tiny neural net (8 bands B3,B4,B5,B6,B7,B8a,B11,B12 + 3 geometry
cosines → 5 tansig hidden units → 1 output, separate net per variable)
trained on 41,472 PROSAIL cases with a global prior: LAI mode 2,
Cab 20–90 (floor 20), leaf water tied to dry matter (relative water
~75%, implied Cw mode ≈0.015), ALA≈60° spherical, hspot 0.1–0.5,
7 reference soils × scalar brightness. Sources: Weiss, Baret & Jay
ATBD S2ToolBox v2.1; fastsl2p docs; Djamai et al. 2019 (SL2P CWC slope
0.42, bias −0.37 kg/m² on SMAPVEX16 crops); Fernandes et al. 2023.
Consequences on our data: (1) bare-soil floor CWC≈0.30 kg/m² ≈ training
prior mean (measured here: NDVI<0.15 farms SL2P 0.344 vs ours 0.031);
(2) separate nets are mutually inconsistent — implied leaf water
CWC/LAI ≈0.041 g/cm², outside the sugarcane range, while ours ≈0.019;
(3) wet-soil SWIR darkening is not modelled (scalar soil brightness),
so irrigated bare/low-cover soil inflates CWC; (4) dust flag is weak
(14% flagged 2020-09-02 vs our abstention ~98%). Defensible parts we
adopted: real per-scene geometry, dropping B2/B8, pixel-level thinking.
Not copied: Cab floor, Cw–Cm tie, spherical ALA, global LAI prior,
separate inconsistent outputs, any global rescaling toward SL2P.

## What was tried (all arms reported, same protocol)
1. Distance/band variants on Exp19 LUTs: standardized distance is worst;
   raw reflectance, shape-normalized, and red-edge/SWIR subsets improve
   ranking (farm Spearman 0.958→0.979) and scale modestly.
2. Pixel-level inversion (6 key dates): peak-season CWC 0.30→0.40–0.43;
   farm-mean-spectrum inversion is part of the underestimation (Jensen /
   bare patches), but not all of it.
3. Prior v2 (flat free Cw/Cab targets, wider Cm, small hspot, erectophile
   lidfa, local soil, real geometry, 40k LUT): CWC 0.219→0.363 (shape),
   CCC 0.368→0.438, ranking 0.961/0.991.
4. SL2P-like prior arm: no better than v2 (CWC 0.345 shape) — the SL2P
   scale does not come from its prior alone.
5. **Domain randomization — bare-soil spectral mixing** (training spectra
   mixed with real local bare-soil spectra, fraction ~Beta(1.2,3),
   mean 0.29; targets area-weighted): the big lever. Ablation: mixing
   alone ≥ mixing+shadow+haze; shadow/haze alone small. Sensitivity:
   weak/strong mixing both work (CWC 0.41–0.45), so it is not a tuned
   knife-edge. Independent check: pixel NDVI<0.2 fraction inside farms
   averages 0.10–0.26 in season, 0.78 early — mixing fraction is physical.
6. ExtraTrees/MLP on the same randomized training set: similar to LUT
   (CWC 0.391/0.396), no advantage; LUT kept for spread/abstention.

## Final model and results
v2 prior + soil mixing + shape-distance LUT_top40:
| metric | Exp19 prior | Exp20 final | SL2P |
|---|---|---|---|
| CWC mean (kg/m²) | 0.219 | **0.447** | 0.565 |
| CCC mean (g/m²) | 0.368 | **0.702** | 0.672 |
| LAI mean | 1.18 | 1.81 | 1.38 |
| bias vs SL2P CWC | +0.345 | **+0.119** | — |
| farm Spearman CWC/CCC | 0.958/0.959 | **0.969/0.987** | — |
| regional Pearson CWC | 0.919 | **0.978** | — |
| bare farms CWC (NDVI<0.15) | 0.043 | **0.031** | 0.344 |
| dense farms CWC (NDVI>0.7) | 0.459 | **0.857** | 0.951 |
Stable across years (bias +0.115 in 2020, +0.123 in 2021). Synthetic
guard: on soil-mixed synthetic truth, domain-randomized arm CWC RMSE
0.103–0.122 vs 0.163–0.216 for non-randomized; on pure-canopy truth it
pays a modest price (RMSE 0.127 vs 0.100) — reported, not hidden.
Abstention v2 (distance + spread): 18.5% overall, 79% on dust day
2020-09-02 at farm level (pixel level was ~98% in Exp19); adding the
B2 haze flag reaches 100% dust but abstains 49% overall because bright
bare soil triggers it — kept as diagnostic only. Forward closure
(neighbour-spectra reconstruction) RMSE 0.006–0.010 per band (raw mode).

## Interpretation / limits
The dominant domain-gap factor was the observation model: farm-mean
spectra are soil/canopy mixtures, and a pure-canopy LUT reads them as
low-LAI/low-water canopy. Modelling the mixing in training repairs
most of the scale gap while keeping the bare-soil anchor near zero —
unlike SL2P. Remaining gap vs SL2P (+0.119) is within SL2P's own
documented CWC error (theoretical RMSE 0.23 kg/m²) and partly its
bare-soil/wet-soil inflation. CCC now slightly exceeds SL2P (+0.030);
whether that is overshoot needs ground data. No field accuracy claimed.
Next: pixel-level final model on all dates, EcoFi LAI priors, TRY,
locked ground validation when available.

## Pixel-level run on all 96 dates (2026-12-27)
Final model run per pixel (`src/pixel_run_96.py`, resume-capable) on all 96
unique Sentinel-2 dates: 26,829,178 valid in-farm pixels, 0 failed dates,
~31 min wall, Python 3.12.3 (s2-data venv; numpy 2.5.5, scipy 1.18.1,
pandas 3.1.2, rasterio 1.5.2). Outputs outside Git:
`~/workspace/RS/Thesis/data/pixel-run-96/` (per-date npz with CWC/CCC/LAI,
neighbour spread, spectral distance, abstention flag; farm×date CSV;
validation summary). Abstention v2 thresholds unchanged from farm level
(dist>0.11841 or sd_cwc>0.18345).
Validation (`src/pixel_validate_maps.py`, 48,252 shared farm×dates):
pixel-aggregated CWC 0.440 vs farm-mean-spectrum 0.441 vs SL2P 0.563 kg/m²
(bias +0.123); CCC 0.692 vs SL2P 0.668 g/m²; farm Spearman vs SL2P
0.968/0.987, regional Pearson 0.979; pixel vs farm-mean mean |ΔCWC| 0.015,
Spearman 0.999; bare-farm anchor 0.035 vs SL2P 0.341. Stable per year
(bias +0.116 in 2020, +0.130 in 2021). Pixel abstention 29.0% overall and
80.1% on dust day 2020-09-02 — higher than farm level (18.5%) because the
thresholds were calibrated on farm means and pixel spread grows at peak
season (43% on 2020-08-28); pixel-level threshold recalibration is the
honest next step before map delivery. Persian maps fig4–fig6 in figures/.
No field accuracy claimed; SL2P is not ground truth.
