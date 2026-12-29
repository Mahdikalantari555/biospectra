# Experiment 34 — Full physical consistency + dropout dose + flag A/B on arm C

Wave 6 of the overnight PGML loop (2026-12-29).

- **B `physwet_train` / C `physwet_dropout_aug`** — Exp33 members from
  cache (not retrained; clean CWC reproduction asserted exact).
- **D `full_physical_dropout_aug`** — C recipe with the 677
  whole-spectrum `saturated_wet_soil` rows inside edge-augment copies
  replaced by physical soil-share wet copies (same rows/rng/strengths).
- **E `full_physical_half_dose`** — D with 1,488 dropout copies (exact
  subset of the 2,975; base = D, predeclared in `FINDING.md`).
- Flag A/B (`base_cap10_b11`, `cap3`, `nob11_rhat`, `cap3_nob11`) refit
  on C (primary) and D/E, same predeclared acceptability rule as Exp33.
- Member/seed variance of C−B, D−C, E−D contrasts (paired by seed;
  bounds seed/init variance only).
- Same 7 acceptance criteria as Exp33; lock-candidate rule predeclared
  in `FINDING.md`. Verdict: **D + nob11_rhat flag** is the lock
  candidate; E rejected (B11 coverage loss 0.021 vs D, real
  winter-candidate Aug uncertain 46.3%) despite synthetic 7/7.

Rules: no field/crop accuracy claim, SL2P not used, no pixel masking,
Hajeb and Landsat untouched, no crop labels (phenology candidates only),
no push. Flag thresholds 0.12/0.18 unchanged. No tuning on test.

## Run

```bash
~/workspace/RS/Thesis/data/priors-env/bin/python \
  experiments/robustness/34_full_physical_dropout_dose/src/run_exp34.py
~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest \
  experiments/robustness/34_full_physical_dropout_dose/tests -q
```

Sequential CPU only; BLAS thread caps = 2 set before numpy import;
per-member cache in `outputs/cache/` (resumable). Runtime 839.8 s.

## Outputs

- `outputs/summary.json` — arms, acceptance, flag A/B, member contrasts,
  lock candidate, real candidates.
- `outputs/metrics.csv` — per-arm per-scenario synthetic metrics.
- `outputs/calibration_metrics.csv` — calibration-split coverage/width.
- `outputs/flag_ab.csv` — dropout-feature variants (arms C/D/E).
- `outputs/member_metrics.csv` — per-member CWC RMSE, key scenarios.
- `outputs/real_candidate_metrics.csv` — candidate protocol, all arms.
- `figures/fig1-fa-full-physical-dose.png` — Persian annotated bars.
- `FINDING.md` — questions, predeclared design/acceptance/lock rule,
  results, verdict.
