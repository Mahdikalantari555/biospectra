"""Mask composition: nodata, QA layers, ROI and value ranges."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import ValidationError
from biospectra.satellite.raster import open_aligned


@dataclass(slots=True)
class MaskConfig:
    use_nodata: bool = True
    qa_path: str | None = None
    qa_exclude: list[int] = field(default_factory=list)
    roi: list[int] | None = None  # [col_off, row_off, width, height]
    value_range: dict[str, list[float]] = field(default_factory=dict)  # srf_band -> [min, max]

    @classmethod
    def from_mapping(cls, payload: dict[str, Any] | None) -> "MaskConfig":
        payload = dict(payload or {})
        config = cls(
            use_nodata=bool(payload.get("use_nodata", True)),
            qa_path=payload.get("qa_path"),
            qa_exclude=[int(item) for item in payload.get("qa_exclude", [])],
            roi=payload.get("roi"),
            value_range={
                str(key): [float(v) for v in value]
                for key, value in (payload.get("value_range") or {}).items()
            },
        )
        if config.roi is not None:
            if len(config.roi) != 4:
                raise ValidationError("roi must be [col, row, width, height]")
            col, row, width, height = (int(item) for item in config.roi)
            if width < 1 or height < 1 or col < 0 or row < 0:
                raise ValidationError("roi has invalid geometry")
        for key, value in config.value_range.items():
            if len(value) != 2 or value[0] > value[1]:
                raise ValidationError(f"value_range for {key} must be [min, max]")
        return config

    def to_dict(self) -> dict[str, Any]:
        return {
            "use_nodata": self.use_nodata,
            "qa_path": self.qa_path,
            "qa_exclude": list(self.qa_exclude),
            "roi": list(self.roi) if self.roi else None,
            "value_range": {k: list(v) for k, v in self.value_range.items()},
        }


class MaskBuilder:
    """Composes validity masks for windows of the source raster."""

    def __init__(self, source: Any, config: MaskConfig, *, srf_band_order: list[str]) -> None:
        self.source = source
        self.config = config
        self.srf_band_order = srf_band_order
        self._qa = None
        if config.qa_path:
            self._qa = open_aligned(config.qa_path, reference=source)

    def close(self) -> None:
        if self._qa is not None:
            self._qa.close()
            self._qa = None

    def __enter__(self) -> "MaskBuilder":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def valid_mask(
        self,
        window: tuple[int, int, int, int],
        raw_bands: list[NDArray[np.float64]],
        scaled_bands: list[NDArray[np.float64]],
    ) -> NDArray[np.bool_]:
        row_off, col_off, nrows, ncols = window
        valid = np.ones((nrows, ncols), dtype=bool)

        if self.config.use_nodata and self.source.nodata is not None:
            nodata = self.source.nodata
            for raw in raw_bands:
                if np.isnan(nodata):
                    valid &= ~np.isnan(raw)
                else:
                    valid &= raw != nodata

        for raw, scaled in zip(raw_bands, scaled_bands):
            valid &= np.isfinite(scaled)

        # Value-range constraints per SRF band (applied to scaled reflectance).
        for index, band in enumerate(self.srf_band_order):
            limits = self.config.value_range.get(band)
            if limits:
                valid &= (scaled_bands[index] >= limits[0]) & (scaled_bands[index] <= limits[1])

        if self._qa is not None and self.config.qa_exclude:
            from rasterio.windows import Window

            qa_values = self._qa.read(1, window=Window(col_off, row_off, ncols, nrows))
            excluded = np.isin(qa_values, np.asarray(self.config.qa_exclude))
            valid &= ~excluded

        if self.config.roi is not None:
            roi_col, roi_row, roi_w, roi_h = (int(item) for item in self.config.roi)
            rows = np.arange(row_off, row_off + nrows)[:, None]
            cols = np.arange(col_off, col_off + ncols)[None, :]
            in_roi = (
                (rows >= roi_row)
                & (rows < roi_row + roi_h)
                & (cols >= roi_col)
                & (cols < roi_col + roi_w)
            )
            valid &= in_roi

        return valid
