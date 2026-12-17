# Capability: Satellite Processing

## Requirement: Raster metadata
The system SHALL inspect and preserve CRS, affine transform, nodata, scale/offset, and band metadata.
### Scenario: Inspect scene
- WHEN a raster is selected
- THEN show spatial and spectral metadata before processing.

## Requirement: Mask-aware tiled execution
The system SHALL support QA/cloud/user masks and bounded-memory windowed processing.
### Scenario: Process masked scene
- WHEN raster and mask inputs are supplied
- THEN exclude masked pixels from retrieval and preserve mask provenance.

## Requirement: Georeferenced exports
The system SHALL export parameter and quality layers with correct georeferencing and nodata.
### Scenario: Export maps
- WHEN processing completes
- THEN output CRS/transform SHALL match the source grid and include a provenance manifest.
