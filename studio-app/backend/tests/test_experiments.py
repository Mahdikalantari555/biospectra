"""Experiment designs, execution, summaries and reproducibility manifests."""

import numpy as np
import pytest

from biospectra.core.errors import ValidationError
from biospectra.experiments import build_design, load_manifest, reconstruct_check, run_experiment
from biospectra.experiments.designs import ExperimentDesign
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting

MODEL = ProsailForwardModel()

FREE_IDS = ("cab", "lai")
BOUNDS = {d.id: (d.minimum, d.maximum) for d in REGISTRY.list()}
BASE_TRUTH = {d.id: d.default for d in REGISTRY.list()}
BASE_TRUTH.update({"cab": 55.0, "lai": 4.5})


def _settings():
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in FREE_IDS else ParameterMode.FIXED
        settings[definition.id] = ParameterSetting(value=definition.default, mode=mode)
    return settings


def _payload(design, *, wait_observations="spectrum", srf_id=None, optimizer=None):
    return {
        "settings": {
            key: {"value": item.value, "mode": item.mode.value} for key, item in _settings().items()
        },
        "observation": {"kind": wait_observations, "srf_id": srf_id, "allow_exploratory": True},
        "design": design,
        "optimizer": optimizer or {"algorithm": "hybrid", "lut_samples": 30, "max_nfev": 60,
                                   "top_k": 1},
    }


# --- designs ---------------------------------------------------------------


def test_sweep_design_is_cartesian_product() -> None:
    design = build_design(
        {"kind": "sweep", "seed": 1, "sweep": {"cab": [20.0, 40.0], "lai": [1.0, 3.0]}},
        free_ids=FREE_IDS,
        bounds=BOUNDS,
        base_truth=BASE_TRUTH,
    )
    assert len(design) == 4
    combos = {(case.truth["cab"], case.truth["lai"]) for case in design.cases}
    assert combos == {(20.0, 1.0), (20.0, 3.0), (40.0, 1.0), (40.0, 3.0)}
    # default truth values fill unspecified parameters
    assert design.cases[0].truth["n"] == pytest.approx(1.5)


def test_lhs_design_is_reproducible() -> None:
    payload = {"kind": "lhs", "seed": 7, "n_cases": 5}
    first = build_design(payload, free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH)
    second = build_design(payload, free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH)
    assert len(first) == 5
    assert [case.truth for case in first.cases] == [case.truth for case in second.cases]
    for case in first.cases:
        assert BOUNDS["cab"][0] <= case.truth["cab"] <= BOUNDS["cab"][1]
    # different seed changes the design
    third = build_design(
        {"kind": "lhs", "seed": 8, "n_cases": 5},
        free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH,
    )
    assert [case.truth for case in first.cases] != [case.truth for case in third.cases]


def test_noise_design_expands_levels_and_repetitions() -> None:
    design = build_design(
        {"kind": "noise", "seed": 3, "noise_levels": [0.0, 0.01], "repetitions": 2},
        free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH,
    )
    assert len(design) == 4
    assert sorted({case.noise_sigma for case in design.cases}) == [0.0, 0.01]
    seeds = [case.seed for case in design.cases]
    assert len(set(seeds)) == 4  # every realization gets its own seed


def test_algorithms_design_crosses_algorithms_and_noise() -> None:
    design = build_design(
        {
            "kind": "algorithms",
            "seed": 2,
            "algorithms": ["lut", "local"],
            "noise_levels": [0.005],
            "repetitions": 2,
        },
        free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH,
    )
    assert len(design) == 4
    assert {case.algorithm for case in design.cases} == {"lut", "local"}


def test_design_validation_errors() -> None:
    with pytest.raises(ValidationError, match="Unknown experiment design"):
        build_design({"kind": "nope"}, free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH)
    with pytest.raises(ValidationError, match="sweep"):
        build_design({"kind": "sweep"}, free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH)
    with pytest.raises(ValidationError, match="outside bounds"):
        build_design(
            {"kind": "noise", "truth": {"cab": 999.0}},
            free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH,
        )
    with pytest.raises(ValidationError, match="free parameter"):
        build_design(
            {"kind": "noise"}, free_ids=(), bounds=BOUNDS, base_truth=BASE_TRUTH
        )


def test_design_dict_roundtrip() -> None:
    design = build_design(
        {"kind": "noise", "seed": 4, "noise_levels": [0.002], "repetitions": 2},
        free_ids=FREE_IDS, bounds=BOUNDS, base_truth=BASE_TRUTH,
    )
    restored = ExperimentDesign.from_dict(design.to_dict())
    assert restored.kind == design.kind
    assert len(restored) == len(design)
    assert restored.cases[1].seed == design.cases[1].seed
    assert restored.cases[1].truth == design.cases[1].truth


# --- runner ----------------------------------------------------------------


def test_run_experiment_produces_cases_summary_and_manifest(tmp_path) -> None:
    payload = _payload(
        {"kind": "noise", "seed": 5, "noise_levels": [0.0, 0.004], "repetitions": 1}
    )
    outcome = run_experiment(payload, model=MODEL, srf_lookup=None, run_id="exp-test")
    assert outcome["run_id"] == "exp-test"
    assert len(outcome["cases"]) == 2
    assert len(outcome["summary"]["groups"]) == 2
    manifest = outcome["manifest"]
    assert manifest["claim_level"] == "synthetic-recovery-software-test"
    assert manifest["model"]["version"] == MODEL.model_version
    assert manifest["design"]["seed"] == 5
    assert manifest["settings"]["cab"]["unit"]
    assert manifest["optimizer"]["algorithm"] == "hybrid"
    assert manifest["input_fingerprint"]
    # recovery quality on noiseless case is good
    noiseless = next(case for case in outcome["cases"] if case["noise_sigma"] == 0.0)
    assert abs(noiseless["errors"]["cab"]) < 2.0
    assert abs(noiseless["errors"]["lai"]) < 0.3


def test_experiment_is_reproducible_from_manifest() -> None:
    payload = _payload({"kind": "noise", "seed": 9, "noise_levels": [0.003], "repetitions": 1})
    first = run_experiment(payload, model=MODEL, srf_lookup=None, run_id="exp-a")
    second = run_experiment(payload, model=MODEL, srf_lookup=None, run_id="exp-b")
    assert first["cases"][0]["estimates"] == pytest.approx(
        second["cases"][0]["estimates"], rel=0, abs=1e-9
    )
    assert first["cases"][0]["seed"] == second["cases"][0]["seed"]
    # design reconstructs from the stored manifest
    design = ExperimentDesign.from_dict(first["manifest"]["design"])
    assert len(design) == 1
    check = reconstruct_check(
        first["manifest"], model=MODEL, srf_available=lambda _id: False
    )
    assert check["reconstructable"] is True
    assert check["config"]["design_kind"] == "noise"


def test_reconstruct_reports_missing_srf(tmp_path) -> None:
    payload = _payload(
        {"kind": "noise", "seed": 1, "noise_levels": [0.0], "repetitions": 1},
        wait_observations="bands",
        srf_id="sentinel2-gaussian-exploratory",
    )
    outcome = run_experiment(
        payload, model=MODEL, srf_lookup=_lookup, run_id="exp-srf"
    )
    check = reconstruct_check(outcome["manifest"], model=MODEL, srf_available=lambda _id: False)
    assert check["reconstructable"] is False
    assert any(item["dependency"] == "srf" for item in check["missing"])


def _lookup(srf_id: str):
    from biospectra.observation.srf import build_default_catalog

    return build_default_catalog().get(srf_id)


def test_experiment_requires_free_parameters() -> None:
    settings = {d.id: {"value": d.default, "mode": "fixed"} for d in REGISTRY.list()}
    payload = _payload({"kind": "noise"})
    payload["settings"] = settings
    with pytest.raises(ValidationError, match="free parameter"):
        run_experiment(payload, model=MODEL, srf_lookup=None, run_id="exp-fixed")


def test_manifest_load_rejects_non_experiment(tmp_path) -> None:
    path = tmp_path / "m.json"
    path.write_text('{"kind": "other"}', encoding="utf-8")
    with pytest.raises(ValidationError, match="experiment manifest"):
        load_manifest(path)
    with pytest.raises(Exception, match="not found"):
        load_manifest(tmp_path / "missing.json")
