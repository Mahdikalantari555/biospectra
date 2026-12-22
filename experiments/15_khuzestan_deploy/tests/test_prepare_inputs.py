from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "studio-app/backend/src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import prepare_inputs


def _mock_scene_series():
    geometry = {
        "solar_zenith": np.full((1, 2, 2), 30.0, dtype=np.float32),
        "view_zenith": np.full((1, 2, 2), 5.0, dtype=np.float32),
        "relative_azimuth": np.full((1, 2, 2), 10.0, dtype=np.float32),
        "valid": np.ones((1, 2, 2), dtype=bool),
    }
    return {
        "reflectance": np.full((1, 2, 2, 10), 0.2, dtype=np.float32),
        "geometry": geometry,
        "scl": np.full((1, 2, 2), 4, dtype=np.uint8),
        "qa_valid": np.ones((1, 2, 2), dtype=bool),
        "dates": np.array(["2020-06-01"]),
        "band_names": np.array(["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]),
        "grid": {
            "shape": [2, 2],
            "transform": [20.0, 0.0, 500000.0, 0.0, -20.0, 4500000.0],
            "crs": "EPSG:32639",
            "resolution_m": 20.0,
        },
        "metadata": [{"scene_id": "S2_TEST", "date": "2020-06-01"}],
    }


def _mock_weather():
    return {
        "dates": np.array(["2020-06-01", "2020-06-02"]),
        "gdd_c_day": np.array([3.0, 4.0]),
        "precipitation_mm_day": np.array([0.0, 1.0]),
        "et0_mm_day": np.array([4.0, 4.5]),
        "temperature_mean_c": np.array([20.0, 21.0]),
        "temperature_min_c": np.array([14.0, 15.0]),
        "temperature_max_c": np.array([26.0, 27.0]),
        "shortwave_radiation_mj_m2_day": np.array([18.0, 19.0]),
        "metadata": {"source": "mock", "timezone": "UTC"},
    }


def test_build_bundle_writes_consistent_npz_and_metadata(tmp_path, monkeypatch):
    scene_root = tmp_path / "scenes"
    (scene_root / "sentinel_test").mkdir(parents=True)
    monkeypatch.setattr(prepare_inputs, "load_scene_series", lambda *a, **k: _mock_scene_series())
    monkeypatch.setattr(prepare_inputs, "fetch_daily", lambda *a, **k: _mock_weather())

    output = tmp_path / "bundle" / "inputs.npz"
    metadata = prepare_inputs.build_bundle(
        scene_root, output, 32.0, 53.0, date(2020, 6, 1), date(2020, 6, 2)
    )

    assert output.is_file()
    metadata_path = output.with_suffix(".metadata.json")
    assert metadata_path.is_file()
    assert metadata["output_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    stored = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert stored["schema_version"] == "biospectra-f5-inputs-2"
    assert stored["reflectance_shape"] == [1, 2, 2, 10]
    with np.load(output, allow_pickle=False) as bundle:
        assert bundle["reflectance"].shape == (1, 2, 2, 10)
        assert bundle["geometry_degrees"].shape == (1, 2, 2, 3)
        assert bundle["weather_dates"].shape == (2,)
        assert bundle["qa_valid"].all()


def test_build_bundle_refuses_to_overwrite_existing_artifacts(tmp_path, monkeypatch):
    scene_root = tmp_path / "scenes"
    (scene_root / "sentinel_test").mkdir(parents=True)
    monkeypatch.setattr(prepare_inputs, "load_scene_series", lambda *a, **k: _mock_scene_series())
    monkeypatch.setattr(prepare_inputs, "fetch_daily", lambda *a, **k: _mock_weather())
    output = tmp_path / "inputs.npz"
    output.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        prepare_inputs.build_bundle(
            scene_root, output, 32.0, 53.0, date(2020, 6, 1), date(2020, 6, 2)
        )


def test_missing_granule_metadata_is_reported_as_missing(tmp_path):
    scene = tmp_path / "sentinel_test"
    scene.mkdir()
    (scene / "MTL.json").write_text(json.dumps({"datetime": "2020-06-01T10:00:00Z"}))
    assert prepare_inputs._granule_metadata_paths([scene], tmp_path / "angles") == [None]


def test_build_bundle_rejects_invalid_coordinates_before_io(tmp_path):
    with pytest.raises(ValueError, match="latitude"):
        prepare_inputs.build_bundle(
            tmp_path / "missing-scenes", tmp_path / "inputs.npz", 91.0, 53.0,
            date(2020, 6, 1), date(2020, 6, 2)
        )


def test_geometry_completeness_is_not_confused_with_any_available_pixel(tmp_path, monkeypatch):
    scene_root = tmp_path / "scenes"
    (scene_root / "sentinel_test").mkdir(parents=True)
    series = _mock_scene_series()
    series["geometry"]["view_zenith"][0, 0, 0] = np.nan
    monkeypatch.setattr(prepare_inputs, "load_scene_series", lambda *a, **k: series)
    monkeypatch.setattr(prepare_inputs, "fetch_daily", lambda *a, **k: _mock_weather())
    metadata = prepare_inputs.build_bundle(
        scene_root, tmp_path / "inputs.npz", 32.0, 53.0,
        date(2020, 6, 1), date(2020, 6, 2)
    )
    satellite = metadata["satellite"]
    assert satellite["geometry_complete_by_scene"] == [False]
    assert satellite["geometry_available_by_scene"] == [True]
    assert satellite["geometry_pixel_count_by_scene"] == [3]


def test_bundle_applies_polygon_mask_before_serialization(tmp_path, monkeypatch):
    scene_root=tmp_path/"scenes"; (scene_root/"sentinel_test").mkdir(parents=True)
    monkeypatch.setattr(prepare_inputs,"load_scene_series",lambda *a,**k:_mock_scene_series())
    monkeypatch.setattr(prepare_inputs,"fetch_daily",lambda *a,**k:_mock_weather())
    feature={"type":"Feature","properties":{"farm_id":"KSC_01"},"geometry":{"type":"Polygon","coordinates":[[
      [500000.,4499960.],[500020.,4499960.],[500020.,4500000.],[500000.,4500000.],[500000.,4499960.]]]}}
    fp=tmp_path/"farm.geojson"; fp.write_text(json.dumps(feature))
    out=tmp_path/"inputs.npz"
    meta=prepare_inputs.build_bundle(scene_root,out,32.,53.,date(2020,6,1),date(2020,6,2),farm_geojson_path=fp,farm_geojson_crs="EPSG:32639")
    assert meta["farm"]["applied"]
    with np.load(out,allow_pickle=False) as bundle:
      np.testing.assert_array_equal(bundle["farm_mask"],[[True,False],[True,False]])
      np.testing.assert_array_equal(bundle["qa_valid"][0],[[True,False],[True,False]])
      assert np.isnan(bundle["reflectance"][0,:,1,:]).all()
      assert (bundle["scl"][0,:,1]==0).all()


def test_boa_add_offset_pb04_applies_only_to_pb04_and_newer(tmp_path, monkeypatch):
    scene_root = tmp_path / "scenes"
    s1 = scene_root / "sentinel_20200106"
    s2 = scene_root / "sentinel_20211226"
    s3 = scene_root / "sentinel_unknown"
    for d in (s1, s2, s3):
        d.mkdir(parents=True)
    (s1 / "MTL.json").write_text(json.dumps({"properties": {"s2:processing_baseline": "02.12"}}))
    (s2 / "MTL.json").write_text(json.dumps({"properties": {"s2:processing_baseline": "04.00"}}))
    (s3 / "MTL.json").write_text(json.dumps({"properties": {}}))

    captured = {}

    def _fake_load(*args, **kwargs):
        captured["boa_add_offsets"] = kwargs.get("boa_add_offsets")
        return _mock_scene_series()

    monkeypatch.setattr(prepare_inputs, "load_scene_series", _fake_load)
    monkeypatch.setattr(prepare_inputs, "fetch_daily", lambda *a, **k: _mock_weather())

    out = tmp_path / "inputs.npz"
    prepare_inputs.build_bundle(
        scene_root, out, 31.0, 48.5, date(2020, 1, 1), date(2020, 1, 2),
        boa_add_offset_pb04=-1000.0,
    )
    assert captured["boa_add_offsets"] == [None, -1000.0, None]
    with pytest.raises(ValueError, match="finite"):
        prepare_inputs.build_bundle(
            scene_root, tmp_path / "inputs2.npz", 31.0, 48.5, date(2020, 1, 1), date(2020, 1, 2),
            boa_add_offset_pb04=float("nan"),
        )
