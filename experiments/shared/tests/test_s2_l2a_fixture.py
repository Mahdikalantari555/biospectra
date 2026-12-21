"""Contract and smoke tests for the committed real S2 L2A 10x10 fixture.

The fixture is one 200 m x 200 m window from a real S2B L2A scene. These tests
verify its integrity and the L2A/20 m data contract; they are not accuracy tests
and there is no ground truth.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from dataclasses import replace

import numpy as np
import pytest
import rasterio

SHARED = Path(__file__).resolve().parents[1]
REPO = SHARED.parents[1]
sys.path.insert(0, str(SHARED))
sys.path.insert(0, str(REPO / "studio-app/backend/src"))

from s2_l2a_fixture import BAND_ORDER, load_s2_l2a_fixture  # noqa: E402

FIXTURE = SHARED / "fixtures" / "s2_l2a_20200106_39RTQ_10x10"
NATIVE_GRIDS = {
    "B2": (20, 20, 10.0),
    "B3": (20, 20, 10.0),
    "B4": (20, 20, 10.0),
    "B8": (20, 20, 10.0),
    "B5": (10, 10, 20.0),
    "B6": (10, 10, 20.0),
    "B7": (10, 10, 20.0),
    "B8A": (10, 10, 20.0),
    "B11": (10, 10, 20.0),
    "B12": (10, 10, 20.0),
}


def _manifest() -> dict:
    return json.loads((FIXTURE / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_hashes_size_and_fixture_marker():
    manifest = _manifest()
    assert manifest["fixture"] is True
    assert manifest["not_a_data_source"] is True
    assert manifest["size_bytes"] == sum(e["bytes"] for e in manifest["files"].values())
    assert manifest["size_bytes"] < manifest["size_budget_bytes"]
    assert manifest["window"]["extent_m_20m"] == 200
    assert manifest["window"]["extent_m_10m"] == 200
    for rel, entry in manifest["files"].items():
        path = FIXTURE / rel
        assert path.is_file(), rel
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], rel
        assert path.stat().st_size == entry["bytes"], rel


def test_native_grids_dn_and_scl_contract():
    manifest = _manifest()
    for name, (height, width, resolution) in NATIVE_GRIDS.items():
        info = manifest["bands"][name]
        with rasterio.open(FIXTURE / info["file"]) as ds:
            assert ds.shape == (height, width)
            assert ds.dtypes[0] == "uint16"
            assert np.isclose(abs(ds.res[0]), resolution)
            data = ds.read(1)
            assert data.dtype == np.uint16
            assert (data > 0).all(), f"{name} contains DN=0 NO_DATA"
            assert data.max() <= 10000, f"{name} exceeds the 10000 quantification"

    with rasterio.open(FIXTURE / manifest["scl"]["file"]) as ds:
        scl = ds.read(1)
        assert scl.shape == (10, 10)
        assert scl.dtype == np.uint8
        assert (scl > 0).all()
        assert set(np.unique(scl).tolist()) <= {4, 5}


def test_reflectance_scaling_is_physical():
    fx = load_s2_l2a_fixture()
    quantification = float(fx.metadata["quantification_value"])
    assert quantification == 10000.0
    assert all(float(v) == 0.0 for v in fx.metadata["offsets"].values())
    for name in BAND_ORDER:
        dn = fx.read_dn(name)
        rho = fx.reflectance_native(name)
        assert rho.shape == dn.shape
        expected = (dn + float(fx.metadata["offsets"][name])) / quantification
        np.testing.assert_allclose(rho, expected, rtol=1e-6, atol=1e-7)
        assert rho.min() >= 0.0
        assert rho.max() <= 1.0


def test_bands_json_matches_experiment_09_contract():
    bands = json.loads((FIXTURE / "bands.json").read_text(encoding="utf-8"))
    assert set(bands) == set(BAND_ORDER)
    manifest = _manifest()
    for name, rel in bands.items():
        assert (FIXTURE / rel).is_file()
        assert manifest["bands"][name]["file"] == rel


def test_product_metadata_is_experiment_09_valid():
    metadata = json.loads((FIXTURE / "product_metadata.json").read_text(encoding="utf-8"))
    required = {
        "product_id", "sensing_time", "platform", "processing_baseline",
        "quantification_value", "offsets",
    }
    assert required <= set(metadata)
    assert metadata["platform"] in ("S2A", "S2B", "S2C")
    assert float(metadata["quantification_value"]) > 0
    assert set(metadata["offsets"]) == set(BAND_ORDER)
    assert all(np.isfinite(float(v)) for v in metadata["offsets"].values())
    assert metadata["processing_baseline"] == "02.12"


def test_loader_harmonize_20m_smoke():
    fx = load_s2_l2a_fixture()
    reflectance, scl = fx.harmonize_20m()
    assert reflectance.shape == (10, 10, 10)
    assert scl.shape == (10, 10)
    assert reflectance.dtype == np.float32
    assert np.isfinite(reflectance).all()
    assert reflectance.min() >= 0.0
    assert reflectance.max() <= 1.0
    assert set(np.unique(scl).tolist()) <= {4, 5}


def test_20m_dn_zero_is_masked_as_nodata(tmp_path):
    """20 m bands must treat DN=0 exactly like the 10 m resampling path."""
    fx = load_s2_l2a_fixture()
    modified = tmp_path / "B5_with_nodata.tif"
    shutil.copy2(fx.band_path("B5"), modified)
    with rasterio.open(modified, "r+") as ds:
        data = ds.read(1)
        data[0, 0] = 0
        ds.write(data, 1)
    bands = dict(fx.bands)
    bands["B5"] = modified
    modified_fixture = replace(fx, bands=bands)
    reflectance, scl = modified_fixture.harmonize_20m()
    assert scl[0, 0] in (4, 5)
    assert np.isnan(reflectance[0, 0, BAND_ORDER.index("B5")])


def test_backend_harmonize_matches_loader():
    from biospectra.satellite.sentinel2 import harmonize_scene

    fx = load_s2_l2a_fixture()
    with rasterio.open(fx.scl_path) as ds:
        target_grid = (ds.height, ds.width, ds.transform, ds.crs)
    result = harmonize_scene(fx.root / "scene", target_grid=target_grid)
    rho = result["reflectance"]
    scl = result["scl"]
    assert rho.shape == (10, 10, 10)
    assert scl.shape == (10, 10)
    assert result["metadata"]["reflectance_scale"] == 1e-4
    assert np.isfinite(rho).all()
    assert rho.max() <= 1.0 + 1e-6

    rho_loader, scl_loader = fx.harmonize_20m()
    np.testing.assert_allclose(rho, rho_loader, rtol=1e-6, atol=1e-6, equal_nan=True)
    np.testing.assert_array_equal(scl, scl_loader)


def test_generator_check_passes():
    script = REPO / "experiments/shared/fixtures/build_s2_l2a_fixture.py"
    result = subprocess.run(
        [sys.executable, str(script), "--out", str(FIXTURE), "--check"],
        check=False, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert '"ok": true' in result.stdout


def test_fixture_is_small():
    total = sum(p.stat().st_size for p in FIXTURE.rglob("*") if p.is_file())
    assert total < 100 * 1024, f"fixture is {total} bytes, expected < 100 KiB"