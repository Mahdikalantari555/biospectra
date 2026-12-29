# Exp25 stream 1 — Synthetic v3.1

Status: **Executed and reviewed 2026-12-28 night.** Scope: fix Exp21 v3
defects for the PGML final architecture. No field accuracy claimed;
SL2P comparison only, never tuned to. Hajeb/Landsat untouched.

## Commands / environment
- `~/workspace/RS/Thesis/data/priors-env/bin/python experiments/25_pgml/src/synthetic_v31.py --ablate` (489 s, 12k paired samples/arm)
- `~/workspace/RS/Thesis/data/priors-env/bin/python experiments/25_pgml/src/synthetic_v31.py` (345 s, 60k)
- `~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest experiments/25_pgml/tests/test_synthetic_v31.py -q` → 2 passed
- priors-env Python 3.12.3, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2,
  prosail 2.0.5 (geo unavailable on this machine). Seed 20261229.

## Fix (a): negative f_trash
Exp21 capped `f_trash <= 0.85 - f_soil`, negative whenever f_soil>0.85
(5.2% of rows). v3.1 caps fractions sequentially: f_soil<=0.80,
f_trash<=max(0,0.85-f_soil), f_stem<=max(0,0.90-f_soil-f_trash), so all
fractions >=0, sum<=0.90, f_green>=0.10 by construction. Unit tests
cover the invariant and the bare/low-LAI regression case. Final 60k:
negative share 0.0, f_green min 0.10, means f_soil 0.362 / f_trash
0.072 / f_stem 0.064 / f_green 0.502, dust share 4.9% (kept in training).

## Fix (b): summer NIR too dark — lever ablation
Paired 12k grid, chosen by spectral realism only (summer neighbour-
reconstruction residual bias, NDVI KS, neighbour distance):

| arm | NDVI KS | resid B8 | resid B8A | resid B4 | resid B11 | dist |
|---|---|---|---|---|---|---|
| base (v3+fraction fix) | 0.098 | 0.057 | 0.062 | 0.015 | 0.034 | 0.062 |
| N+0.35 | 0.090 | 0.051 | 0.056 | 0.014 | 0.031 | 0.060 |
| lidfa-12 | 0.136 | 0.024 | 0.028 | 0.007 | 0.016 | 0.061 |
| stem only | 0.161 | 0.051 | 0.055 | 0.013 | 0.030 | 0.061 |
| hspot*0.5 | 0.101 | 0.062 | 0.066 | 0.016 | 0.036 | 0.063 |
| shadow*0.5 | 0.098 | 0.055 | 0.059 | 0.014 | 0.032 | 0.062 |
| N+lidfa | 0.142 | 0.017 | 0.021 | 0.007 | 0.012 | 0.059 |
| **N+lidfa+stem (chosen)** | **0.105** | **0.013** | **0.017** | **0.005** | **0.010** | **0.057** |
| +shadow*0.5 | 0.106 | 0.010 | 0.014 | 0.004 | 0.008 | 0.057 |
| mild N+0.2/lidfa-7/stem | 0.097 | 0.028 | 0.033 | 0.008 | 0.018 | 0.057 |

lidfa (more horizontal effective leaf angle, mean 66->54 deg) is the
dominant lever; leaf structure N+0.35 (mean 1.57->1.92, cap 2.6) helps;
stem/sheath fraction alone hurts NDVI distribution but in combination
restores KS while keeping NIR brightness; hspot/shadow negligible
(shadow halving rejected: winter darkness is a real feature, gain tiny).
Stem endmember is a documented proxy: real senescent spectra with an
NIR/SWIR lift (STEM_LIFT in code), fraction stage-tied, mean 0.064.
Full table: `outputs/lut_v31_ablation.csv`.

## Final v3.1 (60k) validation vs v3 (50k) and v2-final
- Realism: NDVI KS 0.104 (v3 0.095, v2 0.234 — slight KS cost, reported);
  summer reconstruction residual B8 0.056->0.012, B8A 0.059->0.016,
  B4 0.014->0.005, B11 0.032->0.009; summer neighbour distance
  0.051->0.047; overall dist median 0.052->0.048.
- Synthetic guards on held-out v3.1 truth (CWC RMSE clean/stress):
  v3.1 0.138/0.194, v3 0.146/0.209, v2-final 0.177/0.220.
  CCC clean/stress: 0.286/0.400 vs 0.308/0.419 vs 0.394/0.626.
- Real farm protocol (LUT_top40 shape, comparison only): mean CWC
  0.457 (v3 0.443, v2 0.447; SL2P 0.565), CCC 0.800 (0.767/0.702;
  SL2P 0.672 — v3.1 CCC now above SL2P, bias -0.128, not proven
  overestimation without ground data), farm rank CWC/CCC 0.977/0.992
  (0.972/0.988), seasonal r 0.988 (0.977), bare anchor 0.010
  (0.017/0.031; SL2P floor 0.344), dense 0.994 (0.891; SL2P 0.951),
  dust-day 0.689 (v3 0.776 — dust value largely repaired), neighbour
  sd median 0.135.

## Artifacts
- `src/synthetic_v31.py`, `tests/test_synthetic_v31.py` (2 passed)
- `outputs/lut_v31.npz` (60k x 10 bands, y=Cw/Cab/CWC/CCC/LAI),
  `outputs/lut_v31_parameters.csv` (incl. f_soil/f_trash/f_stem/f_green/
  dust/stage/month/platform), `outputs/lut_v31_ablation.csv`,
  `outputs/lut_v31_guards.csv`, `outputs/lut_v31_realism.csv`,
  `outputs/lut_v31_summary.json`
- `figures/fig_v31_residual_summer.png`, `figures/fig_v31_ndvi_protocol.png`
  (Persian, visually checked)

## Limitations
Stem endmember is a proxy, not measured stem spectra; lidfa shift is an
effective row-canopy parameter, not a measured leaf-angle distribution;
NDVI KS slightly worse than v3 (0.104 vs 0.095); CCC mean now above
SL2P with no ground truth to arbitrate; synthetic realism only.
