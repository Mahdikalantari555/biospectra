# S2 L2A smoke fixture — 2020-01-06, tile 39RTQ, 10x10 (200 m)

This is a **fixture, not a dataset**. It contains one real 200 m x
200 m window from Sentinel-2 B L2A (tile 39RTQ, 2020-01-06, baseline
02.12), cut from the local GeoDataEngine scene. It exists so smoke tests and
remote agents can exercise L2A scaling, SCL handling, native 10 m/20 m grids
and raster I/O without downloading a scene or relying on `../PINN`.

## What it is

- Real L2A digital numbers (uint16), not synthetic values.
- Native resolutions preserved: 10 m for B02/B03/B04/B08, 20 m for B05/B06/B07/
  B8A/B11/B12 and SCL. No resampling or rescaling of source DN.
- Window: 20 m row 558, col 28, 10x10 pixels (200 m x
  200 m); the 10 m grid uses rows 1116..1135 and
  cols 56..75.
- SCL in this window: [4, 5] only (clear land/veg).
  No DN=0, water, cloud, shadow or saturated pixels in this window.
- BOA scaling for this product: `(DN + 0.0) / 10000`;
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
micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py   --source /home/mahdi/RS/Thesis/Data/s2_l2a/sentinel_20200106_39RTQ_2T234503   --out experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10   --row 558 --col 28 --size 10 --force

micromamba run -n geo python experiments/shared/fixtures/build_s2_l2a_fixture.py   --out experiments/shared/fixtures/s2_l2a_20200106_39RTQ_10x10 --check
```

The generator refuses to overwrite an existing fixture without `--force` and
refuses windows containing DN=0 or non-clear SCL unless explicitly allowed.
The indexed payload is 17.0 KiB
(manifest.json and this README are not part of that hash list); the whole
fixture is deliberately under 100 KiB (budget 2048 KiB).

## Provenance and license

Source: `S2B_MSIL2A_20200106T073209_R049_T39RTQ_20201002T234503` (Sentinel-2B L2A, tile 39RTQ,
2020-01-06, baseline 02.12), local Planetary Computer/GeoDataEngine copy at
`/home/mahdi/RS/Thesis/Data/s2_l2a/sentinel_20200106_39RTQ_2T234503`. Sentinel-2 data are openly available under Copernicus/ESA terms; the
fixture files are derived from that product by window extraction only. The
fixture is not a data source for scientific claims.
