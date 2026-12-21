# Experiment 12 — Temporal twin identifiability

**Status:** Synthetic runner and unit tests pass in GitHub Actions; workstation/geo rerun pending.

## Question
Do LAI/Cw satellite-like observations over time contain local sensitivity to the three initial states [LAI, Cw, relative soil storage] under different forcing regimes?

## Design
Central finite differences perturb each initial state and calculate the singular-value rank of the flattened [LAI, Cw] trajectory sensitivity matrix. Scenarios include wet, dry-down, and an LAI-only/no-growth negative control.

## Synthetic smoke result
- Dry-down: rank 3/3; condition number 6.65.
- Wet: rank 3/3; condition number 6.73.
- Negative control: rank 1/3, as expected by construction.

These are local initial-state sensitivity results for the illustrative process model only. They do not establish global identifiability, process-parameter identifiability, or identifiability under PROSAIL observation physics.

## Run
\`\`\`bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/12_twin_identifiability/run_synthetic.py
\`\`\`

## Required next tests
1. Replace direct [LAI, Cw] observations with PROSAIL-D + Sentinel-2 SRF observations.
2. Add realistic retrieval noise, missing acquisitions and cloud gaps.
3. Experiment 15 now adds a separate single-pulse magnitude/time sensitivity test; jointly unknown rain/irrigation and process parameters remain untested.
4. Evaluate multiple parameter draws and profile/global diagnostics before making identifiability claims.
