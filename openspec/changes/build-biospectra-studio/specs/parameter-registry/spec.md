# Capability: Parameter Registry

## Requirement: Central metadata
The system SHALL define every parameter in one registry with stable ID, label, physical meaning, unit, bounds, default, transform, and provenance.
### Scenario: Render controls
- WHEN the UI loads a model configuration
- THEN controls SHALL be generated from registry metadata and show units, bounds, and mode.

## Requirement: Constraint modes
Each parameter SHALL support active, fixed, and prior-constrained modes.
### Scenario: Build free vector
- WHEN inversion starts
- THEN fixed parameters SHALL be excluded from the optimizer vector
- AND prior-constrained parameters SHALL contribute through an explicit documented term.

## Requirement: Identifiability warning
- WHEN selected free parameters are weakly identifiable from available observations
- THEN show a warning with diagnostic evidence
- AND do not imply unique recovery.
