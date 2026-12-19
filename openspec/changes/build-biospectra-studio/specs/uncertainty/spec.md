# Capability: Advanced Uncertainty

## Requirement: Sensitivity and identifiability
The system SHALL provide Jacobian and scaled sensitivity, rank/conditioning diagnostics, and parameter correlations.
### Scenario: Diagnose identifiability
- WHEN a fitted result is analyzed
- THEN identify weak sensitivities and correlated parameters with supporting diagnostics.

## Requirement: Multi-start and profile likelihood
The system SHALL support multi-start dispersion and profile likelihood for selected parameters.
### Scenario: Estimate stability
- WHEN uncertainty analysis runs
- THEN report method-specific intervals/dispersion and assumptions.

## Requirement: Honest uncertainty labels
The system SHALL distinguish local approximations from calibrated posterior uncertainty and SHALL NOT label local covariance as a posterior.
