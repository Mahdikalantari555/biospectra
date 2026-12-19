"""Hybrid inversion: recovery, determinism, bounds, weights and failures."""

import numpy as np
import pytest

from biospectra.core.errors import ValidationError
from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.lut import latin_hypercube
from biospectra.inversion.observation import Observation, observation_from_mapping
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting

MODEL = ProsailForwardModel()


def _settings(free_ids=("cab", "lai"), **overrides):
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in free_ids else ParameterMode.FIXED
        value = overrides.get(definition.id, definition.default)
        settings[definition.id] = ParameterSetting(value=float(value), mode=mode)
    return settings


def _truth(**overrides):
    # Only the free parameters vary; fixed parameters must match the retrieval
    # settings exactly, otherwise the synthetic problem is intentionally biased.
    values = {"cab": 55.0, "lai": 4.5}
    values.update(overrides)
    return values


def _problem(noise=0.005, seed=7, free_ids=("cab", "lai"), truth=None, kind="spectrum"):
    truth = truth or _truth()
    settings = _settings(free_ids)
    truth_settings = REGISTRY.settings_from_values(settings, truth)
    observation, _ = synthetic_observation(
        truth_settings, MODEL, kind=kind, noise_sigma=noise, seed=seed
    )
    return RetrievalProblem(observation=observation, settings=settings, model=MODEL)


def test_latin_hypercube_is_deterministic_and_inside_bounds() -> None:
    lower = np.array([0.0, 10.0])
    upper = np.array([1.0, 20.0])
    a = latin_hypercube(lower, upper, 32, seed=5)
    b = latin_hypercube(lower, upper, 32, seed=5)
    np.testing.assert_array_equal(a, b)
    assert np.all(a >= lower) and np.all(a <= upper)
    # one sample per stratum per dimension
    strata = np.floor((a - lower) / (upper - lower) * 32).astype(int)
    for dim in range(2):
        assert sorted(strata[:, dim]) == list(range(32))


def test_synthetic_recovery_of_identifiable_pair() -> None:
    problem = _problem(noise=0.001)
    result = invert(problem, OptimizerConfig(algorithm="hybrid", seed=1, lut_samples=60,
                                             top_k=2, max_nfev=150))
    assert result.convergence["success"]
    assert result.estimates["cab"] == pytest.approx(55.0, abs=2.5)
    assert result.estimates["lai"] == pytest.approx(4.5, abs=0.35)
    assert result.metrics["rmse"] < 0.01
    assert result.fixed["n"] == pytest.approx(1.5)
    assert result.free_ids == ["cab", "lai"]


def test_repeated_runs_with_same_seed_are_identical() -> None:
    first = invert(_problem(), OptimizerConfig(algorithm="hybrid", seed=11, lut_samples=40,
                                               max_nfev=100))
    second = invert(_problem(), OptimizerConfig(algorithm="hybrid", seed=11, lut_samples=40,
                                                max_nfev=100))
    assert first.estimates == pytest.approx(second.estimates, rel=0, abs=1e-12)
    assert first.metrics["rmse"] == pytest.approx(second.metrics["rmse"], rel=1e-12)


def test_weighted_objective_reports_components_separately() -> None:
    problem = _problem(noise=0.0)
    weights = np.full(problem.observation.size, 4.0)
    problem.observation = Observation(
        kind="spectrum",
        values=problem.observation.values,
        weights=weights,
        wavelengths_nm=problem.observation.wavelengths_nm,
    )
    vector = problem.free.pack({"cab": 50.0, "lai": 4.0})
    total, spectral, prior = problem.objective_parts(vector)
    assert prior == 0.0
    assert total == pytest.approx(spectral)
    # weighting multiplies the unweighted sum of squares by the constant factor
    unweighted = float(np.sum((problem.predict(vector) - problem.observation.values) ** 2))
    assert spectral == pytest.approx(4.0 * unweighted, rel=1e-9)


def test_prior_term_is_added_and_reported() -> None:
    settings = _settings(free_ids=("cab", "lai"))
    settings["cab"] = ParameterSetting(
        value=55.0, mode=ParameterMode.PRIOR, prior_mean=40.0, prior_std=5.0
    )
    truth = _truth()
    truth_settings = REGISTRY.settings_from_values(settings, truth)
    observation, _ = synthetic_observation(truth_settings, MODEL, noise_sigma=0.002, seed=3)
    problem = RetrievalProblem(observation=observation, settings=settings, model=MODEL)
    assert [term.id for term in problem.free.priors] == ["cab"]
    vector = problem.free.pack({"cab": 55.0, "lai": 4.5})
    total, spectral, prior = problem.objective_parts(vector)
    assert prior == pytest.approx(((55.0 - 40.0) / 5.0) ** 2)
    assert total == pytest.approx(spectral + prior)
    result = invert(problem, OptimizerConfig(algorithm="local", max_nfev=80, seed=1))
    assert result.objective_components["prior"] > 0
    # the prior pulls the estimate toward 40 relative to the truth of 55
    assert result.estimates["cab"] < 55.0


def test_bounds_are_respected_and_active_bounds_reported() -> None:
    settings = _settings(free_ids=("cab", "lai"))
    settings["cab"] = ParameterSetting(
        value=30.0, mode=ParameterMode.BOUNDED, lower=28.0, upper=32.0
    )
    # The synthetic truth (cab=55) lies outside the nested retrieval bounds on
    # purpose; generate it with plain fixed-mode settings.
    truth = _truth(cab=55.0)
    truth_settings = {
        key: ParameterSetting(value=float(truth.get(key, definition.default)),
                              mode=ParameterMode.FIXED)
        for key, definition in ((item.id, item) for item in REGISTRY.list())
    }
    observation, _ = synthetic_observation(truth_settings, MODEL, noise_sigma=0.002, seed=2)
    problem = RetrievalProblem(observation=observation, settings=settings, model=MODEL)
    result = invert(problem, OptimizerConfig(algorithm="hybrid", seed=4, lut_samples=40,
                                             max_nfev=120))
    assert 28.0 <= result.estimates["cab"] <= 32.0
    assert result.convergence["active_bounds"] == ["cab"]
    assert any("مرز فعال" in warning for warning in result.warnings)


def test_all_fixed_parameters_rejected() -> None:
    problem = _problem(free_ids=())
    with pytest.raises(ValidationError, match="پارامتر آزاد"):
        invert(problem, OptimizerConfig())


def test_invalid_observation_values_rejected() -> None:
    with pytest.raises(ValidationError, match=r"\[0, 1\]"):
        Observation(
            kind="spectrum",
            values=np.array([0.1, 1.5]),
            weights=np.ones(2),
            wavelengths_nm=np.array([400.0, 500.0]),
        )
    with pytest.raises(ValidationError, match="weights"):
        Observation(
            kind="spectrum",
            values=np.array([0.1, 0.2]),
            weights=np.array([1.0, 0.0]),
            wavelengths_nm=np.array([400.0, 500.0]),
        )


def test_observation_mapping_helpers() -> None:
    spectrum = observation_from_mapping(
        {
            "kind": "spectrum",
            "reflectance": [0.1, 0.2],
            "wavelength_nm": [400.0, 500.0],
        }
    )
    assert spectrum.size == 2
    assert spectrum.weights.tolist() == [1.0, 1.0]
    bands = observation_from_mapping(
        {"kind": "bands", "bands": {"B04": 0.1, "B08": 0.3}, "weights": {"B04": 2.0}}
    )
    assert bands.bands == ("B04", "B08")
    assert bands.weights.tolist() == [2.0, 1.0]
    with pytest.raises(ValidationError):
        observation_from_mapping({"kind": "nope"})


def test_failed_model_evaluations_are_penalized_not_hidden() -> None:
    problem = _problem(noise=0.0)

    class ExplodingModel:
        model_id = "exploding"
        model_version = "0"

        def run(self, settings):
            raise ValidationError("model says no")

    problem.model = ExplodingModel()
    residual = problem.residuals(problem.free.initial)
    assert np.allclose(residual[: problem.observation.size], 1.0e3)
    assert problem.stats.failed_evaluations >= 1
    warning = problem.failed_evaluation_warning()
    assert warning and "جریمه" in warning


def test_unknown_algorithm_rejected() -> None:
    with pytest.raises(ValidationError, match="Unknown algorithm"):
        OptimizerConfig.from_mapping({"algorithm": "magic"})


@pytest.mark.parametrize("algorithm", ["lut", "local", "de", "anneal"])
def test_algorithms_share_contract(algorithm: str) -> None:
    problem = _problem(noise=0.004, seed=9)
    config = OptimizerConfig(
        algorithm=algorithm, seed=5, lut_samples=30, max_nfev=60, de_maxiter=8,
        anneal_maxiter=15, de_popsize=6,
    )
    result = invert(problem, config, compute_diagnostics=False)
    assert set(result.estimates) == {"cab", "lai"}
    assert np.isfinite(result.metrics["rmse"])
    assert result.convergence["nfev"] >= 1
    assert result.algorithm == algorithm
