"""Jacobian, sensitivity, rank/conditioning and identifiability warnings."""

import numpy as np
import pytest

from biospectra.diagnostics import finite_difference_jacobian, jacobian_diagnostics
from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting

MODEL = ProsailForwardModel()


def _problem(free_ids=("cab", "lai"), noise=0.003, seed=5):
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in free_ids else ParameterMode.FIXED
        settings[definition.id] = ParameterSetting(value=definition.default, mode=mode)
    truth = REGISTRY.settings_from_values(
        settings, {"cab": 50.0, "lai": 4.0, "n": 1.6, "cw": 0.017}
    )
    observation, _ = synthetic_observation(truth, MODEL, noise_sigma=noise, seed=seed)
    return RetrievalProblem(observation=observation, settings=settings, model=MODEL)


def test_jacobian_shape_and_finiteness() -> None:
    problem = _problem()
    jacobian, warnings = finite_difference_jacobian(problem, problem.free.initial)
    assert jacobian.shape == (problem.observation.size, 2)
    assert np.all(np.isfinite(jacobian))
    assert warnings == []
    # vegetation spectra respond to chlorophyll
    cab_column = jacobian[:, 0]
    assert np.linalg.norm(cab_column) > 0


def test_diagnostics_identify_healthy_two_parameter_problem() -> None:
    problem = _problem()
    diagnostics = jacobian_diagnostics(problem, problem.free.initial)
    assert diagnostics["n_free"] == 2
    assert diagnostics["rank"] == 2
    assert diagnostics["condition_number"] is not None
    assert diagnostics["condition_number"] < 1e6
    assert diagnostics["warnings"] == []
    assert diagnostics["method"]["kind"] == "finite_difference"
    assert set(diagnostics["correlation"]) == {"cab", "lai"}
    for item in diagnostics["parameters"]:
        assert item["unit"]
        assert item["scaled_sensitivity"] > 0


def test_fixed_parameter_is_absent_from_diagnostics() -> None:
    problem = _problem(free_ids=("cab",))
    diagnostics = jacobian_diagnostics(problem, problem.free.initial)
    assert diagnostics["n_free"] == 1
    assert [item["id"] for item in diagnostics["parameters"]] == ["cab"]


def test_insensitive_parameter_triggers_identifiability_warning() -> None:
    # At nadir view (tto=0) the relative azimuth psi has no effect on the
    # canopy reflectance, so the weak-sensitivity warning must fire with
    # diagnostic evidence (and the rank drops below n_free).
    problem = _problem(free_ids=("cab", "psi"))
    diagnostics = jacobian_diagnostics(problem, problem.free.initial)
    weak = [item for item in diagnostics["parameters"] if item["weak"]]
    assert any(item["id"] == "psi" for item in weak)
    assert any("شناسایی‌پذیری" in warning or "قابل تشخیص" in warning
               for warning in diagnostics["warnings"])
    assert diagnostics["rank"] < diagnostics["n_free"]


def test_correlation_block_is_symmetric_with_unit_diagonal() -> None:
    problem = _problem()
    diagnostics = jacobian_diagnostics(problem, problem.free.initial)
    corr = diagnostics["correlation"]
    assert corr["cab"]["cab"] == pytest.approx(1.0)
    assert corr["cab"]["lai"] == pytest.approx(corr["lai"]["cab"], abs=1e-9)
