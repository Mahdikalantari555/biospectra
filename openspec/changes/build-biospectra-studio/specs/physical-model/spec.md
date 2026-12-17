# Capability: Physical Model

## Requirement: Canonical forward model
The system SHALL use PROSPECT-D coupled with 4SAIL as the canonical forward model.
### Scenario: Simulate canopy reflectance
- WHEN valid model parameters and observation geometry are submitted
- THEN return a finite spectrum on a declared wavelength grid
- AND identify model/version and conventions.

## Requirement: Physical input validation
The system SHALL validate parameter domains, units, array shapes, and output validity.
### Scenario: Invalid parameter
- WHEN a parameter is outside its declared domain or has incompatible units
- THEN return a structured error
- AND do not silently clip the input.

## Requirement: Sensor spectral response
The system SHALL convolve spectra using validated, versioned sensor SRF tables.
### Scenario: Sensor simulation
- WHEN a supported sensor is selected
- THEN calculate band responses using its tabulated SRFs
- AND record SRF provenance and band mapping.
### Scenario: Missing authoritative SRF
- WHEN SRF data are missing or invalid
- THEN production retrieval SHALL stop; approximate SRFs may only be explicitly labelled exploratory.
