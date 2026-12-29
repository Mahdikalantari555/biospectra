# Experiment 29 — Input guard + edge-aware uncertainty recalibration (wave 2, 2026-12-29)

Status: **Executed 2026-12-29** (wave 2; interrupted by the 01:05 cron
timeout, resumed from member cache and completed in the 02:05 run).
Command: `~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/29_input_guard_uncertainty/src/run_exp29.py`, exit 0,
priors-env Python 3.12.3 (numpy 2.5.5, pandas 3.1.2, scipy 1.18.1,
sklearn 1.10.0), final-segment runtime 212.5 s, tests 6 passed.
Outputs: `outputs/{summary.json,metrics.csv,calibration_metrics.csv}`,
`figures/fig1-fa-guard-uncertainty.png` (checked visually).

## Results (CWC RMSE kg/m² unless noted)
- Acceptance all met: clean within +1%, edge-mean better, strong spikes
  bounded.
- Clean: A (v3.2-lite) 0.1277, B (+guard) 0.1274 (−0.26%); CCC
  0.2675→0.2667. Guard is free on clean data (repairs 0.54% of rows).
- Edge mean (core scenarios): A 0.1699 → B 0.1666; median 0.146→0.144.
- Strong spikes are where augmentation alone fails catastrophically and
  the guard is decisive: ±0.3 on 50% rows A 17110 (max |pred| 4.1e5) →
  B 0.197 (max 2.07); two-band ±0.3 A 36194 → B 0.255; unclipped ±0.5
  A 33475 → B 0.167; all-rows ±0.3 A 34947 → B 0.236. Exp27-magnitude
  spikes: 0.189→0.162, CCC 1.245→0.310.
- Edge-aware recalibration: pooled equal-scenario 90% coverage on test
  0.769 (old) → 0.908 (new), CCC 0.904; cost: median interval width
  0.304→0.409 (+35%) and uncertain-flag share 27.8%→35.7%. Flag class
  separation improves: good/caution/uncertain RMSE 0.088/0.169/0.276 →
  0.077/0.145/0.259.
- Residual weaknesses, honestly: saturated wet soil coverage only 0.701
  (was 0.541) with RMSE 0.366 — still the worst scenario; B11 dropout
  coverage 0.722 and good-class RMSE 0.177 (flag still under-detects
  dropout; B slightly worse than A there, 0.260 vs 0.234); extreme dust
  slightly worse with guard (0.144 vs 0.139; guard "repairs" 34.7% of
  dust rows — dust partly looks like a spike).
- No masking anywhere; guard repairs/clips, never removes a pixel.
  Synthetic only; no field accuracy claim.

## Verdict
Adopt the input guard + edge-aware recalibration as the default PGML
inference layer: bounded worst case at zero clean cost, honest ~90%
coverage at +35% width. Next: wet-soil physics in the synthetic
observation model (not proxy), explicit band-dropout detection feature
for the flag, and combining guard+recalibration with Exp30 multi-crop
training (v3.3) as one candidate version.

## Question
Exp27: v3.2-lite augmentation fixed most edges, but (1) index features with
near-zero denominators remain an unbounded-extrapolation risk under spikes
stronger than the augmentation distribution, and (2) uncertainty coverage
stays below 90% on most edges (wet soil 0.62, B11 dropout 0.55, thin cloud
0.76, brown 0.78). Can a deterministic input guard bound worst-case error
without hurting clean accuracy, and can edge-aware recalibration restore
~90% coverage without absurd interval width?

## Design
Same split/protocol as Exp27: 51k train (incl. 35% targeted edge-augmentation
copies), 5k test, 4-seed ensembles (seeds 700-703), v3.1 synthetic data.
Calibration uses the remaining 4,000 spectra, disjoint from train and test.
- A: PGML v3.2-lite replicated.
- B: A + input guard (`src/guard.py`) at training-feature level (guarded
  `build_features` inside `PGML.fit`, incl. augmented batches) and inference:
  non-finite fill, per-band clipping to [0.002, clip(1.25·train p99.99,
  0.35, 0.85)], single-band spike repair via spectral-neighbour regression
  (threshold max(0.06, 5·residual sd), ≤3 bands/row), index denominator
  floors (0.02 ratio / 0.04 ND) and index clipping to train p0.01–p99.99
  expanded 10%. Guard never masks a pixel; repair/clip amounts are
  diagnostics for the uncertainty layer.
- C: uncertainty recalibration for B on calibration split (clean + Exp27
  corruption/mixing scenarios, equal scenario weight): NNLS expected-RMSE
  coefficients (LUT sd², distance², ensemble sd², disagreement²,
  guard-amount², const) + interval α·r̂+β·lut_sd+γ·dist+δ·guard grid-searched
  for pooled coverage ≈0.90 with worst-scenario shortfall penalty.
  Flag thresholds 0.12/0.18 unchanged (user decision pending).
- Extra test-only spikes: ±0.3 on 50% rows, two bands ±0.3, ±0.5 unclipped
  (negative reflectance allowed), ±0.3 on all rows.

## Acceptance
Clean CWC B within +1% of A; edge-mean better; strong-spike CWC RMSE
bounded (<0.35); test core coverage ≈0.90 with reported width cost;
flag class RMSE separation preserved. Synthetic only; no field claim.
