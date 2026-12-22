"""Focused unit and API tests for BioSpectra Studio backend bug fixes and new endpoints."""

from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from biospectra.api.app import app
from biospectra.api.deps import CATALOG, CONFIG, STORE
from biospectra.core.errors import ConflictError, JobCancelled
from biospectra.execution.jobs import JobManager, JobState
from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.observation.indices import compute_spectral_indices, normalize_band_key
from biospectra.observation.srf import discover_sentinel2_srf_v5
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting
from biospectra.satellite.process import (
    STATUS_CODES,
    STATUS_FAILED,
    STATUS_MASKED,
    STATUS_NODATA,
    STATUS_OK,
    STATUS_SKIPPED,
    process_raster,
)
from biospectra.storage.runs import RunStore
from biospectra.temporal import (
    CanopyWaterProcess,
    ekf_rts_smoother,
    observe_canopy_state,
)
from biospectra.temporal.kalman_batch import batch_ekf_rts_smoother

client = TestClient(app)
MODEL = ProsailForwardModel()


@pytest.fixture(autouse=True)
def _isolate_data_dir():
    before_runs = {item["run_id"] for item in STORE.list()}
    before_uploads = {p for p in CONFIG.uploads_dir.glob("*")} if CONFIG.uploads_dir.exists() else set()
    yield
    for item in STORE.list():
        if item["run_id"] not in before_runs:
            (CONFIG.runs_dir / f"{item['run_id']}.json").unlink(missing_ok=True)
            shutil.rmtree(CONFIG.runs_dir / item["run_id"], ignore_errors=True)
    if CONFIG.uploads_dir.exists():
        for path in CONFIG.uploads_dir.glob("*"):
            if path not in before_uploads:
                path.unlink(missing_ok=True)


def _free_settings(**overrides):
    settings = {}
    for definition in REGISTRY.list():
        mode = "free" if definition.id in ("cab", "lai") else "fixed"
        settings[definition.id] = {"value": definition.default, "mode": mode}
    settings.update(overrides)
    return settings


def _make_problem():
    settings = {
        definition.id: ParameterSetting(
            value=definition.default,
            mode=ParameterMode.FREE if definition.id in ("cab", "lai") else ParameterMode.FIXED,
        )
        for definition in REGISTRY.list()
    }
    truth = REGISTRY.settings_from_values(settings, {"cab": 52.0, "lai": 4.0})
    obs, _ = synthetic_observation(truth, MODEL, kind="spectrum", noise_sigma=0.002, seed=5)
    return RetrievalProblem(observation=obs, settings=settings, model=MODEL)


def _make_raster(path: Path, *, width: int = 8, height: int = 8, nodata: float = 0.0, value: float = 0.2) -> Path:
    data = np.full((4, height, width), value, dtype="float32")
    if nodata == 0.0:
        data[:, 0, :] = 0.0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=4,
        dtype="float32",
        crs="EPSG:32639",
        transform=from_origin(500000.0, 3600000.0, 10.0, 10.0),
        nodata=nodata,
    ) as dst:
        dst.write(data)
    return path


# --- 1. kalman_batch fix & equivalence -------------------------------------


def test_batch_ekf_rts_matches_single_pixel_smoother() -> None:
    process = CanopyWaterProcess()
    t_steps = 10
    base_forcing = np.tile([9.0, 1.0, 3.2], (t_steps, 1))
    x0 = np.array([1.2, 0.019, 0.7])
    truth = process.simulate(x0, base_forcing)
    obs0 = truth[1:, :2].copy()
    obs0[3, :] = np.nan  # full gap
    obs0[6, 1] = np.nan  # partial channel gap

    p0 = np.diag([0.1, 1e-4, 0.05])
    q = np.diag([0.002, 1e-6, 0.002])
    r = np.diag([0.02**2, 0.002**2])

    ref = ekf_rts_smoother(
        obs0,
        base_forcing,
        x0,
        p0,
        q,
        r,
        lambda s, u: process.step(s, u),
        observe_canopy_state,
    )

    obs1 = truth[1:, :2].copy()
    obs1[2, 0] = np.nan
    obs_batch = np.stack([obs0, obs1], axis=1)  # (T, 2, 2)
    u_batch = np.stack([base_forcing, base_forcing], axis=1)
    x0_batch = np.stack([x0, x0], axis=0)

    batched = batch_ekf_rts_smoother(obs_batch, u_batch, x0_batch, p0, q, r)
    assert batched.smoothed_state.shape == (t_steps + 1, 2, 3)
    np.testing.assert_allclose(batched.smoothed_state[:, 0, :], ref.smoothed_state, atol=1e-5)
    np.testing.assert_allclose(batched.observed[:, 0, :], ref.observed)
    assert np.all(np.isfinite(batched.smoothed_covariance))


# --- 2. CORS methods -------------------------------------------------------


def test_cors_allows_patch_and_delete() -> None:
    response = client.options(
        "/api/v1/runs/some-id",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "DELETE",
        },
    )
    assert response.status_code == 200
    allow_methods = response.headers.get("access-control-allow-methods", "")
    assert "DELETE" in allow_methods
    assert "PATCH" in allow_methods


# --- 3. Convergence history ------------------------------------------------


@pytest.mark.parametrize("algorithm", ["hybrid", "lut", "local", "de", "anneal"])
def test_convergence_history_bounded_and_structured(algorithm: str) -> None:
    problem = _make_problem()
    cfg = OptimizerConfig(
        algorithm=algorithm,
        seed=3,
        lut_samples=25,
        top_k=1,
        max_nfev=40,
        de_maxiter=4,
        de_popsize=4,
        anneal_maxiter=8,
    )
    result = invert(problem, cfg, compute_diagnostics=False)
    history = result.convergence["history"]
    assert isinstance(history, list) and len(history) >= 1
    assert len(history) <= 300
    required_keys = {"eval", "objective", "spectral", "prior", "stage", "best"}
    bests = []
    evals = []
    for point in history:
        assert required_keys <= set(point)
        assert np.isfinite(point["objective"])
        assert np.isfinite(point["best"])
        bests.append(point["best"])
        evals.append(point["eval"])
    assert evals == sorted(evals)
    # Running best must be non-increasing.
    assert all(bests[i] <= bests[i - 1] + 1e-12 for i in range(1, len(bests)))


# --- 4. Jobs condition-wakeup SSE + memory cap -----------------------------


def test_job_manager_sse_events_and_finished_job_cap(tmp_path) -> None:
    store = RunStore(tmp_path / "runs")
    manager = JobManager(store, max_finished_jobs=3)

    release = threading.Event()
    started = threading.Event()

    def slow_job(ctx):
        started.set()
        ctx.progress(0.4, "working")
        release.wait(2.0)
        return {"ok": True}

    manager.submit("test", slow_job, run_id="sse-1")
    assert started.wait(2.0)

    received: list[tuple[str, dict | None]] = []

    def consumer():
        for evt, payload in manager.subscribe_events("sse-1", heartbeat_seconds=0.05):
            received.append((evt, payload))

    t = threading.Thread(target=consumer)
    t.start()
    time.sleep(0.15)  # allow at least one keepalive
    release.set()
    t.join(timeout=5.0)

    events = [evt for evt, _ in received]
    assert "keepalive" in events
    assert events[-1] == "done"
    assert received[-1][1] is not None and received[-1][1]["state"] == JobState.SUCCEEDED.value

    # Cap finished jobs in memory (keep last 3).
    for i in range(6):
        jid = f"cap-{i}"
        manager.submit("test", lambda ctx: {"i": i}, run_id=jid)
        manager.wait(jid, timeout=5.0)
    assert len(manager._jobs) <= 3
    # Evicted jobs are still readable from RunStore.
    assert manager.get("cap-0")["state"] == JobState.SUCCEEDED.value


def test_jobs_sse_endpoint_emits_named_events() -> None:
    res = client.post(
        "/api/v1/inversions",
        json={
            "observation": {"kind": "spectrum", "wavelength_nm": [500.0, 700.0], "reflectance": [0.1, 0.25]},
            "settings": _free_settings(),
            "optimizer": {"algorithm": "lut", "lut_samples": 6},
            "wait": False,
        },
    )
    job_id = res.json()["run_id"]
    sse = client.get(f"/api/v1/jobs/{job_id}/events")
    assert sse.status_code == 200
    assert "event: done" in sse.text
    final_line = sse.text.strip().split("\n")[-1]
    assert final_line.startswith("data: ")
    assert json.loads(final_line.removeprefix("data: "))["state"] == "succeeded"


# --- 5. Run lifecycle & compare + export MIME types ------------------------


def test_run_patch_compare_delete_and_mime_types() -> None:
    r1 = client.post(
        "/api/v1/inversions",
        json={
            "observation": {"kind": "spectrum", "wavelength_nm": [500.0, 700.0], "reflectance": [0.1, 0.2]},
            "settings": _free_settings(),
            "optimizer": {"algorithm": "lut", "lut_samples": 6, "seed": 1},
            "wait": True,
            "title": "first",
        },
    ).json()
    r2 = client.post(
        "/api/v1/inversions",
        json={
            "observation": {"kind": "spectrum", "wavelength_nm": [500.0, 700.0], "reflectance": [0.12, 0.22]},
            "settings": _free_settings(),
            "optimizer": {"algorithm": "lut", "lut_samples": 6, "seed": 2},
            "wait": True,
            "title": "second",
        },
    ).json()
    id1, id2 = r1["run_id"], r2["run_id"]

    # PATCH metadata
    patched = client.patch(
        f"/api/v1/runs/{id1}",
        json={"title": "updated-title", "notes": "check note", "tags": ["s2", "demo"]},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["title"] == "updated-title"
    assert body["notes"] == "check note"
    assert body["tags"] == ["s2", "demo"]

    # Compare 2 runs
    cmp_res = client.post("/api/v1/runs/compare", json={"run_ids": [id1, id2]})
    assert cmp_res.status_code == 200
    cmp_body = cmp_res.json()
    assert len(cmp_body["runs"]) == 2
    assert "rmse" in cmp_body["metric_keys"]
    assert "cab" in cmp_body["parameter_keys"]

    # Compare validation: requires 2..4 runs
    assert client.post("/api/v1/runs/compare", json={"run_ids": [id1]}).status_code == 422

    # Export MIME types for .png, .svg, .npz
    STORE.write_artifact_bytes(id1, "plot.png", b"\x89PNG\r\n\x1a\n")
    STORE.write_artifact_text(id1, "plot.svg", "<svg></svg>")
    STORE.write_artifact_bytes(id1, "array.npz", b"PK\x03\x04")
    assert client.get(f"/api/v1/runs/{id1}/exports/plot.png").headers["content-type"].startswith("image/png")
    assert client.get(f"/api/v1/runs/{id1}/exports/plot.svg").headers["content-type"].startswith("image/svg+xml")
    assert client.get(f"/api/v1/runs/{id1}/exports/array.npz").headers["content-type"].startswith("application/octet-stream")

    # DELETE run removes record and returns 404 thereafter
    deleted = client.delete(f"/api/v1/runs/{id1}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "run_id": id1}
    assert client.delete(f"/api/v1/runs/{id1}").status_code == 404
    assert client.get(f"/api/v1/runs/{id1}").status_code == 404


# --- 6. SRF v5 catalog, detail & forward band convolution ------------------


def test_srf_v5_discovery_graceful_noop_and_detail() -> None:
    # Graceful no-op for absent folder
    assert discover_sentinel2_srf_v5(Path("/nonexistent/biospectra/srf")) == []

    health = client.get("/api/v1/health").json()
    assert health["srf_count"] >= 1

    catalog_sets = client.get("/api/v1/srf").json()["sets"]
    ids = {item["id"] for item in catalog_sets}
    assert "sentinel2-gaussian-exploratory" in ids
    exp_detail = client.get("/api/v1/srf/sentinel2-gaussian-exploratory").json()
    assert exp_detail["authority"] == "exploratory"
    assert len(exp_detail["bands"]) == 12
    assert all(b["fwhm_nm"] > 0 and b["centroid_nm"] > 0 and b["peak_nm"] > 0 for b in exp_detail["bands"])

    if "sentinel2a-srf-v5" in ids:
        v5 = client.get("/api/v1/srf/sentinel2a-srf-v5").json()
        assert v5["authority"] == "authoritative"
        assert v5["provenance"]["checksum_verified"] is True
        assert "COPE-GSEG-EOPG-TN-15-0007" in v5["provenance"]["document"]
        assert len(v5["bands"]) == 10
        assert [b["name"] for b in v5["bands"]] == [
            "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"
        ]

    # Unknown SRF returns 404
    assert client.get("/api/v1/srf/does-not-exist").status_code == 404


def test_forward_with_optional_srf_id() -> None:
    exp = client.post(
        "/api/v1/forward",
        json={"settings": {}, "srf_id": "sentinel2-gaussian-exploratory"},
    )
    assert exp.status_code == 200
    body = exp.json()
    assert body["srf_id"] == "sentinel2-gaussian-exploratory"
    assert body["srf_authority"] == "exploratory"
    assert any("اکتشافی" in w for w in body["warnings"])
    assert "B04" in body["bands"] and 0.0 <= body["bands"]["B04"] <= 1.0
    assert len(body["wavelength_nm"]) == 2101

    if any(s["id"] == "sentinel2a-srf-v5" for s in CATALOG.list()):
        auth = client.post("/api/v1/forward", json={"settings": {}, "srf_id": "sentinel2a-srf-v5"})
        assert auth.status_code == 200
        abody = auth.json()
        assert abody["srf_authority"] == "authoritative"
        assert abody["warnings"] == []
        assert "B4" in abody["bands"]


# --- 7. Spectral indices & CSV parsing -------------------------------------


def test_spectral_indices_normalizes_b04_vs_b4_and_warns_missing() -> None:
    assert normalize_band_key("B04") == "B4"
    assert normalize_band_key("b08") == "B8"
    assert normalize_band_key("B8A") == "B8A"

    padded = {"B04": 0.06, "B05": 0.12, "B08": 0.42, "B8A": 0.44, "B11": 0.22, "B12": 0.11}
    unpadded = {"B4": 0.06, "B5": 0.12, "B8": 0.42, "B8A": 0.44, "B11": 0.22, "B12": 0.11}

    r_pad = client.post("/api/v1/spectra/indices", json={"bands": padded}).json()
    r_unpad = client.post("/api/v1/spectra/indices", json={"bands": unpadded}).json()
    m_pad = {i["id"]: i["value"] for i in r_pad["indices"]}
    m_unpad = {i["id"]: i["value"] for i in r_unpad["indices"]}
    assert m_pad == pytest.approx(m_unpad)
    assert set(m_pad) == {"ndvi", "ndwi", "ndii", "msi", "ndre", "gvmi"}
    assert m_pad["ndvi"] == pytest.approx((0.42 - 0.06) / (0.42 + 0.06))

    # Missing band warning
    partial, warns = compute_spectral_indices({"B4": 0.1, "B8": 0.4})
    by_id = {i["id"]: i for i in partial}
    assert by_id["ndvi"]["value"] is not None
    assert by_id["ndwi"]["value"] is None
    assert warns

    # Spectrum without SRF warns about nominal point sampling
    wl = np.arange(400.0, 2401.0, 5.0).tolist()
    refl = np.full(len(wl), 0.25).tolist()
    spec_res = client.post(
        "/api/v1/spectra/indices",
        json={"wavelengths_nm": wl, "reflectance": refl},
    ).json()
    assert any("SRF" in w for w in spec_res["warnings"])


def test_parse_csv_json_and_multipart_and_validation() -> None:
    good_csv = "wavelength_nm,reflectance\n400,0.05\n700,0.20\n1600,0.18\n2400,0.09\n"
    res = client.post("/api/v1/spectra/parse-csv", json={"csv_text": good_csv})
    assert res.status_code == 200
    body = res.json()
    assert body["row_count"] == 4
    assert body["observation"]["kind"] == "spectrum"
    assert body["observation"]["wavelength_nm"] == [400.0, 700.0, 1600.0, 2400.0]

    # Multipart upload
    mp = client.post(
        "/api/v1/spectra/parse-csv",
        files={"file": ("leaf.csv", good_csv.encode("utf-8"), "text/csv")},
    )
    assert mp.status_code == 200
    assert mp.json()["row_count"] == 4

    # Non-monotonic wavelengths rejected
    bad_order = "wavelength_nm,reflectance\n500,0.1\n450,0.2\n"
    assert client.post("/api/v1/spectra/parse-csv", json={"csv_text": bad_order}).status_code == 422

    # Reflectance outside [0, 1] rejected
    bad_refl = "wavelength_nm,reflectance\n500,0.1\n600,1.5\n"
    assert client.post("/api/v1/spectra/parse-csv", json={"csv_text": bad_refl}).status_code == 422


# --- 8. Satellite status legend, preview, ROI & multi-tile failure logs ----


def test_status_legend_matches_process_codes() -> None:
    res = client.get("/api/v1/satellite/status-legend")
    assert res.status_code == 200
    body = res.json()
    assert {int(k): v for k, v in body["codes"].items()} == STATUS_CODES
    codes_in_legend = {item["code"] for item in body["legend"]}
    assert codes_in_legend == {STATUS_NODATA, STATUS_MASKED, STATUS_OK, STATUS_FAILED, STATUS_SKIPPED}
    assert all("label" in item and "color" in item for item in body["legend"])


def test_raster_preview_and_roi_processing(tmp_path) -> None:
    CONFIG.ensure_directories()
    raster_path = _make_raster(CONFIG.uploads_dir / f"prev-{uuid.uuid4().hex[:6]}.tif", width=10, height=8)

    # Preview uploaded raster with bbox
    prev = client.post(
        "/api/v1/raster/preview",
        json={
            "raster_id": raster_path.name,
            "band": 1,
            "max_size": 5,
            "bbox": {"col_min": 0, "row_min": 0, "col_max": 10, "row_max": 8},
        },
    )
    assert prev.status_code == 200
    pb = prev.json()
    assert pb["full_width"] == 10 and pb["full_height"] == 8
    assert max(pb["width"], pb["height"]) <= 5
    assert "histogram" in pb and "edges" in pb["histogram"] and "counts" in pb["histogram"]
    assert pb["p2"] == pytest.approx(0.2)

    # Process with explicit ROI bbox preserving full grid CRS/transform/nodata
    proc = client.post(
        "/api/v1/raster/process",
        json={
            "raster_path": str(raster_path),
            "srf_id": "sentinel2-gaussian-exploratory",
            "allow_exploratory": True,
            "bands": {"B02": 1, "B04": 2, "B08": 3, "B11": 4},
            "settings": _free_settings(),
            "optimizer": {"algorithm": "lut", "lut_samples": 4, "seed": 1},
            "roi": {"col_min": 2, "row_min": 2, "col_max": 5, "row_max": 4},
            "tile_size": 4,
            "outputs": ["cab"],
            "wait": True,
        },
    )
    assert proc.status_code == 200
    rec = proc.json()
    assert rec["result"]["counts"]["processed"] == 6  # 3x2 ROI inside valid area

    # Preview status.tif output includes status_legend
    st_prev = client.post(
        "/api/v1/raster/preview",
        json={"run_id": rec["run_id"], "export_name": "status.tif", "max_size": 64},
    )
    assert st_prev.status_code == 200
    assert st_prev.json()["band_label"] == "status"
    assert "status_legend" in st_prev.json()


def test_pixel_failures_logged_across_all_tiles(tmp_path) -> None:
    raster_path = _make_raster(tmp_path / "fail_all_tiles.tif", width=8, height=8, nodata=-999.0, value=5.0)

    class FakeCtx:
        def __init__(self):
            self.logs: list[tuple[str, str]] = []
        def check_cancelled(self):
            pass
        def progress(self, fraction: float, message: str = ""):
            pass
        def log(self, level: str, message: str):
            self.logs.append((level, message))
        def add_artifact(self, name: str):
            pass

    ctx = FakeCtx()
    outcome = process_raster(
        {
            "raster_path": str(raster_path),
            "srf_id": "sentinel2-gaussian-exploratory",
            "allow_exploratory": True,
            "bands": {"B02": 1, "B04": 2, "B08": 3, "B11": 4},
            "settings": {"cab": {"value": 40.0, "mode": "free"}},
            "optimizer": {"algorithm": "lut", "lut_samples": 4, "seed": 1},
            "tile_size": 4,
            "outputs": ["cab"],
        },
        model=MODEL,
        srf_lookup=lambda sid: CATALOG.get(sid),
        run_id="rst-fail-tiles",
        ctx=ctx,
        output_dir=tmp_path / "out",
    )
    assert outcome["counts"]["failed"] == 64
    failure_logs = [msg for lvl, msg in ctx.logs if lvl == "warning" and "خطای پیکسل" in msg]
    # Tile 1 only has 16 pixels; logging past tile 1 proves failures on tile 2 were also logged (cap 20).
    assert len(failure_logs) == 20
    assert any("(0,4)" in msg for msg in failure_logs)


# --- 9. Temporal EKF-RTS synthetic demo ------------------------------------


def test_temporal_demo_returns_honest_synthetic_labels() -> None:
    res = client.post(
        "/api/v1/temporal/demo",
        json={"days": 60, "seed": 7, "obs_interval_days": 5, "noise_std": 0.03, "irrigation_day": 25, "irrigation_mm": 50.0},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["evidence_level"] == "synthetic_demo"
    assert "excludes stem and sheath water" in body["target_note"]
    assert any("گوسی" in c for c in body["caveats"])
    assert len(body["dates_day"]) == 61
    assert len(body["truth_cwc"]) == 61
    assert len(body["smoothed_cwc"]) == 61
    assert len(body["smoothed_std"]) == 61
    assert body["irrigation_days"] == [25]
    assert np.all(np.isfinite(body["smoothed_cwc"]))
    assert np.all(np.asarray(body["smoothed_std"]) >= 0)
    assert body["metrics"]["rmse_smoothed"] >= 0

    # Deterministic for fixed seed
    res2 = client.post(
        "/api/v1/temporal/demo",
        json={"days": 60, "seed": 7, "obs_interval_days": 5, "noise_std": 0.03, "irrigation_day": 25, "irrigation_mm": 50.0},
    )
    assert res2.json()["smoothed_cwc"] == body["smoothed_cwc"]
