# Experiment 21 — Realistic synthetic v3

Status: **Executed and reviewed 2026-12-27 night** (design below was recorded before the run).

## Question
The Exp20 synthetic distribution (v2 flat independent targets + soil mixing)
does not look like real temporal sugarcane spectra. Which variables are
missing or wrongly independent, and does a phenology-correlated v3
distribution close the spectral gap without breaking retrieval?

## Design
1. Diagnosis: neighbour-reconstruction residuals of real farm spectra
   (490 farms x 96 dates) against the current LUT, per band x season x
   NDVI class; NDVI distribution and band means by NDVI class, real vs
   synthetic.
2. v3: sample a real scene date/platform/geometry first, then a phenology
   stage conditional on month (farms asynchronous), stage-correlated
   LAI/Cab/Cm/Cbrown, Cw tied to Cm via relative water content, row-gap
   soil fraction decreasing with LAI, wet/dry real soil endmembers,
   trash/senescent endmember, shadow scaling, rare dust/haze events,
   S2A/S2B SRF by platform. 20% flat-coverage arm retained so target
   coverage is not narrowed. Targets unchanged: CWC=10*Cw*LAI (kg/m2),
   CCC=0.01*Cab*LAI (g/m2), area-weighted by green fraction.
3. Validation: spectral realism (NDVI distribution, band bias by NDVI
   class, neighbour distance, reconstruction residuals by season),
   synthetic retrieval guards (v3 truth, v2 truth, mixed/stress truth)
   for current LUT vs v3 LUT, and the real farm protocol (means, farm
   rank vs SL2P as comparison only, bare anchor, dense, dust day,
   seasonal correlation). All arms reported, including if v3 is worse.

## Limits
Synthetic calibration/realism only. No field accuracy claimed; SL2P is
not ground truth and nothing is tuned to it. Hajeb/Landsat untouched.

## Results (executed 2026-12-27 night)
Command: `~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/21_synthetic_v3/src/synthetic_v3.py` (geo env unavailable;
Python 3.12.3, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, prosail 2.0.5;
seed 20261228; first full run 404 s, checkpointed rerun 138 s; 4 tests
passed). One crash mid-run (empty S2B chunk in the v2-truth arm) was fixed
and a pure-spectra checkpoint added. Parameter rationale: PARAMETERS.md.

### What was missing (diagnosis, real farm spectra vs Exp20 LUT)
- Synthetic NDVI distribution far too green: NDVI>0.75 is 21% synthetic vs
  3% real; NDVI<0.15 is 1% vs 20% (KS 0.234). Farm-mean spectra keep a
  large soil/trash background even at peak; independent soil fraction
  (mean 0.29) and independent stage-free parameters cannot reproduce it.
- Seasonal brightness cycle missing: Jan-Mar real spectra are darker than
  synthetic reconstruction in every band (-0.011..-0.028); Apr-Sep real
  red-edge/NIR are brighter (+0.03 at B8, +0.05 at pixel level on
  2020-08-28). Same pattern at pixel level on sample dates.
- Within NDVI classes, real high-NDVI spectra are brighter in visible and
  NIR than synthetic; real low-NDVI spectra are darker (wet soil/shadow/
  trash). Independent Cw/Cm/Cab/LAI/Cbrown draws create canopies that do
  not occur in the temporal record.

### v3 design
Real scene date/platform/geometry sampled first; phenology stage by month
(asynchronous farms); stage-correlated LAI/Cab/Cm/Cbrown/lidfa/hspot;
Cw tied to Cm via relative water content with stressed tail; row-gap soil
fraction falling with LAI (floor calibrated on the real NDVI distribution,
KS 0.19->0.09 in one documented iteration); wet-soil SWIR darkening;
trash endmember from real low-NDVI autumn spectra; shadow by sun zenith
and LAI; rare dust events; S2A/S2B SRF; 20% flat-coverage arm retained.
50k samples, `outputs/lut_v3.npz` + `lut_v3_parameters.csv`.

### Validation (honest, mixed)
- Realism: NDVI KS 0.234 -> 0.095; neighbour distance median
  0.061 -> 0.052; seasonal NDVI trajectory now follows the real cycle
  (Mar 0.23 vs real 0.16, Aug 0.54 vs 0.64) instead of a flat 0.57.
  BUT reconstruction residual bias/RMSE got worse in summer NIR
  (B8 bias +0.013 -> +0.035, RMSE 0.048 -> 0.060): v3 spectra are darker
  than real summer spectra. The remaining gap is canopy brightness
  (leaf N / lidfa / stem contribution), not mixing fractions.
- Synthetic guards (CWC RMSE): on v3 truth 0.200 (current) -> 0.151 (v3);
  on stress truth 0.258 -> 0.224; on v2 truth 0.091 -> 0.104 (the price
  of the phenology prior, reported not hidden). CCC/LAI same pattern.
- Real farm protocol: CWC 0.447 -> 0.443, CCC 0.702 -> 0.767, LAI
  1.81 -> 1.73; farm rank vs SL2P CWC 0.969 -> 0.972, CCC 0.987 -> 0.988;
  bare anchor 0.031 -> 0.017 (SL2P floor 0.344); dense CWC 0.857 -> 0.891
  (SL2P 0.951); dust-day CWC 0.697 -> 0.776 (worse: dust events in
  training make the model read dust as canopy; flagging must handle it);
  seasonal correlation 0.978 -> 0.977. Neighbour spread median rises
  0.107 -> 0.137: v3 is honestly more uncertain.

### Interpretation / next step
v3 is a better training distribution for temporal/phenology realism,
bare-soil anchoring and stress robustness, and a worse one for absolute
summer brightness and dust-day level. Do not replace the final model on
this evidence alone. Next: brighten canopy NIR physically (leaf N range,
lidfa, stem/sheath component), keep dust out of the value model and in
the uncertainty flag, then retrain the MLP hybrid on v3 and compare.
No field accuracy claimed; SL2P comparison only.
