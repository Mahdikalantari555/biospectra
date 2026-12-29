# Experiment 31 — Combined candidate: v3.3 multi-crop + input guard + recalibration

Wave 3 of the overnight PGML loop (2026-12-29). One combined candidate
version, assembled **inference-only from member caches** (no retraining):

- `v33_raw` — Exp30 `pgml_v33_multi` members, raw spectra/features.
- `v33_guard` — same members + Exp29 input guard at inference (guard
  fitted on the 51k train split; guarded spectra + guarded
  `build_features`) + edge-aware uncertainty recalibration with an
  explicit band-dropout detection feature (standardised spectral-
  neighbour residuals before repair; capped, squared in the NNLS
  expected-RMSE features; small grid term in the interval).
- `v32_guardB` — reference: Exp29 arm B (guard in training + inference).

An identical recalibration without the dropout features is fitted in the
same run as an ablation. Same split/protocol as Exp27/29/30
(51k train / 5k test / 4k calibration, seeds 700–703). Test scenarios:
Exp27 core edges + Exp29 extra strong spikes + Exp30 eval proxies
(flooded/senescence/wet-soil). Real candidates: Exp28/30 protocol
(100 m blocks, phenology-candidate classes, 4 dates) — no crop labels,
values not quotable as rice/wheat CWC.

Rules: no field-accuracy claim, SL2P not used, no pixel masking (guard
repairs/clips only), Hajeb and Landsat untouched, no fake crop labels,
no push, no commit by the run script. Flag thresholds 0.12/0.18
unchanged. No tuning on test; calibration split only.

## Run

```bash
~/workspace/RS/Thesis/data/priors-env/bin/python \
  experiments/robustness/31_combined_guard_multicrop/src/run_exp31.py
~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest \
  experiments/robustness/31_combined_guard_multicrop/tests -q
```

Sequential CPU only; BLAS thread caps = 2 set before numpy import.
If a member cache is missing/incomplete the script stops instead of
retraining.

## Outputs

- `outputs/summary.json` — acceptance, key numbers, recalibration params.
- `outputs/metrics.csv` — per-scenario synthetic metrics (3 arms,
  coverage new/ablation/old, flag classes).
- `outputs/calibration_metrics.csv` — calibration-split coverage/width.
- `outputs/real_candidate_metrics.csv` — Exp28/30 candidate protocol,
  `v33_raw` vs `v33_guard`.
- `figures/fig1-fa-combined-guard-multicrop.png` — Persian annotated bars.
- `FINDING.md` — question, design, results, verdict, next step.
