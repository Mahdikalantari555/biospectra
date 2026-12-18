"""API contract tests: forward, inversion, diagnostics, uncertainty, jobs,
exports, SRF management and raster endpoints."""

import json
import shutil
import time
import uuid

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from biospectra.api.app import app
from biospectra.api.deps import CATALOG, CONFIG, STORE

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolate_data_dir():
    """Remove runs and SRF imports created by a test afterwards."""
    before_runs = {item["run_id"] for item in STORE.list()}
    before_srf = {item["id"] for item in CATALOG.list()}
    yield
    for item in STORE.list():
        if item["run_id"] not in before_runs:
            (CONFIG.runs_dir / f"{item['run_id']}.json").unlink(missing_ok=True)
            shutil.rmtree(CONFIG.runs_dir / item["run_id"], ignore_errors=True)
    for srf_id in list(CATALOG._sets):
        if srf_id not in before_srf:
            del CATALOG._sets[srf_id]
            (CONFIG.srf_dir / f"{srf_id}.csv").unlink(missing_ok=True)
            (CONFIG.srf_dir / f"{srf_id}.json").unlink(missing_ok=True)


def _wait_job(job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        record = client.get(f"/api/v1/jobs/{job_id}").json()
        if record["state"] in ("succeeded", "failed", "cancelled"):
            return record
        time.sleep(0.1)
    raise AssertionError("job did not finish in time")


def _free_settings(**overrides):
    settings = {}
    from biospectra.parameters.registry import REGISTRY

    for definition in REGISTRY.list():
        mode = "free" if definition.id in ("cab", "lai") else "fixed"
        settings[definition.id] = {"value": definition.default, "mode": mode}
    settings.update(overrides)
    return settings


# --- core ------------------------------------------------------------------


def test_health_reports_dependencies() -> None:
    payload = client.get("/api/v1/health").json()
    assert payload["status"] == "ok"
    assert payload["model_id"] == "prospect-d-4sail"
    assert payload["model_available"] is True  # prosail pinned in test env
    assert payload["dependencies"]["rasterio"]
    assert payload["registry_version"]


def test_parameters_registry_shape() -> None:
    payload = client.get("/api/v1/parameters").json()
    assert len(payload["parameters"]) == 15
    assert payload["model_id"] == "prospect-d-4sail"
    cab = next(item for item in payload["parameters"] if item["id"] == "cab")
    assert cab["unit"] == "µg cm⁻²"
    assert cab["label_fa"]


def test_forward_produces_physical_spectrum() -> None:
    response = client.post("/api/v1/forward", json={"settings": {}})
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["wavelength_nm"]) == 2101
    assert payload["wavelength_nm"][0] == 400
    assert payload["wavelength_nm"][-1] == 2500
    reflectance = np.asarray(payload["reflectance"])
    assert np.all(np.isfinite(reflectance))
    assert np.all((reflectance >= 0) & (reflectance <= 1))


def test_forward_structured_validation_error() -> None:
    response = client.post(
        "/api/v1/forward", json={"settings": {"cw": {"value": 99.0, "mode": "fixed"}}}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "validation_error"
    assert "cw" in body["message"]
    assert body["detail"]  # backward-compatible alias


def test_forward_unknown_parameter_rejected() -> None:
    response = client.post(
        "/api/v1/forward", json={"settings": {"nope": {"value": 1.0}}}
    )
    assert response.status_code == 422
    assert "Unknown parameters" in response.json()["message"]


# --- SRF -------------------------------------------------------------------


def test_srf_catalog_exposes_authority() -> None:
    payload = client.get("/api/v1/srf").json()
    entry = next(item for item in payload["sets"] if item["id"].startswith("sentinel2"))
    assert entry["authority"] == "exploratory"
    assert entry["n_bands"] >= 10
    assert entry["curve_hashes"]


def test_srf_import_from_allowed_path(tmp_path) -> None:
    csv_path = CONFIG.uploads_dir / f"official-{uuid.uuid4().hex[:6]}.csv"
    csv_path.write_text(
        "band,wavelength_nm,response\nB04,600,0\nB04,650,1\nB04,700,0\n",
        encoding="utf-8",
    )
    try:
        response = client.post(
            "/api/v1/srf/import",
            json={
                "srf_id": f"unit-test-{uuid.uuid4().hex[:6]}",
                "path": str(csv_path),
                "source": "unit-test",
                "version": "v1",
                "authority": "authoritative",
            },
        )
        assert response.status_code == 200
        assert response.json()["srf"]["authority"] == "authoritative"
    finally:
        csv_path.unlink(missing_ok=True)


def test_srf_import_rejects_outside_paths() -> None:
    response = client.post(
        "/api/v1/srf/import",
        json={
            "srf_id": "evil",
            "path": "/etc/hosts",
            "source": "x",
            "version": "1",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"] == "path_not_allowed"


# --- synthetic + inversion -------------------------------------------------


def test_synthetic_and_inversion_roundtrip() -> None:
    synthetic = client.post(
        "/api/v1/synthetic",
        json={
            "settings": _free_settings(cab={"value": 55.0, "mode": "free"},
                                       lai={"value": 4.5, "mode": "free"}),
            "kind": "spectrum",
            "noise_sigma": 0.002,
            "seed": 7,
        },
    ).json()
    assert len(synthetic["values"]) == 2101
    assert synthetic["meta"]["synthetic"] is True

    response = client.post(
        "/api/v1/inversions",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
            },
            "settings": _free_settings(),
            "optimizer": {"algorithm": "hybrid", "seed": 3, "lut_samples": 40,
                          "top_k": 1, "max_nfev": 120},
            "wait": True,
        },
    )
    assert response.status_code == 200
    record = response.json()
    assert record["state"] == "succeeded"
    result = record["result"]
    assert abs(result["estimates"]["cab"] - 55.0) < 3.0
    assert abs(result["estimates"]["lai"] - 4.5) < 0.4
    assert result["metrics"]["rmse"] < 0.01
    assert set(record["artifacts"]) >= {"parameters.csv", "manifest.json", "report.md"}

    # exports are listed and downloadable
    exports = client.get(f"/api/v1/runs/{record['run_id']}/exports").json()
    names = {item["name"] for item in exports["artifacts"]}
    assert "parameters.csv" in names
    csv_text = client.get(
        f"/api/v1/runs/{record['run_id']}/exports/parameters.csv"
    ).text
    assert "unit" in csv_text.splitlines()[0]
    manifest = json.loads(
        client.get(f"/api/v1/runs/{record['run_id']}/exports/manifest.json").text
    )
    assert manifest["provenance"]["model_version"]
    assert manifest["optimizer_settings"]["seed"] == 3


def test_inversion_band_observation_respects_srf_authority() -> None:
    body = {
        "observation": {"kind": "bands", "bands": {"B04": 0.1, "B08": 0.3}},
        "settings": _free_settings(),
        "srf_id": "sentinel2-gaussian-exploratory",
        "wait": True,
        "optimizer": {"algorithm": "lut", "lut_samples": 10},
    }
    blocked = client.post("/api/v1/inversions", json={**body, "allow_exploratory": False})
    assert blocked.status_code == 422
    assert blocked.json()["error"] == "srf_error"

    allowed = client.post("/api/v1/inversions", json={**body, "allow_exploratory": True})
    assert allowed.status_code == 200
    warnings = allowed.json()["result"]["warnings"]
    assert any("اکتشافی" in item for item in warnings)


def test_inversion_async_returns_job_and_completes() -> None:
    synthetic = client.post(
        "/api/v1/synthetic",
        json={"settings": _free_settings(), "kind": "spectrum", "noise_sigma": 0.0, "seed": 1},
    ).json()
    response = client.post(
        "/api/v1/inversions",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
            },
            "settings": _free_settings(),
            "optimizer": {"algorithm": "local", "max_nfev": 60},
            "wait": False,
        },
    )
    assert response.status_code == 200
    record = response.json()
    assert record["state"] in ("queued", "running")
    done = _wait_job(record["run_id"])
    assert done["state"] == "succeeded"
    assert done["result"]["estimates"]


# --- diagnostics + uncertainty ---------------------------------------------


def test_diagnostics_endpoint() -> None:
    synthetic = client.post(
        "/api/v1/synthetic",
        json={"settings": _free_settings(), "kind": "spectrum", "noise_sigma": 0.003, "seed": 4},
    ).json()
    response = client.post(
        "/api/v1/diagnostics",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
            },
            "settings": _free_settings(),
        },
    )
    assert response.status_code == 200
    diagnostics = response.json()["diagnostics"]
    assert diagnostics["n_free"] == 2
    assert diagnostics["rank"] in (1, 2)
    assert diagnostics["method"]["kind"] == "finite_difference"
    assert diagnostics["labels"]["identifiability"]


def test_uncertainty_endpoint_multistart_and_profile() -> None:
    synthetic = client.post(
        "/api/v1/synthetic",
        json={"settings": _free_settings(cab={"value": 52.0, "mode": "free"},
                                         lai={"value": 4.2, "mode": "free"}),
              "kind": "spectrum", "noise_sigma": 0.004, "seed": 6},
    ).json()
    observation = {
        "kind": "spectrum",
        "wavelength_nm": synthetic["wavelength_nm"],
        "reflectance": synthetic["values"],
    }
    response = client.post(
        "/api/v1/uncertainty",
        json={
            "observation": observation,
            "settings": _free_settings(),
            "analyses": ["multistart", "profile"],
            "multistart": {"n_starts": 4, "seed": 2},
            "profile": {"parameter_ids": ["cab"], "n_steps": 5, "threshold": 4.0},
            "optimizer": {"algorithm": "local", "max_nfev": 60},
            "wait": True,
        },
    )
    assert response.status_code == 200
    record = response.json()
    assert record["state"] == "succeeded"
    result = record["result"]
    assert result["multistart"]["n_starts"] == 4
    assert "cab" in result["profiles"]
    assert result["profiles"]["cab"]["interval"]
    assert "multistart.json" in record["artifacts"]


# --- experiments -----------------------------------------------------------


def test_experiment_job_and_manifest_reconstruction() -> None:
    response = client.post(
        "/api/v1/experiments",
        json={
            "settings": _free_settings(),
            "design": {"kind": "noise", "seed": 5, "noise_levels": [0.0, 0.004],
                       "repetitions": 1},
            "optimizer": {"algorithm": "hybrid", "lut_samples": 30, "top_k": 1,
                          "max_nfev": 60},
            "wait": False,
            "title": "unit experiment",
        },
    )
    assert response.status_code == 200
    record = response.json()
    done = _wait_job(record["run_id"], timeout=120)
    assert done["state"] == "succeeded"
    assert len(done["result"]["cases"]) == 2
    assert {"cases.csv", "summary.csv", "manifest.json"} <= set(done["artifacts"])

    # logs and progress are observable
    assert any("آزمایش" in entry["message"] for entry in done["logs"]) or done["message"]

    # manifest reconstruction check
    check = client.post(
        "/api/v1/experiments/reconstruct",
        json={"manifest": done["result"]["manifest"]},
    ).json()
    assert check["reconstructable"] is True
    assert check["config"]["n_cases"] == 2

    # CSV export is downloadable
    csv_text = client.get(f"/api/v1/runs/{run_id(done)}/exports/cases.csv").text
    assert "cab_truth" in csv_text.splitlines()[0]


def run_id(done: dict) -> str:
    return done["run_id"]


# --- jobs + runs -----------------------------------------------------------


def test_unknown_job_returns_structured_404() -> None:
    response = client.get("/api/v1/jobs/never-existed")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_cancel_endpoint_on_finished_job_is_idempotent() -> None:
    response = client.post(
        "/api/v1/experiments",
        json={
            "settings": _free_settings(),
            "design": {"kind": "noise", "seed": 1, "noise_levels": [0.0], "repetitions": 1},
            "optimizer": {"algorithm": "lut", "lut_samples": 10},
            "wait": False,
        },
    )
    record = _wait_job(response.json()["run_id"])
    cancel = client.post(f"/api/v1/jobs/{record['run_id']}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["state"] == "succeeded"  # already terminal: no state change


def test_jobs_sse_stream_reaches_terminal_state() -> None:
    response = client.post(
        "/api/v1/experiments",
        json={
            "settings": _free_settings(),
            "design": {"kind": "noise", "seed": 2, "noise_levels": [0.0], "repetitions": 1},
            "optimizer": {"algorithm": "lut", "lut_samples": 10},
            "wait": False,
        },
    )
    job_id = response.json()["run_id"]
    events = client.get(f"/api/v1/jobs/{job_id}/events")
    assert events.status_code == 200
    assert events.headers["content-type"].startswith("text/event-stream")
    assert "data:" in events.text
    final = json.loads(events.text.strip().split("\n")[-1].removeprefix("data: "))
    assert final["state"] == "succeeded"


def test_runs_listing_and_traversal_protection() -> None:
    response = client.post(
        "/api/v1/inversions",
        json={
            "observation": {"kind": "spectrum", "wavelength_nm": [400.0, 500.0],
                            "reflectance": [0.1, 0.2]},
            "settings": _free_settings(),
            "optimizer": {"algorithm": "lut", "lut_samples": 8},
            "wait": True,
        },
    )
    # tiny2-point observation still works (model interpolates)
    assert response.status_code == 200, response.text
    run = response.json()["run_id"]
    listing = client.get("/api/v1/runs").json()["runs"]
    assert any(item["run_id"] == run for item in listing)
    detail = client.get(f"/api/v1/runs/{run}").json()
    assert detail["kind"] == "inversion"
    evil = client.get(f"/api/v1/runs/{run}/exports/..%2F..%2Fevil.json")
    assert evil.status_code in (403, 422, 404)


# --- raster ----------------------------------------------------------------


def _make_api_raster() -> str:
    CONFIG.ensure_directories()
    path = CONFIG.uploads_dir / f"api-{uuid.uuid4().hex[:6]}.tif"
    count = 4
    data = np.full((count, 6, 6), 0.2, "float32")
    data[:, 0, :] = 0.0
    with rasterio.open(
        path, "w", driver="GTiff", width=6, height=6, count=count, dtype="float32",
        crs="EPSG:32639", transform=from_origin(500000.0, 3600000.0, 10.0, 10.0),
        nodata=0.0,
    ) as dst:
        dst.write(data)
    return str(path)


def test_raster_inspect_upload_and_process() -> None:
    # inspect an allowed path
    raster_path = _make_api_raster()
    try:
        inspect = client.post("/api/v1/raster/inspect", json={"path": raster_path})
        assert inspect.status_code == 200
        assert inspect.json()["metadata"]["crs"] == "EPSG:32639"

        # outside the sandbox is rejected
        denied = client.post("/api/v1/raster/inspect", json={"path": "/etc/hosts"})
        assert denied.status_code == 403

        # upload endpoint stores inside the sandbox
        with open(raster_path, "rb") as handle:
            upload = client.post(
                "/api/v1/raster/upload",
                files={"file": ("scene.tif", handle.read(), "image/tiff")},
            )
        assert upload.status_code == 200
        uploaded = upload.json()["path"]
        assert uploaded.startswith(str(CONFIG.uploads_dir))

        # process synchronously with a tiny budget
        response = client.post(
            "/api/v1/raster/process",
            json={
                "raster_path": uploaded,
                "srf_id": "sentinel2-gaussian-exploratory",
                "allow_exploratory": True,
                "bands": {"B02": 1, "B04": 2, "B08": 3, "B11": 4},
                "settings": _free_settings(),
                "optimizer": {"algorithm": "lut", "lut_samples": 6, "seed": 1},
                "tile_size": 4,
                "outputs": ["cab", "lai"],
                "wait": True,
            },
        )
        assert response.status_code == 200, response.text
        record = response.json()
        assert record["state"] == "succeeded"
        result = record["result"]
        assert result["counts"]["processed"] > 0
        assert "status.tif" in record["artifacts"]
        assert "raster_manifest.json" in record["artifacts"]

        # georeferenced outputs are downloadable through the export API
        status = client.get(f"/api/v1/runs/{record['run_id']}/exports/status.tif")
        assert status.status_code == 200
        assert len(status.content) > 100
        manifest = json.loads(
            client.get(
                f"/api/v1/runs/{record['run_id']}/exports/raster_manifest.json"
            ).text
        )
        assert manifest["source"]["crs"] == "EPSG:32639"
        assert manifest["outputs"]["status_codes"]
    finally:
        for path in (raster_path,):
            __import__("pathlib").Path(path).unlink(missing_ok=True)
