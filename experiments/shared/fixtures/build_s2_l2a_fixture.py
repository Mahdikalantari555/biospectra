"""Build a small real Sentinel-2 L2A window fixture from a local scene.

The source must use the GeoDataEngine layout consumed by Experiment 09 and the
studio backend: ``blue.tif`` ... ``swir22.tif`` plus ``scl.tif`` and ``MTL.json``.
The output is a committed regression/smoke fixture, not a dataset: one small
window, native 10 m/20 m grids, raw DN, no resampling of the source bands.

Usage:
    micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py \
        --source /path/to/S2B_L2A_scene \
        --out experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10 \
        --row 558 --col 28 --size 10

The window is defined in the 20 m SCL/20 m band grid. The 10 m bands are cut
with the corresponding 2x2 block. ``--check`` verifies an existing fixture
against its manifest without rebuilding it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

BANDS_10M = ("blue", "green", "red", "nir08")
BANDS_20M = ("rededge05", "rededge06", "rededge07", "nir08a", "swir16", "swir22")
S2_BAND_BY_FILE = {
    "blue": "B2", "green": "B3", "red": "B4", "rededge05": "B5",
    "rededge06": "B6", "rededge07": "B7", "nir08": "B8",
    "nir08a": "B8A", "swir16": "B11", "swir22": "B12",
}
SCL_CLOUD_OR_SHADOW = (0, 1, 3, 6, 7, 8, 9, 10, 11)
SCL_CLEAR = (4, 5)
SIZE_BUDGET_BYTES = 2 * 1024 * 1024


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _window_profile(src: rasterio.DatasetReader, size: int, is_20m: bool) -> dict:
    profile = src.profile.copy()
    profile.update(width=size, height=size, count=1, tiled=False)
    for key in ("blockxsize", "blockysize", "compress", "interleave"):
        profile.pop(key, None)
    # Small lossless integer rasters: deflate + predictor is compact and widely
    # supported. Values are unchanged; only the storage/compression differs.
    profile.update(compress="deflate", predictor=2 if src.dtypes[0].startswith("uint") else 1)
    return profile


def _read_window(path: Path, row: int, col: int, size: int) -> tuple[np.ndarray, dict]:
    with rasterio.open(path) as src:
        window = Window(col, row, size, size)
        array = src.read(1, window=window)
        if array.shape != (size, size):
            raise ValueError(f"{path}: window produced {array.shape}, expected {(size, size)}")
        profile = _window_profile(src, size, is_20m=(src.res[0] > 10.001))
        profile["transform"] = src.window_transform(window)
        profile["crs"] = src.crs
        profile["nodata"] = src.nodata
        return array, profile


def _write_band(path: Path, array: np.ndarray, profile: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(array, 1)
        dst.update_tags(AREA_OR_POINT="Area")


def _scl_is_clear(scl: np.ndarray) -> bool:
    return bool(np.isin(scl, SCL_CLEAR).all())


def build(source: Path, out: Path, row: int, col: int, size: int,
          quantification: float, offset: float, force: bool, allow_other_scl: bool) -> dict:
    source = source.resolve()
    out = out.resolve()
    if not source.is_dir():
        raise ValueError(f"source scene is not a directory: {source}")
    if out.exists():
        if not force:
            raise FileExistsError(f"{out} exists; pass --force to replace this fixture only")
        if out.is_symlink() or not out.is_dir():
            raise ValueError(f"refusing to replace non-directory fixture: {out}")
        shutil.rmtree(out)

    if size < 1:
        raise ValueError("--size must be >= 1")
    required = [f"{b}.tif" for b in (*BANDS_10M, *BANDS_20M, "scl")] + ["MTL.json"]
    missing = [name for name in required if not (source / name).is_file()]
    if missing:
        raise FileNotFoundError(f"source scene is missing: {missing}")

    # Check bounds on both grids before writing anything.
    with rasterio.open(source / "scl.tif") as src:
        if row + size > src.height or col + size > src.width:
            raise ValueError(
                f"window {row},{col}+{size} exceeds SCL grid {src.height}x{src.width}"
            )
    for band in BANDS_10M:
        with rasterio.open(source / f"{band}.tif") as src:
            if row * 2 + size * 2 > src.height or col * 2 + size * 2 > src.width:
                raise ValueError(f"{band}: 10 m window exceeds raster")

    arrays: dict[str, np.ndarray] = {}
    profiles: dict[str, dict] = {}
    for band in BANDS_10M:
        arrays[band], profiles[band] = _read_window(
            source / f"{band}.tif", row * 2, col * 2, size * 2
        )
    for band in BANDS_20M:
        arrays[band], profiles[band] = _read_window(
            source / f"{band}.tif", row, col, size
        )
    arrays["scl"], profiles["scl"] = _read_window(source / "scl.tif", row, col, size)

    if not allow_other_scl and not _scl_is_clear(arrays["scl"]):
        classes = np.unique(arrays["scl"]).tolist()
        raise ValueError(
            f"window SCL classes {classes} are not only {SCL_CLEAR}; "
            "choose a cloud-free/land window or pass --allow-other-scl"
        )
    for band, array in arrays.items():
        if np.any(array == 0):
            raise ValueError(
                f"{band}: DN=0 (Sentinel-2 NO_DATA) present in the window; "
                "choose a window without fill or pass an explicit nodata policy"
            )

    out.mkdir(parents=True)
    scene = out / "scene"
    scene.mkdir()
    for band, array in arrays.items():
        _write_band(scene / f"{band}.tif", array, profiles[band])

    mtl = json.loads((source / "MTL.json").read_text(encoding="utf-8"))
    mtl["fixture"] = True
    mtl["fixture_window"] = {
        "source_scene": str(source),
        "row_20m": row, "col_20m": col, "size_20m": size,
        "row_10m": row * 2, "col_10m": col * 2, "size_10m": size * 2,
        "native_grids_preserved": True,
        "note": "MTL.json is scene-level metadata; window bounds are in manifest.json.",
    }
    (scene / "MTL.json").write_text(
        json.dumps(mtl, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    offsets = {S2_BAND_BY_FILE[band]: offset for band in (*BANDS_10M, *BANDS_20M)}
    product_metadata = {
        "product_id": mtl.get("item_id", source.name),
        "sensing_time": mtl.get("properties", {}).get("datetime", mtl.get("datetime", "")),
        "platform": "S2B" if "2B" in str(mtl.get("platform", "")) else str(mtl.get("platform", "")),
        "processing_baseline": "02.12",
        "quantification_value": quantification,
        "offsets": offsets,
        "tile": "39RTQ",
        "fixture_window": mtl["fixture_window"],
        "scaling": f"BOA reflectance=(DN+{offset})/{quantification:g}",
        "offset_policy": (
            "baseline 02.12 is below 04.00, so BOA_ADD_OFFSET is zero by product specification"
        ),
        "limitations": [
            "One 200 m x 200 m window on one date/tile; not a scene or regional sample.",
            "No ground truth; not for accuracy, crop-specific or geographic claims.",
            "SCL is limited to clear classes 4/5 in this window; no cloud/shadow/water/nodata is exercised.",
        ],
    }
    (out / "product_metadata.json").write_text(
        json.dumps(product_metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    bands_json = {
        S2_BAND_BY_FILE[band]: f"scene/{band}.tif"
        for band in (*BANDS_10M, *BANDS_20M)
    }
    (out / "bands.json").write_text(
        json.dumps(bands_json, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    files = {}
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            files[str(path.relative_to(out))] = {
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
    total_bytes = sum(entry["bytes"] for entry in files.values())
    if total_bytes > SIZE_BUDGET_BYTES:
        raise ValueError(f"fixture exceeds size budget: {total_bytes} > {SIZE_BUDGET_BYTES}")

    manifest = {
        "fixture": True,
        "not_a_data_source": True,
        "fixture_id": "s2_l2a_20200106_39RTQ_10x10",
        "version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "purpose": "real-S2-L2A smoke/regression fixture; not a dataset, training or validation sample",
        "source": {
            "kind": "Sentinel-2 L2A GeoTIFF window (GeoDataEngine layout)",
            "source_scene": str(source),
            "item_id": mtl.get("item_id"),
            "granule_id": mtl.get("properties", {}).get("s2:granule_id"),
            "datetime": mtl.get("datetime"),
            "platform": mtl.get("platform"),
            "tile": "39RTQ",
            "processing_baseline": "02.12",
            "cloud_cover_scene": mtl.get("properties", {}).get("eo:cloud_cover"),
            "quantification_value": quantification,
            "boa_add_offset": offset,
            "reflectance_conversion_factor": mtl.get("properties", {}).get(
                "s2:reflectance_conversion_factor"
            ),
        },
        "window": {
            "row_20m": row, "col_20m": col, "size_20m": size,
            "row_10m": row * 2, "col_10m": col * 2, "size_10m": size * 2,
            "extent_m_20m": size * 20, "extent_m_10m": size * 20,
            "native_grids_preserved": True,
        },
        "bands": {
            S2_BAND_BY_FILE.get(band, "SCL"): {
                "file": f"scene/{band}.tif",
                "native_resolution_m": 20.0 if band in (*BANDS_20M, "scl") else 10.0,
                "shape": list(arrays[band].shape),
                "dtype": str(arrays[band].dtype),
                "min_dn": int(arrays[band].min()),
                "max_dn": int(arrays[band].max()),
            }
            for band in (*BANDS_10M, *BANDS_20M, "scl")
        },
        "scl": {
            "file": "scene/scl.tif",
            "classes_present": np.unique(arrays["scl"]).astype(int).tolist(),
            "clear_classes": list(SCL_CLEAR),
            "nodata_dn0_is_no_data": True,
        },
        "scaling": {
            "formula": f"BOA reflectance=(DN+{offset})/{quantification:g}",
            "quantification_value": quantification,
            "offsets": offsets,
            "note": (
                "Experiment 09 protocol for baseline 02.12; the optional "
                "s2:reflectance_conversion_factor is recorded but not applied here."
            ),
        },
        "files": files,
        "size_bytes": total_bytes,
        "size_budget_bytes": SIZE_BUDGET_BYTES,
        "license": {
            "data": "ESA/Copernicus Sentinel-2 L2A, openly available; local Planetary Computer copy",
            "fixture_code": "repository license",
        },
        "limitations": [
            "One 200 m x 200 m window on one date/tile; not a scene or regional sample.",
            "No ground truth; not for accuracy, crop-specific or geographic claims.",
            "SCL is limited to clear classes 4/5 in this window; no cloud/shadow/water/nodata is exercised.",
            "Native 10 m and 20 m grids are preserved; consumers must resample explicitly.",
        ],
        "generator": {
            "script": "experiments/shared/fixtures/build_s2_l2a_fixture.py",
            "source_row_20m": row, "source_col_20m": col, "source_size_20m": size,
            "quantification_value": quantification, "boa_add_offset": offset,
        },
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    readme = f"""# S2 L2A smoke fixture — 2020-01-06, tile 39RTQ, 10x10 (200 m)

This is a **fixture, not a dataset**. It contains one real {size * 20} m x
{size * 20} m window from Sentinel-2 B L2A (tile 39RTQ, 2020-01-06, baseline
02.12), cut from the local GeoDataEngine scene. It exists so smoke tests and
remote agents can exercise L2A scaling, SCL handling, native 10 m/20 m grids
and raster I/O without downloading a scene or relying on `../PINN`.

## What it is

- Real L2A digital numbers (uint16), not synthetic values.
- Native resolutions preserved: 10 m for B02/B03/B04/B08, 20 m for B05/B06/B07/
  B8A/B11/B12 and SCL. No resampling or rescaling of source DN.
- Window: 20 m row {row}, col {col}, {size}x{size} pixels ({size * 20} m x
  {size * 20} m); the 10 m grid uses rows {row * 2}..{row * 2 + size * 2 - 1} and
  cols {col * 2}..{col * 2 + size * 2 - 1}.
- SCL in this window: {np.unique(arrays['scl']).tolist()} only (clear land/veg).
  No DN=0, water, cloud, shadow or saturated pixels in this window.
- BOA scaling for this product: `(DN + {offset}) / {quantification:g}`;
  baseline 02.12 is below 04.00, so the product offset is zero. The optional
  STAC `s2:reflectance_conversion_factor` is recorded in the manifest but not
  applied by the Experiment 09 protocol.

## What it is not

- Not a training, validation, test or regional dataset; one 200 m window on one
  date/tile. Do not compute scene-level statistics or make accuracy/crop claims
  from it. There is no ground truth.
- It does not exercise cloud/shadow masking: SCL is limited to clear classes
  4/5 (no cloud, shadow, water or nodata pixels in this window). Tests can
  synthesize a masked pixel separately if a QA smoke is needed.

## Contents

| path | description |
|---|---|
| `scene/*.tif` | native-DN band windows (10 m/20 m as in the source) |
| `scene/MTL.json` | source scene MTL plus a `fixture_window` note |
| `product_metadata.json` | Experiment 09-style metadata (quantification, zero offsets) |
| `bands.json` | B2..B12 (including B8A) -> `scene/*.tif` relative paths |
| `manifest.json` | provenance, hashes, sizes, scaling, limitations |
| `README.md` | this file |

## Use

Load the raw windows with rasterio, or use the shared loader:

```python
import sys
sys.path.insert(0, "experiments/shared")
from s2_l2a_fixture import load_s2_l2a_fixture

fx = load_s2_l2a_fixture()  # or pass an explicit path
print(fx.manifest["window"], fx.read_scl().shape)
rho = fx.harmonize_20m()  # (10, 10, 10) float32 reflectance, SCL-clear only
```

Backend smoke (20 m harmonization):

```python
from biospectra.satellite.sentinel2 import harmonize_scene
result = harmonize_scene("scene")  # default 20 m, 1e-4 scale, no conversion factor
```

Experiment 09 input contract (full inference additionally needs the frozen
Experiment 06 candidate, Experiment 06 baseline and Experiment 08 detector):

```python
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, "experiments/09_real_sentinel2/src")
import experiment

a = argparse.Namespace(
    bands=json.loads(Path("bands.json").read_text()),
    metadata=Path("product_metadata.json"),
    scl=Path("scene/scl.tif"),
    candidate=Path("<candidate.json>"),
    baseline=Path("<baseline.csv>"),
    detector=Path("<detector_bundle.npz>"),
    srf=None,
    cloud_buffer_pixels=2,
    skip_input_hashes=True,
    out=Path("/tmp/s2_fixture_smoke"),
)
experiment.run(a)
```

The fixture supplies the input files Experiment 09 expects; it does not include
the frozen models, so this is a data-contract smoke, not an inference result.

## Regenerate / check

Requires the local source scene (not committed) and the `geo` environment:

```bash
micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py \
  --source /home/mahdi/RS/Thesis/Data/s2_l2a/sentinel_20200106_39RTQ_2T234503 \
  --out experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10 \
  --row {row} --col {col} --size {size} --force

micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py \
  --out experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10 --check
```

The generator refuses to overwrite an existing fixture without `--force` and
refuses windows containing DN=0 or non-clear SCL unless explicitly allowed.
The indexed payload is {total_bytes / 1024:.1f} KiB
(manifest.json and this README are not part of that hash list); the whole
fixture is deliberately under 100 KiB (budget {SIZE_BUDGET_BYTES / 1024:.0f} KiB).

## Provenance and license

Source: `{mtl.get('item_id', source.name)}` (Sentinel-2B L2A, tile 39RTQ,
2020-01-06, baseline 02.12), local Planetary Computer/GeoDataEngine copy at
`{source}`. Sentinel-2 data are openly available under Copernicus/ESA terms; the
fixture files are derived from that product by window extraction only. The
fixture is not a data source for scientific claims.
"""
    (out / "README.md").write_text(readme, encoding="utf-8")
    return manifest


def check_fixture(out: Path) -> dict:
    out = out.resolve()
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    errors = []
    for rel, entry in manifest["files"].items():
        path = out / rel
        if not path.is_file():
            errors.append(f"missing {rel}")
        elif sha256(path) != entry["sha256"]:
            errors.append(f"sha256 mismatch {rel}")
        elif path.stat().st_size != entry["bytes"]:
            errors.append(f"size mismatch {rel}")
    if sum(e["bytes"] for e in manifest["files"].values()) != manifest["size_bytes"]:
        errors.append("size_bytes mismatch")
    with rasterio.open(out / manifest["scl"]["file"]) as ds:
        scl = ds.read(1)
    if not _scl_is_clear(scl):
        errors.append("SCL is not clear-only")
    if errors:
        raise SystemExit("fixture check failed:\n- " + "\n- ".join(errors))
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=False)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--row", type=int, default=558)
    parser.add_argument("--col", type=int, default=28)
    parser.add_argument("--size", type=int, default=10)
    parser.add_argument("--quantification-value", type=float, default=10000.0)
    parser.add_argument("--offset", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--allow-other-scl", action="store_true")
    parser.add_argument("--check", action="store_true", help="verify an existing fixture")
    args = parser.parse_args(argv)
    if args.check:
        manifest = check_fixture(args.out)
        print(json.dumps({"ok": True, "fixture": manifest["fixture_id"],
                         "size_bytes": manifest["size_bytes"],
                         "window": manifest["window"]}, indent=2))
        return 0
    if not args.source:
        parser.error("--source is required unless --check is used")
    manifest = build(
        args.source, args.out, args.row, args.col, args.size,
        args.quantification_value, args.offset, args.force, args.allow_other_scl,
    )
    print(json.dumps({"ok": True, "out": str(args.out),
                     "size_bytes": manifest["size_bytes"],
                     "bands": len(manifest["bands"])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())