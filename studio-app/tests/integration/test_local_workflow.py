"""End-to-end local workflow: forward -> synthetic -> inversion -> exports ->
diagnostics -> experiment -> manifest reconstruction.

Runs against the real FastAPI application with the pinned PROSAIL engine.
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from biospectra.api.app import app
from biospectra.api.deps import CONFIG, STORE

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolate_runs():
    import shutil

    before = {item["run_id"] for item in STORE.list()}
    yield
    for item in STORE.list():
        if item["run_id"] not in before:
            (CONFIG.runs_dir / f"{item['run_id']}.json").unlink(missing_ok=True)
            shutil.rmtree(CONFIG.runs_dir / item["run_id"], ignore_errors=True)


def _wait(job_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        record = client.get(f"/api/v1/jobs/{job_id}").json()
        if record["state"] in ("succeeded", "failed", "cancelled"):
            return record
        time.sleep(0.1)
    raise AssertionError("job timeout")


def _settings(**overrides):
    from biospectra.parameters.registry import REGISTRY

    settings = {}
    for definition in REGISTRY.list():
        mode = "free" if definition.id in ("cab", "lai") else "fixed"
        settings[definition.id] = {"value": definition.default, "mode": mode}
    settings.update(overrides)
    return settings


def test_full_synthetic_retrieval_workflow() -> None:
    # 1) health and registry
    health = client.get("/api/v1/health").json()
    assert health["model_available"] is True
    registry = client.get("/api/v1/parameters").json()
    assert len(registry["parameters"]) == 15

    # 2) forward simulation at default parameters
    forward = client.post("/api/v1/forward", json={"settings": {}}).json()
    assert len(forward["wavelength_nm"]) == 2101

    # 3) synthetic observation with known truth
    truth_settings = _settings(cab={"value": 55.0, "mode": "free"},
                               lai={"value": 4.5, "mode": "free"})
    synthetic = client.post(
        "/api/v1/synthetic",
        json={"settings": truth_settings, "kind": "spectrum",
              "noise_sigma": 0.002, "seed": 7},
    ).json()

    # 4) hybrid inversion on that observation
    inversion = client.post(
        "/api/v1/inversions",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
                "source": synthetic["meta"],
            },
            "settings": _settings(),
            "optimizer": {"algorithm": "hybrid", "seed": 3, "lut_samples": 50,
                          "top_k": 2, "max_nfev": 150},
            "wait": True,
            "title": "workflow recovery",
        },
    )
    assert inversion.status_code == 200, inversion.text
    record = inversion.json()
    assert record["state"] == "succeeded"
    estimates = record["result"]["estimates"]
    assert abs(estimates["cab"] - 55.0) < 3.0
    assert abs(estimates["lai"] - 4.5) < 0.4
    # synthetic claim is labelled, not dressed as field validation
    assert record["result"]["labels"]["validation"].startswith("نتایج مصنوعی")

    run_id = record["run_id"]

    # 5) exports: parameters (units), spectrum, manifest, report
    exports = client.get(f"/api/v1/runs/{run_id}/exports").json()["artifacts"]
    names = {item["name"] for item in exports}
    assert {"parameters.csv", "spectrum.csv", "manifest.json", "report.md"} <= names
    parameters_csv = client.get(f"/api/v1/runs/{run_id}/exports/parameters.csv").text
    assert "unit" in parameters_csv.splitlines()[0]
    manifest = json.loads(
        client.get(f"/api/v1/runs/{run_id}/exports/manifest.json").text
    )
    assert manifest["provenance"]["model_id"] == "prospect-d-4sail"
    assert manifest["provenance"]["observation"]["fingerprint"]
    assert manifest["optimizer_settings"]["algorithm"] == "hybrid"

    # 6) identifiability diagnostics on the retrieved state
    diagnostics = client.post(
        "/api/v1/diagnostics",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
            },
            "settings": _settings(),
            "estimates": estimates,
        },
    ).json()["diagnostics"]
    assert diagnostics["n_free"] == 2
    assert diagnostics["rank"] == 2
    assert diagnostics["condition_number"] is not None

    # 7) automated experiment with progress + logs, then summary export
    experiment = client.post(
        "/api/v1/experiments",
        json={
            "settings": _settings(),
            "design": {"kind": "noise", "seed": 11,
                       "noise_levels": [0.0, 0.004], "repetitions": 1},
            "optimizer": {"algorithm": "hybrid", "lut_samples": 30, "top_k": 1,
                          "max_nfev": 60},
            "wait": False,
            "title": "workflow experiment",
        },
    )
    assert experiment.status_code == 200
    job = _wait(experiment.json()["run_id"])
    assert job["state"] == "succeeded"
    assert job["progress"] == 1.0
    assert job["logs"], "structured logs must be persisted"
    summary_csv = client.get(
        f"/api/v1/runs/{job['run_id']}/exports/summary.csv"
    ).text
    assert "rmse" in summary_csv.splitlines()[0]

    # 8) reproducibility: the experiment manifest reconstructs its configuration
    check = client.post(
        "/api/v1/experiments/reconstruct",
        json={"manifest": job["result"]["manifest"]},
    ).json()
    assert check["reconstructable"] is True
    assert check["config"]["seed"] == 11

    # 9) run catalogue lists both runs with titles
    runs = client.get("/api/v1/runs").json()["runs"]
    by_id = {item["run_id"]: item for item in runs}
    assert by_id[run_id]["title"] == "workflow recovery"
    assert by_id[job["run_id"]]["title"] == "workflow experiment"


def test_uncertainty_flow_is_labelled_honestly() -> None:
    synthetic = client.post(
        "/api/v1/synthetic",
        json={"settings": _settings(cab={"value": 52.0, "mode": "free"},
                                    lai={"value": 4.2, "mode": "free"}),
              "kind": "spectrum", "noise_sigma": 0.004, "seed": 5},
    ).json()
    record = client.post(
        "/api/v1/uncertainty",
        json={
            "observation": {
                "kind": "spectrum",
                "wavelength_nm": synthetic["wavelength_nm"],
                "reflectance": synthetic["values"],
            },
            "settings": _settings(),
            "analyses": ["multistart", "profile"],
            "multistart": {"n_starts": 5, "seed": 1},
            "profile": {"parameter_ids": ["lai"], "n_steps": 5},
            "optimizer": {"algorithm": "local", "max_nfev": 80},
            "wait": True,
        },
    ).json()
    assert record["state"] == "succeeded"
    result = record["result"]
    assert "پسین" not in json.dumps(result["multistart"]["labels"], ensure_ascii=False).replace(
        "توزیع پسین محسوب نشده است", ""
    )
    assert result["labels"]["uncertainty"]
    assert result["profiles"]["lai"]["labels"]["interval"]
