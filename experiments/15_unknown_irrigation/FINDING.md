# Experiment 15 — Unknown irrigation pulse observability

**Status:** Implemented; synthetic runner and full-column-rank assertion pass in GitHub Actions (Python 3.11.18).

## Question
Can LAI and leaf-Cw trajectories locally distinguish the magnitude and timing of one unobserved irrigation pulse under the illustrative three-state process model?

## Design
- 30 daily steps; initial relative storage 0.20.
- Fixed GDD, rainfall and ET0 forcing; one hidden pulse (80 mm at day index 12).
- Two unknowns: pulse magnitude and continuous pulse day.
- Central finite differences of the flattened LAI/Cw trajectory; parameter-scaled singular-value analysis.
- Irrigation is an optional fourth forcing channel; three-channel forcing remains backward-compatible.

## Limitations
This is a structural/local sensitivity experiment, not an irrigation detector. It assumes the process model and all non-pulse inputs are known. In field conditions, irrigation can be confounded with rainfall, soil capacity, ET0 bias and process parameters. A full multi-input identifiability analysis and realistic observation operator are required before estimating irrigation.

## Run
\`\`\`bash
PYTHONPATH=studio-app/backend/src python experiments/15_unknown_irrigation/run_synthetic.py
\`\`\`
