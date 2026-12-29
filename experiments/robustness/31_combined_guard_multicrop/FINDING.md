# Experiment 31 — Combined guard + multi-crop candidate (wave 3, 2026-12-29)

Status: **Executed 2026-12-29** (wave 3, inference-only from caches, no
retraining). Command: `~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/31_combined_guard_multicrop/src/run_exp31.py`, exit 0,
priors-env Python 3.12.3 (numpy 2.5.5, pandas 3.1.2, scipy 1.18.1,
sklearn 1.10.0; `geo` env unavailable), runtime 86.8 s, tests 6 passed.
Outputs: `outputs/{summary.json,metrics.csv,calibration_metrics.csv,
real_candidate_metrics.csv,run.log}`,
`figures/fig1-fa-combined-guard-multicrop.png` (checked visually;
Persian rendering correct, no reshaper/bidi). Protocol verified:
`v33_raw` reproduces Exp30 exactly (clean 0.1272, noise spikes 0.7191,
flooded 0.1264; rice-like distance 0.1423 and uncertain 77.24%
identical to Exp30 recorded), LUT cKDTree equivalence max diff 0.0.

## Question
Exp29: the input guard + edge-aware recalibration bounds worst-case
spike error at zero clean cost on v3.2-lite (guard in training too), but
wet-soil coverage 0.701 and B11-dropout coverage 0.722 remain weak and
the flag under-detects dropout. Exp30: v3.3 multi-crop training wins on
synthetic proxies (flooded 0.203→0.126) but halves the edge budget, so
noise spikes degrade 0.189→0.719 — spike defence must come from the
guard. Can ONE combined version — v3.3 members + guard at inference
only (no retraining) + recalibration with an explicit band-dropout
detection feature — keep v3.3's clean/proxy accuracy, restore spike
boundedness, and hold ~90% pooled coverage on edges + proxies, without
degrading real candidate classes (sugarcane farms, bare anchor)?

## Design
Inference-only combination from caches (stop, do not retrain, if a cache
is missing/incompatible). Same split/protocol as Exp27/29/30: 51k train
/ 5k test / 4k calibration, model seeds 700–703.
- `v33_raw`: Exp30 cache `pgml_v33_multi`, raw spectra/features.
- `v33_guard`: same members + Exp29 guard at inference (guard fitted on
  the 51k train split; guarded spectra + guarded `build_features`, as
  Exp29 `predict_B`). Note the asymmetry vs Exp29 arm B: these members
  never saw guarded features in training.
- `v32_guardB`: reference, Exp29 cache arm B, guarded inference.
- v3.3 training set reconstructed deterministically exactly as Exp30
  code (edge copies frac 0.175 rng 20261229; multi-crop copies rng
  20261236) only for the own-training LUT distance/neighbour layer;
  cKDTree shape transform as Exp29 `lut_query`, equivalence vs
  `common20.lut_predict` verified on a 200-row sample.
- Test scenarios: Exp27 `edge_suite` core (rng SEED+1, SUBSET_SCEN
  excluded as Exp29), Exp29 extra strong spikes (rng SEED+21), Exp30
  eval proxies flooded/senescence/wet_soil (imported from
  `multicrop.py`, rng SEED+11, same order as Exp30).
- Recalibration for `v33_guard` on the 4k calibration split: clean +
  core edge scenarios (rng SEED+11) + 3 proxies (rng SEED+41), equal
  scenario weight; NNLS expected-RMSE + interval grid search as Exp29,
  PLUS band-dropout detection features from guard internals computed
  before repair on the layer-1 clipped spectrum:
  z_j = |x_j − neighbour_pred_j| / resid_sd_j, `drop_max` = max_j z_j,
  `drop_b11` = z_B11; capped at 10, squared in NNLS features; interval
  adds eps·min(drop_max,10)/10 (grid). Identical recalibration without
  dropout features fitted in the same run (ablation: B11-dropout
  coverage / good-class RMSE). Flag thresholds 0.12/0.18 unchanged.
- Real candidates: Exp28/30 protocol exactly (100 m blocks, cluster_map
  phenology-candidate classes, 4 dates), `v33_guard` spectra, distance
  to v3.3 own training set, recalibrated flag; `v33_raw` recomputed
  alongside and compared with Exp30 recorded numbers (rice-like
  2020-08-28 distance 0.142, uncertain 77.2% for v3.3 raw; sugarcane
  farms and bare anchor must not degrade). Candidate classes are
  phenology candidates, NO crop labels, values not quotable as
  rice/wheat CWC.
- Rules: no field-accuracy claim, SL2P not used, no pixel masking
  (guard repairs/clips only), Hajeb and Landsat untouched, no fake crop
  labels, no push, no commit by the script, sequential CPU, BLAS caps 2.

## Acceptance (predeclared)
Clean CWC `v33_guard` within +1% of `v33_raw`; noise_spikes CWC < 0.25
(v3.3 raw 0.719); all strong-spike scenarios < 0.35; flooded proxy
within +5% of `v33_raw`; pooled equal-scenario 90% interval coverage on
test (core + proxies) within 0.88–0.92; wet-soil (saturated) and
B11-dropout coverage reported honestly (target ≥0.80 each; failure is a
finding, not a reason to tune on test). No tuning on test.

## Results (CWC RMSE kg/m² unless noted; test split)
Acceptance: 4 of 5 predeclared criteria pass, 1 narrowly fails; both
coverage targets fail honestly (no tuning on test was done).
- Clean within +1%: **FAIL, narrowly** — `v33_guard` 0.1286 vs
  `v33_raw` 0.1272 (+1.15%; CCC 0.2673 vs 0.2650). The guard is not
  quite free at inference-only on members trained with raw features
  (Exp29 arm B, guard in training too, was −0.26% and clean 0.1274
  here). Guard repairs only 0.5% of clean rows; the cost is the
  feature-distribution shift (index floors/clipping), not repairs.
- Noise spikes < 0.25: **PASS** — 0.7191 raw → 0.1678 guard
  (v32_guardB reference 0.1624). The halved edge budget of v3.3 is
  compensated by the guard, as designed.
- Strong spikes all < 0.35: **PASS** — guard 0.2190 / 0.2766 / 0.1774 /
  0.2624 vs raw 7623 / 16122 / 14910 / 15568 (max |pred| raw up to
  6.0e5, guard ≤ 2.23). Slightly worse than training-level guard B
  (0.1973 / 0.2552 / 0.1667 / 0.2360) but bounded.
- Flooded proxy within +5% of raw: **PASS** — 0.1264 vs 0.1264
  (CCC 0.2132); v3.3's proxy win survives the guard (B reference
  0.1937). Senescence proxy 0.1151 → 0.1198 (+4.1%), wet-soil proxy
  0.2748 → 0.2755.
- Pooled equal-scenario 90% coverage (18 core+proxy scenarios) in
  0.88–0.92: **PASS** — 0.900 (old Exp25 calibration 0.752; CCC
  0.904), median width 0.413 (old 0.299), uncertain-flag share 36.2%.
  Flag class separation (pooled): good/caution/uncertain RMSE
  0.066/0.142/0.278 at shares 39.1/24.7/36.2%.
- Wet-soil coverage target ≥0.80: **FAIL** — saturated wet soil 0.698
  (RMSE 0.3750, still worst scenario; guard does not change it),
  wet-soil proxy 0.697. Same wall as Exp29 (0.701): recalibration
  cannot cover a biased scenario by widening alone at sane width.
- B11-dropout coverage target ≥0.80: **FAIL** — 0.767 with the dropout
  feature vs 0.750 for the identical no-dropout ablation (width
  0.339 vs 0.326). The feature helps modestly and honestly: good-class
  share 51.1% → 35.3%, good-class RMSE 0.153 → 0.150, pooled coverage
  unchanged (0.900 vs 0.901) at equal width (0.413 both). NNLS gave
  drop_max² coefficient 0 and drop_b11² 0.00235, interval eps 0 — the
  B11-specific residual carries the signal (median z_B11 2.01 on
  dropout vs 0.66 clean; drop_max 2.35 vs 1.53), but a neighbour-
  averaged band is only ~2σ out, so detection is intrinsically weak.
  Point error also worsens with inference-only guard: B11 dropout
  0.2482 raw → 0.2903 guard (B 0.2598).
- Other honest costs of inference-only guard: extreme dust
  0.1377 raw → 0.1814 guard (guard repairs 34.7% of dust rows; B with
  training-level guard 0.1438). Edge mean over core+proxy scenarios:
  raw 0.2017, guard 0.1751, B 0.1736 — the combined version matches B
  on average while keeping the flooded/senescence proxy gains, but
  loses to B on clean, dust and dropout specifically.
- Real candidates (2020-08-28; values/distances essentially unchanged,
  guard repairs ≤1.9% of blocks in every group): sugarcane farms CWC
  median 0.840 raw and guard, distance 0.060 both; bare anchor 0.034,
  distance 0.062, uncertain 1.0% both; rice-like candidate distance
  0.142 both, CWC median 0.598 both (NOT quotable as rice CWC),
  uncertain 77.2% → 82.2% under recalibrated flag. No degradation of
  farms/bare in values or distance. But the recalibrated flag is
  markedly more conservative on real spectra than the Exp25-coefficient
  flag used in Exp30: farms uncertain 53.5% → 63.4% (Aug) and
  25.0% → 42.4% (Oct); winter-cereal candidate Aug uncertain
  1.5% → 47.2% (rhat median 0.088 → 0.176, drop_max median 4.14 —
  senesced real spectra look like neighbour-residual outliers to a
  calibration fitted on synthetic edges; Apr, in-season, only
  8.7% → 10.6%). This is the synthetic→real calibration domain gap,
  reported, not hidden: intervals/flags on real data are conservative,
  and their real coverage is unknown (no ground data).
- No masking anywhere; guard repairs/clips only. Synthetic + candidate
  spectra only; no field/crop accuracy claim; SL2P not used.

## Verdict
The combined version works as one candidate: v3.3 proxy gains kept
(flooded 0.1264), spike catastrophe removed (0.7191 → 0.1678; strong
spikes bounded ≤0.2766), pooled coverage 0.900, real values/distances
unchanged. It is not free: clean +1.15% (criterion +1% narrowly
missed), dust and B11-dropout point errors worse than raw, wet-soil
coverage 0.698 and B11 coverage 0.767 still below the 0.80 target, and
the recalibrated flag over-flags real (especially senesced) spectra.
The pattern vs reference B says the remaining clean/dust/dropout costs
are specifically the price of guard-at-inference-only. Next step
(wave 4 candidate): retrain v3.3 with the guard at training-feature
level (Exp29 B recipe on v3.3 data) and re-test the same acceptance;
wet-soil physics in the synthetic observation model (coverage wall is
bias, not width); a stronger dropout signal than neighbour residual
(e.g. index-consistency) or accept 0.77; real-spectra flag
conservatism needs a domain-gap-aware calibration check before any
operational use.
