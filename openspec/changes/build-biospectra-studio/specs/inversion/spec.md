# Capability: Hybrid Inversion

## Requirement: Hybrid retrieval
The system SHALL initialize candidates using LUT/global search and refine them with bounded local optimization.
### Scenario: Retrieve synthetic observation
- WHEN a valid spectrum and parameter constraints are supplied
- THEN return retrieved parameters, predicted spectrum, residual metrics, convergence state, and evaluation count.

## Requirement: Weighted objective
The system SHALL support positive per-band weights and explicit prior/regularization terms.
### Scenario: Weighted fit
- WHEN weights and priors are configured
- THEN apply them consistently and report spectral and prior objective contributions separately.

## Requirement: Reproducibility
The system SHALL record seeds and all optimizer settings.
### Scenario: Repeat run
- WHEN input, seed, versions, and settings are identical
- THEN deterministic stages SHALL agree within documented numerical tolerances.
