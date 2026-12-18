#!/usr/bin/env python3
"""Prepare Experiment 04 inputs from a downloaded Sentinel-2 L2A scene.

Builds:
  * a co-registered 10-band BOA reflectance GeoTIFF on a common 20 m grid
    (band order B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12), unitless [0,1], with
    product L2A quantification (DN / 10000) applied exactly once and
    cloud/shadow/snow/invalid pixels set to nodata via the SCL band;
  * a scene geometry JSON with tts/tto/psi in degrees.

Usage:
    python prepare_stack.py <scene_dir> <out_tif> <out_geometry.json>

Notes / limitations:
  * The downloaded STAC-style MTL.json carries solar geometry
    (s2:mean_solar_zenith / s2:mean_solar_azimuth) but NO viewing geometry
    (view zenith / view azimuth). Per the todo "do not guess view geometry"
    rule, tto/psi cannot be extracted from the available metadata. They are
    therefore set to nominal near-nadir values (tto=0, psi=0) purely so the
    retrieval code can run; this is a documented limitation, not a measured
    value. Results should be treated as a pilot pending proper viewing angles.
  * Sentinel-2 L2A DN -> BOA reflectance: reflectance = DN * 0.0001
    (QUANTIFICATION_VALUE = 10000, BOA_ADD_OFFSET = 0), applied once here.
"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

# Required output band order for Experiment 04.
BAND_ORDER = ("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
# Map PROSAIL band id -> downloaded file name.
FILE_BY_BAND = {
    "B2":"blue","B3":"green","B4":"red","B5":"rededge05","B6":"rededge06",
    "B7":"rededge07","B8":"nir08","B8A":"nir08a","B11":"swir16","B12":"swir22",
}
QUANTIFICATION_VALUE = 10000.0  # Sentinel-2 L2A: reflectance = DN / 10000
NODATA = -9999.0
# SCL classes treated as valid (land / water); everything else (clouds,
# shadows, snow, defective, nodata) is masked out.
VALID_SCL = {4, 5, 6}  # 4=vegetation, 5=bare soil, 6=water


def read_band(scene, name, ref_transform, ref_crs, ref_shape):
    path = Path(scene) / f"{name}.tif"
    with rasterio.open(path) as src:
        profile = src.profile
        data = src.read(1, out_dtype="float32")
        if (src.transform, src.crs, (src.height, src.width)) == (ref_transform, ref_crs, ref_shape):
            arr = data
        else:
            arr = np.empty(ref_shape, dtype="float32")
            reproject(
                data, arr,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=ref_transform, dst_crs=ref_crs,
                resampling=Resampling.average,
                src_nodata=src.nodata, dst_nodata=NODATA,
            )
    return arr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path, help="Sentinel-2 L2A scene directory (contains band TIFs + MTL.json)")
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

    # Use a native 20 m band (B5) as the reference grid so every band ends on
    # the identical 20 m transform / extent.
    with rasterio.open(scene / f"{FILE_BY_BAND['B5']}.tif") as ref:
        ref_transform = ref.transform
        ref_crs = ref.crs
        ref_shape = (ref.height, ref.width)

    bands = []
    for bid in BAND_ORDER:
        name = FILE_BY_BAND[bid]
        arr = read_band(scene, name, ref_transform, ref_crs, ref_shape)
        # DN -> unitless BOA reflectance, applied once.
        arr = arr / float(args.quantification)
        bands.append(arr)
    cube = np.stack(bands, axis=0).astype("float32")  # (10, H, W)

    # SCL-based validity mask (20 m, already on reference grid).
    with rasterio.open(scene / "scl.tif") as scl_src:
        scl = scl_src.read(1, out_dtype=np.uint8)
    if scl.shape != ref_shape:
        scl_tmp = np.empty(ref_shape, dtype=np.uint8)
        reproject(scl, scl_tmp,
                  src_transform=scl_src.transform, src_crs=scl_src.crs,
                  dst_transform=ref_transform, dst_crs=ref_crs,
                  resampling=Resampling.nearest,
                  src_nodata=scl_src.nodata, dst_nodata=255)
        scl = scl_tmp
    valid = np.isin(scl, list(VALID_SCL))

    # Reflectance must be finite and within a physical range.
    valid &= np.all(np.isfinite(cube), axis=0)
    valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)

    # Write 10-band BOA reflectance stack; invalid pixels -> nodata.
    out_tif = args.out_tif
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    out_profile = {
        "driver":"GTiff","dtype":"float32","count":10,
        "height":ref_shape[0],"width":ref_shape[1],
        "crs":ref_crs,"transform":ref_transform,
        "nodata":NODATA,"compress":"deflate","tiled":True,
        "blockxsize":256,"blockysize":256,
    }
    with rasterio.open(out_tif, "w", **out_profile) as dst:
        for i, bid in enumerate(BAND_ORDER):
            arr = cube[i].copy()
            arr[~valid] = NODATA
            dst.write(arr, i + 1)
            dst.set_band_description(i + 1, bid)
        dst.update_tags(
            sensor="MSI",
            platform="Sentinel-2",
            level="L2A",
            units="unitless BOA reflectance (DN/10000, applied once)",
            band_order=",".join(BAND_ORDER),
            valid_scl_classes=",".join(str(c) for c in sorted(VALID_SCL)),
            nodata=str(NODATA),
        )

    # Geometry JSON. tts extracted from product metadata; tto/psi are NOT
    # available in the downloaded metadata (see limitation note above).
    # Geometry JSON: Experiment 04 inverts ALL geometry values to float, so it
    # must contain ONLY numeric tts/tto/psi (see retrieval_core.invert_hierarchical).
    # tts is extracted from product metadata; tto/psi are NOT available in the
    # downloaded MTL.json (see geometry_notes.json).
    geometry = {
        "tts": float(solar_zenith),
        "tto": 0.0,
        "psi": 0.0,
    }
    args.out_geometry.parent.mkdir(parents=True, exist_ok=True)
    args.out_geometry.write_text(json.dumps(geometry, indent=2), encoding="utf-8")

    # Provenance / limitation note kept separate so it is not parsed by the
    # experiment code (which casts every geometry value to float).
    notes = {
        "scene": str(scene),
        "tts_source": "MTL.json properties.s2:mean_solar_zenith",
        "tts": float(solar_zenith),
        "solar_azimuth_deg": float(solar_azimuth) if solar_azimuth is not None else None,
        "platform": mtl.get("platform"),
        "tile": props.get("s2:mgrs_tile"),
        "datetime": props.get("datetime"),
        "limitation": "view geometry (tto/psi) not present in downloaded MTL.json; "
                      "set to nominal near-nadir (0, 0) so the pilot can run. "
                      "Replace with measured viewing angles before any accuracy claim.",
    }
    notes_path = args.out_geometry.with_suffix(".notes.json")
    notes_path.write_text(json.dumps(notes, indent=2), encoding="utf-8")

    n_valid = int(valid.sum())
    n_total = int(valid.size)
    print(json.dumps({
        "scene": str(scene),
        "out_tif": str(out_tif.resolve()),
        "out_geometry": str(args.out_geometry.resolve()),
        "grid_m": 20.0,
        "shape": list(ref_shape),
        "bands": list(BAND_ORDER),
        "pixels_valid": n_valid,
        "pixels_total": n_total,
        "valid_fraction": round(n_valid / max(n_total,1), 4),
        "tts": geometry["tts"],
        "tto": geometry["tto"],
        "psi": geometry["psi"],
        "limitation": "tto/psi not in metadata; set to nominal near-nadir (0,0)",
    }, indent=2))


if __name__ == "__main__":
    main()
