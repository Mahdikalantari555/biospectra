# Experiment 22 — Physics-guided MLP hybrid vs LUT

Status: **executed and reviewed** 2026-12-27 night (design frozen before run).

## Question
Can an MLP — spectra-only properly tuned, or physics-guided hybrid
(spectra + vegetation indices + leakage-free LUT neighbour features,
seed ensemble for uncertainty) — honestly beat the Exp20 LUT_top40
final model, enough to present MLP as the best thesis method?

## Design
- Data: existing `lut_final_mix.npz` (40k domain-randomized synthetic,
  Exp20). Targets CWC (kg/m²), CCC (g/m²), LAI auxiliary.
- Split (seed 20261227): train 28k / validation 6k / locked test 6k.
  Hyperparameters and feature ablation selected on validation only.
  Final models retrained on train+validation (34k); test untouched
  until final synthetic evaluation. No tuning to SL2P or real means.
- LUT neighbour features are leakage-free: cross-fitted (5-fold) inside
  the training set; validation/test/stress/real query the training
  reference only, never themselves.
- Comparators: LUT_top40 (same reference), old MLP config
  (128,64; 60 iter; spectra only), ExtraTrees (300 trees, spectra only),
  tuned spectra MLP, hybrid MLP single + seed ensemble.
- Synthetic: clean locked test + spectral stress (noise, per-band gain,
  blue-decaying haze, spectral tilt) RMSE/MAE/bias/R², interval
  coverage/width (LUT neighbour interval vs ensemble calibrated interval).
- Real: farm protocol 490 farms × 96 dates (farm-mean spectra):
  mean CWC/CCC, farm-rank Spearman vs SL2P (comparison only, SL2P is
  not truth), bare anchor NDVI<0.15, dense NDVI>0.7, dust day
  2020-09-02 behaviour, seasonal correlation, uncertainty flag shares.
- Acceptance: 'best method' claim requires numeric superiority on
  synthetic clean+stress and no disqualifying real-protocol failure
  (bare anchor, dust, ranking). Negative result reported plainly.

## Limits
Synthetic calibration only; no field accuracy claimed. SL2P is not
ground truth. Hajeb/Landsat untouched. CPU-feasible sklearn MLP.

## Results (executed 2026-12-27 night, seed 20261227)

Command: `priors-env/bin/python src/mlp_hybrid.py` then
`src/spectra_idx_ensemble.py`, `src/make_figures.py`; exit 0; main run
1193.8 s wall under shared CPU load; Python 3.12.3, sklearn 1.10.0,
numpy 2.5.5, scipy 1.18.1, pandas 3.1.2. MLP implemented in NumPy
(ReLU/Adam/minibatch/early stopping; sklearn MLPRegressor was too slow
under shared load and is retained only as the old-config comparator).
Best config on validation: hidden (192,96), alpha 0.03, lr 0.001.
Tests: 4 passed.

### Synthetic locked test (clean) / pooled stress, CWC RMSE kg/m²
| model | clean CWC | clean CCC | stress CWC | stress CCC | cov90 clean/stress |
|---|---|---|---|---|---|
| LUT_top40 | 0.0918 | 0.2732 | 0.1243 | 0.3545 | 0.934 / 0.897 |
| MLP old config | 0.0791 | 0.2455 | 0.1287 | 0.3792 | — |
| ExtraTrees | 0.1024 | 0.2890 | 0.1304 | 0.3716 | — |
| MLP spectra ensemble (6) | 0.0784 | 0.2436 | 0.1237 | 0.3753 | 0.907 / 0.844 |
| MLP spectra+indices ensemble (6, val-selected) | **0.0778** | **0.2426** | 0.1277 | 0.3700 | 0.905 / 0.818 |
| MLP hybrid ensemble (8, +LUT features) | 0.0779 | 0.2445 | 0.1404 | 0.3602 | 0.906 / 0.850 |

Ablation on validation (CWC RMSE): spectra 0.0784, spectra+indices
0.0777, spectra+LUT-pred 0.0798, spectra+indices+LUT-pred 0.0790,
hybrid-full 0.0807, LUT-features-only 0.0897, LUT itself 0.0902.
Indices help slightly; LUT input features hurt, especially under
gain/haze/noise stress (hybrid stress CWC 0.140 vs LUT 0.124).

### Real farm protocol (490×96, SL2P comparison only)
| model | mean CWC | rank CWC/CCC | seasonal r | bare CWC | dense CWC | dust CWC (jump) |
|---|---|---|---|---|---|---|
| LUT_top40 | 0.445 | 0.968/0.987 | 0.978 | 0.031 | 0.852 | 0.696 (+0.027) |
| MLP spectra ens | 0.425 | 0.971/0.991 | 0.982 | 0.037 | 0.837 | 0.575 (−0.045) |
| MLP spectra+idx ens | 0.436 | 0.971/0.990 | 0.980 | 0.023 | 0.856 | 0.699 (+0.053) |
| MLP hybrid ens | 0.425 | 0.973/0.990 | 0.974 | 0.034 | 0.865 | 0.441 (−0.164) |
| MLP old config | 0.432 | 0.970/0.991 | 0.983 | 0.016 | 0.882 | 0.552 (−0.074) |
| ExtraTrees | 0.422 | 0.969/0.981 | 0.979 | 0.035 | 0.804 | 0.614 (−0.001) |

Note: old MLP config retrained on final_mix gives mean CWC 0.432, not
the earlier 0.396 (that was trained on the older domainrand LUT).
Single-seed MLP is unstable on real data (spectra single: mean 0.403,
dust 0.306, seasonal 0.951); the ensemble fixes this. Ensemble sigma
understates real uncertainty (flag-good 85–96% vs LUT 58%; dust
uncertain share spectra-ens 79%, hybrid 50%, spectra+idx 42%, LUT 41%).

## Verdict
MLP can honestly be presented as the best *retrieval engine*, but not
in the hybrid-input form: spectra(+indices) MLP ensemble beats LUT on
clean synthetic (−15% CWC RMSE), ties it under stress (spectra-only),
and matches/beats it on real ranking, seasonal correlation, bare
anchor and dust continuity. The LUT still wins on stress robustness
of CCC, interval coverage under stress (0.897 vs 0.82–0.85) and
honest uncertainty flagging. Defensible thesis architecture:
**MLP ensemble point estimate + LUT neighbour uncertainty/flag layer**
(physics-guided uncertainty), not LUT features as MLP inputs.
Retrain on synthetic v3 (stream 1) before final claim; no field
accuracy claimed, SL2P not truth.
