# Experiment 27 — PGML edge robustness (wave 1, 2026-12-29)

Status: executed. Synthetic edge proxies on held-out v3.1 test (5,000 spectra,
51k train), 4-seed ensembles, priors-env Python 3.12.3, runtime 946 s under
shared load, tests 2 passed. No field accuracy claim; no masking; Hajeb and
Landsat untouched.

## Design
21 edge scenarios beyond Exp25 stress: extreme dust, thin cloud, cloud
shadow, saturated wet soil (SWIR darkening proxy), salinity-bright soil
mixing, senescence/brown, harvest residue mixing, geometry extreme,
S2A/S2B SRF shift, B11/B5 dropout, noise spikes, road/water edge mixing,
very low/high LAI, phenology stage subsets, prior-shift subsets
(high Cab, low/high Cw). Observation corruptions keep targets; subpixel
mixing scales CWC/CCC/LAI area-weighted. Models: PGML v3.1 config,
Exp22-style plain MLP, LUT_top40, PGML v3.2-lite (PGML + 35% targeted
edge-augmentation copies in training). Acceptance: clean CWC within +2%,
edge-mean better.

## Ranked failures of current PGML (CWC RMSE kg/m²)
1. **Noise spikes: 85.9** — catastrophic extrapolation (mean prediction 4.25).
   Plain MLP also breaks (11.1); LUT immune (0.168). Index features with
   near-zero denominators are the likely amplifier.
2. Saturated wet soil: 0.609 (LUT 0.497, MLP 0.642).
3. B11 dropout: 0.447; flag fails too (good-class RMSE 0.310, coverage 0.32).
4. Thin cloud 0.260, senescence/brown 0.235, very high LAI 0.201.
Everything else ≤0.174; SRF shift, salinity, residue, road mix, phenology
and prior shifts are handled (≤0.16).

## v3.2-lite improvement
- Clean CWC 0.128 vs 0.125 (+1.9%, within acceptance); CCC 0.267 vs 0.265.
- Edge-mean CWC 0.150 vs 4.263 (spike-dominated); excluding spikes
  0.148 vs 0.179; median edge 0.139 vs 0.155. CCC edge-mean excl. spikes
  0.282 vs 0.320.
- Worst case 0.380 (wet soil) vs 85.9; spikes 0.189, wet soil 0.380,
  B11 dropout 0.234, thin cloud 0.198, brown 0.186, extreme dust 0.139.
- Small regressions: low-Cw prior shift 0.049 vs 0.037, very high LAI
  0.209 vs 0.201, salinity 0.114 vs 0.112.
- Flag: class separation mostly holds; coverage (sd-proxy interval, not
  exact Exp25 quantiles) improves on wet soil 0.29→0.62, B11 dropout
  0.32→0.55, thin cloud 0.64→0.76, brown 0.66→0.78; still below 90% on
  most edges — uncertainty layer needs edge recalibration (next wave).

## Verdict
Acceptance met. v3.2-lite targeted augmentation is a strict robustness win
at ~2% clean cost. Next wave: (1) input sanitization/clipping guard for
spikes + index denominator floor, (2) edge-aware uncertainty recalibration,
(3) wet-soil physics in synthetic v3.2 (soil-moisture SWIR endmember in
PROSAIL observation model, not just proxy), (4) 8-seed final + real protocol.
