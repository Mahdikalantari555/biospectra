"""Shared service helpers for building scientific problems from API payloads."""

from __future__ import annotations

from typing import Any, Mapping

from biospectra.core.errors import ValidationError
from biospectra.inversion.local import OptimizerConfig
from biospectra.inversion.observation import Observation, observation_from_mapping
from biospectra.inversion.problem import RetrievalProblem
from biospectra.models.prosail_adapter import ProsailForwardModel
from biospectra.parameters.registry import REGISTRY, ParameterMode, ParameterSetting

MODEL = ProsailForwardModel()


def build_settings(payload: Mapping[str, Any] | None) -> dict[str, ParameterSetting]:
    """Build validated settings; unspecified parameters fall back to defaults."""
    raw = dict(payload or {})
    known = {definition.id for definition in REGISTRY.list()}
    unknown = set(raw) - known
    if unknown:
        raise ValidationError(f"Unknown parameters: {', '.join(sorted(unknown))}")
    settings: dict[str, ParameterSetting] = {}
    for definition in REGISTRY.list():
        item = raw.get(definition.id) or {}
        settings[definition.id] = ParameterSetting(
            value=float(item.get("value", definition.default)),
            mode=ParameterMode(item.get("mode", "fixed")),
            lower=item.get("lower"),
            upper=item.get("upper"),
            prior_mean=item.get("prior_mean"),
            prior_std=item.get("prior_std"),
        )
    return REGISTRY.validate(settings)


def build_optimizer(payload: Mapping[str, Any] | None) -> OptimizerConfig:
    return OptimizerConfig.from_mapping(dict(payload or {}))


def build_observation(payload: Mapping[str, Any]) -> Observation:
    return observation_from_mapping(payload)


def build_problem(
    observation_payload: Mapping[str, Any],
    settings_payload: Mapping[str, Any] | None,
    *,
    srf_id: str | None,
    allow_exploratory: bool,
    model: Any = MODEL,
    srf_lookup: Any = None,
) -> RetrievalProblem:
    from biospectra.api.deps import srf_lookup as default_lookup

    lookup = srf_lookup or default_lookup
    observation = build_observation(observation_payload)
    settings = build_settings(settings_payload)
    srf_set = None
    if observation.kind == "bands":
        if not srf_id:
            raise ValidationError("مشاهده باندی به srf_id نیاز دارد")
        srf_set = lookup(str(srf_id))
    elif srf_id:
        raise ValidationError("srf_id فقط برای مشاهده باندی مجاز است")
    return RetrievalProblem(
        observation=observation,
        settings=settings,
        model=model,
        srf_set=srf_set,
        allow_exploratory_srf=allow_exploratory,
    )


def observation_request_to_synthetic(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Normalize an ObservationInput for synthetic generation."""
    kind = payload.get("kind", "spectrum")
    if kind == "bands":
        return {"kind": "bands", "srf_id": payload.get("srf_id")}
    return {"kind": "spectrum"}
