"""Sentinel-2 L2A scene harmonisation for BioSpectra.

Consumes scene directories produced by thesis_implementation's interactive
GeoDataEngine/Microsoft Planetary Computer downloader. Reflectance bands are
warped to a deterministic 20 m grid; SCL is always nearest-neighbour and stays
categorical. No synthetic 10 m detail is created for red-edge/SWIR bands.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

BANDS = ("blue", "green", "red", "rededge05", "rededge06", "rededge07",
         "nir08", "nir08a", "swir16", "swir22")
SCL_CLEAR = (4, 5)
SCL_CLOUD_SHADOW_SNOW = (3, 8, 9, 10, 11)
DEFAULT_REFLECTANCE_SCALE = 1e-4


def _read_mtl(scene_dir: Path) -> dict:
    path = scene_dir / "MTL.json"
    if not path.is_file():
        raise FileNotFoundError(f"Missing GeoDataEngine scene metadata: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("processing_level") not in (None, "L2A"):
        raise ValueError(f"Expected L2A scene in {scene_dir}")
    return data


def _band_path(scene_dir: Path, band: str) -> Path:
    path = scene_dir / f"{band}.tif"
    if not path.is_file():
        raise FileNotFoundError(f"Missing required Sentinel-2 band: {path}")
    return path


def _parse_processing_baseline(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).strip().lstrip("Nn"))
    except (TypeError, ValueError):
        return None


def harmonize_scene(scene_dir: str | Path, *, resolution_m: float = 20.0,
                    reflectance_scale: float = DEFAULT_REFLECTANCE_SCALE,
                    target_grid: tuple | None = None,
                    tl_xml_path: str | Path | None = None,
                    reflectance_conversion_factor: float | None = None,
                    boa_add_offset: float | None = None) -> dict:
    """Read one downloaded scene onto a common UTM grid and return arrays.

    Output reflectance has shape (height, width, 10), float32 surface
    reflectance. QA validity is SCL in {4,5}; all other classes are invalid.
    `reflectance_conversion_factor` is the official S2 L2A
    ``s2:reflectance_conversion_factor`` (equal to the inverse-square Earth-Sun
    distance term); it is applied once, in addition to the 0.0001 DN scale.
    For Processing Baseline >= 04.00, callers must supply ``boa_add_offset``
    explicitly (typically ``-1000.0`` DN for ESA PB 04.00+ reflectance) so the
    +1000 DN offset is never silently omitted.
    Per-pixel geometry comes from the official MTD_TL.xml angle grids when
    supplied, and is all-NaN with provenance `missing` otherwise.
    """
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject

    from .geometry import scene_geometry

    scene_dir = Path(scene_dir)
    if resolution_m != 20.0:
        raise ValueError("BioSpectra's Sentinel-2 retrieval contract requires a 20 m grid")
    if not np.isfinite(reflectance_scale) or reflectance_scale <= 0:
        raise ValueError("reflectance_scale must be finite and positive")
    if reflectance_conversion_factor is not None:
        if not np.isfinite(reflectance_conversion_factor) or reflectance_conversion_factor <= 0:
            raise ValueError("reflectance_conversion_factor must be finite and positive")
        reflectance_scale = float(reflectance_scale) * float(reflectance_conversion_factor)
    mtl = _read_mtl(scene_dir)
    properties = mtl.get("properties", {}) if isinstance(mtl.get("properties", {}), dict) else {}
    processing_baseline = properties.get("s2:processing_baseline")
    pb_value = _parse_processing_baseline(processing_baseline)
    if boa_add_offset is not None:
        if not np.isfinite(boa_add_offset):
            raise ValueError("boa_add_offset must be finite")
        offset_dn = float(boa_add_offset)
        offset_source = "explicit_argument"
    elif pb_value is not None and pb_value >= 4.0:
        raise ValueError(
            f"Scene {scene_dir.name} reports s2:processing_baseline={processing_baseline!r} "
            "(>= 04.00) without an explicit boa_add_offset; refusing to assume 0 DN "
            "(pass boa_add_offset=-1000.0 after verifying source metadata)."
        )
    else:
        offset_dn = 0.0
        offset_source = "pre_pb04_zero"
    red_path = _band_path(scene_dir, "red")
    with rasterio.open(red_path) as src:
        if src.crs is None:
            raise ValueError("Sentinel-2 source raster has no CRS")
        bounds = src.bounds
        src_crs = src.crs
        if target_grid is None:
            # Anchor standalone scenes to their source bounds.
            from rasterio.transform import from_origin
            left, bottom, right, top = bounds
            width = max(1, int(np.ceil((right-left)/resolution_m)))
            height = max(1, int(np.ceil((top-bottom)/resolution_m)))
            dst_transform = from_origin(left, top, resolution_m, resolution_m)
            dst_crs = src_crs
        else:
            height, width, dst_transform, dst_crs = target_grid
            if height <= 0 or width <= 0 or dst_crs is None:
                raise ValueError("target_grid must contain positive dimensions and a CRS")
            if not np.isclose(abs(dst_transform.a), resolution_m) or not np.isclose(abs(dst_transform.e), resolution_m):
                raise ValueError("target_grid resolution must match resolution_m")

    reflectance = np.full((height, width, len(BANDS)), np.nan, dtype=np.float32)
    for index, band in enumerate(BANDS):
        path = _band_path(scene_dir, band)
        with rasterio.open(path) as src:
            if src.crs is None:
                raise ValueError(f"{band} raster has no CRS")
            raw = src.read(1)
            nodata = src.nodata
            if np.issubdtype(raw.dtype, np.integer):
                raw = raw.astype(np.float32)
            else:
                raw = raw.astype(np.float32, copy=False)
            raw[~np.isfinite(raw)] = np.nan
            if nodata is not None:
                raw[raw == nodata] = np.nan
            scaled = (raw + offset_dn) * reflectance_scale
            destination = np.full((height, width), np.nan, dtype=np.float32)
            reproject(
                source=scaled, destination=destination,
                src_transform=src.transform, src_crs=src.crs, src_nodata=np.nan,
                dst_transform=dst_transform, dst_crs=dst_crs, dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            reflectance[:, :, index] = destination

    scl_path = _band_path(scene_dir, "scl")
    with rasterio.open(scl_path) as src:
        scl = np.zeros((height, width), dtype=np.uint8)
        reproject(
            source=rasterio.band(src, 1), destination=scl,
            src_transform=src.transform, src_crs=src.crs, src_nodata=src.nodata,
            dst_transform=dst_transform, dst_crs=dst_crs, dst_nodata=0,
            resampling=Resampling.nearest,
        )
    qa_valid = np.isin(scl, SCL_CLEAR)
    reflectance[~qa_valid] = np.nan
    geometry = scene_geometry(scene_dir, (height, width, dst_transform, dst_crs),
                             tl_xml_path=tl_xml_path)
    metadata = {
        "scene_id": mtl.get("item_id", scene_dir.name),
        "date": str(mtl.get("datetime", ""))[:10],
        "processing_level": "L2A",
        "processing_baseline": processing_baseline,
        "source": "Microsoft Planetary Computer sentinel-2-l2a via GeoDataEngine",
        "resolution_m": resolution_m,
        "reflectance_scale": reflectance_scale,
        "boa_add_offset_dn": offset_dn,
        "boa_add_offset_source": offset_source,
        "reflectance_conversion_factor_applied": reflectance_conversion_factor,
        "qa_source": "SCL",
        "clear_scl_classes": list(SCL_CLEAR),
        "sun_zenith_deg": float(np.nanmean(geometry["solar_zenith"]))
        if np.isfinite(geometry["solar_zenith"]).any() else None,
        "view_zenith_deg": float(np.nanmedian(geometry["view_zenith"]))
        if np.isfinite(geometry["view_zenith"]).any() else None,
        "relative_azimuth_deg": float(np.nanmedian(geometry["relative_azimuth"]))
        if np.isfinite(geometry["relative_azimuth"]).any() else None,
        "geometry_source": geometry["geometry_source"],
        "geometry_complete": bool(geometry["valid"].all()),
        "geometry_valid_pixel_count": int(geometry["valid"].sum()),
        "geometry_grid_step_m": list(geometry.get("grid_step_m", [])),
        "crs": str(dst_crs),
        "transform": list(tuple(dst_transform)[:6]),
        "shape": [height, width],
        "target_grid_applied": target_grid is not None,
    }
    return {"reflectance": reflectance, "scl": scl, "qa_valid": qa_valid,
            "geometry": geometry,
            "transform": dst_transform, "crs": dst_crs, "metadata": metadata}


def load_scene_series(scene_dirs: Iterable[str | Path], *, resolution_m: float = 20.0,
                      reflectance_scale: float = DEFAULT_REFLECTANCE_SCALE,
                      reflectance_conversion_factor: float | Sequence[float] | None = None,
                      tl_xml_paths: Sequence[str | Path] | dict | None = None,
                      boa_add_offsets: float | Sequence[float | None] | None = None) -> dict:
    """Harmonise scenes and require a common spatial grid before stacking.

    `reflectance_conversion_factor` may be a scalar or per-scene sequence of the
    official S2 L2A factor; it is applied once on top of the 0.0001 DN scale.
    `tl_xml_paths` may be a per-scene sequence or a mapping from scene directory
    to MTD_TL.xml; when omitted, a companion metadata file is auto-detected.
    """
    directories = list(scene_dirs)
    if not directories:
        raise ValueError("No Sentinel-2 scene directories supplied")
    if isinstance(reflectance_conversion_factor, (list, tuple)):
        factors: list[float | None] = list(reflectance_conversion_factor)
        if len(factors) != len(directories):
            raise ValueError("reflectance_conversion_factor must be scalar or per-scene")
    else:
        factors = [reflectance_conversion_factor] * len(directories)
    if tl_xml_paths is None:
        tl_paths: list[str | Path | None] = [None] * len(directories)
    elif isinstance(tl_xml_paths, dict):
        tl_paths = [tl_xml_paths.get(Path(path)) for path in directories]
    else:
        tl_paths = list(tl_xml_paths)
        if len(tl_paths) != len(directories):
            raise ValueError("tl_xml_paths must be scalar-or-per-scene matching the inputs")
    if isinstance(boa_add_offsets, (list, tuple)):
        offsets: list[float | None] = list(boa_add_offsets)
        if len(offsets) != len(directories):
            raise ValueError("boa_add_offsets must be scalar or per-scene")
    else:
        offsets = [boa_add_offsets] * len(directories)
    # Build a union grid in the first scene's projected CRS. This avoids
    # silently discarding valid pixels when acquisitions have different
    # clipped extents, while preserving one deterministic 20 m pixel lattice.
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds
    with rasterio.open(_band_path(Path(directories[0]), "red")) as reference:
        if reference.crs is None or not reference.crs.is_projected:
            raise ValueError("Sentinel-2 common grid requires a projected CRS")
        target_crs = reference.crs
    bounds_in_target = []
    for directory in directories:
        with rasterio.open(_band_path(Path(directory), "red")) as source:
            if source.crs is None or not source.crs.is_projected:
                raise ValueError(f"Sentinel-2 red band must use a projected CRS: {directory}")
            bounds_in_target.append(transform_bounds(
                source.crs, target_crs, *source.bounds, densify_pts=21
            ))
    left = min(b[0] for b in bounds_in_target)
    bottom = min(b[1] for b in bounds_in_target)
    right = max(b[2] for b in bounds_in_target)
    top = max(b[3] for b in bounds_in_target)
    # Anchor the lattice at integer multiples of the requested pixel size.
    left = np.floor(left / resolution_m) * resolution_m
    bottom = np.floor(bottom / resolution_m) * resolution_m
    right = np.ceil(right / resolution_m) * resolution_m
    top = np.ceil(top / resolution_m) * resolution_m
    width = max(1, int(round((right-left) / resolution_m)))
    height = max(1, int(round((top-bottom) / resolution_m)))
    target_grid = (height, width, from_origin(left, top, resolution_m, resolution_m), target_crs)
    scenes = [
        harmonize_scene(p, resolution_m=resolution_m,
                        reflectance_scale=reflectance_scale,
                        target_grid=target_grid,
                        tl_xml_path=tl_paths[index],
                        reflectance_conversion_factor=factors[index],
                        boa_add_offset=offsets[index])
        for index, p in enumerate(directories)
    ]
    scenes.sort(key=lambda s: s["metadata"]["date"])
    dates = [s["metadata"]["date"] for s in scenes]
    if any(not d for d in dates):
        raise ValueError("Every Sentinel-2 scene must have an acquisition date in MTL.json")
    if len(set(dates)) != len(dates):
        raise ValueError("Duplicate acquisition dates; mosaic same-day tiles before stacking")
    geometry = {
        key: np.stack([s["geometry"][key] for s in scenes])
        for key in ("solar_zenith", "solar_azimuth", "view_zenith",
                    "view_azimuth", "relative_azimuth")
    }
    geometry["valid"] = np.stack([s["geometry"]["valid"] for s in scenes])
    geometry["geometry_source"] = [s["metadata"]["geometry_source"] for s in scenes]
    return {
        "reflectance": np.stack([s["reflectance"] for s in scenes]),
        "scl": np.stack([s["scl"] for s in scenes]),
        "qa_valid": np.stack([s["qa_valid"] for s in scenes]),
        "geometry": geometry,
        "dates": np.asarray([s["metadata"]["date"] for s in scenes]),
        "band_names": np.asarray(BANDS),
        "metadata": [s["metadata"] for s in scenes],
        "grid": {"shape": [height, width],
                 "crs": str(target_crs),
                 "transform": list(tuple(target_grid[2])[:6]),
                 "resolution_m": resolution_m},
    }
