"""Free-vector construction, prior terms and settings helpers."""

import numpy as np
import pytest

from biospectra.core.errors import ValidationError
from biospectra.parameters.registry import (
    REGISTRY,
    REGISTRY_VERSION,
    ParameterMode,
    ParameterSetting,
)


def _settings(**overrides):
    settings = REGISTRY.defaults()
    for key, value in overrides.items():
        settings[key] = value
    return settings


def test_fixed_parameters_are_excluded_from_free_vector() -> None:
    settings = _settings(
        cab=ParameterSetting(50.0, ParameterMode.FREE),
        lai=ParameterSetting(3.0, ParameterMode.FIXED),
    )
    free = REGISTRY.build_free_vector(settings)
    assert "cab" in free.ids
    assert "lai" not in free.ids
    assert free.fixed["lai"] == pytest.approx(3.0)


def test_bounded_mode_sets_nested_bounds() -> None:
    settings = _settings(
        cab=ParameterSetting(30.0, ParameterMode.BOUNDED, lower=20.0, upper=60.0)
    )
    free = REGISTRY.build_free_vector(settings)
    index = free.ids.index("cab")
    assert free.lower[index] == pytest.approx(20.0)
    assert free.upper[index] == pytest.approx(60.0)
    assert free.initial[index] == pytest.approx(30.0)


def test_prior_mode_produces_explicit_prior_term() -> None:
    settings = _settings(
        cw=ParameterSetting(0.012, ParameterMode.PRIOR, prior_mean=0.01, prior_std=0.002)
    )
    free = REGISTRY.build_free_vector(settings)
    assert len(free.priors) == 1
    term = free.priors[0]
    assert term.id == "cw"
    assert term.penalty(0.01) == pytest.approx(0.0)
    assert term.penalty(0.012) == pytest.approx(1.0)  # one sigma away
    # priors remain in the free vector (they are optimized with a penalty)
    assert "cw" in free.ids


def test_pack_unpack_roundtrip_merges_fixed_values() -> None:
    settings = _settings(
        cab=ParameterSetting(50.0, ParameterMode.FREE),
        lai=ParameterSetting(2.5, ParameterMode.FIXED),
    )
    free = REGISTRY.build_free_vector(settings)
    vector = free.pack({"cab": 42.0})
    assert vector.tolist() == [42.0]
    full = free.unpack(vector)
    assert full["cab"] == pytest.approx(42.0)
    assert full["lai"] == pytest.approx(2.5)
    assert len(full) == len(REGISTRY.list())


def test_unpack_rejects_wrong_shape() -> None:
    free = REGISTRY.build_free_vector(_settings(cab=ParameterSetting(50.0, ParameterMode.FREE)))
    with pytest.raises(ValidationError, match="shape"):
        free.unpack([1.0, 2.0])


def test_bounds_violated_reports_parameter() -> None:
    free = REGISTRY.build_free_vector(_settings(cab=ParameterSetting(50.0, ParameterMode.FREE)))
    assert free.bounds_violated([200.0]) == ["cab"]
    assert free.bounds_violated([50.0]) == []


def test_settings_from_values_preserves_modes() -> None:
    base = _settings(cab=ParameterSetting(40.0, ParameterMode.FREE))
    merged = REGISTRY.settings_from_values(base, {"cab": 77.0, "lai": 5.0})
    assert merged["cab"].value == pytest.approx(77.0)
    assert merged["cab"].mode == ParameterMode.FREE
    assert merged["lai"].value == pytest.approx(5.0)


def test_registry_dict_is_versioned_and_complete() -> None:
    payload = REGISTRY.to_dict()
    assert payload["registry_version"] == REGISTRY_VERSION
    assert len(payload["parameters"]) == 15
    for item in payload["parameters"]:
        assert item["unit"]
        assert item["minimum"] <= item["default"] <= item["maximum"]
        assert item["label_fa"]


def test_unknown_parameter_rejected() -> None:
    with pytest.raises(ValidationError, match="Unknown"):
        REGISTRY.build_free_vector({"nope": ParameterSetting(1.0)})
    assert not np.isnan(REGISTRY.build_free_vector(REGISTRY.defaults()).initial).any()
