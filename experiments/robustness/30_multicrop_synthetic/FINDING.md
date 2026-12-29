# Experiment 30 — Multi-crop synthetic augmentation proxies (wave 2)

Status: **Executed 2026-12-29** (wave 2; interrupted by the 01:05 cron
timeout before member caching existed, rerun sequentially in the 02:05
run; member cache + BLAS thread caps added to `src/multicrop.py`).
Command: `~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/30_multicrop_synthetic/src/multicrop.py`, exit 0,
priors-env Python 3.12.3 (numpy 2.5.5, pandas 3.1.2), runtime 337.6 s,
tests 4 passed. Outputs: `outputs/{summary.json,synthetic_metrics.csv,
real_candidate_metrics.csv,augmentation_manifest.csv}`,
`figures/fig1-fa-multicrop.png` (Persian rendering fixed and checked:
matplotlib shapes RTL natively here; reshaper+bidi double-reversed it).

## Results (CWC RMSE kg/m² unless noted)
- Synthetic proxies: v3.3-multicrop beats v3.2-lite on flooded
  0.203→0.126 (CCC 0.306→0.213), wet-soil 0.288→0.275, senescence
  0.116→0.115 (CCC 0.246→0.175); clean 0.1277→0.1272 (within +2%
  acceptance, slightly better).
- Cost of halving the edge budget: noise spikes 0.189→0.719, thin
  cloud 0.198→0.204. Spike defence must come from the Exp29 input
  guard, not from augmentation budget.
- Real candidate protocol (Exp28 reuse): acceptance FAILED on the real
  transfer criteria — rice-like flooded candidate (2020-08-28, 725 ha)
  distance to own training set 0.140→0.142 (no drop), uncertain share
  75.0%→77.2% (no drop). The flooded proxy does not match the real
  flooded spectra manifold; synthetic-proxy success does not transfer.
  Flag still correctly refuses confidence; candidate CWC median
  0.636→0.598 is NOT quotable as rice CWC.
- No collateral damage: sugarcane farms Aug CWC median 0.838→0.840,
  distance 0.060→0.060 (uncertain share 49.4%→53.5%, own-LUT sd
  larger, flag approximation); bare anchor 0.038→0.034, uncertain ~1%;
  winter-cereal candidate Apr CWC 0.278→0.249, uncertain 10.0%→8.7%;
  double-crop summer still out-of-domain (distance 0.146, 78.6%
  uncertain both models).
- No masking; candidate classes remain phenology candidates without
  crop labels; no field/crop accuracy claim.

## Verdict
Multi-crop proxy training is a synthetic win and a real-transfer
negative: keep the proxies for robustness breadth, but do not claim
rice/wheat transfer from them. Next: derive a real flooded-background
endmember from the candidate spectra themselves (self-supervised,
still no crop labels) or PROSAIL with a water background, then re-test
distance/flag; combine v3.3 training with Exp29 guard+recalibration.

## Question
Exp28: rice-like flooded candidate spectra are out-of-domain for the
sugarcane v3.1 model (distance 0.149 vs sugarcane 0.060, 68% uncertain);
winter-cereal-like candidate is closer (0.089, 4% uncertain). Can
documented spectral proxies for flooded background, cereal senescence and
wet saturated soil — added to PGML training — bring candidate spectra
closer to the training manifold without hurting clean sugarcane, the bare
anchor, or sugarcane farms?

## Design
- Proxies on v3.1 spectra, explicitly NOT PROSAIL physics and NOT crop
  truth: (1) flooded water-endmember mixing f~U(0.05,0.60), canopy
  targets area-weighted; (2) stronger brown/senescence transform with
  documented Cab/CCC and Cw/CWC target scaling (low-Cab/high-Cbrown-like);
  (3) wet saturated-soil SWIR darkening scaled by soil fraction, targets
  unchanged. Eval variants use shifted parameters.
- Same total augmentation budget: v3.2-lite = 35% Exp27 edge copies;
  v3.3-multicrop = 17.5% edge + 17.5% multi-crop copies (equal thirds).
  4-seed ensembles, Exp25 PGML config, Exp27 split (51k train / 5k test).
- Synthetic: clean, flooded/senescence/wet proxy scenarios + selected
  Exp27 edges. Acceptance: clean CWC within +2% of v3.2-lite; proxy
  scenarios better.
- Real: Exp28 protocol (100 m blocks, candidate classes, 4 dates);
  per-model shape distance to its own training set + common v3.1 distance;
  Exp25 flag coefficients (approximation). Success: flooded candidate
  distance/uncertain share drops, bare stays near-zero, sugarcane farms
  unchanged. No pixel masking; no field/crop accuracy claim; candidate
  values not quotable as rice/wheat CWC without labels.
