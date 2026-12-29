# Experiment 33 — Physical wet soil + dropout-flag A/B + band-dropout augmentation

Wave 5 of the overnight PGML loop (2026-12-29).

- **A `exp32_physcal`** — Exp32 guard-train members (cache, no retraining)
  + physical wet-soil calibration only.
- **B `physwet_train`** — guard-train retraining with the Exp30 wet proxy
  (0.25 floor) replaced by physical saturated copies (soil-share only, no
  floor) + physical calibration.
- **C `physwet_dropout_aug`** — B + 2,975 band-dropout augmentation copies
  (2/3 B11, 1/3 B5) + physical calibration.
- Physical `wet_soil_physical` replaces `saturated_wet_soil` in
  calibration + acceptance; old scenario/proxy report-only as labelled
  nonphysical bounds.
- Flag A/B on arm B: cap z=3 vs 10 and/or drop_b11 excluded from rhat,
  predeclared criterion in `FINDING.md` (synthetic B11 coverage loss
  ≤0.01, pooled 0.88–0.92, vs real winter-cereal-candidate Aug uncertain
  share; no real labels).

Rules: no field/crop accuracy claim, SL2P not used, no pixel masking,
Hajeb and Landsat untouched, no crop labels (phenology candidates only),
no push. Flag thresholds 0.12/0.18 unchanged. No tuning on test.

## Run

```bash
~/workspace/RS/Thesis/data/priors-env/bin/python \
  experiments/robustness/33_physical_wetsoil_flag_ab/src/run_exp33.py
~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest \
  experiments/robustness/33_physical_wetsoil_flag_ab/tests -q
```

Sequential CPU only; BLAS thread caps = 2 set before numpy import;
per-member cache in `outputs/cache/` (resumable).

## Outputs

- `outputs/summary.json` — arms, acceptance, flag A/B, real candidates.
- `outputs/metrics.csv` — per-arm per-scenario synthetic metrics.
- `outputs/calibration_metrics.csv` — calibration-split coverage/width.
- `outputs/flag_ab.csv` — dropout-feature variants (arm B).
- `outputs/real_candidate_metrics.csv` — candidate protocol, all arms.
- `figures/fig1-fa-physical-wetsoil-flag-ab.png` — Persian annotated bars.
- `FINDING.md` — questions, design, results, verdict, next wave.
