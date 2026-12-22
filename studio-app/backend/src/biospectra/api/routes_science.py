"""Science endpoints: inversion, diagnostics, uncertainty and experiments."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from biospectra.api.deps import JOBS, MODEL, STORE, srf_available, srf_lookup
from biospectra.api.schemas import (
    DiagnosticsRequest,
    ExperimentRequest,
    InversionRequest,
    ReconstructRequest,
    UncertaintyRequest,
)
from biospectra.api.service import build_optimizer, build_observation, build_problem, build_settings
from biospectra.core.errors import BioSpectraError, ValidationError
from biospectra.core.provenance import utc_now_iso
from biospectra.exports.scientific import export_experiment, export_inversion, write_json_artifact
from biospectra.experiments.runner import reconstruct_check, run_experiment
from biospectra.inversion.hybrid import invert
from biospectra.uncertainty.multistart import multistart
from biospectra.uncertainty.profile import profile_likelihood

router = APIRouter(tags=["science"])


def _sync_record(
    run_id: str,
    kind: str,
    result: dict[str, Any],
    artifacts: list[str],
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    record = {
        "run_id": run_id,
        "kind": kind,
        "state": "succeeded",
        "created_at": now,
        "started_at": now,
        "finished_at": now,
        "progress": 1.0,
        "message": "انجام شد",
        "logs": [{"ts": now, "level": "info", "message": "اجرای همگام"}],
        "error": None,
        "result": result,
        "artifacts": artifacts,
        "metadata": dict(metadata or {}),
        "exclusive_key": None,
    }
    STORE.save(record)
    return record


def _new_run_id(kind: str) -> str:
    import time
    import uuid

    return f"{kind}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"


# --- inversion -------------------------------------------------------------


def _execute_inversion(payload: InversionRequest, run_id: str, ctx: Any = None) -> dict[str, Any]:
    if ctx is not None:
        ctx.check_cancelled()
        ctx.progress(0.05, "ساخت مسئله وارون‌سازی")
    problem = build_problem(
        payload.observation.model_dump(),
        {key: item.model_dump() for key, item in payload.settings.items()},
        srf_id=payload.srf_id,
        allow_exploratory=payload.allow_exploratory,
    )
    config = build_optimizer(payload.optimizer.to_config_dict() if payload.optimizer else {})
    result = invert(
        problem,
        config,
        run_id=run_id,
        compute_diagnostics=payload.compute_diagnostics,
        ctx=ctx,
    )
    if ctx is not None:
        ctx.check_cancelled()
        ctx.progress(0.95, "ذخیره خروجی‌های علمی")
    artifacts = export_inversion(STORE, result)
    if ctx is not None:
        for name in artifacts:
            ctx.add_artifact(name)
    return {"result": result.to_dict(), "artifacts": artifacts}


@router.post("/inversions")
def create_inversion(payload: InversionRequest) -> dict:
    run_id = _new_run_id("inv")
    metadata = {"title": payload.title or "وارون‌سازی"}
    if payload.wait:
        try:
            outcome = _execute_inversion(payload, run_id)
        except BioSpectraError as exc:
            raise
        return _sync_record(
            run_id, "inversion", outcome["result"], outcome["artifacts"], metadata
        )
    try:
        return JOBS.submit(
            "inversion",
            lambda ctx: _execute_inversion(payload, run_id, ctx),
            metadata=metadata,
            run_id=run_id,
        )
    except BioSpectraError as exc:
        raise


# --- diagnostics -----------------------------------------------------------


@router.post("/diagnostics")
def diagnostics(payload: DiagnosticsRequest) -> dict:
    from biospectra.diagnostics.jacobian import jacobian_diagnostics

    try:
        problem = build_problem(
            payload.observation.model_dump(),
            {key: item.model_dump() for key, item in payload.settings.items()},
            srf_id=payload.srf_id,
            allow_exploratory=payload.allow_exploratory,
        )
        if payload.estimates is not None:
            unknown = set(payload.estimates) - set(problem.free.ids)
            if unknown:
                raise ValidationError(
                    f"پارامترهای ناشناخته در estimates: {', '.join(sorted(unknown))}"
                )
            vector = problem.free.pack(payload.estimates)
        else:
            vector = problem.free.initial
        return {"diagnostics": jacobian_diagnostics(problem, vector)}
    except BioSpectraError as exc:
        raise


# --- uncertainty -----------------------------------------------------------


def _execute_uncertainty(payload: UncertaintyRequest, run_id: str, ctx: Any = None) -> dict[str, Any]:
    if ctx is not None:
        ctx.check_cancelled()
        ctx.progress(0.05, "آماده‌سازی تحلیل عدم‌قطعیت")
    problem = build_problem(
        payload.observation.model_dump(),
        {key: item.model_dump() for key, item in payload.settings.items()},
        srf_id=payload.srf_id,
        allow_exploratory=payload.allow_exploratory,
    )
    estimates = payload.estimates
    if estimates is not None:
        unknown = set(estimates) - set(problem.free.ids)
        if unknown:
            raise ValidationError(
                f"پارامترهای ناشناخته در estimates: {', '.join(sorted(unknown))}"
            )
        vector = problem.free.pack(estimates)
    else:
        vector = problem.free.initial
        estimates = {key: float(value) for key, value in zip(problem.free.ids, vector)}

    config = build_optimizer(payload.optimizer.to_config_dict() if payload.optimizer else {})
    outcome: dict[str, Any] = {"run_id": run_id, "kind": "uncertainty", "estimates": estimates}
    artifacts: list[str] = []

    has_ms = "multistart" in payload.analyses
    has_prof = "profile" in payload.analyses

    if has_ms:
        ms_range = (0.05, 0.45) if has_prof else (0.05, 0.95)
        payload_ms = multistart(
            problem,
            config,
            n_starts=payload.multistart.n_starts,
            seed=payload.multistart.seed,
            ctx=ctx,
            progress_range=ms_range,
        )
        outcome["multistart"] = payload_ms
        ms_art = write_json_artifact(STORE, run_id, "multistart.json", payload_ms)
        artifacts.append(ms_art)
        if ctx is not None:
            ctx.add_artifact(ms_art)

    if has_prof:
        requested = payload.profile.parameter_ids or list(problem.free.ids)
        profiles: dict[str, Any] = {}
        start_frac = 0.45 if has_ms else 0.05
        span = (0.95 - start_frac) / max(len(requested), 1)
        for idx, param_id in enumerate(requested):
            if ctx is not None:
                ctx.check_cancelled()
            p0 = start_frac + idx * span
            p1 = start_frac + (idx + 1) * span
            profile_result = profile_likelihood(
                problem,
                param_id,
                estimates,
                n_steps=payload.profile.n_steps,
                threshold=payload.profile.threshold,
                config=config,
                run_id=run_id,
                ctx=ctx,
                progress_range=(p0, p1),
            )
            profiles[param_id] = profile_result
            prof_art = write_json_artifact(
                STORE, run_id, f"profile_{param_id}.json", profile_result
            )
            artifacts.append(prof_art)
            if ctx is not None:
                ctx.add_artifact(prof_art)
        outcome["profiles"] = profiles

    outcome["labels"] = {
        "uncertainty": "خروجی‌ها روش‌محور و موضعی‌اند؛ برچسب «پسین» به کار نرفته است."
    }
    return {"result": outcome, "artifacts": artifacts}


@router.post("/uncertainty")
def uncertainty(payload: UncertaintyRequest) -> dict:
    run_id = _new_run_id("unc")
    metadata = {"title": "تحلیل عدم‌قطعیت"}
    if payload.wait:
        try:
            outcome = _execute_uncertainty(payload, run_id)
        except BioSpectraError as exc:
            raise
        return _sync_record(
            run_id, "uncertainty", outcome["result"], outcome["artifacts"], metadata
        )
    try:
        return JOBS.submit(
            "uncertainty",
            lambda ctx: _execute_uncertainty(payload, run_id, ctx),
            metadata=metadata,
            run_id=run_id,
        )
    except BioSpectraError as exc:
        raise


# --- experiments -----------------------------------------------------------


def _experiment_body(payload: ExperimentRequest) -> dict[str, Any]:
    return {
        "settings": {key: item.model_dump() for key, item in payload.settings.items()},
        "observation": {
            "kind": payload.observation.kind,
            "srf_id": payload.srf_id,
            "allow_exploratory": payload.allow_exploratory,
        },
        "design": payload.design,
        "optimizer": payload.optimizer.to_config_dict() if payload.optimizer else {},
    }


def _execute_experiment(payload: ExperimentRequest, run_id: str, ctx: Any = None) -> dict[str, Any]:
    body = _experiment_body(payload)
    outcome = run_experiment(
        body, model=MODEL, srf_lookup=srf_lookup, run_id=run_id, ctx=ctx
    )
    artifacts = export_experiment(STORE, outcome)
    return {"result": outcome, "artifacts": artifacts}


@router.post("/experiments")
def experiments(payload: ExperimentRequest) -> dict:
    run_id = _new_run_id("exp")
    metadata = {"title": payload.title or "آزمایش خودکار"}
    if payload.wait:
        try:
            outcome = _execute_experiment(payload, run_id)
        except BioSpectraError as exc:
            raise
        return _sync_record(
            run_id, "experiment", outcome["result"], outcome["artifacts"], metadata
        )
    try:
        return JOBS.submit(
            "experiment",
            lambda ctx: _execute_experiment(payload, run_id, ctx),
            metadata=metadata,
            run_id=run_id,
        )
    except BioSpectraError as exc:
        raise


@router.post("/experiments/reconstruct")
def experiments_reconstruct(payload: ReconstructRequest) -> dict:
    try:
        return reconstruct_check(payload.manifest, model=MODEL, srf_available=srf_available)
    except BioSpectraError as exc:
        raise
