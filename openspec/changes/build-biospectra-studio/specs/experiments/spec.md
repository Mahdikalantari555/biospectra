# Capability: Automated Experiments

## Requirement: Experiment designs
The system SHALL support parameter sweeps, Latin-hypercube designs, repeated noise realizations, multi-start runs, and algorithm comparisons.
### Scenario: Execute experiment
- WHEN a valid design is submitted
- THEN execute requested repetitions and persist individual results plus summary.

## Requirement: Reproducibility manifest
Every experiment SHALL record parameter definitions/units/bounds, design, seed, noise model, model/SRF versions, optimizer settings, software version, and input provenance.
### Scenario: Reproduce experiment
- WHEN a saved manifest is loaded
- THEN reconstruct its configuration or explicitly report unavailable dependencies or inputs.
