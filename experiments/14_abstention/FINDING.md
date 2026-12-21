# Experiment 14 — Validation-only abstention

**Status:** Synthetic runner and unit tests pass in GitHub Actions; workstation/geo rerun pending.

## Question
Can a novelty threshold be selected on validation data to cap empirical retrieval error, then evaluated without retuning on a held-out synthetic test set?

## Synthetic smoke result
- Validation size: 1,000.
- Maximum validation empirical risk: 0.08.
- Selected threshold: 0.5871.
- Validation coverage: 58.4%; empirical risk: 0.07974.
- Held-out test coverage: 60.0%; empirical risk: 0.08372.

The validation-to-test risk difference is sampling variability; the method does not provide a finite-sample guarantee.

## Run
\`\`\`bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/14_abstention/run_synthetic.py
\`\`\`

## Limitations
The score-error relation is synthetic and controlled. Real calibration requires a representative validation set, a locked independent test set, and explicit handling of site/time dependence. This is not conformal prediction or guaranteed risk control.
