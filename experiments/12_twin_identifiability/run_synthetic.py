"""Run F2 PROSAIL-rendered synthetic twins and the K2 identifiability decision.

Default invocation (from the repository root)::

    PYTHONPATH=studio-app/backend/src micromamba run -n geo python \
        experiments/12_twin_identifiability/run_synthetic.py

The runner writes a fresh ``outputs/<run_id>/`` directory and refuses to
overwrite an existing explicit ``--out-dir``.  All evidence is synthetic:
PROSAIL-D rendering plus a frozen/stand-in F1 retrieval, not field or
satellite observations.

Legacy process-only smoke (the previous runner) is available with
``--legacy-smoke`` and also writes to a fresh directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

_ROOT = Path(__file__).resolve().parents[2]
# Support package-style imports regardless of the caller's working directory.
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_ROOT / "experiments" / "shared") not in sys.path:
    sys.path.insert(0, str(_ROOT / "experiments" / "shared"))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import prosail_twin as twin  # noqa: E402
from biospectra.retrieval import MLPEnsemble  # noqa: E402
from experiments.shared.retrieval_core import load_srf  # noqa: E402

DEFAULT_SRF = _ROOT / "experiments" / "shared" / "sentinel2_srf_v5" / "srf_v5_s2a_msi.csv"
DEFAULT_RETRIEVAL_MODEL = (
    _ROOT / "experiments" / "11_retrieval_mlp" / "outputs" / "frozen_s2a_20261221" / "model.joblib"
)
OUTPUTS = _ROOT / "experiments" / "12_twin_identifiability" / "outputs"


class OutputExistsError(RuntimeError):
    pass


class RunLog:
    """Timestamped log written to file and stdout."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = path.open("a", encoding="utf-8")

    def write(self, message: str, *, level: str = "INFO") -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        line = f"{stamp} [{level:5s}] {message}"
        print(line, flush=True)
        self._handle.write(line + "\n")
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()


def _package_versions() -> dict[str, str]:
    import importlib.metadata

    versions: dict[str, str] = {}
    for package in ("numpy", "scipy", "scikit-learn", "prosail", "pandas", "joblib", "python"):
        try:
            if package == "python":
                versions[package] = sys.version.split()[0]
            else:
                versions[package] = importlib.metadata.version(package)
        except Exception:  # pragma: no cover - optional package
            versions[package] = "unknown"
    return versions


def _git_info() -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            result = subprocess.run(
                ["git", *args], cwd=_ROOT, capture_output=True, text=True, check=False
            )
            return result.stdout.strip() if result.returncode == 0 else None
        except OSError:
            return None

    commit = run("rev-parse", "HEAD")
    status = run("status", "--porcelain")
    return {
        "commit": commit,
        "dirty": bool(status) if status is not None else None,
        "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
    }


def _peak_rss_mb() -> float | None:
    try:
        import resource

        return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0)
    except Exception:  # pragma: no cover - non-Linux
        return None


def train_compact_stand_in(
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
    out_path: Path,
    *,
    samples: int = 1500,
    n_models: int = 4,
    max_iter: int = 200,
    seed: int = 42,
) -> tuple[MLPEnsemble, dict[str, Any]]:
    """Train a compact deterministic stand-in when the frozen F1 artifact is absent.

    This is explicitly not F1 acceptance.  It uses the same PROSAIL-D operator
    and feature contract as F1, with a fixed seed and a small sample count.
    """
    import joblib

    from retrieval_core import sample_truths

    if samples < 100 or n_models < 2 or max_iter < 1:
        raise ValueError("stand-in requires samples>=100, n_models>=2 and max_iter>=1")
    rng = np.random.default_rng(int(seed) + 101)
    truths = sample_truths(int(samples), int(seed))
    reflectance = np.empty((int(samples), 10), dtype=np.float32)
    geometry = np.empty((int(samples), 3), dtype=float)
    targets = np.empty((int(samples), 2), dtype=np.float32)
    for index, params in enumerate(truths):
        geometry[index] = [
            rng.uniform(5.0, 60.0),
            rng.uniform(0.0, 15.0),
            rng.uniform(0.0, 180.0),
        ]
        reflectance[index] = twin.forward(
            {**params, "tts": geometry[index, 0], "tto": geometry[index, 1], "psi": geometry[index, 2]},
            srf,
        )
        targets[index] = [params["lai"], params["cw"]]
    from biospectra.retrieval import build_features

    features = build_features(reflectance, geometry)
    model = MLPEnsemble.fit(
        features,
        targets,
        n_models=int(n_models),
        hidden_neurons=5,
        seed=int(seed),
        max_iter=int(max_iter),
    )
    model.metadata.update(
        {
            "role": "twin_retrieval_stand_in",
            "evidence_scope": (
                "Compact deterministic synthetic PROSAIL-D stand-in, not F1 acceptance "
                "and not field/satellite validation."
            ),
            "training_samples": int(samples),
            "n_models": int(n_models),
            "max_iter": int(max_iter),
            "seed": int(seed),
            "srf": str(getattr(srf, "get", lambda _: None)("path", "")),
        }
    )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model.to_artifact(), out_path, compress=3)
    metadata = {
        "path": str(out_path),
        "role": "twin_retrieval_stand_in",
        "sha256": twin.sha256_file(out_path),
        "metadata": model.metadata,
    }
    return model, metadata


def load_retrieval_model(
    model_path: Path,
    *,
    srf: Mapping[str, tuple[np.ndarray, np.ndarray]],
    stand_in_out: Path,
    seed: int,
    allow_stand_in: bool = True,
) -> tuple[MLPEnsemble, dict[str, Any]]:
    """Load the frozen F1 artifact, or train and save a compact stand-in.

    The frozen model is preferred whenever it exists.  A stand-in is only used
    when the artifact is absent and ``allow_stand_in`` is true; its metadata
    says so explicitly and it is never labelled F1 acceptance.
    """
    model_path = Path(model_path)
    if model_path.exists():
        import joblib

        model = MLPEnsemble.from_artifact(joblib.load(model_path))
        metadata = {
            "path": str(model_path),
            "role": "frozen_f1",
            "sha256": twin.sha256_file(model_path),
            "metadata": model.metadata,
        }
        return model, metadata
    if not allow_stand_in:
        raise FileNotFoundError(
            f"frozen retrieval model not found: {model_path}; pass --allow-stand-in/stand-in output "
            "or provide a model"
        )
    model, metadata = train_compact_stand_in(
        srf, Path(stand_in_out), seed=seed
    )
    return model, metadata


def _sensitivity_rows(report: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    if report is None:
        return []
    return [
        {
            "parameter": name,
            "column_norm_scaled": report["column_norms_scaled"][name],
            "column_norm_unscaled": report["column_norms_unscaled"][name],
            "rank_without": report["leave_one_out_rank"][name],
            "adds_rank": report["parameter_adds_rank"][name],
        }
        for name in report["parameter_names"]
    ]


def write_sensitivity_csv(path: Path, report: Mapping[str, Any] | None) -> None:
    import pandas as pd

    pd.DataFrame(_sensitivity_rows(report)).to_csv(path, index=False)


def write_irrigation_csv(
    path: Path,
    report: Mapping[str, Any] | None,
    what_if: Mapping[str, Any] | None = None,
) -> None:
    import pandas as pd

    rows: list[dict[str, Any]] = []
    for case, candidate in (("truth", report), ("what_if_injected_pulse", what_if)):
        if candidate is None:
            continue
        for name in candidate["parameter_names"]:
            rows.append(
                {
                    "case": case,
                    "parameter": name,
                    "column_norm_scaled": candidate["column_norms_scaled"][name],
                    "column_norm_unscaled": candidate["column_norms_unscaled"][name],
                    "rank_without": candidate["leave_one_out_rank"][name],
                    "adds_rank": candidate["parameter_adds_rank"][name],
                }
            )
    pd.DataFrame(rows).to_csv(path, index=False)


def write_scenario_files(
    scenario_dir: Path,
    scenario: twin.TwinScenario,
    analysis: Mapping[str, Any],
    result: Mapping[str, np.ndarray],
) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)
    (scenario_dir / f"{scenario.name}_config.json").write_text(
        twin.canonical_json(scenario.config()) + "\n", encoding="utf-8"
    )
    report = {
        "scenario": scenario.name,
        "evidence": scenario.evidence,
        "retrieval": analysis["retrieval"],
        "state_jacobian": analysis["state_jacobian"],
        "process_parameter_jacobian": analysis["process_parameter_jacobian"],
        "irrigation_jacobian": analysis["irrigation_jacobian"],
        "irrigation_what_if": analysis["irrigation_what_if"],
        "identifiability_decision": analysis["identifiability_decision"],
        "config_sha256": analysis["config_sha256"],
    }
    (scenario_dir / f"{scenario.name}_sensitivity_report.json").write_text(
        twin.canonical_json(report) + "\n", encoding="utf-8"
    )
    write_sensitivity_csv(scenario_dir / f"{scenario.name}_state_sensitivity.csv",
                          analysis["state_jacobian"])
    write_sensitivity_csv(
        scenario_dir / f"{scenario.name}_process_parameter_sensitivity.csv",
        analysis["process_parameter_jacobian"],
    )
    write_irrigation_csv(
        scenario_dir / f"{scenario.name}_irrigation_sensitivity.csv",
        analysis["irrigation_jacobian"],
        analysis["irrigation_what_if"],
    )
    twin.write_retrieval_csv(scenario_dir / f"{scenario.name}_retrievals.csv", result)
    twin.write_observation_csv(scenario_dir / f"{scenario.name}_observations.csv", result)


def _summary_row(analysis: Mapping[str, Any]) -> dict[str, Any]:
    state = analysis["state_jacobian"]
    static = analysis["process_parameter_jacobian"]
    irrigation = analysis["irrigation_jacobian"]
    retrieval = analysis["retrieval"]
    decision = analysis["identifiability_decision"]

    def sv_list(report: Mapping[str, Any] | None) -> str:
        if report is None:
            return ""
        return ";".join(f"{v:.6g}" for v in report["singular_values_scaled"])

    def metric(label: str, key: str) -> float | None:
        value = retrieval.get(label, {}).get(key)
        return None if value is None else float(value)

    return {
        "scenario": analysis["scenario"],
        "description": analysis["description"],
        "tags": ";".join(analysis["tags"]),
        "evidence": analysis["evidence"],
        "seed": analysis["seed"],
        "days": analysis["days"],
        "n_candidate": analysis["n_candidate"],
        "n_observed": analysis["n_observed"],
        "n_missing": analysis["n_missing"],
        "missing_days": ";".join(str(d) for d in analysis["missing_days"]),
        "reflectance_noise_sigma": analysis["reflectance_noise_sigma"],
        "state_rank": state["rank"],
        "state_singular_values_scaled": sv_list(state),
        "state_condition_number": state["condition_number"],
        "state_condition_number_raw": state["condition_number_raw"],
        "state_null_space_dimension": state["null_space_dimension"],
        "process_parameter_rank": None if static is None else static["rank"],
        "process_parameter_singular_values_scaled": "" if static is None else sv_list(static),
        "irrigation_applicable": bool(irrigation["applicable"]),
        "irrigation_rank": int(irrigation["rank"]),
        "irrigation_condition_number": irrigation["condition_number"],
        "irrigation_what_if_rank": None
        if analysis["irrigation_what_if"] is None
        else int(analysis["irrigation_what_if"]["rank"]),
        "LAI_rmse": metric("LAI_m2_m2", "rmse"),
        "LAI_mae": metric("LAI_m2_m2", "mae"),
        "Cw_rmse": metric("Cw_cm", "rmse"),
        "Cw_mae": metric("Cw_cm", "mae"),
        "CWC_rmse": metric("CWC_kg_m2", "rmse"),
        "CWC_mae": metric("CWC_kg_m2", "mae"),
        "retrieval_nonpositive_fraction": retrieval.get("retrieved_nonpositive_fraction"),
        "decision_code": decision["code"],
        "cws_separable_local": decision["cws_separable_local"],
        "cw_identifiable_local": decision["cw_identifiable_local"],
        "s_identifiable_local": decision["s_identifiable_local"],
        "cwc_identifiable_local": decision["cwc_identifiable_local"],
        "irrigation_identifiable": decision["irrigation_identifiable"],
        "irrigation_claim_justified": decision["irrigation_claim_justified"],
        "k2_fallback_applies": decision["k2_fallback_applies"],
        "fallback_action": decision["fallback_action"],
        "config_sha256": analysis["config_sha256"],
    }


def execute_f2(
    *,
    out_dir: Path,
    seed: int,
    quick: bool,
    retrieval_model: Path,
    srf_path: Path,
    stand_in_out: Path,
    allow_stand_in: bool = True,
    compute_static: bool = True,
    relative_tolerance: float = twin.DEFAULT_RELATIVE_TOLERANCE,
    condition_limit: float = twin.DEFAULT_CONDITION_LIMIT,
    log: RunLog | None = None,
) -> dict[str, Any]:
    """Run all scenarios into a fresh temporary directory, then atomically rename."""
    started = time.perf_counter()
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise OutputExistsError(f"output directory already exists: {out_dir}")
    tmp_dir = out_dir.parent / f"{out_dir.name}.tmp-{os.getpid()}"
    if tmp_dir.exists():
        raise OutputExistsError(f"temporary output directory already exists: {tmp_dir}")
    tmp_dir.mkdir(parents=True)
    # The log lives inside tmp_dir so the atomic rename below moves it into the
    # final output directory. RunLog.__init__ mkdirs its parent, so it must point
    # at tmp_dir, not out_dir: out_dir must stay absent until os.replace.
    log = log or RunLog(tmp_dir / "run.log")

    try:
        log.write(f"run_id={out_dir.name} seed={seed} quick={quick} out={out_dir}")
        srf = load_srf(srf_path)
        # If the stand-in artifact belongs inside the final run directory,
        # write it under tmp_dir and let the final atomic rename publish it.
        requested_stand_in = Path(stand_in_out)
        try:
            stand_in_relative = requested_stand_in.relative_to(out_dir)
        except ValueError:
            effective_stand_in = requested_stand_in
            published_stand_in = requested_stand_in
        else:
            effective_stand_in = tmp_dir / stand_in_relative
            published_stand_in = out_dir / stand_in_relative
        model, model_metadata = load_retrieval_model(
            Path(retrieval_model),
            srf=srf,
            stand_in_out=effective_stand_in,
            seed=seed,
            allow_stand_in=allow_stand_in,
        )
        if model_metadata.get("role") == "twin_retrieval_stand_in":
            model_metadata["path"] = str(published_stand_in)
        log.write(
            f"retrieval_model role={model_metadata['role']} path={model_metadata['path']} "
            f"sha256={model_metadata['sha256'][:16]}..."
        )
        scenarios = twin.build_scenarios(seed, quick=quick)
        config_hash = twin.sha256_json([scenario.config() for scenario in scenarios])
        log.write(f"scenarios={len(scenarios)} config_hash={config_hash}")

        analyses: list[dict[str, Any]] = []
        results: list[Mapping[str, np.ndarray]] = []
        for index, scenario in enumerate(scenarios, start=1):
            log.write(f"[{index}/{len(scenarios)}] analyse {scenario.name}")
            analysis, result = twin.analyse_scenario(
                scenario,
                model,
                srf,
                relative_tolerance=relative_tolerance,
                compute_static=compute_static,
                condition_limit=condition_limit,
            )
            analyses.append(analysis)
            results.append(result)
            write_scenario_files(tmp_dir / "scenarios", scenario, analysis, result)
            decision = analysis["identifiability_decision"]
            log.write(
                f"    rank={analysis['state_jacobian']['rank']}/3 "
                f"irr_rank={analysis['irrigation_jacobian']['rank']} "
                f"decision={decision['code']} k2_fallback={decision['k2_fallback_applies']}",
                level="INFO",
            )

        aggregate = twin.aggregate_decisions(analyses)
        table = [_summary_row(analysis) for analysis in analyses]
        elapsed = time.perf_counter() - started
        metadata = {
            "experiment": "12_twin_identifiability",
            "phase": "F2",
            "gate": "K2",
            "run_id": out_dir.name,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "status": "complete",
            "command": " ".join(sys.argv),
            "cwd": str(_ROOT),
            "environment": "micromamba geo",
            "python_executable": sys.executable,
            "python_version": sys.version.split()[0],
            "package_versions": _package_versions(),
            "git": _git_info(),
            "seed_master": int(seed),
            "scenario_seeds": {s.name: int(s.seed) for s in scenarios},
            "config_version": 1,
            "config_hash": config_hash,
            "quick": bool(quick),
            "retrieval_model": model_metadata,
            "srf": {
                "path": str(srf_path),
                "sha256": twin.sha256_file(Path(srf_path)),
                "bands": list(twin.load_srf and ()) or None,
            },
            "relative_tolerance": float(relative_tolerance),
            "condition_limit": float(condition_limit),
            "compute_static_jacobian": bool(compute_static),
            "elapsed_seconds": round(elapsed, 3),
            "peak_rss_mb": _peak_rss_mb(),
            "platform": platform.platform(),
            "n_scenarios": len(scenarios),
            "evidence": twin.DEFAULT_EVIDENCE,
            "limitations": [
                "All truth, reflectance, geometry and retrieval results are synthetic.",
                "No field, satellite or ground-truth data are used.",
                "Local sensitivity rank is not global identifiability.",
                "The frozen F1 model is an underpowered synthetic holdout model "
                "(LAI R2 ~0.64, Cw R2 ~0.72 in its own locked test), not F2 acceptance.",
                "Retrieval ensemble spread is not a calibrated prediction interval.",
                "Process parameters are illustrative; static-parameter rank is sensitivity, "
                "not estimability without priors/regularization.",
            ],
            "outputs": {
                "summary_json": "summary.json",
                "scenario_table_csv": "scenarios.csv",
                "run_metadata_json": "run_metadata.json",
                "retrieval_model_json": "retrieval_model.json",
                "per_scenario_directory": "scenarios/",
            },
        }
        # Fill the SRF band list without a redundant load.
        metadata["srf"]["bands"] = list(srf.keys())
        (tmp_dir / "run_metadata.json").write_text(
            json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        (tmp_dir / "retrieval_model.json").write_text(
            json.dumps(model_metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        import pandas as pd

        pd.DataFrame(table).to_csv(tmp_dir / "scenarios.csv", index=False)
        summary = {
            "experiment": "12_twin_identifiability",
            "phase": "F2",
            "gate": "K2",
            "run_id": out_dir.name,
            "created_utc": metadata["created_utc"],
            "seed_master": int(seed),
            "quick": bool(quick),
            "config_hash": config_hash,
            "retrieval_model": {
                "path": model_metadata["path"],
                "role": model_metadata["role"],
                "sha256": model_metadata["sha256"],
            },
            "n_scenarios": len(analyses),
            "scenarios": analyses,
            "scenario_table": table,
            "aggregate": aggregate,
            "elapsed_seconds": round(elapsed, 3),
            "peak_rss_mb": metadata["peak_rss_mb"],
            "evidence": twin.DEFAULT_EVIDENCE,
            "limitations": metadata["limitations"],
        }
        (tmp_dir / "summary.json").write_text(
            json.dumps(twin._jsonable(summary), indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        log.write(
            f"complete: aggregate={aggregate['overall_decision']} "
            f"fallback_scenarios={aggregate['k2_fallback_scenarios']} elapsed={elapsed:.2f}s"
        )
        if out_dir.exists():
            raise OutputExistsError(f"output directory appeared during run: {out_dir}")
        os.replace(tmp_dir, out_dir)
        return summary
    except BaseException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def _default_out_dir(quick: bool) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    git = _git_info()
    short = (git.get("commit") or "nogit")[:8]
    prefix = "f2_quick_" if quick else "f2_"
    return OUTPUTS / f"{prefix}{stamp}_{short}"


def _fresh_default(out_dir: Path) -> Path:
    if not out_dir.exists():
        return out_dir
    for suffix in range(1, 1000):
        candidate = out_dir.with_name(f"{out_dir.name}_{suffix}")
        if not candidate.exists():
            return candidate
    raise OutputExistsError(f"could not find a fresh output directory near {out_dir}")


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="fresh output directory (refuses if it exists)")
    parser.add_argument("--seed", type=int, default=42, help="master seed (default: 42)")
    parser.add_argument("--quick", action="store_true", help="small 6-scenario run for tests/CLI")
    parser.add_argument("--legacy-smoke", action="store_true",
                        help="run the old process-only sensitivity smoke in a fresh directory")
    parser.add_argument("--retrieval-model", type=Path, default=DEFAULT_RETRIEVAL_MODEL,
                        help="frozen F1 model.joblib (or stand-in training source)")
    parser.add_argument("--srf", type=Path, default=DEFAULT_SRF, help="Sentinel-2A SRF CSV")
    parser.add_argument("--stand-in-out", type=Path, default=None,
                        help="output path for a compact retrieval stand-in (default: run dir)")
    parser.add_argument("--allow-stand-in", action="store_true", default=True,
                        help="train a compact stand-in if the frozen model is absent (default: true)")
    parser.add_argument("--no-stand-in", dest="allow_stand_in", action="store_false",
                        help="fail instead of training a stand-in")
    parser.add_argument("--no-static-jacobian", action="store_true",
                        help="skip the 9-parameter process-sensitivity Jacobian (faster)")
    parser.add_argument("--relative-tolerance", type=float, default=twin.DEFAULT_RELATIVE_TOLERANCE,
                        help="singular-value relative tolerance for numerical rank")
    parser.add_argument("--condition-limit", type=float, default=twin.DEFAULT_CONDITION_LIMIT,
                        help="condition-number limit for practical identifiability")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    log: RunLog | None = None
    tmp_dir: Path | None = None
    try:
        if args.legacy_smoke:
            out_dir = args.out_dir or (
                OUTPUTS / f"legacy_smoke_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
            )
            if args.out_dir is None:
                out_dir = _fresh_default(out_dir)
            elif out_dir.exists():
                raise OutputExistsError(f"output directory already exists: {out_dir}")
            out_dir.parent.mkdir(parents=True, exist_ok=True)
            log = RunLog(out_dir / "run.log")
            log.write(f"legacy process-only smoke out={out_dir} seed={args.seed}")
            payload = twin.run_legacy_smoke(out_dir, seed=args.seed)
            log.write("legacy smoke complete")
            print(json.dumps(payload, indent=2, allow_nan=False))
            return 0

        out_dir = args.out_dir or _fresh_default(_default_out_dir(args.quick))
        if args.out_dir is not None and out_dir.exists():
            raise OutputExistsError(f"output directory already exists: {out_dir}")
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        # RunLog is created inside execute_f2 after its own existence check:
        # RunLog.__init__ mkdirs out_dir, which would make that check raise.
        stand_in_out = args.stand_in_out or (out_dir / "retrieval_model_stand_in.joblib")
        summary = execute_f2(
            out_dir=out_dir,
            seed=args.seed,
            quick=args.quick,
            retrieval_model=args.retrieval_model,
            srf_path=args.srf,
            stand_in_out=stand_in_out,
            allow_stand_in=args.allow_stand_in,
            compute_static=not args.no_static_jacobian,
            relative_tolerance=args.relative_tolerance,
            condition_limit=args.condition_limit,
            log=log,
        )
        print(json.dumps(summary["aggregate"], indent=2, allow_nan=False))
        return 0
    except OutputExistsError as exc:
        if log is not None:
            log.write(str(exc), level="ERROR")
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - CLI must report a clean failure
        if log is not None:
            log.write(f"run failed: {type(exc).__name__}: {exc}", level="ERROR")
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if log is not None:
            log.close()


if __name__ == "__main__":
    raise SystemExit(main())