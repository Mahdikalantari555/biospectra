# Experiment 45 — Does time help PGML? (2027-01-01)

## Question
With a real Sentinel-2 time series (96 dates, 2020–2021) instead of
isolated dates, can temporal information improve the frozen PGML
D+nob11 retrieval? Owner instruction: prove the temporal effect first
with existing data; only then download the remaining scenes of the ROI.

## Design
- Synthetic phenology trajectories: 240 farms × 96 real dates, smooth
  LAI/Cab/Cw paths (asynchronous 350–430 d cycles, harvest drop),
  sudden stress-like Cw drops on 45% of farms (22–40% RWC, 25–55 d),
  PROSAIL + v3.1 observation model (soil/trash/stem mixing, wet soil,
  shadow, haze/dust, noise), one forced all-farm dust date (2020-09-02).
- Arms vs frozen single-date D+nob11: (A) uncertainty-weighted robust
  RTS smoother (local-level state-space, innovation reweighting,
  process noise tuned on validation farms only), (B) phase-conditional
  prior shrinkage (phase from NDVI level+slope), (C) multi-date
  context (±1 date uncertainty-weighted mean), (D) temporal-consistency
  innovation-z flag. Controls: global shrinkage (non-temporal),
  phase+smoother combination. Two seeds (20270101, 777); test = held-out
  120 farms.
- Real: 287 complete farms × 96 dates from farm-mean spectra; jitter,
  roughness, large-drop step retention, dust-day jump, flag shares,
  rank stability. No masking; no field-accuracy claim; SL2P not used.
- Predeclared positive criterion: ≥5% synthetic CWC RMSE gain,
  detection delay not worse, ~90% coverage, real jitter lower without
  destroying real steps (≥80% amplitude retained).

## Results (synthetic test farms)
| arm | CWC RMSE seed1 | gain | CWC RMSE seed2 | gain | CCC RMSE seed1 |
|---|---|---|---|---|---|
| single-date frozen | 0.1169 | — | 0.1176 | — | 0.3025 |
| RTS smoother | 0.1052 | +10.0% | 0.1080 | +8.1% | 0.2718 |
| phase prior | 0.1079 | +7.7% | 0.1142 | +2.9% | 0.2509 |
| global shrinkage (control) | 0.1094 | +6.5% | 0.1172 | +0.4% | — |
| context ±1 | 0.1372 | −17.3% | 0.1438 | −22.3% | 0.3420 |
| phase+smoother | 0.1107 | +5.3% | — | −1.5% | — |

- Smoother coverage 89.1% / 89.5% (90% interval, scale calibrated on
  validation farms); single-date interval over-covers (94.7%).
- Stress-drop detection: median delay 0 d for single and smoother,
  detection rate 100% both seeds (44 stress farms in test, seed1).
- Dust/corrupt subset RMSE: single 0.1452 → smoother 0.1207 (seed1
  sweep); phase prior 0.1208.
- Innovation-z flag does NOT detect injected corruption (AUC 0.51);
  rhat flag is better (0.65). Temporal-consistency flag rejected.
- Phase-prior and global-shrinkage gains are seed-unstable; the
  smoother gain is stable across seeds and is the genuinely temporal
  effect. Context averaging is harmful (irregular gaps + real steps).

## Results (real 96 dates)
- Jitter (median |Δ| per 10 d): single 0.0767 → smoother 0.0555
  (−28%); phase prior 0.0670; context 0.0349 (but see step loss).
- Large-drop (>0.25 in ≤20 d, n=1135) amplitude retained over 2 steps:
  smoother 85.7%, phase prior 83.6%, context 55.7%.
- Dust day 2020-09-02 median jump: single −0.0817 → smoother −0.0746.
- Rank stability between consecutive dates: 0.925 → 0.962 (smoother).
- Flag shares unchanged (good/caution/uncertain 43.6/31.3/25.1%);
  no pixel masked.

## Verdict
**Positive.** The uncertainty-weighted robust RTS smoother meets every
predeclared criterion in both seeds (gain 8–10% ≥ 5%, coverage ~89–90%,
delay unchanged, jitter −28%, step retention 86%). Temporal
information genuinely helps; the winning mechanism is light,
uncertainty-weighted smoothing with innovation reweighting — not
context averaging and not the phase prior alone.

## Download (triggered by the positive verdict)
Remaining Sentinel-2 L2A scenes of the ROI outside 2020–2021
(2015–2019 and 2022–2026), tile 39RTQ, relative orbit 49, same crop
and band set, SCL cloud <10% inside the farm ROI, no band masking.
See `src/download_s2_remaining.py`; output outside Git in
`data/s2-data/s2_output_extra/` with screening/download manifests.
Result: 563 candidates screened, 409 qualifying scenes / 409 unique
dates (2015-09-14 to 2026-11-27; per year 2015:1, 2016:10, 2017:24,
2018:50, 2019:48, 2022:53, 2023:52, 2024:52, 2025:66, 2026:53),
0 errors, 7.08 GB of GeoTIFF (6.7 GiB on disk), all 409 scene dirs
verified with 11 band files each. Combined with the existing archive
the ROI now has 506 scenes / 505 unique dates.

## Limitations
Synthetic truth inherits the v3.1 observation model (including
per-date green-fraction scaling, which makes truth itself jumpy);
gain is proven against that truth, not field data. Smoother process
noise is tuned on synthetic validation farms; re-check on the longer
real series once downloaded. Offline smoother uses future dates;
a causal filter variant is needed for near-real-time warning.

## Execution
priors-env Python 3.12.3, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2,
sklearn 1.10.0, prosail 2.0.5, rasterio 1.5.2 (geo env unavailable).
`src/run_exp45.py` (seed via EXP45_SEED), ~55–120 s per seed, exit 0;
tests 3/3 passed. Figure `figures/fig1-fa-timeseries-pgml.png`
visually checked. Local commit only, no push.
