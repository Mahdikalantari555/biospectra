"""Official Sentinel-2 granule angle grids (MTD_TL.xml) mapped to a target grid.

The L2A tile metadata ships 23x23 sun and viewing-incidence angle grids on a
5 km lattice anchored at the tile upper-left corner. These are official
metadata, not imputed nominal angles. Viewing azimuth is derived as the
relative azimuth (sun azimuth minus view azimuth), which is the quantity the
retrieval observation operator uses.

Missing metadata yields NaN masks and a `missing` provenance; callers must
abstain rather than substitute default angles.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]
ANGLE_FILES = ("MTD_TL.xml", "granule_metadata.xml", "mtl_tl.xml", "MTD_TL.xml.gz")


@dataclass(frozen=True, slots=True)
class AngleGrid:
    zenith: FloatArray
    azimuth: FloatArray
    origin_x: float
    origin_y: float
    col_step_m: float
    row_step_m: float
    source: str

    def coordinates(self) -> tuple[FloatArray, FloatArray]:
        rows, cols = np.arange(self.zenith.shape[0]), np.arange(self.zenith.shape[1])
        x = self.origin_x + (cols + 0.5) * self.col_step_m
        y = self.origin_y - (rows + 0.5) * self.row_step_m
        return np.meshgrid(x, y)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _values_grid(element: ET.Element) -> FloatArray | None:
    rows: list[list[float]] = []
    for values in element.iter():
        if _local(values.tag) != "VALUES":
            continue
        cells: list[float] = []
        for token in (values.text or "").split():
            try:
                cells.append(float(token))
            except ValueError:
                cells.append(math.nan)
        if cells:
            rows.append(cells)
    if not rows:
        return None
    width = max(len(row) for row in rows)
    padded = [row + [math.nan] * (width - len(row)) for row in rows]
    return np.asarray(padded, dtype=np.float64)


def _angle_block(root: ET.Element, tag: str) -> tuple[FloatArray, FloatArray] | None:
    for element in root.iter():
        if _local(element.tag) != tag:
            continue
        zenith = azimuth = None
        for child in element.iter():
            local = _local(child.tag)
            if local == "Zenith" and zenith is None:
                zenith = _values_grid(child)
            elif local == "Azimuth" and azimuth is None:
                azimuth = _values_grid(child)
        if zenith is not None and azimuth is not None and zenith.shape == azimuth.shape:
            return zenith, azimuth
    return None


def _grid_origin(root: ET.Element) -> tuple[float, float, float] | None:
    """Return (ULX, ULY, pixel size) from the 20 m tile geoposition."""
    for element in root.iter():
        if _local(element.tag) != "Geoposition":
            continue
        values = {_local(child.tag): child for child in element.iter()}
        try:
            return float(values["ULX"].text), float(values["ULY"].text), float(values["XDIM"].text)
        except (KeyError, TypeError, ValueError):
            continue
    return None


def _resolution_20(root: ET.Element) -> float:
    for element in root.iter():
        if _local(element.tag) == "Geoposition":
            resolution = element.get("resolution")
            if resolution == "20":
                dims = {_local(child.tag): child for child in element.iter()}
                try:
                    return float(dims["XDIM"].text)
                except (KeyError, TypeError, ValueError):
                    return 20.0
    return 20.0


def _tile_crs(root: ET.Element) -> str | None:
    """Return HORIZONTAL_CS_CODE (e.g. 'EPSG:32614') from Tile_Geocoding, if present."""
    for element in root.iter():
        if _local(element.tag) == "HORIZONTAL_CS_CODE":
            code = (element.text or "").strip()
            if code:
                return code
    return None


def _circular_nanmean_deg(stack: FloatArray) -> FloatArray:
    """Compute circular mean across axis=0 in degrees [0, 360), preserving all-NaN cells."""
    rad = np.deg2rad(stack)
    finite = np.isfinite(rad)
    count = np.sum(finite, axis=0)
    cos_sum = np.sum(np.where(finite, np.cos(rad), 0.0), axis=0)
    sin_sum = np.sum(np.where(finite, np.sin(rad), 0.0), axis=0)
    out = np.full(stack.shape[1:], np.nan, dtype=np.float64)
    has_val = count > 0
    if np.any(has_val):
        out[has_val] = np.rad2deg(np.arctan2(sin_sum[has_val], cos_sum[has_val])) % 360.0
    return out


def _nanmean_quiet(stack: FloatArray) -> FloatArray:
    """Arithmetic mean across axis=0 ignoring NaNs, without empty-slice warnings."""
    finite = np.isfinite(stack)
    count = np.sum(finite, axis=0)
    total = np.sum(np.where(finite, stack, 0.0), axis=0)
    out = np.full(stack.shape[1:], np.nan, dtype=np.float64)
    has_val = count > 0
    if np.any(has_val):
        out[has_val] = total[has_val] / count[has_val]
    return out


def parse_mtl_tl_angles(path: str | Path) -> dict[str, Any]:
    """Parse sun and viewing angle grids from an S2 L2A MTD_TL.xml file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Granule angle metadata not found: {path}")
    if path.suffix == ".gz":
        import gzip

        text = gzip.decompress(path.read_bytes()).decode("utf-8-sig", errors="replace")
        root = ET.fromstring(text)
    else:
        root = ET.parse(path).getroot()
    sun = _angle_block(root, "Sun_Angles_Grid")
    view_blocks: list[tuple[FloatArray, FloatArray]] = []
    for element in root.iter():
        if _local(element.tag) != "Viewing_Incidence_Angles_Grids":
            continue
        zenith = azimuth = None
        for child in element.iter():
            local = _local(child.tag)
            if local == "Zenith" and zenith is None:
                zenith = _values_grid(child)
            elif local == "Azimuth" and azimuth is None:
                azimuth = _values_grid(child)
        if zenith is not None and azimuth is not None and zenith.shape == azimuth.shape:
            view_blocks.append((zenith, azimuth))
    if sun is None:
        raise ValueError(f"No Sun_Angles_Grid in {path}")
    if not view_blocks:
        raise ValueError(f"No Viewing_Incidence_Angles_Grids in {path}")
    zenith_stack = np.stack([b[0] for b in view_blocks])
    azimuth_stack = np.stack([b[1] for b in view_blocks])
    view_zenith = _nanmean_quiet(zenith_stack)
    view_azimuth = _circular_nanmean_deg(azimuth_stack)
    # If every view block is NaN outside a shared swath, fall back to the first
    # finite grid rather than returning an all-NaN mask.
    if not np.isfinite(view_zenith).any():
        view_zenith = view_blocks[0][0]
        view_azimuth = view_blocks[0][1]
    origin = _grid_origin(root)
    if origin is None:
        raise ValueError(f"No tile Geoposition in {path}")
    ulx, uly, pixel_size = origin
    tile_crs = _tile_crs(root)
    # Angle grids are anchored at the tile upper-left corner, independent of
    # the 20 m pixel size; COL_STEP/ROW_STEP are authoritative when present.
    col_step = row_step = 5000.0
    seen_col = seen_row = False
    for element in root.iter():
        tag = _local(element.tag)
        if tag == "COL_STEP" and not seen_col:
            try:
                col_step = float(element.text)
                seen_col = True
            except (TypeError, ValueError):
                continue
        elif tag == "ROW_STEP" and not seen_row:
            try:
                row_step = float(element.text)
                seen_row = True
            except (TypeError, ValueError):
                continue
        if seen_col and seen_row:
            break
    return {
        "sun_zenith": sun[0], "sun_azimuth": sun[1],
        "view_zenith": view_zenith, "view_azimuth": view_azimuth,
        "origin_x": ulx, "origin_y": uly, "pixel_size_m": pixel_size,
        "col_step_m": col_step, "row_step_m": row_step,
        "tile_crs": tile_crs,
        "n_view_grids": len(view_blocks),
        "source": str(path),
    }


def relative_azimuth(sun_azimuth: FloatArray, view_azimuth: FloatArray) -> FloatArray:
    return np.abs((sun_azimuth - view_azimuth + 180.0) % 360.0 - 180.0)


def _interpolate_angles(grid: AngleGrid, xs: FloatArray, ys: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Bilinear interpolation of zenith and vectorised azimuth on the 5 km lattice."""
    from scipy.interpolate import RegularGridInterpolator

    col_f = (xs - grid.origin_x) / grid.col_step_m
    row_f = (grid.origin_y - ys) / grid.row_step_m
    points = np.column_stack([row_f.ravel(), col_f.ravel()])
    zen_interp = RegularGridInterpolator((np.arange(grid.zenith.shape[0]),
                                        np.arange(grid.zenith.shape[1])), grid.zenith,
                                        bounds_error=False, fill_value=np.nan)
    az_interp = RegularGridInterpolator(
        (np.arange(grid.zenith.shape[0]), np.arange(grid.zenith.shape[1])),
        np.stack([np.cos(np.deg2rad(grid.azimuth)),
                  np.sin(np.deg2rad(grid.azimuth))], axis=-1),
        bounds_error=False, fill_value=np.nan,
    )
    zen = zen_interp(points).reshape(xs.shape)
    components = az_interp(points)
    valid = np.all(np.isfinite(components), axis=1)
    azimuth = np.full(xs.size, np.nan)
    azimuth[valid] = np.rad2deg(np.arctan2(components[valid, 1], components[valid, 0])) % 360.0
    return zen.reshape(xs.shape), azimuth.reshape(xs.shape)


def geometry_arrays_on_grid(metadata: dict[str, Any], target_grid: tuple[int, int, Any, Any],
                           *, interpolation: str = "bilinear") -> dict[str, Any]:
    """Map parsed angle metadata to a (height, width, transform, crs) target grid."""
    height, width, transform, crs = target_grid
    if interpolation != "bilinear":
        raise ValueError("Only bilinear angle interpolation is supported")

    def _grid(zenith: np.ndarray, azimuth: np.ndarray) -> AngleGrid:
        return AngleGrid(
            zenith=zenith, azimuth=azimuth,
            origin_x=float(metadata["origin_x"]), origin_y=float(metadata["origin_y"]),
            col_step_m=float(metadata["col_step_m"]), row_step_m=float(metadata["row_step_m"]),
            source="MTD_TL",
        )

    # Pixel-centre coordinates in the target grid's CRS.
    cols_idx, rows_idx = np.meshgrid(np.arange(width), np.arange(height))
    xs = transform.c + (cols_idx + 0.5) * transform.a + (rows_idx + 0.5) * transform.b
    ys = transform.f + (cols_idx + 0.5) * transform.d + (rows_idx + 0.5) * transform.e
    # The angle lattice is in the tile CRS from HORIZONTAL_CS_CODE; reproject
    # pixel centres only when target CRS differs from the declared tile CRS.
    tile_crs = metadata.get("tile_crs")
    if tile_crs and crs is not None:
        from rasterio.crs import CRS
        from rasterio.warp import transform as warp_transform
        if CRS.from_user_input(crs) != CRS.from_user_input(tile_crs):
            xs_t, ys_t = warp_transform(crs, tile_crs,
                                        xs.ravel().tolist(), ys.ravel().tolist())
            xs = np.asarray(xs_t, dtype=float).reshape(height, width)
            ys = np.asarray(ys_t, dtype=float).reshape(height, width)

    sun_zen, sun_az = _interpolate_angles(
        _grid(metadata["sun_zenith"], metadata["sun_azimuth"]), xs.ravel(), ys.ravel())
    view_zen, view_az = _interpolate_angles(
        _grid(metadata["view_zenith"], metadata["view_azimuth"]), xs.ravel(), ys.ravel())
    sun_zen = sun_zen.reshape(height, width)
    sun_az = sun_az.reshape(height, width)
    view_zen = view_zen.reshape(height, width)
    view_az = view_az.reshape(height, width)
    rel = relative_azimuth(sun_az, view_az)
    valid = np.isfinite(view_zen) & np.isfinite(view_az) & np.isfinite(sun_zen) & np.isfinite(sun_az)
    return {
        "solar_zenith": sun_zen, "solar_azimuth": sun_az,
        "view_zenith": view_zen, "view_azimuth": view_az,
        "relative_azimuth": rel, "valid": valid,
        "source": "MTD_TL_official_5km_grid",
        "grid_origin": (float(metadata["origin_x"]), float(metadata["origin_y"])),
        "grid_step_m": (float(metadata["col_step_m"]), float(metadata["row_step_m"])),
        "interpolation": "bilinear",
        "tile_crs": tile_crs,
        "n_view_grids": int(metadata.get("n_view_grids", 0)),
    }


def scene_geometry(scene_dir: str | Path, target_grid: tuple[int, int, Any, Any], *,
                   tl_xml_path: str | Path | None = None,
                   interpolation: str = "bilinear") -> dict[str, Any]:
    """Resolve per-pixel geometry for one scene.

    Priority: explicit MTD_TL.xml, a companion MTD_TL.xml in the scene directory,
    then explicit MTL.json view properties as a constant scene-level value.
    Missing everything returns NaNs and provenance `missing`; callers must abstain.
    """
    scene_dir = Path(scene_dir)
    candidates = [Path(tl_xml_path)] if tl_xml_path is not None else []
    candidates.extend(scene_dir / name for name in ANGLE_FILES)
    metadata = None
    used_path = None
    for candidate in candidates:
        if candidate is not None and Path(candidate).is_file():
            try:
                metadata = parse_mtl_tl_angles(candidate)
                used_path = str(candidate)
                break
            except (ValueError, ET.ParseError, FileNotFoundError):
                continue
    if metadata is not None:
        arrays = geometry_arrays_on_grid(metadata, target_grid, interpolation=interpolation)
        arrays["mtl_tl_path"] = used_path
        arrays["geometry_source"] = "MTD_TL_official_angle_grid"
        arrays["geometry_complete"] = bool(np.all(arrays["valid"]))
        return arrays
    # Fallback: explicit MTL.json sun/view properties, used only when no
    # MTD_TL.xml angle grid is available. Missing components stay NaN; a
    # constant view angle is still official metadata, not an imputed value.
    height, width = target_grid[0], target_grid[1]
    sun_zen = sun_az = view_zen = view_az = None
    mtl_path = scene_dir / "MTL.json"
    if mtl_path.is_file():
        import json

        try:
            mtl = json.loads(mtl_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            mtl = {}
        properties = mtl.get("properties", {}) if isinstance(mtl.get("properties", {}), dict) else {}
        sun_angles = mtl.get("METADATA", {}).get("SUN_PARAMETERS", {})
        sun_elevation = sun_angles.get("SUN_ELEVATION", mtl.get("view:sun_elevation"))
        sun_azimuth = sun_angles.get("SUN_AZIMUTH", mtl.get("view:sun_azimuth"))
        solar_zenith_prop = properties.get("s2:mean_solar_zenith")
        solar_azimuth_prop = properties.get("s2:mean_solar_azimuth")
        view_zenith = properties.get("view:off_nadir", properties.get("view:incidence_angle"))
        view_azimuth = properties.get("view:azimuth", properties.get("view:azimuth_angle"))
        if sun_elevation is not None and sun_azimuth is not None:
            sun_zen = np.full((height, width), 90.0 - float(sun_elevation))
            sun_az = np.full((height, width), float(sun_azimuth))
        elif solar_zenith_prop is not None and solar_azimuth_prop is not None:
            sun_zen = np.full((height, width), float(solar_zenith_prop))
            sun_az = np.full((height, width), float(solar_azimuth_prop))
        if view_zenith is not None and view_azimuth is not None:
            view_zen = np.full((height, width), float(view_zenith))
            view_az = np.full((height, width), float(view_azimuth) % 360.0)
    nan = np.full((height, width), np.nan)
    if sun_zen is None and view_zen is None:
        return {
            "solar_zenith": nan, "solar_azimuth": nan.copy(), "view_zenith": nan.copy(),
            "view_azimuth": nan.copy(), "relative_azimuth": nan.copy(),
            "valid": np.zeros((height, width), dtype=bool),
            "source": "missing", "geometry_source": "missing",
            "geometry_complete": False, "mtl_tl_path": None,
        }
    sun_zen = sun_zen if sun_zen is not None else nan
    sun_az = sun_az if sun_az is not None else nan.copy()
    view_zen = view_zen if view_zen is not None else nan.copy()
    view_az = view_az if view_az is not None else nan.copy()
    return {
        "solar_zenith": sun_zen, "solar_azimuth": sun_az,
        "view_zenith": view_zen, "view_azimuth": view_az,
        "relative_azimuth": relative_azimuth(sun_az, view_az),
        "valid": np.isfinite(view_zen) & np.isfinite(view_az)
        & np.isfinite(sun_zen) & np.isfinite(sun_az),
        "source": "MTL_json_properties_constant",
        "geometry_source": "MTL_json_properties",
        "geometry_complete": bool(
            np.isfinite(sun_zen).all()
            and np.isfinite(sun_az).all()
            and np.isfinite(view_zen).all()
            and np.isfinite(view_az).all()
        ),
        "mtl_tl_path": None,
    }