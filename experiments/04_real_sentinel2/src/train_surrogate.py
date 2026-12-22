"""Train the Experiment 04 CWC surrogate once using synthetic PROSAIL-D spectra."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import warnings
import joblib
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "experiments" / "shared"))
sys.path.insert(0, str(HERE))
from retrieval_core import forward, load_srf, sample_truths
from surrogate import FEATURE_NAMES, MODEL_SCHEMA, feature_matrix


def train(args):
    started = time.monotonic()
    if args.samples < 120:
        raise ValueError("--samples must be at least 120")
    if args.ensemble_size < 2:
        raise ValueError("--ensemble-size must be at least 2")
    srf = load_srf(args.srf)
    truths = sample_truths(args.samples, args.seed)
    rng = np.random.default_rng(args.seed + 17)
    x = np.empty((args.samples, len(FEATURE_NAMES)), dtype=np.float32)
    y = np.empty(args.samples, dtype=np.float32)
    print(f"Generating {args.samples:,} PROSAIL-D samples...", flush=True)
    for i, params in enumerate(truths):
        geometry = {"tts": float(rng.uniform(5, 60)), "tto": float(rng.uniform(0, 15)),
                    "psi": float(rng.uniform(0, 180))}
        simulated = forward({**params, **geometry}, srf)
        x[i] = feature_matrix(simulated.reshape(1, -1), geometry)[0]
        y[i] = float(params["cw"]) * float(params["lai"]) * 10.0
        if (i + 1) % 5000 == 0 or i + 1 == args.samples:
            print(f"PROSAIL samples: {i + 1:,}/{args.samples:,} | "
                  f"{time.monotonic() - started:.0f}s", flush=True)

    order = rng.permutation(args.samples)
    train_end = int(args.samples * (2.0 / 3.0))
    train_ids, valid_ids = order[:train_end], order[train_end:]
    models, validation_predictions = [], []
    print(f"Training {args.ensemble_size} small MLPs (5 hidden neurons each)...", flush=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        for index in range(args.ensemble_size):
            model = make_pipeline(
                StandardScaler(),
                MLPRegressor(hidden_layer_sizes=(5,), activation="tanh", solver="adam",
                             alpha=1e-4, batch_size=256, learning_rate_init=0.003,
                             max_iter=300, early_stopping=True, validation_fraction=0.1,
                             n_iter_no_change=20, random_state=args.seed + index),
            )
            model.fit(x[train_ids], y[train_ids])
            models.append(model)
            validation_predictions.append(model.predict(x[valid_ids]))
            print(f"MLP {index + 1}/{args.ensemble_size}: {model[-1].n_iter_} iterations",
                  flush=True)

    prediction = np.vstack(validation_predictions).mean(axis=0)
    metrics = {
        "synthetic_validation_r2": float(r2_score(y[valid_ids], prediction)),
        "synthetic_validation_rmse_kg_m2": float(np.sqrt(mean_squared_error(y[valid_ids], prediction))),
        "synthetic_validation_mae_kg_m2": float(mean_absolute_error(y[valid_ids], prediction)),
        "synthetic_validation_n": int(len(valid_ids)),
    }
    srf_bytes = Path(args.srf).read_bytes()
    srf_sha256 = hashlib.sha256(srf_bytes).hexdigest()
    metadata = {
        "synthetic_samples": int(args.samples), "training_samples": int(len(train_ids)),
        "validation_samples": int(len(valid_ids)), "ensemble_size": int(args.ensemble_size),
        "hidden_layer_sizes": [5], "seed": int(args.seed),
        "srf_path": str(args.srf), "srf_sha256": srf_sha256,
        "sampling": "Latin-hypercube over shared PROSAIL parameter bounds; random scene angles",
        "geometry_ranges_deg": {"tts": [5, 60], "tto": [0, 15], "psi": [0, 180]},
        "metrics": metrics,
        "validation_scope": "synthetic PROSAIL-D holdout only; not field or satellite validation",
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }
    bundle = {"schema": MODEL_SCHEMA, "feature_names": FEATURE_NAMES,
              "target": "PROSAIL-D leaf canopy water content (kg m-2)",
              "models": models, "metadata": metadata}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, args.out, compress=3)
    report = args.out.with_suffix(".training.json")
    report.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps({"model": str(args.out), "report": str(report), **metadata}, indent=2),
          flush=True)
    return bundle


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--samples", type=int, default=80460)
    p.add_argument("--ensemble-size", type=int, default=12)
    p.add_argument("--seed", type=int, default=42)
    return p


if __name__ == "__main__":
    train(parser().parse_args())
