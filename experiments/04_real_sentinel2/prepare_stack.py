#!/usr/bin/env python3
"""Prepare Experiment 04 inputs from a downloaded Sentinel-2 L2A scene.

Creates a co-registered 10-band BOA reflectance GeoTIFF in the required
B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12 order. No SCL-based masking is applied.
Invalid/no-data and out-of-range reflectance values are marked as nodata.

Usage:
    python prepare_stack.py <scene_dir> <out_tif> <out_geometry.json>
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

BAND_ORDER = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
FILE_BY_BAND = {
    "B2": "blue", "B3": "green", "B4": "red", "B5": "rededge05",
    "B6": "rededge06", "B7": "rededge07", "B8": "nir08",
    "B8A": "nir08a", "B11": "swir16", "B12": "swir22",
}
QUANTIFICATION_VALUE = 10000.0
NODATA = -9999.0


def read_band(scene, name, ref_transform, ref_crs, ref_shape):
    path = Path(scene) / f"{name}.tif"
    with rasterio.open(path) as src:
        data = src.read(1, out_dtype="float32")
        source_nodata = src.nodata
        if (src.transform, src.crs, (src.height, src.width)) == (ref_transform, ref_crs, ref_shape):
            arr = data.copy()
            if source_nodata is not None:
                arr[data == source_nodata] = NODATA
        else:
            arr = np.empty(ref_shape, dtype="float32")
            reproject(
                data, arr,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=ref_transform, dst_crs=ref_crs,
                resampling=Resampling.average,
                src_nodata=source_nodata, dst_nodata=NODATA,
            )
    return arr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path, help="Sentinel-2 L2A scene directory")
    ap.add_argument("out_tif", type=Path)
    ap.add_argument("out_geometry", type=Path)
    ap.add_argument("--quantification", type=float, default=QUANTIFICATION_VALUE)
    args = ap.parse_args()

    scene = args.scene
    mtl = json.loads((scene / "MTL.json").read_text(encoding="utf-8"))
    props = mtl.get("properties", {})
    solar_zenith = props.get("s2:mean_solar_zenith")
    solar_azimuth = props.get("s2:mean_solar_azimuth")
    if solar_zenith is None:
        raise ValueError("MTL.json lacks s2:mean_solar_zenith; cannot derive tts")

    with rasterio.open(scene / f"{FILE_BY_BAND['B5']}.tif") as ref:
        ref_transform, ref_crs = ref.transform, ref.crs
        ref_shape = (ref.height, ref.width)

    bands = []
    for band_id in BAND_ORDER:
        arr = read_band(scene, FILE_BY_BAND[band_id], ref_transform, ref_crs, ref_shape)
        bands.append(arr / float(args.quantification))
    cube = np.stack(bands, axis=0).astype("float32")

    # Deliberately do not read or apply SCL: its classification is not trusted
    # as a hard exclusion mask in this experiment.
    valid = np.all(np.isfinite(cube), axis=0)
    valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)

    out_tif = args.out_tif
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "GTiff", "dtype": "float32", "count": len(BAND_ORDER),
        "height": ref_shape[0], "width": ref_shape[1],
        "crs": ref_crs, "transform": ref_transform, "nodata": NODATA,
        "compress": "deflate", "tiled": True,
        "blockxsize": 256, "blockysize": 256,
    }
    with rasterio.open(out_tif, "w", **profile) as dst:
        for index, band_id in enumerate(BAND_ORDER, start=1):
            arr = cube[index - 1].copy()
            arr[~valid] = NODATA
            dst.write(arr, index)
            dst.set_band_description(index, band_id)
        dst.update_tags(
            sensor="MSI", platform="Sentinel-2", level="L2A",
            units="unitless BOA reflectance (DN/quantification, applied once)",
            band_order=",".join(BAND_ORDER),
            scl_masking="not_used",
            nodata=str(NODATA),
        )

    geometry = {"tts": float(solar_zenith), "tto": 0.0, "psi": 0.0}
    args.out_geometry.parent.mkdir(parents=True, exist_ok=True)
    args.out_geometry.write_text(json.dumps(geometry, indent=2), encoding="utf-8")
    notes = {
        "scene": str(scene),
        "tts_source": "MTL.json properties.s2:mean_solar_zenith",
        "tts": float(solar_zenith),
        "solar_azimuth_deg": float(solar_azimuth) if solar_azimuth is not None else None,
        "platform": mtl.get("platform"),
        "tile": props.get("s2:mgrs_tile"),
        "datetime": props.get("datetime"),
        "limitation": "View geometry tto/psi are unavailable in this MTL.json and remain nominal 0 values; replace with measured viewing angles before accuracy claims.",
        "masking": "SCL is not used; only finite and reflectance-range checks are applied.",
    }
    args.out_geometry.with_suffix(".notes.json").write_text(
        json.dumps(notes, indent=2), encoding="utf-8"
    )

    valid_count = int(valid.sum())
    total = int(valid.size)
    print(json.dumps({
        "scene": str(scene), "out_tif": str(out_tif.resolve()),
        "out_geometry": str(args.out_geometry.resolve()),
        "grid_m": 20.0, "shape": list(ref_shape), "bands": list(BAND_ORDER),
        "pixels_valid": valid_count, "pixels_total": total,
        "valid_fraction": round(valid_count / max(total, 1), 4),
        "tts": geometry["tts"], "tto": geometry["tto"], "psi": geometry["psi"],
        "scl_masking": False,
    }, indent=2))


if __name__ == "__main__":
    main()
