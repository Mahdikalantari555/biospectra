# Experiment 32 — Guard at training level + wet-soil audit + real flag gap

Wave 4 of the overnight PGML loop (2026-12-29).

- `v33_guard_train` — v3.3 multi-crop data (Exp30, rebuilt
  deterministically) retrained with the Exp29 input guard at
  training-feature level (guarded `build_features` in `PGML.fit`) +
  guard at inference + Exp31 recalibration with band-dropout features.
  Members cached per seed in `outputs/cache/` (resumable).
- Compared against `v33_raw` (Exp30 cache), `v33_guard_inference`
  (Exp31 arm, recomputed) and `v32_guardB` (Exp29 cache) under the
  same predeclared acceptance as Exp31.
- Wet-soil physics audit: Exp27 `saturated_wet_soil` (whole-spectrum
  darkening) vs a first-order physical scenario
  `x' = x*(1 - s*f_soil*(1-wet))`, by `f_soil`/LAI terciles.
- Real flag domain-gap check: drop_max/rhat distributions and rhat²
  term decomposition for Exp28/30 phenology-candidate groups vs the
  synthetic calibration reference. No fix applied.

Rules: no field/crop accuracy claim, SL2P not used, no pixel masking,
Hajeb and Landsat untouched, no crop labels (phenology candidates
only), no push. Flag thresholds 0.12/0.18 unchanged. No tuning on test.

## Run

```bash
~/workspace/RS/Thesis/data/priors-env/bin/python \
  experiments/robustness/32_guard_train_wetsoil_audit/src/run_exp32.py
~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest \
  experiments/robustness/32_guard_train_wetsoil_audit/tests -q
```

Sequential CPU only; BLAS thread caps = 2 set before numpy import.

## Outputs

- `outputs/summary.json` — acceptance, key numbers, wet audit, flag gap.
- `outputs/metrics.csv` — per-scenario synthetic metrics (4 arms).
- `outputs/calibration_metrics.csv` — calibration-split coverage/width.
- `outputs/wetsoil_audit.csv` — wet scenarios × f_soil/LAI strata.
- `outputs/real_candidate_metrics.csv` — candidate protocol, both guard arms.
- `figures/fig1-fa-guard-train-wetsoil-audit.png` — Persian annotated bars.
- `FINDING.md` — questions, design, results, verdict, next wave.
