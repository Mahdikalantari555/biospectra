"""Bounded-memory window iteration over rasters."""

from __future__ import annotations

from typing import Iterator

from biospectra.core.errors import ValidationError


def iter_windows(width: int, height: int, tile_size: int) -> Iterator[tuple[int, int, int, int]]:
    """Yield ``(row_off, col_off, nrows, ncols)`` windows covering the grid.

    The last row/column of windows is clipped to the grid so memory usage per
    window stays bounded by ``tile_size``.
    """
    if width < 1 or height < 1:
        raise ValidationError("Raster grid must be non-empty")
    if tile_size < 1:
        raise ValidationError("tile_size must be >= 1")
    for row_off in range(0, height, tile_size):
        nrows = min(tile_size, height - row_off)
        for col_off in range(0, width, tile_size):
            ncols = min(tile_size, width - col_off)
            yield row_off, col_off, nrows, ncols


def window_count(width: int, height: int, tile_size: int) -> int:
    rows = (height + tile_size - 1) // tile_size
    cols = (width + tile_size - 1) // tile_size
    return rows * cols
