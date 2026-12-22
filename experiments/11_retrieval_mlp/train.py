"""Train the F1 compact LAI/Cw MLP ensemble on synthetic PROSAIL-D."""
from __future__ import annotations
import argparse
import hashlib
import json
import platform
import resource
import sys
import time
from pathlib import Path
import joblib
import numpy as np
import prosail
import scipy
import sklearn
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "shared"))
from retrieval_core import forward, load_srf, sample_truths  # noqa: E402
from biospectra.retrieval import MLPEnsemble, build_features  # noqa: E402

def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _metric_block(truth: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    return {
        "rmse": float(np.sqrt(mean_squared_error(truth, pred))),
        "mae": float(mean_absolute_error(truth, pred)),
        "r2": float(r2_score(truth, pred)),
        "bias": float(np.mean(pred - truth)),
    }

def run(args: argparse.Namespace) -> dict[str, object]:
    started = time.perf_counter()
    if args.samples < 100:
        raise ValueError("--samples must be >= 100")
    if args.models < 2 or args.max_iter < 1:
        raise ValueError("--models>=2 and --max-iter>=1 required")
    if args.out.exists():
        raise FileExistsError(f"Refusing to overwrite existing model artifact: {args.out}")
    report_path = args.out.with_suffix(".training.json")
    if report_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing training report: {report_path}")
    srf_sha256 = _file_sha256(args.srf)
    srf = load_srf(args.srf)
    truths = sample_truths(args.samples, args.seed)
    rng = np.random.default_rng(args.seed + 101)
    reflectance = np.empty((args.samples, 10), np.float32)
    geometry = np.empty((args.samples, 3), np.float64)
    targets = np.empty((args.samples, 2), np.float32)
    for index, params in enumerate(truths):
        geometry[index] = [rng.uniform(5, 60), rng.uniform(0, 15), rng.uniform(0, 180)]
        reflectance[index] = forward({**params, "tts": geometry[index, 0],
            "tto": geometry[index, 1], "psi": geometry[index, 2]}, srf)
        targets[index] = [params["lai"], params["cw"]]
        if (index + 1) % 5000 == 0 or index + 1 == args.samples:
            print(f"PROSAIL {index + 1}/{args.samples}", flush=True)
    features = build_features(reflectance, geometry)
    order = rng.permutation(args.samples)
    train_end, validation_end = int(args.samples * .70), int(args.samples * .85)
    train_ids, validation_ids, test_ids = order[:train_end], order[train_end:validation_end], order[validation_end:]
    model = MLPEnsemble.fit(features[train_ids], targets[train_ids], n_models=args.models,
        hidden_neurons=5, seed=args.seed, max_iter=args.max_iter)
    member_iters = []
    for est in model.estimators:
        mlp = est.regressor_.steps[-1][1]
        member_iters.append(int(getattr(mlp, "n_iter_", -1)))
    metrics: dict[str, object] = {}
    metrics_median: dict[str, object] = {}
    for label, ids in (("validation", validation_ids), ("locked_test", test_ids)):
        out = model.predict(features[ids])
        pred_mean = out["mean"]
        pred_median = np.median(out["members"], axis=0)
        cwc_true = 10.0 * targets[ids, 0].astype(np.float64) * targets[ids, 1].astype(np.float64)
        cwc_members = 10.0 * out["members"][:, :, 0] * out["members"][:, :, 1]
        metrics[label] = {
            "LAI": _metric_block(targets[ids, 0], pred_mean[:, 0]),
            "Cw_cm": _metric_block(targets[ids, 1], pred_mean[:, 1]),
            "CWC_green_kg_m2": _metric_block(cwc_true, out["cwc_green_mean_kg_m2"]),
            "physical_valid_fraction": float(np.mean(out["physical_valid"])),
        }
        metrics_median[label] = {
            "LAI": _metric_block(targets[ids, 0], pred_median[:, 0]),
            "Cw_cm": _metric_block(targets[ids, 1], pred_median[:, 1]),
            "CWC_green_kg_m2": _metric_block(cwc_true, np.median(cwc_members, axis=0)),
        }
    peak_rss_kb = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    model.metadata.update({
        "seed": args.seed, "prosail_version": "D", "srf": str(args.srf), "srf_sha256": srf_sha256,
        "synthetic_sample_count": args.samples,
        "split": {"train": len(train_ids), "validation": len(validation_ids), "locked_test": len(test_ids)},
        "convergence": {
            "member_n_iter": member_iters,
            "members_hitting_max_iter": sum(1 for n in member_iters if n >= args.max_iter),
        },
        "metrics": metrics,
        "metrics_median_members": metrics_median,
        "runtime_env": {
            "python": platform.python_version(),
            "executable": sys.executable,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "sklearn": sklearn.__version__,
            "prosail": getattr(prosail, "__version__", "unknown"),
            "joblib": joblib.__version__,
            "peak_rss_kb": peak_rss_kb,
        },
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "evidence_scope": "synthetic PROSAIL-D holdout only; no field or satellite validation",
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model.to_artifact(), args.out, compress=3)
    report_path.write_text(json.dumps(model.metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return {"model": str(args.out), "report": str(report_path), **model.metadata}

def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--samples", type=int, default=80460)
    p.add_argument("--models", type=int, default=12)
    p.add_argument("--max-iter", type=int, default=500)
    p.add_argument("--seed", type=int, default=42)
    return p

if __name__ == "__main__":
    print(json.dumps(run(parser().parse_args()), indent=2, allow_nan=False), flush=True)
