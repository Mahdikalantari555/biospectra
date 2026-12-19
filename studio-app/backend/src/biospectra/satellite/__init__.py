"""Satellite raster ingestion, masks, bounded-memory tiling and exports."""

from biospectra.satellite.process import process_raster
from biospectra.satellite.raster import inspect_raster

__all__ = ["inspect_raster", "process_raster"]
