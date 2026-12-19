"""GeoTIFF I/O for Sentinel-2-style multiband rasters, plus a demo scene generator.

Georeferencing is read from the GeoTIFF ModelPixelScale / ModelTiepoint /
GeoKeyDirectory tags (no GDAL dependency). Outputs are written as float32
multiband GeoTIFFs with the same projection (EPSG code) and affine transform.
"""

from __future__ import annotations

import json
import os

import numpy as np
import tifffile
from scipy.ndimage import map_coordinates, gaussian_filter

import science as sc

TAG_PIXEL_SCALE = 33550
TAG_TIEPOINT = 33922
TAG_GEOKEYS = 34735
NODATA = -9999.0


def _parse_epsg(keys) -> int | None:
    if not keys or len(keys) < 4:
        return None
    n = keys[3]
    found = None
    for i in range(n):
        base = 4 + 4 * i
        if base + 3 >= len(keys):
            break
        key_id, loc, _cnt, val = keys[base:base + 4]
        if loc == 0 and key_id in (3072, 2048):  # ProjectedCSType / GeographicType
            found = int(val)
    return found


def _to_chw_or_hwc(arr: np.ndarray) -> np.ndarray:
    """Return array as (H, W, B)."""
    if arr.ndim == 2:
        return arr[:, :, None]
    if arr.ndim != 3:
        raise ValueError(f"Unsupported raster shape {arr.shape}")
    s = arr.shape
    if s[-1] <= 32 and s[-1] < min(s[:-1]):
        return arr
    if s[0] <= 32 and s[0] < min(s[1:]):
        return np.moveaxis(arr, 0, -1)
    return arr


def read_geotiff(path: str, load: bool = True) -> dict:
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        tags = page.tags
        scale = tags[TAG_PIXEL_SCALE].value if TAG_PIXEL_SCALE in tags else None
        tie = tags[TAG_TIEPOINT].value if TAG_TIEPOINT in tags else None
        keys = tags[TAG_GEOKEYS].value if TAG_GEOKEYS in tags else None
        if scale is None or tie is None:
            raise ValueError("GeoTIFF has no ModelPixelScale/ModelTiepoint tags — not georeferenced")
        epsg = _parse_epsg(list(keys)) if keys is not None else None
        desc = page.description or ""
        meta = {}
        try:
            meta = json.loads(desc) if desc.strip().startswith("{") else {}
        except json.JSONDecodeError:
            meta = {}
        data = None
        if load:
            data = _to_chw_or_hwc(tf.asarray()).astype(np.float64)
        else:
            h, w = page.shape[0], page.shape[1]
            nb = page.shape[2] if len(page.shape) == 3 else 1
            data = None
    h = int(page.shape[0]) if len(page.shape) >= 2 else 0
    w = int(page.shape[1]) if len(page.shape) >= 2 else 0
    if load:
        h, w, nb = data.shape
    else:
        nb = int(page.shape[2]) if len(page.shape) == 3 else 1
    return {
        "data": data,  # H x W x B
        "width": w, "height": h, "bands": nb,
        "epsg": epsg,
        "x0": float(tie[3]), "y0": float(tie[4]),
        "sx": float(scale[0]), "sy": float(scale[1]),
        "meta": meta,
        "dtype": str(page.dtype),
    }


def write_geotiff(path: str, arr_hwc: np.ndarray, x0: float, y0: float, sx: float,
                  sy: float, epsg: int, names: list[str], meta: dict) -> None:
    keys = [1, 1, 0, 3,
            1024, 0, 1, 1,      # GTModelTypeGeoKey = projected
            1025, 0, 1, 1,      # GTRasterTypeGeoKey = PixelIsArea
            3072, 0, 1, int(epsg)]  # ProjectedCSTypeGeoKey
    extra = [
        (TAG_PIXEL_SCALE, "d", 3, (sx, sy, 0.0), True),
        (TAG_TIEPOINT, "d", 6, (0.0, 0.0, 0.0, x0, y0, 0.0), True),
        (TAG_GEOKEYS, "H", len(keys), tuple(keys), True),
    ]
    m = dict(meta)
    m["bands"] = names
    tifffile.imwrite(
        path, arr_hwc.astype(np.float32), photometric="minisblack",
        description=json.dumps(m), extratags=extra,
    )


def inspect(path: str) -> dict:
    g = read_geotiff(path, load=False)
    return {k: g[k] for k in ("width", "height", "bands", "epsg", "x0", "y0", "sx", "sy", "meta", "dtype")}


def load_reflectance(path: str) -> tuple[np.ndarray, dict]:
    """Load S2-style scene as reflectance (0-1). Integer DN are divided by 10000."""
    g = read_geotiff(path)
    data = g["data"]
    if "uint" in g["dtype"] or "int" in g["dtype"]:
        data = data / 10000.0
    elif np.nanmax(data) > 2.0:
        data = data / 10000.0
    return np.clip(data, -0.5, 1.5), g


# --------------------------------------------------------------------------- #
# Demo scene generator (Sentinel-2-like 10 m time series, 10 bands)
# --------------------------------------------------------------------------- #
DEMO_DATES = [
    {"date": "2025-04-18", "sza": 36.0, "vza": 3.0, "raa": 25.0, "phen": 0.42, "cab": 0.92, "label": "Spring green-up"},
    {"date": "2025-06-12", "sza": 26.0, "vza": 2.0, "raa": 30.0, "phen": 1.00, "cab": 1.00, "label": "Peak canopy"},
    {"date": "2025-08-20", "sza": 33.0, "vza": 4.0, "raa": 40.0, "phen": 0.72, "cab": 0.78, "label": "Late-season senescence"},
]


def _field(rng, shape, sigma):
    f = gaussian_filter(rng.normal(size=shape), sigma)
    f = (f - f.min()) / (f.max() - f.min() + 1e-12)
    return f


def make_demo(out_dir: str, seed: int = 2025, size: int = 180, cell: int = 15) -> list[dict]:
    rng = np.random.default_rng(seed)
    G = size // cell
    W, names, _ = sc.sensor_matrix("s2")
    pri = sc.priors_array(None)
    f_lai = _field(rng, (G, G), 1.2)
    f_cab = _field(rng, (G, G), 1.5)
    f_cw = _field(rng, (G, G), 1.0)
    f_cm = _field(rng, (G, G), 1.3)
    f_n = _field(rng, (G, G), 2.0)
    f_ala = _field(rng, (G, G), 1.8)
    base = {
        "lai": 1.0 + 5.0 * f_lai,
        "cab": 25.0 + 45.0 * f_cab,
        "cw": 0.008 + 0.018 * f_cw,
        "cm": 0.005 + 0.010 * f_cm,
        "n": 1.3 + 0.7 * f_n,
        "ala": 30.0 + 35.0 * f_ala,
    }
    # Pond (water/shadow) and a cloud patch, for mask demonstrations.
    yy, xx = np.mgrid[0:size, 0:size]
    pond = ((xx - 0.30 * size) / (0.09 * size)) ** 2 + ((yy - 0.72 * size) / (0.06 * size)) ** 2 < 1.0
    cloud = ((xx - 0.68 * size) / (0.12 * size)) ** 2 + ((yy - 0.25 * size) / (0.10 * size)) ** 2 < 1.0

    os.makedirs(out_dir, exist_ok=True)
    out = []
    for di, d in enumerate(DEMO_DATES):
        geo = {"tts": d["sza"], "tto": d["vza"], "psi": d["raa"]}
        grid = np.zeros((G, G, len(names)))
        for gy in range(G):
            for gx in range(G):
                p = {
                    "n": base["n"][gy, gx],
                    "cab": base["cab"][gy, gx] * d["cab"],
                    "cw": base["cw"][gy, gx],
                    "cm": base["cm"][gy, gx],
                    "lai": max(0.3, base["lai"][gy, gx] * d["phen"]),
                    "ala": base["ala"][gy, gx],
                }
                R = sc.forward(p, geo, sc.soil_of(None))
                grid[gy, gx] = W @ R
        # Bilinear interpolation of cell spectra onto the pixel grid.
        yc = (np.arange(size) + 0.5) / cell - 0.5
        xc = (np.arange(size) + 0.5) / cell - 0.5
        YY, XX = np.meshgrid(yc, xc, indexing="ij")
        img = np.zeros((size, size, len(names)))
        for b in range(len(names)):
            img[:, :, b] = map_coordinates(grid[:, :, b], [YY, XX], order=1, mode="nearest")
        # Water pond: dark in NIR, flat in visible.
        img[pond, :] = np.array([0.04, 0.05, 0.04, 0.03, 0.03, 0.03, 0.02, 0.02, 0.02, 0.01])
        # Cloud: bright, flat.
        if di == 1:
            img[cloud, :] = 0.38
        img += rng.normal(scale=0.003, size=img.shape)
        img = np.clip(img, 0.0, 1.0)
        dn = np.round(img * 10000.0).astype(np.uint16)
        fname = f"demo_{d['date']}.tif"
        path = os.path.join(out_dir, fname)
        meta = {
            "source": "PROSPECT Inversion Studio demo (synthetic PROSAIL field)",
            "date": d["date"], "sza": d["sza"], "vza": d["vza"], "raa": d["raa"],
            "scale": 10000,
        }
        x0, y0 = 500000.0, 4650000.0
        tifffile.imwrite(
            path, dn, photometric="minisblack",
            description=json.dumps(meta),
            extratags=[
                (TAG_PIXEL_SCALE, "d", 3, (10.0, 10.0, 0.0), True),
                (TAG_TIEPOINT, "d", 6, (0.0, 0.0, 0.0, x0, y0, 0.0), True),
                (TAG_GEOKEYS, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 32631), True),
            ],
        )
        out.append({
            "file": path, "name": f"Demo field · {d['date']}", "date": d["date"],
            "sza": d["sza"], "vza": d["vza"], "raa": d["raa"], "label": d["label"],
            "epsg": 32631, "width": size, "height": size, "bands": len(names),
        })
    return out
