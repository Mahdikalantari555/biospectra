"""Raster inspection, masks, tiling, tile equivalence and georeferenced outputs."""

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from biospectra.core.errors import JobCancelled, ValidationError
from biospectra.observation.srf import build_default_catalog
from biospectra.satellite.masks import MaskBuilder, MaskConfig
from biospectra.satellite.process import (
    STATUS_MASKED,
    STATUS_OK,
    STATUS_SKIPPED,
    process_raster,
)
from biospectra.satellite.raster import inspect_raster, validate_band_mapping
from biospectra.satellite.tiling import iter_windows, window_count

SRF = build_default_catalog().get("sentinel2-gaussian-exploratory")
BANDS = ["B02", "B04", "B08", "B11"]  # 4-band subset mapped below


class FakeModel:
    """Cheap stand-in: same interface as ProsailForwardModel, constant spectrum."""

    model_id = "fake-raster-model"
    model_version = "test-1"

    def run(self, settings):
        from biospectra.models.base import Spectrum

        wavelengths = np.arange(400.0, 2501.0)
        # deterministic smooth spectrum driven by cab and lai
        cab = settings["cab"].value
        lai = settings["lai"].value
        base = 0.05 + 0.002 * cab + 0.01 * lai
        shape = base + 0.15 * np.exp(-0.5 * ((wavelengths - 700.0) / 120.0) ** 2)
        reflectance = np.clip(shape, 0.0, 1.0)
        return Spectrum(wavelengths, reflectance)


class FakeCtx:
    def __init__(self, cancel_after_tiles: int | None = None) -> None:
        self.cancel_after_tiles = cancel_after_tiles
        self.tiles_seen = 0
        self.progress_messages: list[tuple[float, str]] = []
        self.logs: list[tuple[str, str]] = []
        self.artifacts: list[str] = []
        self.cancelled = False

    def check_cancelled(self) -> None:
        if self.cancel_after_tiles is not None and self.tiles_seen >= self.cancel_after_tiles:
            raise JobCancelled("cancelled for test")
        self.tiles_seen += 1

    def progress(self, fraction: float, message: str = "") -> None:
        self.progress_messages.append((fraction, message))

    def log(self, level: str, message: str) -> None:
        self.logs.append((level, message))

    def add_artifact(self, name: str) -> None:
        self.artifacts.append(name)


def make_raster(
    path: Path,
    *,
    width: int = 8,
    height: int = 8,
    nodata: float | None = 0.0,
    scale: float | None = None,
    dtype: str = "float32",
    base_value: float = 0.2,
    hole: tuple[int, int, int, int] | None = None,
) -> Path:
    count = len(BANDS)
    transform = from_origin(500000.0, 3600000.0, 10.0, 10.0)
    profile = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": count,
        "dtype": dtype,
        "crs": "EPSG:32639",
        "transform": transform,
        "nodata": nodata,
    }
    if dtype == "uint16":
        data = np.full((count, height, width), int(base_value / (scale or 1.0)), "uint16")
    else:
        data = np.full((count, height, width), base_value, "float32")
    if nodata is not None:
        data[:, 0, :] = nodata  # first row is nodata
    if hole:
        col, row, w, h = hole
        data[:, row : row + h, col : col + w] = nodata if nodata is not None else -9999.0
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data)
        if scale is not None:
            dst.scales = (scale,) * count
            dst.offsets = (0.0,) * count
    return path


def _payload(raster_path: Path, **overrides) -> dict:
    payload = {
        "raster_path": str(raster_path),
        "srf_id": "sentinel2-gaussian-exploratory",
        "allow_exploratory": True,
        "bands": {band: index + 1 for index, band in enumerate(BANDS)},
        "settings": {
            "cab": {"value": 40.0, "mode": "free"},
            "lai": {"value": 3.0, "mode": "free"},
        },
        "optimizer": {"algorithm": "lut", "lut_samples": 8, "seed": 1},
        "tile_size": 4,
        "outputs": ["cab", "lai"],
    }
    payload.update(overrides)
    return payload


def _lookup(srf_id: str):
    return SRF


def test_inspect_reports_spatial_and_band_metadata(tmp_path) -> None:
    path = make_raster(tmp_path / "scene.tif", scale=1e-4, dtype="uint16")
    meta = inspect_raster(path)
    assert meta["crs"] == "EPSG:32639"
    assert meta["transform"][:6] == [10.0, 0.0, 500000.0, 0.0, -10.0, 3600000.0]
    assert meta["nodata"] == 0
    assert meta["scales"][0] == pytest.approx(1e-4)
    assert meta["count"] == len(BANDS)
    assert meta["width"] == 8 and meta["height"] == 8
    assert meta["warnings"] == []


def test_inspect_missing_file_raises(tmp_path) -> None:
    with pytest.raises(ValidationError, match="not found"):
        inspect_raster(tmp_path / "absent.tif")


def test_band_mapping_rejects_ambiguous_and_unknown() -> None:
    with pytest.raises(ValidationError, match="مبهم"):
        validate_band_mapping(
            {"B02": 1, "B04": 1}, available_bands=SRF.bands, band_count=4
        )
    with pytest.raises(ValidationError, match="وجود ندارد"):
        validate_band_mapping({"B99": 1}, available_bands=SRF.bands, band_count=4)
    with pytest.raises(ValidationError, match="خارج از بازه"):
        validate_band_mapping({"B04": 9}, available_bands=SRF.bands, band_count=4)
    order = validate_band_mapping(
        {"B04": 2, "B02": 1}, available_bands=SRF.bands, band_count=4
    )
    assert order == [1, 2]  # raster indices in SRF band order (B02 before B04)


def test_iter_windows_covers_grid_with_bounded_tiles() -> None:
    windows = list(iter_windows(10, 7, 4))
    assert window_count(10, 7, 4) == len(windows) == 6
    covered = np.zeros((7, 10), dtype=int)
    for row, col, nrows, ncols in windows:
        assert nrows <= 4 and ncols <= 4
        covered[row : row + nrows, col : col + ncols] += 1
    assert np.all(covered == 1)
    with pytest.raises(ValidationError):
        list(iter_windows(10, 10, 0))


def test_mask_composition_nodata_qa_and_roi(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "m.tif")
    qa_path = tmp_path / "qa.tif"
    qa = np.zeros((8, 8), "uint8")
    qa[2:4, :] = 5  # cloud row
    with rasterio.open(
        qa_path, "w", driver="GTiff", width=8, height=8, count=1, dtype="uint8",
        crs="EPSG:32639", transform=from_origin(500000.0, 3600000.0, 10.0, 10.0),
    ) as dst:
        dst.write(qa, 1)

    config = MaskConfig(use_nodata=True, qa_path=str(qa_path), qa_exclude=[5],
                        roi=[0, 0, 8, 4])
    with rasterio.open(raster_path) as source, MaskBuilder(
        source, config, srf_band_order=BANDS
    ) as builder:
        window = (0, 0, 8, 8)  # row_off, col_off, nrows, ncols
        raw = [
            source.read(i + 1).astype(np.float64) for i in range(len(BANDS))
        ]
        scaled = [band * source.scales[i] for i, band in enumerate(raw)]
        valid = builder.valid_mask(window, raw, scaled)
    assert not valid[0, :].any()      # nodata row
    assert not valid[2:4, :].any()    # QA-excluded rows
    assert not valid[4:, :].any()     # outside ROI (rows 4..7)
    assert valid[1, :].all()          # valid row inside ROI


def test_tiled_processing_writes_georeferenced_outputs(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    ctx = FakeCtx()
    outcome = process_raster(
        _payload(raster_path),
        model=FakeModel(),
        srf_lookup=_lookup,
        run_id="rst-basic",
        ctx=ctx,
        output_dir=tmp_path / "out",
    )
    assert outcome["counts"]["processed"] > 0
    assert outcome["counts"]["masked"] == 8  # first row is nodata
    assert outcome["counts"]["failed"] == 0

    with rasterio.open(tmp_path / "out" / "cab.tif") as dst:
        source_meta = inspect_raster(raster_path)
        assert dst.crs.to_string() == source_meta["crs"]
        assert list(dst.transform)[:6] == source_meta["transform"]
        assert dst.width == 8 and dst.height == 8
        assert dst.nodata == pytest.approx(-9999.0)
        cab = dst.read(1)
    assert np.all(cab[0, :] == -9999.0)  # masked row keeps nodata
    valid = cab[1:, :]
    assert np.all(np.isfinite(valid[valid != -9999.0]))
    assert np.all((valid[valid != -9999.0] >= 0) & (valid[valid != -9999.0] <= 100))

    with rasterio.open(tmp_path / "out" / "status.tif") as status_ds:
        status = status_ds.read(1)
    assert np.all(status[0, :] == STATUS_MASKED)
    assert np.all(status[1:, :] == STATUS_OK)

    # progress + artifacts + manifest
    assert ctx.progress_messages and ctx.progress_messages[-1][0] == 1.0
    assert "raster_manifest.json" in ctx.artifacts
    manifest = (tmp_path / "out" / "raster_manifest.json")
    assert manifest.is_file()


def test_tile_size_does_not_change_results(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    process_raster(
        _payload(raster_path, tile_size=2),
        model=FakeModel(), srf_lookup=_lookup, run_id="rst-t2",
        output_dir=tmp_path / "out2",
    )
    process_raster(
        _payload(raster_path, tile_size=64),
        model=FakeModel(), srf_lookup=_lookup, run_id="rst-t64",
        output_dir=tmp_path / "out64",
    )
    for name in ("cab.tif", "lai.tif", "rmse.tif", "status.tif"):
        with rasterio.open(tmp_path / "out2" / name) as a, rasterio.open(
            tmp_path / "out64" / name
        ) as b:
            np.testing.assert_array_equal(a.read(1), b.read(1))


def test_scale_offset_applied_and_unscaled_values_fail_visibly(tmp_path) -> None:
    path = make_raster(tmp_path / "scaled.tif", dtype="uint16", scale=1e-4, base_value=0.2)
    outcome = process_raster(
        _payload(path, tile_size=16),
        model=FakeModel(), srf_lookup=_lookup, run_id="rst-scale",
        output_dir=tmp_path / "out-scale",
    )
    assert outcome["counts"]["processed"] > 0
    assert outcome["counts"]["failed"] == 0

    # Same values without the declared scale exceed [0, 1] and must fail loudly.
    raw_path = make_raster(tmp_path / "raw.tif", dtype="uint16", scale=None, base_value=0.2)
    # overwrite with raw counts (no scale metadata)
    with rasterio.open(raw_path, "r+") as dst:
        dst.write(np.full((len(BANDS), 8, 8), 2000, "uint16"))
    outcome_raw = process_raster(
        _payload(raw_path, tile_size=16),
        model=FakeModel(), srf_lookup=_lookup, run_id="rst-raw",
        output_dir=tmp_path / "out-raw",
    )
    assert outcome_raw["counts"]["failed"] > 0
    assert outcome_raw["counts"]["processed"] == 0


def test_preview_stride_skips_pixels_explicitly(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    outcome = process_raster(
        _payload(raster_path, tile_size=8, preview={"max_pixels": 4}),
        model=FakeModel(), srf_lookup=_lookup, run_id="rst-preview",
        output_dir=tmp_path / "out-preview",
    )
    assert outcome["stride"] > 1
    assert outcome["counts"]["skipped"] > 0
    with rasterio.open(tmp_path / "out-preview" / "status.tif") as ds:
        status = ds.read(1)
    assert STATUS_SKIPPED in status
    assert outcome["counts"]["processed"] <= 9


def test_cancellation_preserves_completed_artifacts(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    ctx = FakeCtx(cancel_after_tiles=1)
    with pytest.raises(JobCancelled):
        process_raster(
            _payload(raster_path, tile_size=4),
            model=FakeModel(), srf_lookup=_lookup, run_id="rst-cancel",
            ctx=ctx, output_dir=tmp_path / "out-cancel",
        )
    # output files exist and are readable (first tile completed)
    for name in ("cab.tif", "lai.tif", "status.tif", "rmse.tif"):
        assert (tmp_path / "out-cancel" / name).is_file()
    with rasterio.open(tmp_path / "out-cancel" / "status.tif") as ds:
        status = ds.read(1)
    assert np.any(status == STATUS_OK)
    assert np.any(status == -1)  # untouched tiles remain unset, not fabricated


def test_unknown_output_parameter_rejected(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    with pytest.raises(ValidationError, match="ناشناخته"):
        process_raster(
            _payload(raster_path, outputs=["not_a_param"]),
            model=FakeModel(), srf_lookup=_lookup, run_id="rst-bad",
            output_dir=tmp_path / "out-bad",
        )


def test_missing_band_mapping_rejected(tmp_path) -> None:
    raster_path = make_raster(tmp_path / "scene.tif")
    with pytest.raises(ValidationError, match="نگاشت"):
        process_raster(
            _payload(raster_path, bands={}),
            model=FakeModel(), srf_lookup=_lookup, run_id="rst-nomap",
            output_dir=tmp_path / "out-nomap",
        )
