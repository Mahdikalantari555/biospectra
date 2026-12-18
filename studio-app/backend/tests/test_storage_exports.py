"""Run store persistence, artifact path safety and scientific exports."""

import json

import pytest

from biospectra.core.errors import NotFoundError, ValidationError
from biospectra.exports import export_experiment, export_inversion
from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting
from biospectra.storage import RunStore

MODEL = ProsailForwardModel()


@pytest.fixture()
def store(tmp_path) -> RunStore:
    return RunStore(tmp_path / "runs")


def test_save_load_list_roundtrip(store: RunStore) -> None:
    record = {
        "run_id": "demo-1",
        "kind": "inversion",
        "state": "succeeded",
        "created_at": "2026-01-01T00:00:00+00:00",
        "logs": [{"ts": "2026-01-01T00:00:00+00:00", "level": "info", "message": "hi"}],
    }
    store.save(record)
    loaded = store.load("demo-1")
    assert loaded["logs"][0]["message"] == "hi"
    listing = store.list()
    assert any(item["run_id"] == "demo-1" for item in listing)
    assert store.exists("demo-1")
    assert not store.exists("nope")


def test_invalid_run_ids_rejected(store: RunStore) -> None:
    with pytest.raises(ValidationError):
        store.save({"run_id": "../escape", "kind": "x", "state": "queued"})
    with pytest.raises(ValidationError):
        store.load("..")
    with pytest.raises(NotFoundError):
        store.load("absent")


def test_artifact_traversal_is_rejected(store: RunStore) -> None:
    store.artifacts_dir("run-1")
    with pytest.raises(ValidationError):
        store.write_artifact_text("run-1", "../evil.txt", "x")
    with pytest.raises(ValidationError):
        store.write_artifact_text("run-1", "/etc/passwd", "x")
    with pytest.raises(ValidationError):
        store.write_artifact_text("run-1", ".hidden/x", "x")
    # nested but safe names are allowed
    name = store.write_artifact_text("run-1", "rasters/cab.tif", "binary-ish")
    assert store.artifact_path("run-1", name).is_file()


def _small_inversion(run_id: str = "inv-x"):
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in ("cab", "lai") else ParameterMode.FIXED
        settings[definition.id] = ParameterSetting(value=definition.default, mode=mode)
    truth = REGISTRY.settings_from_values(settings, {"cab": 55.0, "lai": 4.5})
    observation, _ = synthetic_observation(truth, MODEL, noise_sigma=0.002, seed=7)
    problem = RetrievalProblem(observation=observation, settings=settings, model=MODEL)
    return invert(
        problem,
        OptimizerConfig(algorithm="hybrid", seed=3, lut_samples=40, top_k=1, max_nfev=100),
        run_id=run_id,
        compute_diagnostics=False,
    )


def test_inversion_exports_contain_units_manifest_and_report(store: RunStore) -> None:
    result = _small_inversion("inv-export")
    artifacts = export_inversion(store, result)
    assert set(artifacts) == {"parameters.csv", "spectrum.csv", "manifest.json", "report.md"}

    parameters = store.read_artifact_text("inv-export", "parameters.csv")
    header = parameters.splitlines()[0]
    assert "unit" in header and "mode" in header
    cab_row = next(line for line in parameters.splitlines() if line.startswith("cab,"))
    assert "µg cm⁻²" in cab_row
    assert ",free," in cab_row

    spectrum = store.read_artifact_text("inv-export", "spectrum.csv").splitlines()
    assert spectrum[0] == "point,observed,predicted,residual"
    assert len(spectrum) == result.observed.size + 1

    manifest = json.loads(store.read_artifact_text("inv-export", "manifest.json"))
    assert manifest["metrics"]["rmse"] >= 0
    assert manifest["provenance"]["model_version"] == MODEL.model_version
    assert manifest["optimizer_settings"]["algorithm"] == "hybrid"
    assert manifest["warnings"] is not None
    assert manifest["labels"]["uncertainty"]

    report = store.read_artifact_text("inv-export", "report.md")
    assert "گزارش وارون‌سازی" in report
    assert "RMSE" in report
    assert "هشدارها" in report


def test_experiment_exports_tables_and_manifest(store: RunStore) -> None:
    from biospectra.experiments import run_experiment

    payload = {
        "settings": {
            key: {"value": item.value, "mode": item.mode.value}
            for key, item in (
                (
                    definition.id,
                    ParameterSetting(
                        value=definition.default,
                        mode=ParameterMode.FREE
                        if definition.id in ("cab", "lai")
                        else ParameterMode.FIXED,
                    ),
                )
                for definition in REGISTRY.list()
            )
        },
        "observation": {"kind": "spectrum", "srf_id": None, "allow_exploratory": False},
        "design": {"kind": "noise", "seed": 6, "noise_levels": [0.0], "repetitions": 1},
        "optimizer": {"algorithm": "hybrid", "lut_samples": 25, "max_nfev": 50, "top_k": 1},
    }
    outcome = run_experiment(payload, model=MODEL, srf_lookup=None, run_id="exp-export")
    artifacts = export_experiment(store, outcome)
    assert set(artifacts) == {"cases.csv", "summary.csv", "manifest.json", "report.md"}

    cases = store.read_artifact_text("exp-export", "cases.csv").splitlines()
    assert "cab_truth,cab_estimate,cab_error" in cases[0]
    assert len(cases) == 2

    summary = store.read_artifact_text("exp-export", "summary.csv").splitlines()
    assert "bias,rmse,mae" in summary[0]

    manifest = json.loads(store.read_artifact_text("exp-export", "manifest.json"))
    assert manifest["claim_level"] == "synthetic-recovery-software-test"
    report = store.read_artifact_text("exp-export", "report.md")
    assert "مصنوعی" in report
