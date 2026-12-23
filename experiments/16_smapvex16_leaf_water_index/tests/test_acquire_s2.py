from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window, transform as window_transform
from affine import Affine

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import acquire_s2 as acq


def _write_tif(path, data, transform, crs="EPSG:32614", nodata=None):
    profile = {"driver": "GTiff", "height": data.shape[-2], "width": data.shape[-1],
               "count": 1, "dtype": str(data.dtype), "crs": crs,
               "transform": transform, "nodata": nodata}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return path


@pytest.fixture()
def synthetic_grids(tmp_path):
    """20 m reference B11 grid (40x40) plus 10 m and 20 m band rasters."""
    ref_tf = from_origin(500000.0, 5000000.0, 20.0, 20.0)
    ref_path = _write_tif(tmp_path / "B11.tif",
                          np.full((40, 40), 2000, dtype="uint16"), ref_tf)
    ten_tf = from_origin(500000.0, 5000000.0, 10.0, 10.0)
    ten_path = _write_tif(tmp_path / "B02.tif",
                          np.full((80, 80), 3000, dtype="uint16"), ten_tf)
    twenty_path = _write_tif(tmp_path / "B8A.tif",
                             np.full((40, 40), 2500, dtype="uint16"), ref_tf)
    return {"ref": ref_path, "ten": ten_path, "twenty": twenty_path, "ref_tf": ref_tf}


def test_clip_window_centered_and_clipped():
    w = acq.clip_window(20, 20, 2, 40, 40)
    assert (int(w.row_off), int(w.col_off), int(w.height), int(w.width)) == (18, 18, 5, 5)
    # top-left corner clips to a 4x4 (or smaller) window, keeping the sample in it
    w = acq.clip_window(0, 0, 3, 40, 40)
    assert (int(w.row_off), int(w.col_off)) == (0, 0)
    assert int(w.height) == 4 and int(w.width) == 4
    # bottom-right edge
    w = acq.clip_window(39, 39, 3, 40, 40)
    assert (int(w.row_off), int(w.col_off), int(w.height), int(w.width)) == (36, 36, 4, 4)
    # mixed edge: row top, col right; centred window intersected with bounds
    w = acq.clip_window(0, 39, 2, 40, 40)
    assert (int(w.row_off), int(w.col_off), int(w.height), int(w.width)) == (0, 37, 3, 3)
    assert int(w.height) * int(w.width) < 25


def test_window_transform_and_profile(synthetic_grids):
    with rasterio.open(synthetic_grids["ref"]) as ref:
        win = acq.clip_window(20, 20, 2, ref.height, ref.width)
        prof = acq.chip_profile(ref, win)
        expected = ref.transform * Affine.translation(win.col_off, win.row_off)
        assert np.allclose(tuple(prof["transform"]), tuple(expected))
        assert np.allclose(tuple(prof["transform"]), tuple(window_transform(win, ref.transform)))
        assert prof["count"] == 10
        assert prof["width"] == 5 and prof["height"] == 5
        assert prof["nodata"] == -9999.0
        assert prof["compress"] == "deflate"
        assert prof["dtype"] == "float32"


def test_warped_vrt_10m_band_averaged_to_20m(synthetic_grids):
    with rasterio.open(synthetic_grids["ref"]) as ref:
        win = acq.clip_window(20, 20, 2, ref.height, ref.width)
        arr, info = acq.read_patch(synthetic_grids["ten"], ref, win,
                                   {"scale": 0.0001, "offset": 0.0})
        assert arr.shape == (5, 5)
        assert np.allclose(arr, 0.3)
        assert info == {"scale": 0.0001, "offset": 0.0}
        arr20, info20 = acq.read_patch(synthetic_grids["twenty"], ref, win,
                                       {"scale": 0.0001, "offset": 0.0})
        assert arr20.shape == (5, 5) and np.allclose(arr20, 0.25)
        # legacy fallback when asset metadata is unscaled and raw DN > 2
        arr_fb, info_fb = acq.read_patch(synthetic_grids["ten"], ref, win, {})
        assert info_fb["scale"] == 0.0001 and np.allclose(arr_fb, 0.3)


def test_read_patch_clipped_edge_and_nodata(synthetic_grids, tmp_path):
    tf = from_origin(500000.0, 5000000.0, 20.0, 20.0)
    data = np.full((40, 40), 4000, dtype="uint16")
    data[0, 0] = 0  # nodata pixel at corner
    path = _write_tif(tmp_path / "edge.tif", data, tf, nodata=0)
    with rasterio.open(synthetic_grids["ref"]) as ref:
        win = acq.clip_window(0, 0, 3, ref.height, ref.width)
        arr, _ = acq.read_patch(path, ref, win, {"scale": 0.0001, "offset": 0.0})
        assert arr.shape == (4, 4)
        assert np.isnan(arr[0, 0])
        assert np.allclose(arr[1:, :], 0.4)


def test_chip_write_shape_bands_and_nodata(synthetic_grids, tmp_path):
    with rasterio.open(synthetic_grids["ref"]) as ref:
        win = acq.clip_window(20, 20, 1, ref.height, ref.width)
        prof = acq.chip_profile(ref, win)
        stack = np.zeros((len(acq.BANDS), int(win.height), int(win.width)), dtype="float64")
        for i, b in enumerate(acq.BANDS):
            stack[i] = 0.1 * (i + 1)
        stack[0, 0, 0] = np.nan
        out = tmp_path / "chip.tif"
        acq.write_chip(out, stack, prof)
        with rasterio.open(out) as ds:
            assert ds.count == 10
            assert ds.width == 3 and ds.height == 3
            assert ds.dtypes == ("float32",) * 10
            assert ds.descriptions == acq.BANDS
            assert ds.nodata == -9999.0
            assert ds.compression.name == "deflate"
            assert np.allclose(tuple(ds.transform), tuple(window_transform(win, ref.transform)))
            read = ds.read()
            assert read[0, 0, 0] == np.float32(-9999.0)
            assert np.allclose(read[1], 0.2, atol=1e-6)
            center = read[:, 1, 1]
            assert np.allclose(center, [0.1 * (i + 1) for i in range(10)], atol=1e-6)


def test_summary_and_1x1_backward_compat(synthetic_grids):
    with rasterio.open(synthetic_grids["ref"]) as ref:
        win0 = acq.clip_window(20, 20, 0, ref.height, ref.width)
        assert (int(win0.width), int(win0.height)) == (1, 1)
        arr, _ = acq.read_patch(synthetic_grids["ten"], ref, win0,
                                {"scale": 0.0001, "offset": 0.0})
        assert arr.shape == (1, 1)
        med, sd, n = acq.summarize_patch(arr)
        assert med == pytest.approx(0.3) and sd == 0.0 and n == 1
    patch = np.array([[0.1, 0.2, 0.3], [0.4, np.nan, 0.5], [0.6, 0.7, 0.8]])
    med, sd, n = acq.summarize_patch(patch)
    assert n == 8
    assert med == pytest.approx(float(np.median([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8])))
    assert sd == pytest.approx(float(np.std([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8])))


def test_parse_args_default_buffer_zero_and_override():
    base = ["--input", "in.csv", "--out", "out", "--date-col", "ground_date",
            "--id-col", "sample_id", "--lat-col", "latitude", "--lon-col", "longitude",
            "--target-col", "PWC_AREA_kg_m2"]
    a0 = acq.parse_args(base)
    assert a0.buffer_px == 0
    a1 = acq.parse_args(base + ["--buffer-px", "32"])
    assert a1.buffer_px == 32


def test_prepare_samples_exclusions_growth_stage_and_dedup():
    df = pd.DataFrame({
        "sample_id": ["a", "b", "c", "d", "e", "a", "105r-4"],
        "CROP": ["Corn", "Canola", "Canola", "Soybean", "Corn", "Corn", "Corn"],
        "ground_date": ["2016-06-13", "2016-06-13", "2016-06-13", "2016-06-13", "2016-06-13",
                        "2016-06-13", "2016-06-13"],
        "GROWTH_STAGE": ["14", "65", "69", "13", "14", "14", "14"],
        "latitude": [49.0] * 7, "longitude": [-98.0] * 7,
        "PWC_AREA_kg_m2": [0.1] * 7,
        "PLANT_TYPE": ["Leaves"] * 6 + ["Stems"],
    })
    out, prep = acq.prepare_samples(df, "ground_date", "sample_id", "latitude", "longitude",
                                    "PWC_AREA_kg_m2")
    assert prep["bbch_col"] == "GROWTH_STAGE"
    # Canola stages 65/69 removed; bad id and Stems removed; duplicate sample/date collapsed
    assert out["sample_id"].tolist() == ["a", "d", "e"]
    assert prep["n_input_rows_raw"] == 7
    assert prep["n_deduplicated_rows"] == 1


def test_baseline_scaling():
    assert acq.scaling_for_baseline("02.12") == (0.0001, 0.0)
    assert acq.scaling_for_baseline("03.01") == (0.0001, 0.0)
    assert acq.scaling_for_baseline("04.00") == (0.0001, -0.1)
    assert acq.scaling_for_baseline("05.11") == (0.0001, -0.1)
    assert acq.scaling_for_baseline(None) == (0.0001, 0.0)


def test_snap_transform_recovers_integer_grid():
    from rasterio.transform import Affine
    shifted = Affine(20.0, 0.0, 572823.73, 0.0, -20.0, 5506034.56)
    snapped = acq.snap_transform(shifted)
    assert snapped.c == 572820.0
    assert snapped.f == 5506040.0
    assert snapped.a == 20.0 and snapped.e == -20.0
    shifted10 = Affine(10.0, 0.0, 567023.73, 0.0, -10.0, 5513714.56)
    s10 = acq.snap_transform(shifted10)
    assert s10.c == 567020.0 and s10.f == 5513720.0
    already = Affine(20.0, 0.0, 572820.0, 0.0, -20.0, 5506040.0)
    assert acq.snap_transform(already) == already


def test_slice_chip_local_and_scene_roi(tmp_path):
    from rasterio.warp import transform as transform_xy
    ref_tf = from_origin(500000.0, 5000000.0, 20.0, 20.0)
    ten_tf = from_origin(500000.0, 5000000.0, 10.0, 10.0)
    band_files = {}
    ten_bands = {"B2", "B3", "B4", "B8"}
    for b in acq.BANDS:
        if b in ten_bands:
            p = _write_tif(tmp_path / f"{b}.tif", np.full((80, 80), 3000, dtype="uint16"), ten_tf)
        else:
            val = 2000 if b == "B11" else 2500
            p = _write_tif(tmp_path / f"{b}.tif", np.full((40, 40), val, dtype="uint16"), ref_tf)
        band_files[b] = p
    scl = _write_tif(tmp_path / "scl.tif", np.full((40, 40), 4, dtype="uint8"), ref_tf)
    lon, lat = transform_xy("EPSG:32614", "EPSG:4326", [500400.0], [4999600.0])
    lon, lat = lon[0], lat[0]
    out = tmp_path / "chip.tif"
    res = acq.slice_chip_local(band_files, scl, lat, lon, 1, 0.0001, 0.0, out)
    assert res["ok"], res
    assert res["chip_width"] == 3 and res["chip_height"] == 3
    assert res["center_in_chip_row"] == 1 and res["center_in_chip_col"] == 1
    assert res["center"]["B2"] == pytest.approx(0.3)
    assert res["center"]["B11"] == pytest.approx(0.2)
    assert res["center"]["B5"] == pytest.approx(0.25)
    med, sd, n = res["stats"]["B2"]
    assert med == pytest.approx(0.3) and sd == pytest.approx(0.0) and n == 9
    with rasterio.open(out) as ds:
        assert ds.count == 10 and ds.width == 3 and ds.height == 3
        assert ds.descriptions == acq.BANDS
        assert ds.nodata == -9999.0
        assert np.allclose(ds.read()[:, 1, 1],
                           [res["center"][b] for b in acq.BANDS], atol=1e-6)
    # SCL rejection path
    scl_bad = _write_tif(tmp_path / "scl_bad.tif", np.full((40, 40), 9, dtype="uint8"), ref_tf)
    res_bad = acq.slice_chip_local(band_files, scl_bad, lat, lon, 1, 0.0001, 0.0,
                                   tmp_path / "bad.tif")
    assert res_bad == {"ok": False, "reason": "scl_9"}
    # point chip (buffer 0) keeps the legacy 1x1 shape
    res0 = acq.slice_chip_local(band_files, scl, lat, lon, 0, 0.0001, 0.0,
                                tmp_path / "chip1.tif")
    assert res0["ok"] and res0["chip_width"] == 1 and res0["chip_height"] == 1
    assert res0["stats"]["B2"][1] == 0.0 and res0["stats"]["B2"][2] == 1
    # scene ROI bbox contains every buffered chip around the sample
    bbox = acq._scene_roi_bbox([lat], [lon], 32)
    assert bbox[0] < lon < bbox[2] and bbox[1] < lat < bbox[3]
    # 65x65 chip at 20 m needs at least 650 m half-width from centre
    assert (lon - bbox[0]) * 111320.0 * np.cos(np.radians(lat)) > 640.0
    assert (bbox[2] - lon) * 111320.0 * np.cos(np.radians(lat)) > 640.0
