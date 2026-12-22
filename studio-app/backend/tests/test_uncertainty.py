"""Multi-start dispersion and profile-likelihood intervals with honest labels."""

import pytest

from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting
from biospectra.uncertainty import multistart, profile_likelihood

MODEL = ProsailForwardModel()


def _problem():
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in ("cab", "lai") else ParameterMode.FIXED
        settings[definition.id] = ParameterSetting(value=definition.default, mode=mode)
    truth = REGISTRY.settings_from_values(settings, {"cab": 55.0, "lai": 4.5})
    observation, _ = synthetic_observation(truth, MODEL, noise_sigma=0.005, seed=7)
    return RetrievalProblem(observation=observation, settings=settings, model=MODEL)


def test_multistart_reports_dispersion_and_honest_labels() -> None:
    problem = _problem()
    payload = multistart(
        problem, OptimizerConfig(algorithm="local", max_nfev=120), n_starts=6, seed=3
    )
    assert payload["kind"] == "multistart"
    assert payload["n_starts"] == 6
    assert payload["n_successful"] >= 1
    assert set(payload["dispersion"]) == {"cab", "lai"}
    assert len(payload["runs"]) == 6
    for run in payload["runs"]:
        assert set(run["estimates"]) == {"cab", "lai"}
        assert all(isinstance(v, float) for v in run["estimates"].values())
    for stats in payload["dispersion"].values():
        assert stats["min"] <= stats["mean"] <= stats["max"]
        assert stats["std"] >= 0
    # honest labelling: no posterior claims
    assert "پسین" in payload["labels"]["uncertainty"]
    assert payload["best"]["estimates"]["cab"] == pytest.approx(55.0, abs=5.0)
    # reproducibility of the design seed
    again = multistart(
        problem, OptimizerConfig(algorithm="local", max_nfev=120), n_starts=6, seed=3
    )
    assert again["best"]["estimates"] == pytest.approx(payload["best"]["estimates"], abs=1e-9)


def test_multistart_requires_two_starts() -> None:
    with pytest.raises(Exception, match="n_starts"):
        multistart(_problem(), OptimizerConfig(), n_starts=1, seed=0)


def test_profile_likelihood_is_mechanically_correct_and_labelled() -> None:
    problem = _problem()
    config = OptimizerConfig(algorithm="local", max_nfev=80, seed=1)
    fit = invert(problem, config, compute_diagnostics=False)
    n_steps = 9
    payload = profile_likelihood(
        problem, "cab", fit.estimates, n_steps=n_steps, threshold=1.0, config=config
    )
    assert payload["kind"] == "profile_likelihood"
    assert payload["parameter_id"] == "cab"
    assert len(payload["grid"]) == n_steps
    grid_spacing = (problem.free.upper[0] - problem.free.lower[0]) / (n_steps - 1)
    # interval brackets the grid minimum and the truth lies within one grid
    # step of it (grid discretisation is documented, not hidden)
    assert payload["interval"][0] <= payload["best"]["value"] <= payload["interval"][1]
    assert abs(payload["best"]["value"] - 55.0) <= grid_spacing
    assert payload["interval"][0] - grid_spacing <= 55.0 <= payload["interval"][1] + grid_spacing
    # deltas are non-negative and minimal at the best point
    assert min(payload["delta"]) == pytest.approx(0.0, abs=1e-12)
    assert payload["sigma2"] > 0
    assert payload["sigma2_source"] in {
        "observation_noise_sigma",
        "residual_variance_estimate",
        "weights_assumed_inverse_variance",
    }
    assert payload["labels"]["interval"]
    assert "پسین" in payload["labels"]["interval"]
    assert payload["method"]["kind"] == "profile_likelihood"


def test_profile_likelihood_recovers_interval_on_exactly_known_model() -> None:
    """Controlled linear model: interval mechanics are checked precisely."""
    import numpy as np

    from biospectra.models.base import Spectrum

    class LinearCabModel:
        model_id = "linear-cab"
        model_version = "test-1"

        def run(self, settings):
            reflectance = 0.1 + 0.001 * settings["cab"].value
            wavelengths = np.arange(400.0, 2501.0)
            return Spectrum(wavelengths, np.full(wavelengths.shape, reflectance))

    settings = {}
    for definition in REGISTRY.list():
        if definition.id == "cab":
            settings[definition.id] = ParameterSetting(
                value=50.0, mode=ParameterMode.BOUNDED, lower=48.0, upper=52.0
            )
        else:
            settings[definition.id] = ParameterSetting(
                value=definition.default, mode=ParameterMode.FIXED
            )
    truth = REGISTRY.settings_from_values(
        settings, {"cab": 50.0}
    )
    observation, _ = synthetic_observation(
        truth, LinearCabModel(), noise_sigma=0.01, seed=11
    )
    problem = RetrievalProblem(
        observation=observation, settings=settings, model=LinearCabModel()
    )
    payload = profile_likelihood(
        problem, "cab", {"cab": 50.0}, n_steps=21, threshold=4.0,
        config=OptimizerConfig(algorithm="local", max_nfev=40, seed=1),
    )
    # truth must sit inside the Δ≤4 interval of this exactly-known model
    assert payload["interval"][0] <= 50.0 <= payload["interval"][1]
    assert payload["sigma2_source"] == "observation_noise_sigma"
    assert payload["interval_closed"]
    # interval width follows 2*sqrt(threshold)*sigma/(slope*sqrt(n))
    width = payload["interval"][1] - payload["interval"][0]
    analytic = 2 * 2.0 * 0.01 / (0.001 * (2101 ** 0.5))
    assert width == pytest.approx(analytic, rel=0.75)


def test_profile_rejects_non_free_parameter() -> None:
    with pytest.raises(Exception, match="بردار آزاد"):
        profile_likelihood(_problem(), "n", None)


def test_profile_interval_is_monotone_in_threshold() -> None:
    problem = _problem()
    config = OptimizerConfig(algorithm="local", max_nfev=60, seed=2)
    fit = invert(problem, config, compute_diagnostics=False)
    loose = profile_likelihood(
        problem, "lai", fit.estimates, n_steps=7, threshold=10.0, config=config
    )
    tight = profile_likelihood(
        problem, "lai", fit.estimates, n_steps=7, threshold=0.1, config=config
    )
    loose_width = loose["interval"][1] - loose["interval"][0]
    tight_width = tight["interval"][1] - tight["interval"][0]
    assert loose_width >= tight_width
