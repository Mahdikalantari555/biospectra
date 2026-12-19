# Capability: Scientific Exports

## Requirement: Complete scientific result export
The system SHALL export spectra, parameter tables, experiment manifests, diagnostics, logs, and georeferenced raster products in appropriate machine-readable formats.
### Scenario: Export inversion
- WHEN an inversion is exported
- THEN include values and units, fit metrics, model/SRF provenance, optimizer settings, and warnings.

## Requirement: Raster export
- WHEN raster processing completes
- THEN parameter maps and quality layers SHALL be available as georeferenced rasters with a companion metadata manifest.
