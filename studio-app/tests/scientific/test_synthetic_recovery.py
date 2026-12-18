"""Scientific validation: engine parity, physical invariants and synthetic
recovery.

IMPORTANT: everything here is same-model synthetic validation of the software
implementation. It is NOT field validation and NOT evidence of agronomic
accuracy.
"""

from __future__ import annotations

import numpy as np
import pytest

from biospectra.inversion import OptimizerConfig, RetrievalProblem, invert
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.observation.srf import build_default_catalog
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting

MODEL = ProsailForwardModel()

pytestmark = pytest.mark.skipif(
    not MODEL.is_available(),
    reason="pinned upstream prosail==2.0.5 not installed",
)


def _settings(free_ids=("cab", "lai")):
    settings = {}
    for definition in REGISTRY.list():
        mode = ParameterMode.FREE if definition.id in free_ids else ParameterMode.FIXED
        settings[definition.id] = ParameterSetting(value=definition.default, mode=mode)
    return settings


# --- engine parity ---------------------------------------------------------


def test_adapter_matches_direct_upstream_call() -> None:
    """The adapter must be a transparent wrapper around the pinned engine."""
    import prosail

    settings = REGISTRY.defaults()
    ours = MODEL.run(settings)
    kwargs = REGISTRY.to_model_kwargs(settings)
    kwargs.update({"prospect_version": "D", "typelidf": 2, "lidfb": 0.0, "factor": "SDR"})
    upstream = np.asarray(prosail.run_prosail(**kwargs), dtype=np.float64)
    np.testing.assert_allclose(ours.reflectance, upstream, rtol=0, atol=0)
    assert ours.wavelength_nm[0] == 400 and ours.wavelength_nm[-1] == 2500


def test_forward_is_deterministic() -> None:
    settings = REGISTRY.defaults()
    first = MODEL.run(settings)
    second = MODEL.run(settings)
    np.testing.assert_array_equal(first.reflectance, second.reflectance)


# --- physical invariants ---------------------------------------------------


def test_reflectance_stays_in_physical_range() -> None:
    rng = np.random.default_rng(0)
    for _ in range(8):
        settings = {}
        for definition in REGISTRY.list():
            value = rng.uniform(definition.minimum, definition.maximum)
            settings[definition.id] = ParameterSetting(value=value, mode=ParameterMode.FIXED)
        spectrum = MODEL.run(settings)
        assert np.all(np.isfinite(spectrum.reflectance))
        assert np.all(spectrum.reflectance >= 0.0)
        assert np.all(spectrum.reflectance <= 1.0)


def test_chlorophyll_absorbs_red_light() -> None:
    low, high = _settings(), _settings()
    low["cab"] = ParameterSetting(20.0, ParameterMode.FIXED)
    high["cab"] = ParameterSetting(80.0, ParameterMode.FIXED)
    red_index = 680 - 400
    low_r = MODEL.run(low).reflectance[red_index]
    high_r = MODEL.run(high).reflectance[red_index]
    assert high_r < low_r  # more chlorophyll -> stronger red absorption


def test_lai_increases_near_infrared_reflectance() -> None:
    low, high = _settings(), _settings()
    low["lai"] = ParameterSetting(1.0, ParameterMode.FIXED)
    high["lai"] = ParameterSetting(6.0, ParameterMode.FIXED)
    nir_index = 800 - 400
    low_r = MODEL.run(low).reflectance[nir_index]
    high_r = MODEL.run(high).reflectance[nir_index]
    assert high_r > low_r


def test_band_convolution_stays_within_spectral_envelope() -> None:
    srf = build_default_catalog().get("sentinel2-gaussian-exploratory")
    spectrum = MODEL.run(REGISTRY.defaults())
    bands = srf.convolve(spectrum)
    assert len(bands) == len(srf.bands)
    for item in bands:
        assert spectrum.reflectance.min() - 1e-12 <= item.reflectance <= (
            spectrum.reflectance.max() + 1e-12
        )


# --- synthetic recovery ----------------------------------------------------


@pytest.mark.parametrize(
    "truth",
    [
        {"cab": 45.0, "lai": 3.0},
        {"cab": 65.0, "lai": 5.5},
        {"cab": 30.0, "lai": 2.0},
    ],
)
def test_identifiable_pair_recovery_across_scenarios(truth: dict) -> None:
    settings = _settings()
    truth_settings = REGISTRY.settings_from_values(settings, truth)
    observation, meta = synthetic_observation(
        truth_settings, MODEL, noise_sigma=0.001, seed=21
    )
    assert meta.to_dict()["claim_level"] == "synthetic-recovery-software-test"
    problem = RetrievalProblem(observation=observation, settings=settings, model=MODEL)
    result = invert(
        problem,
        OptimizerConfig(algorithm="hybrid", seed=5, lut_samples=60, top_k=2, max_nfev=150),
        compute_diagnostics=True,
    )
    assert result.convergence["success"]
    assert abs(result.estimates["cab"] - truth["cab"]) < 3.0
    assert abs(result.estimates["lai"] - truth["lai"]) < 0.4
    assert result.metrics["rmse"] < 0.01
    # honest labels travel with the result
    assert "مصنوعی" in result.to_dict()["labels"]["validation"]


def test_recovery_degrades_gracefully_with_noise() -> None:
    settings = _settings()
    truth = {"cab": 55.0, "lai": 4.5}
    truth_settings = REGISTRY.settings_from_values(settings, truth)
    observation, _ = synthetic_observation(
        truth_settings, MODEL, noise_sigma=0.02, seed=13
    )
    problem = RetrievalProblem(observation=observation, settings=settings, model=MODEL)
    result = invert(
        problem,
        OptimizerConfig(algorithm="hybrid", seed=9, lut_samples=80, top_k=2, max_nfev=200),
        compute_diagnostics=False,
    )
    assert result.convergence["success"]
    # noisier data -> wider error, but the estimate stays in the neighbourhood
    assert abs(result.estimates["cab"] - truth["cab"]) < 12.0
    assert abs(result.estimates["lai"] - truth["lai"]) < 1.5
    assert result.metrics["rmse"] < 0.06


def test_band_space_recovery_with_exploratory_srf_is_labelled() -> None:
    srf = build_default_catalog().get("sentinel2-gaussian-exploratory")
    settings = _settings()
    truth = {"cab": 50.0, "lai": 4.0}
    truth_settings = REGISTRY.settings_from_values(settings, truth)
    observation, _ = synthetic_observation(
        truth_settings, MODEL, kind="bands", srf_set=srf, noise_sigma=0.002, seed=3
    )
    problem = RetrievalProblem(
        observation=observation,
        settings=settings,
        model=MODEL,
        srf_set=srf,
        allow_exploratory_srf=True,
    )
    assert any("اکتشافی" in warning for warning in problem.warnings)
    result = invert(
        problem,
        OptimizerConfig(algorithm="hybrid", seed=2, lut_samples=50, top_k=2, max_nfev=120),
        compute_diagnostics=False,
    )
    assert result.convergence["success"]
    assert any("اکتشافی" in warning for warning in result.warnings)
    assert abs(result.estimates["cab"] - truth["cab"]) < 15.0  # 12 bands, 2 free
    assert abs(result.estimates["lai"] - truth["lai"]) < 1.2
