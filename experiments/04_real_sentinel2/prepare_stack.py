#!/usr/bin/env python3
"""Prepare a co-registered Sentinel-2 L2A ten-band BOA reflectance stack."""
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
            reproject(data, arr, src_transform=src.transform, src_crs=src.crs,
                      dst_transform=ref_transform, dst_crs=ref_crs,
                      resampling=Resampling.average, src_nodata=source_nodata,
                      dst_nodata=NODATA)
    return arr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene", type=Path)
    ap.add_argument("out_tif", type=Path)
    ap.add_argument("out_geometry", type=Path)
    ap.add_argument("--quantification", type=float, default=QUANTIFICATION_VALUE)
    ap.add_argument("--offsets-json", type=Path,
                    help="optional JSON mapping band names to product BOA_ADD_OFFSET values in DN")
    ap.add_argument("--view-zenith", type=float, required=True,
                    help="scene mean view zenith in degrees; never assumed to be zero")
    ap.add_argument("--relative-azimuth", type=float, required=True,
                    help="PROSAIL relative azimuth psi in degrees")
    args = ap.parse_args()
    if args.quantification <= 0:
        ap.error("--quantification must be positive")
    if not 0 <= args.view_zenith <= 90:
        ap.error("--view-zenith must be between 0 and 90 degrees")
    if not 0 <= args.relative_azimuth <= 180:
        ap.error("--relative-azimuth must be between 0 and 180 degrees")

    scene = args.scene
    mtl = json.loads((scene / "MTL.json").read_text(encoding="utf-8"))
    props = mtl.get("properties", {})
    solar_zenith = props.get("s2:mean_solar_zenith")
    if solar_zenith is None:
        raise ValueError("MTL.json lacks s2:mean_solar_zenith; cannot derive tts")
    offsets = {band: 0.0 for band in BAND_ORDER}
    if args.offsets_json:
        supplied = json.loads(args.offsets_json.read_text(encoding="utf-8"))
        unknown = set(supplied) - set(BAND_ORDER)
        if unknown:
            raise ValueError(f"Unknown bands in offsets JSON: {sorted(unknown)}")
        offsets.update({key: float(value) for key, value in supplied.items()})

    with rasterio.open(scene / f"{FILE_BY_BAND['B5']}.tif") as ref:
        ref_transform, ref_crs = ref.transform, ref.crs
        ref_shape = (ref.height, ref.width)
    bands = []
    for band_id in BAND_ORDER:
        arr = read_band(scene, FILE_BY_BAND[band_id], ref_transform, ref_crs, ref_shape)
        scaled = np.where(arr == NODATA, NODATA, (arr + offsets[band_id]) / float(args.quantification))
        bands.append(scaled)
    cube = np.stack(bands, axis=0).astype("float32")
    valid = np.all(np.isfinite(cube), axis=0)
    valid &= np.all(cube != NODATA, axis=0)
    valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)

    out_tif = args.out_tif
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    profile = {"driver": "GTiff", "dtype": "float32", "count": len(BAND_ORDER),
               "height": ref_shape[0], "width": ref_shape[1], "crs": ref_crs,
               "transform": ref_transform, "nodata": NODATA, "compress": "deflate",
               "tiled": True, "blockxsize": 256, "blockysize": 256}
    with rasterio.open(out_tif, "w", **profile) as dst:
        for index, band_id in enumerate(BAND_ORDER, start=1):
            arr = cube[index - 1].copy()
            arr[~valid] = NODATA
            dst.write(arr, index)
            dst.set_band_description(index, band_id)
        dst.update_tags(sensor="MSI", platform="Sentinel-2", level="L2A",
                        units="unitless BOA reflectance",
                        quantification=str(args.quantification),
                        boa_add_offset_dn=json.dumps(offsets, sort_keys=True),
                        band_order=",".join(BAND_ORDER), scl_masking="not_used",
                        nodata=str(NODATA))

    geometry = {"tts": float(solar_zenith), "tto": float(args.view_zenith),
                "psi": float(args.relative_azimuth)}
    args.out_geometry.parent.mkdir(parents=True, exist_ok=True)
    args.out_geometry.write_text(json.dumps(geometry, indent=2), encoding="utf-8")
    notes = {
        "scene": str(scene), "tts_source": "MTL.json properties.s2:mean_solar_zenith",
        "tto_source": "explicit --view-zenith argument",
        "psi_source": "explicit --relative-azimuth argument in PROSAIL convention",
        "boa_add_offset_dn": offsets,
        "offset_note": "Only product-specific offsets supplied by the user are applied; defaults are zero.",
        "limitation": "Scene-mean geometry is used; detector- and pixel-level view-angle variation is not represented.",
        "masking": "SCL is not used; finite, nodata and reflectance-range checks only.",
    }
    args.out_geometry.with_suffix(".notes.json").write_text(json.dumps(notes, indent=2),
                                                             encoding="utf-8")
    total, count = int(valid.size), int(valid.sum())
    print(json.dumps({"scene": str(scene), "out_tif": str(out_tif.resolve()),
                      "out_geometry": str(args.out_geometry.resolve()), "grid_m": 20.0,
                      "shape": list(ref_shape), "bands": list(BAND_ORDER),
                      "pixels_valid": count, "pixels_total": total,
                      "valid_fraction": round(count / max(total, 1), 4),
                      "geometry": geometry, "scl_masking": False}, indent=2))


if __name__ == "__main__":
    main()
