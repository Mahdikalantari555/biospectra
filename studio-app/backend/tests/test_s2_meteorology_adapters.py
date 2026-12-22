import json
from datetime import date
import numpy as np
import pytest

from biospectra.temporal.meteorology import normalize_daily, DAILY
from biospectra.satellite.sentinel2 import BANDS, SCL_CLEAR, harmonize_scene


def _weather_payload():
    keys = list(DAILY)
    values = {
        "temperature_2m_mean": [20.0, 12.0],
        "temperature_2m_min": [10.0, 5.0],
        "temperature_2m_max": [25.0, 18.0],
        "precipitation_sum": [2.0, 0.0],
        "et0_fao_evapotranspiration": [4.0, 3.0],
        "shortwave_radiation_sum": [15.0, 12.0],
    }
    units = {
        "temperature_2m_mean": "°C", "temperature_2m_min": "°C",
        "temperature_2m_max": "°C", "precipitation_sum": "mm",
        "et0_fao_evapotranspiration": "mm", "shortwave_radiation_sum": "MJ/m²",
    }
    return {"daily": {"time": ["2025-01-01", "2025-01-02"], **values},
            "daily_units": units, "timezone": "UTC", "latitude": 30, "longitude": 50}


def test_openmeteo_daily_units_and_gdd():
    out = normalize_daily(_weather_payload(), date(2025,1,1), date(2025,1,2))
    np.testing.assert_allclose(out["gdd_c_day"], [10, 2])
    np.testing.assert_allclose(out["precipitation_mm_day"], [2, 0])
    np.testing.assert_allclose(out["et0_mm_day"], [4, 3])
    assert out["metadata"]["provider"] == "Open-Meteo"


def test_openmeteo_rejects_missing_days():
    payload = _weather_payload()
    payload["daily"]["time"].pop()
    with pytest.raises(ValueError, match="complete daily"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_openmeteo_rejects_unit_mismatch():
    payload = _weather_payload()
    payload["daily_units"]["precipitation_sum"] = "inch"
    with pytest.raises(ValueError, match="Unexpected unit"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_openmeteo_rejects_inconsistent_temperature():
    payload = _weather_payload()
    payload["daily"]["temperature_2m_mean"][0] = 40
    with pytest.raises(ValueError, match="Inconsistent"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_sentinel2_contract_is_native_band_set_and_scl():
    assert len(BANDS) == 10
    assert SCL_CLEAR == (4, 5)


def test_sentinel2_harmonizes_native_resolutions_and_masks_scl(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    import json

    scene = tmp_path / "sentinel_test"
    scene.mkdir()
    # 100 m square: red is 10 m (10x10), red-edge/SWIR are 20 m (5x5).
    for band in BANDS:
        is_10m = band in {"blue", "green", "red", "nir08"}
        resolution = 10 if is_10m else 20
        size = 100 // resolution
        data = np.full((size, size), 1000, dtype=np.uint16)
        with rasterio.open(
            scene / f"{band}.tif", "w", driver="GTiff", height=size, width=size,
            count=1, dtype="uint16", crs="EPSG:32639",
            transform=from_origin(500000, 3500000, resolution, resolution),
            nodata=0,
        ) as dst:
            dst.write(data, 1)
    scl = np.full((5, 5), 4, dtype=np.uint8)
    scl[0, 0] = 9
    with rasterio.open(
        scene / "scl.tif", "w", driver="GTiff", height=5, width=5,
        count=1, dtype="uint8", crs="EPSG:32639",
        transform=from_origin(500000, 3500000, 20, 20), nodata=0,
    ) as dst:
        dst.write(scl, 1)
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": "synthetic-s2", "datetime": "2025-06-01",
        "processing_level": "L2A",
        "METADATA": {"SUN_PARAMETERS": {"SUN_ELEVATION": 60, "SUN_AZIMUTH": 150}},
    }))
    result = harmonize_scene(scene)
    assert result["reflectance"].shape == (5, 5, 10)
    assert result["qa_valid"].sum() == 24
    assert np.isnan(result["reflectance"][0, 0]).all()
    np.testing.assert_allclose(result["reflectance"][1, 1], 0.1, atol=1e-6)
    assert result["metadata"]["sun_zenith_deg"] == 30



def _write_minimal_s2_scene(scene, *, date_text, left=500000, top=3500000, width_m=100):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    import json
    scene.mkdir()
    for band in BANDS:
        resolution = 10 if band in {"blue", "green", "red", "nir08"} else 20
        size = width_m // resolution
        with rasterio.open(
            scene / f"{band}.tif", "w", driver="GTiff", height=size, width=size,
            count=1, dtype="uint16", crs="EPSG:32639",
            transform=from_origin(left, top, resolution, resolution), nodata=0,
        ) as dst:
            dst.write(np.full((size, size), 1000, dtype=np.uint16), 1)
    size = width_m // 20
    with rasterio.open(
        scene / "scl.tif", "w", driver="GTiff", height=size, width=size,
        count=1, dtype="uint8", crs="EPSG:32639",
        transform=from_origin(left, top, 20, 20), nodata=0,
    ) as dst:
        dst.write(np.full((size, size), 4, dtype=np.uint8), 1)
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": scene.name, "datetime": date_text, "processing_level": "L2A",
        "METADATA": {"SUN_PARAMETERS": {"SUN_ELEVATION": 60, "SUN_AZIMUTH": 150}},
    }), encoding="utf-8")


def test_scene_series_aligns_different_extents_on_union_grid(tmp_path):
    from biospectra.satellite.sentinel2 import load_scene_series
    a, b = tmp_path / "a", tmp_path / "b"
    _write_minimal_s2_scene(a, date_text="2025-06-01", left=500000, width_m=100)
    _write_minimal_s2_scene(b, date_text="2025-06-13", left=500040, width_m=100)
    result = load_scene_series([a, b])
    assert result["reflectance"].shape == (2, 5, 7, 10)
    assert result["grid"]["resolution_m"] == 20
    assert result["metadata"][0]["target_grid_applied"] is True
    assert result["metadata"][1]["target_grid_applied"] is True
    # Union grid retains the 40 m western gap for the shifted second scene.
    assert np.isnan(result["reflectance"][1, :, :2, :]).all()
    assert result["qa_valid"][1].sum() == 25


def test_scene_series_rejects_duplicate_acquisition_dates(tmp_path):
    from biospectra.satellite.sentinel2 import load_scene_series
    a, b = tmp_path / "a", tmp_path / "b"
    _write_minimal_s2_scene(a, date_text="2025-06-01")
    _write_minimal_s2_scene(b, date_text="2025-06-01")
    with pytest.raises(ValueError, match="Duplicate acquisition dates"):
        load_scene_series([a, b])



def test_f5_bundle_persists_geospatial_grid_and_separate_time_axes(tmp_path, monkeypatch):
    import json
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    import biospectra.satellite.sentinel2 as sentinel2
    from pathlib import Path
    import sys
    repo_root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(repo_root))
    import importlib.util
    module_path = repo_root / "experiments" / "15_khuzestan_deploy" / "prepare_inputs.py"
    spec = importlib.util.spec_from_file_location("prepare_inputs_f5", module_path)
    prepare_inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prepare_inputs)
    scene_root = tmp_path / "scenes"
    scene_root.mkdir()
    scene = scene_root / "sentinel_20250601_test"
    scene.mkdir()
    for band in sentinel2.BANDS:
        resolution = 10 if band in {"blue", "green", "red", "nir08"} else 20
        size = 100 // resolution
        with rasterio.open(scene / f"{band}.tif", "w", driver="GTiff", height=size, width=size,
            count=1, dtype="uint16", crs="EPSG:32639",
            transform=from_origin(500000, 3500000, resolution, resolution), nodata=0) as ds:
            ds.write(np.full((size, size), 1000, dtype=np.uint16), 1)
    with rasterio.open(scene / "scl.tif", "w", driver="GTiff", height=5, width=5,
        count=1, dtype="uint8", crs="EPSG:32639",
        transform=from_origin(500000, 3500000, 20, 20), nodata=0) as ds:
        ds.write(np.full((5, 5), 4, dtype=np.uint8), 1)
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": "scene-1", "datetime": "2025-06-01", "processing_level": "L2A",
        "METADATA": {"SUN_PARAMETERS": {"SUN_ELEVATION": 60, "SUN_AZIMUTH": 150}},
    }))
    def fake_weather(*args, **kwargs):
        return {
            "dates": np.asarray(["2025-06-01", "2025-06-02"]),
            "gdd_c_day": np.asarray([5., 6.], dtype=np.float32),
            "precipitation_mm_day": np.asarray([1., 0.], dtype=np.float32),
            "et0_mm_day": np.asarray([3., 4.], dtype=np.float32),
            "temperature_mean_c": np.asarray([15., 16.], dtype=np.float32),
            "temperature_min_c": np.asarray([10., 11.], dtype=np.float32),
            "temperature_max_c": np.asarray([20., 21.], dtype=np.float32),
            "shortwave_radiation_mj_m2_day": np.asarray([12., 13.], dtype=np.float32),
            "metadata": {"provider": "Open-Meteo", "timezone": "UTC"},
        }
    monkeypatch.setattr(prepare_inputs, "fetch_daily", fake_weather)
    out = tmp_path / "bundle.npz"
    metadata = prepare_inputs.build_bundle(
        scene_root, out, 30., 50., date(2025, 6, 1), date(2025, 6, 2)
    )
    with np.load(out, allow_pickle=False) as bundle:
        assert bundle["reflectance"].shape == (1, 5, 5, 10)
        assert bundle["grid_shape"].tolist() == [5, 5]
        assert bundle["grid_crs"].item() == "EPSG:32639"
        assert bundle["grid_resolution_m"].item() == pytest.approx(20.)
        assert bundle["scene_dates"].tolist() == ["2025-06-01"]
        assert bundle["geometry_degrees"].shape == (1, 5, 5, 3)
        # Solar geometry falls back to MTL sun properties; view geometry is
        # missing without MTD_TL.xml and must remain NaN (no imputation).
        assert np.isfinite(bundle["geometry_degrees"][:, :, :, 0]).all()
        assert np.isnan(bundle["geometry_degrees"][:, :, :, 1:]).all()
        assert bundle["geometry_valid"].shape == (1, 5, 5)
        assert not bundle["geometry_valid"].any()
        assert bundle["weather_dates"].tolist() == ["2025-06-01", "2025-06-02"]
    sidecar = json.loads(out.with_suffix(".metadata.json").read_text())
    assert sidecar["output_sha256"] == metadata["output_sha256"]
    assert sidecar["satellite"]["grid"]["resolution_m"] == 20.
    assert sidecar["satellite"]["geometry_complete_by_scene"] == [False]
    with pytest.raises(FileExistsError):
        prepare_inputs.build_bundle(scene_root, out, 30., 50., date(2025, 6, 1), date(2025, 6, 2))


def _write_mtl_tl(path, *, sun_zenith=30.0, sun_azimuth=150.0,
                 view_zenith=5.0, view_azimuth=280.0):
    """Write a minimal official-style MTD_TL.xml with constant 23x23 angle grids."""
    n = 23

    def block(values):
        cells = " ".join(f"{values:.6f}" for _ in range(n))
        return "<Values_List>" + "".join(f"<VALUES>{cells}</VALUES>" for _ in range(n)) + "</Values_List>"

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Level-2A_Tile_ID xmlns="https://psd-14.sentinel2.eo.esa.int/PSD/S2_PDI_Level-2A_Tile_Metadata.xsd">
  <Geometric_Info>
    <Tile_Geocoding>
      <Geoposition resolution="20"><ULX>500000</ULX><ULY>3500020</ULY><XDIM>20</XDIM><YDIM>-20</YDIM></Geoposition>
    </Tile_Geocoding>
    <Tile_Angles>
      <Sun_Angles_Grid><Zenith>{block(sun_zenith)}</Zenith><Azimuth>{block(sun_azimuth)}</Azimuth></Sun_Angles_Grid>
      <Viewing_Incidence_Angles_Grids bandId="0" detectorId="8">
        <Zenith>{block(view_zenith)}</Zenith><Azimuth>{block(view_azimuth)}</Azimuth>
      </Viewing_Incidence_Angles_Grids>
    </Tile_Angles>
  </Geometric_Info>
</Level-2A_Tile_ID>
"""
    path.write_text(xml, encoding="utf-8")


def test_scene_geometry_uses_official_mtl_tl_angle_grid(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    import biospectra.satellite.sentinel2 as sentinel2
    scene = tmp_path / "sentinel_20250601_geom"
    scene.mkdir()
    for band in sentinel2.BANDS:
        resolution = 10 if band in {"blue", "green", "red", "nir08"} else 20
        size = 100 // resolution
        with rasterio.open(scene / f"{band}.tif", "w", driver="GTiff", height=size, width=size,
            count=1, dtype="uint16", crs="EPSG:32639",
            transform=from_origin(500000, 3500000, resolution, resolution), nodata=0) as ds:
            ds.write(np.full((size, size), 1000, dtype=np.uint16), 1)
    with rasterio.open(scene / "scl.tif", "w", driver="GTiff", height=5, width=5,
        count=1, dtype="uint8", crs="EPSG:32639",
        transform=from_origin(500000, 3500000, 20, 20), nodata=0) as ds:
        ds.write(np.full((5, 5), 4, dtype=np.uint8), 1)
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": "scene-geom", "datetime": "2025-06-01", "processing_level": "L2A",
        "METADATA": {"SUN_PARAMETERS": {"SUN_ELEVATION": 60, "SUN_AZIMUTH": 150}},
    }), encoding="utf-8")
    _write_mtl_tl(scene / "MTD_TL.xml")
    result = sentinel2.harmonize_scene(scene, target_grid=(5, 5, from_origin(500000, 3500000, 20, 20), "EPSG:32639"))
    geometry = result["geometry"]
    assert geometry["geometry_source"] == "MTD_TL_official_angle_grid"
    assert geometry["valid"].all()
    assert np.isfinite(geometry["solar_zenith"]).all()
    assert np.isfinite(geometry["view_zenith"]).all()
    # Constant 23x23 grids -> constant per-pixel angles.
    assert np.allclose(geometry["solar_zenith"], 30.0)
    assert np.allclose(geometry["view_zenith"], 5.0)
    assert np.allclose(geometry["relative_azimuth"], 130.0)
    assert result["metadata"]["geometry_complete"] is True
    assert result["metadata"]["geometry_valid_pixel_count"] == 25


def test_geometry_reads_s2_mean_solar_properties_without_inventing_view(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    import biospectra.satellite.sentinel2 as sentinel2
    scene = tmp_path / "sentinel_solar_fallback"
    _write_minimal_s2_scene(scene, date_text="2020-01-06")
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": "scene-s2-solar", "datetime": "2020-01-06", "processing_level": "L2A",
        "properties": {
            "s2:processing_baseline": "02.12",
            "s2:mean_solar_zenith": 56.25,
            "s2:mean_solar_azimuth": 160.5,
        },
        "METADATA": {"SUN_PARAMETERS": {"SUN_ELEVATION": None, "SUN_AZIMUTH": None}},
    }), encoding="utf-8")
    result = sentinel2.harmonize_scene(scene, target_grid=(5, 5, from_origin(500000, 3500000, 20, 20), "EPSG:32639"))
    np.testing.assert_allclose(result["geometry"]["solar_zenith"], 56.25)
    np.testing.assert_allclose(result["geometry"]["solar_azimuth"], 160.5)
    assert np.isnan(result["geometry"]["view_zenith"]).all()
    assert np.isnan(result["geometry"]["view_azimuth"]).all()
    assert result["metadata"]["geometry_complete"] is False


def test_harmonize_scene_pb04_requires_explicit_boa_add_offset(tmp_path):
    import biospectra.satellite.sentinel2 as sentinel2
    scene = tmp_path / "sentinel_pb04"
    _write_minimal_s2_scene(scene, date_text="2021-12-26")
    (scene / "MTL.json").write_text(json.dumps({
        "item_id": "scene-pb04", "datetime": "2021-12-26", "processing_level": "L2A",
        "properties": {"s2:processing_baseline": "04.00"},
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="boa_add_offset"):
        sentinel2.harmonize_scene(scene)
    result = sentinel2.harmonize_scene(scene, boa_add_offset=-500.0)
    np.testing.assert_allclose(result["reflectance"][1, 1], 0.05, atol=1e-6)
    assert result["metadata"]["boa_add_offset_dn"] == -500.0
    assert result["metadata"]["boa_add_offset_source"] == "explicit_argument"


def test_parse_mtl_tl_circular_azimuth_row_step_and_tile_crs(tmp_path):
    """Verify circular view-azimuth mean, distinct COL_STEP/ROW_STEP, and non-32639 tile CRS."""
    from rasterio.transform import from_origin
    from biospectra.satellite.geometry import geometry_arrays_on_grid, parse_mtl_tl_angles

    n = 3

    def block(val):
        cells = " ".join(f"{val:.4f}" for _ in range(n))
        return "<Values_List>" + "".join(f"<VALUES>{cells}</VALUES>" for _ in range(n)) + "</Values_List>"

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Level-2A_Tile_ID xmlns="https://psd-14.sentinel2.eo.esa.int/PSD/S2_PDI_Level-2A_Tile_Metadata.xsd">
  <Geometric_Info>
    <Tile_Geocoding>
      <HORIZONTAL_CS_CODE>EPSG:32614</HORIZONTAL_CS_CODE>
      <Geoposition resolution="20"><ULX>500000</ULX><ULY>5500000</ULY><XDIM>20</XDIM><YDIM>-20</YDIM></Geoposition>
    </Tile_Geocoding>
    <Tile_Angles>
      <Sun_Angles_Grid>
        <COL_STEP>4000</COL_STEP>
        <ROW_STEP>6000</ROW_STEP>
        <Zenith>{block(35.0)}</Zenith><Azimuth>{block(170.0)}</Azimuth>
      </Sun_Angles_Grid>
      <Viewing_Incidence_Angles_Grids bandId="0" detectorId="1">
        <Zenith>{block(4.0)}</Zenith><Azimuth>{block(359.0)}</Azimuth>
      </Viewing_Incidence_Angles_Grids>
      <Viewing_Incidence_Angles_Grids bandId="0" detectorId="2">
        <Zenith>{block(6.0)}</Zenith><Azimuth>{block(1.0)}</Azimuth>
      </Viewing_Incidence_Angles_Grids>
    </Tile_Angles>
  </Geometric_Info>
</Level-2A_Tile_ID>
"""
    tl = tmp_path / "MTD_TL.xml"
    tl.write_text(xml, encoding="utf-8")
    meta = parse_mtl_tl_angles(tl)
    assert meta["tile_crs"] == "EPSG:32614"
    assert meta["col_step_m"] == 4000.0
    assert meta["row_step_m"] == 6000.0
    np.testing.assert_allclose(meta["view_zenith"], 5.0)
    # Circular mean of 359° and 1° is 0° (or 360°), NOT 180°.
    az_err = np.abs((meta["view_azimuth"] + 180.0) % 360.0 - 180.0)
    assert np.all(az_err < 1e-6)

    # Interpolate on EPSG:32614 grid (no spurious warp to EPSG:32639).
    arr = geometry_arrays_on_grid(
        meta,
        (2, 2, from_origin(504000, 5494000, 20, 20), "EPSG:32614"),
    )
    assert arr["tile_crs"] == "EPSG:32614"
    assert arr["valid"].all()
    np.testing.assert_allclose(arr["view_zenith"], 5.0)
    np.testing.assert_allclose(arr["relative_azimuth"], 170.0, atol=1e-6)
    assert arr["grid_step_m"] == (4000.0, 6000.0)
