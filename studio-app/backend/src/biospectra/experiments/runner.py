"""Experiment execution: seeded synthetic cases, summaries and manifests."""

from __future__ import annotations

import statistics
import time
from pathlib import Path
from typing import Any, Mapping

from biospectra.core.errors import NotFoundError, ValidationError
from biospectra.core.provenance import base_provenance, stable_hash, utc_now_iso
from biospectra.experiments.designs import ExperimentDesign, ExperimentCase, build_design
from biospectra.inversion.hybrid import invert
from biospectra.inversion.local import OptimizerConfig
from biospectra.inversion.problem import RetrievalProblem
from biospectra.inversion.synthetic import synthetic_observation
from biospectra.parameters.registry import (
    REGISTRY,
    REGISTRY_VERSION,
    ParameterMode,
    ParameterSetting,
)

CLAIM_LEVEL = "synthetic-recovery-software-test"


def _settings_from_payload(payload: Mapping[str, Any]) -> dict[str, ParameterSetting]:
    """Build validated registry settings from an API payload (defaults if omitted)."""
    raw = payload.get("settings") or {}
    settings: dict[str, ParameterSetting] = {}
    for definition in REGISTRY.list():
        item = raw.get(definition.id) or {}
        settings[definition.id] = ParameterSetting(
            value=float(item.get("value", definition.default)),
            mode=ParameterMode(item.get("mode", ParameterMode.FIXED)),
            lower=item.get("lower"),
            upper=item.get("upper"),
            prior_mean=item.get("prior_mean"),
            prior_std=item.get("prior_std"),
        )
    return REGISTRY.validate(settings)


def run_experiment(
    payload: Mapping[str, Any],
    *,
    model: Any,
    srf_lookup: Any,
    run_id: str = "",
    ctx: Any = None,
) -> dict[str, Any]:
    """Execute a designed experiment and return results plus a manifest.

    The manifest is sufficient to reconstruct the configuration; unavailable
    dependencies are reported by :func:`reconstruct_check`.
    """
    started = time.perf_counter()
    settings = _settings_from_payload(payload)
    free_vector = REGISTRY.build_free_vector(settings)
    if free_vector.size == 0:
        raise ValidationError("Experiment requires at least one free parameter")

    observation_payload = dict(payload.get("observation") or {})
    kind = str(observation_payload.get("kind", "spectrum"))
    allow_exploratory = bool(observation_payload.get("allow_exploratory", False))
    srf_id = observation_payload.get("srf_id")
    srf_set = None
    if kind == "bands":
        if not srf_id:
            raise ValidationError("Band-space experiments require an srf_id")
        srf_set = srf_lookup(str(srf_id))
        if not srf_set.is_authoritative and not allow_exploratory:
            from biospectra.observation.srf import require_authoritative

            require_authoritative(srf_set, allow_exploratory=False)

    design_payload = dict(payload.get("design") or {})
    base_truth = {key: float(setting.value) for key, setting in settings.items()}
    bounds = {
        definition.id: (
            float(free_vector.lower[list(free_vector.ids).index(definition.id)])
            if definition.id in free_vector.ids
            else float(definition.minimum),
            float(free_vector.upper[list(free_vector.ids).index(definition.id)])
            if definition.id in free_vector.ids
            else float(definition.maximum),
        )
        for definition in REGISTRY.list()
    }
    design = build_design(
        design_payload,
        free_ids=free_vector.ids,
        bounds=bounds,
        base_truth=base_truth,
    )

    optimizer_payload = dict(payload.get("optimizer") or {})
    base_optimizer = OptimizerConfig.from_mapping(
        {k: v for k, v in optimizer_payload.items() if k != "kind"}
    )

    if ctx is not None:
        ctx.log("info", f"طراحی آزمایش '{design.kind}' با {len(design)} حالت ساخته شد.")

    case_records: list[dict[str, Any]] = []
    total = len(design)
    for position, case in enumerate(design.cases):
        if ctx is not None:
            ctx.check_cancelled()
            ctx.progress(
                (position) / total,
                f"حالت {position + 1}/{total} (نویز={case.noise_sigma})",
            )
        record = _run_case(
            case,
            settings=settings,
            free_ids=free_vector.ids,
            model=model,
            srf_set=srf_set,
            kind=kind,
            optimizer=base_optimizer,
        )
        case_records.append(record)
        if ctx is not None:
            ctx.log(
                "info",
                f"حالت {case.index}: همگرایی={record['success']} "
                f"rmse={record['metrics']['rmse']:.5f} ({record['seconds']:.2f}s)",
            )

    if ctx is not None:
        ctx.progress(1.0, "محاسبه خلاصه آماری")

    summary = summarize(case_records, free_vector.ids)
    manifest = build_manifest(
        payload=payload,
        design=design,
        settings=settings,
        kind=kind,
        srf_id=srf_id,
        srf_set=srf_set,
        allow_exploratory=allow_exploratory,
        optimizer=base_optimizer,
        model=model,
        run_id=run_id,
    )

    return {
        "run_id": run_id,
        "kind": "experiment",
        "design_kind": design.kind,
        "manifest": manifest,
        "summary": summary,
        "cases": case_records,
        "labels": {
            "claim": "نتایج مصنوعی‌اند و فقط پیاده‌سازی نرم‌افزار را می‌سنجند؛ دقت میدانی نیستند.",
            "uncertainty": "خطاهای بازیابی روی داده مصنوعی با همین مدل محاسبه شده‌اند.",
        },
        "runtime_seconds": time.perf_counter() - started,
    }


def _run_case(
    case: ExperimentCase,
    *,
    settings: dict[str, ParameterSetting],
    free_ids: tuple[str, ...],
    model: Any,
    srf_set: Any,
    kind: str,
    optimizer: OptimizerConfig,
) -> dict[str, Any]:
    case_started = time.perf_counter()
    truth_settings = REGISTRY.settings_from_values(settings, case.truth)
    observation, meta = synthetic_observation(
        truth_settings,
        model,
        kind=kind,
        srf_set=srf_set,
        noise_sigma=case.noise_sigma,
        seed=case.seed,
        label=f"synthetic-case-{case.index}",
    )
    problem = RetrievalProblem(
        observation=observation,
        settings=settings,
        model=model,
        srf_set=srf_set,
        allow_exploratory_srf=True,
    )
    config = OptimizerConfig(
        **{
            **optimizer.to_dict(),
            "algorithm": case.algorithm,
            "seed": case.seed,
        }
    )

    if case.algorithm == "multistart" or "n_starts" in case.extra:
        from biospectra.uncertainty.multistart import multistart

        payload = multistart(
            problem,
            OptimizerConfig(**{**config.to_dict(), "algorithm": "local"}),
            n_starts=int(case.extra.get("n_starts", 10)),
            seed=case.seed,
        )
        estimates = payload["best"]["estimates"]
        success = payload["n_successful"] > 0
        nfev = sum(item["nfev"] for item in payload["runs"])
        warnings = payload["warnings"]
        extra_result: dict[str, Any] = {
            "multistart": {
                "n_starts": payload["n_starts"],
                "n_successful": payload["n_successful"],
                "dispersion": payload["dispersion"],
            }
        }
        predicted = problem.predict(problem.free.pack(estimates))
        residual = predicted - observation.values
        import numpy as np

        metrics = {
            "rmse": float(np.sqrt(np.mean(residual**2))),
            "mae": float(np.mean(np.abs(residual))),
            "weighted_ssr": float(np.sum(observation.weights * residual**2)),
            "total_objective": problem.objective(problem.free.pack(estimates)),
            "n_points": int(observation.size),
        }
    else:
        result = invert(problem, config, run_id=f"case-{case.index}", compute_diagnostics=False)
        estimates = result.estimates
        success = bool(result.convergence["success"])
        nfev = int(result.convergence["nfev"])
        warnings = result.warnings
        metrics = result.metrics
        extra_result = {}

    errors = {
        key: float(estimates[key] - case.truth[key]) for key in free_ids if key in estimates
    }
    return {
        "index": case.index,
        "algorithm": case.algorithm,
        "noise_sigma": case.noise_sigma,
        "seed": case.seed,
        "truth": dict(case.truth),
        "estimates": estimates,
        "errors": errors,
        "metrics": metrics,
        "success": success,
        "nfev": nfev,
        "seconds": time.perf_counter() - case_started,
        "warnings": warnings,
        "clipped_noise_samples": meta.clipped_samples,
        **extra_result,
    }


def summarize(cases: list[dict[str, Any]], free_ids: tuple[str, ...]) -> dict[str, Any]:
    """Aggregate per-parameter bias/RMSE per (algorithm, noise level)."""
    groups: dict[tuple[str, float], list[dict[str, Any]]] = {}
    for record in cases:
        groups.setdefault((record["algorithm"], record["noise_sigma"]), []).append(record)

    summaries = []
    for (algorithm, sigma), records in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1])):
        successful = [item for item in records if item["success"]]
        params: dict[str, dict[str, float]] = {}
        for param_id in free_ids:
            errors = [
                item["errors"][param_id] for item in records if param_id in item.get("errors", {})
            ]
            if not errors:
                continue
            params[param_id] = {
                "bias": statistics.fmean(errors),
                "rmse": float((sum(e**2 for e in errors) / len(errors)) ** 0.5),
                "mae": statistics.fmean(abs(e) for e in errors),
                "max_abs_error": max(abs(e) for e in errors),
            }
        summaries.append(
            {
                "algorithm": algorithm,
                "noise_sigma": sigma,
                "n_cases": len(records),
                "n_successful": len(successful),
                "success_rate": len(successful) / len(records) if records else 0.0,
                "params": params,
                "median_nfev": statistics.median(item["nfev"] for item in records),
                "median_seconds": statistics.median(item["seconds"] for item in records),
                "median_rmse": statistics.median(item["metrics"]["rmse"] for item in records),
            }
        )
    return {"groups": summaries}


def build_manifest(
    *,
    payload: Mapping[str, Any],
    design: ExperimentDesign,
    settings: Mapping[str, ParameterSetting],
    kind: str,
    srf_id: Any,
    srf_set: Any,
    allow_exploratory: bool,
    optimizer: OptimizerConfig,
    model: Any,
    run_id: str,
) -> dict[str, Any]:
    provenance = base_provenance()
    provenance.update(
        {
            "manifest_version": 1,
            "run_id": run_id,
            "kind": "experiment",
            "design": design.to_dict(),
            "settings": {
                key: {
                    "value": setting.value,
                    "mode": setting.mode.value,
                    "lower": setting.lower,
                    "upper": setting.upper,
                    "prior_mean": setting.prior_mean,
                    "prior_std": setting.prior_std,
                    "unit": REGISTRY.get(key).unit,
                }
                for key, setting in settings.items()
            },
            "observation": {
                "kind": kind,
                "srf_id": srf_id,
                "allow_exploratory_srf": allow_exploratory,
                "srf": None if srf_set is None else srf_set.to_dict(),
            },
            "optimizer": optimizer.to_dict(),
            "noise_model": "gaussian_absolute_reflectance",
            "model": {"id": model.model_id, "version": model.model_version},
            "registry_version": REGISTRY_VERSION,
            "input_fingerprint": stable_hash(
                {
                    "settings": {k: v.value for k, v in settings.items()},
                    "design": design.to_dict(),
                }
            ),
            "claim_level": CLAIM_LEVEL,
        }
    )
    return provenance


def load_manifest(path: str | Path) -> dict[str, Any]:
    import json

    file_path = Path(path)
    if not file_path.is_file():
        raise NotFoundError(f"Manifest not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict) or payload.get("kind") != "experiment":
        raise ValidationError("Not an experiment manifest")
    return payload


def reconstruct_check(manifest: Mapping[str, Any], *, model: Any, srf_available: Any) -> dict[str, Any]:
    """Reconstruct the configuration or report unavailable dependencies."""
    missing: list[dict[str, str]] = []
    software_version = manifest.get("software_version")
    if software_version and software_version != base_provenance()["software_version"]:
        missing.append(
            {
                "dependency": "software_version",
                "detail": f"manifest={software_version}, current={base_provenance()['software_version']}",
            }
        )
    model_manifest = manifest.get("model") or {}
    if model_manifest.get("version") != model.model_version:
        missing.append(
            {
                "dependency": "model",
                "detail": f"manifest={model_manifest.get('version')}, current={model.model_version}",
            }
        )
    observation = manifest.get("observation") or {}
    srf_id = observation.get("srf_id")
    if observation.get("kind") == "bands" and srf_id and not srf_available(str(srf_id)):
        missing.append({"dependency": "srf", "detail": f"SRF '{srf_id}' is not loaded"})
    for key, setting in (manifest.get("settings") or {}).items():
        try:
            REGISTRY.get(key)
        except ValidationError:
            missing.append({"dependency": "registry", "detail": f"unknown parameter {key}"})
        if not isinstance(setting, Mapping):
            missing.append({"dependency": "settings", "detail": f"malformed setting {key}"})

    config: dict[str, Any] | None = None
    try:
        design = ExperimentDesign.from_dict(manifest["design"])
        config = {"design_kind": design.kind, "n_cases": len(design), "seed": design.seed}
    except (KeyError, ValidationError, TypeError) as exc:
        missing.append({"dependency": "design", "detail": str(exc)})

    return {
        "reconstructable": not missing,
        "missing": missing,
        "config": config,
        "manifest_version": manifest.get("manifest_version"),
    }
