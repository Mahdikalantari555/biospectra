import pytest

from biospectra.core.errors import ValidationError
from biospectra.parameters.registry import (
    ParameterMode,
    ParameterSetting,
    REGISTRY,
)


def test_registry_exposes_fifteen_physical_parameters() -> None:
    definitions = REGISTRY.list()
    assert len(definitions) == 15
    assert {item.id for item in definitions} >= {"cw", "cab", "lai", "tts", "tto", "psi"}


def test_defaults_are_valid_and_have_model_arguments() -> None:
    defaults = REGISTRY.validate(REGISTRY.defaults())
    kwargs = REGISTRY.to_model_kwargs(defaults)
    assert kwargs["cw"] == pytest.approx(0.015)
    assert len(kwargs) == 15


def test_out_of_range_value_is_rejected() -> None:
    settings = REGISTRY.defaults()
    settings["cw"] = ParameterSetting(value=0.2)
    with pytest.raises(ValidationError, match="outside"):
        REGISTRY.validate(settings)


def test_bounded_mode_requires_nested_bounds() -> None:
    settings = REGISTRY.defaults()
    settings["cw"] = ParameterSetting(value=0.01, mode=ParameterMode.BOUNDED, lower=0.005, upper=0.02)
    assert REGISTRY.validate(settings)["cw"].upper == pytest.approx(0.02)
    settings["cw"] = ParameterSetting(value=0.01, mode=ParameterMode.BOUNDED, lower=0.02, upper=0.03)
    with pytest.raises(ValidationError):
        REGISTRY.validate(settings)


def test_prior_requires_positive_standard_deviation() -> None:
    settings = REGISTRY.defaults()
    settings["cw"] = ParameterSetting(value=0.01, mode=ParameterMode.PRIOR, prior_mean=0.01, prior_std=0.0)
    with pytest.raises(ValidationError, match="prior"):
        REGISTRY.validate(settings)
