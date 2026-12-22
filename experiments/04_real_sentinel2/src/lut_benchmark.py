"""CPU benchmark: PROSAIL-D LUT nearest-neighbour retrieval vs Experiment 04 MLP."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
from scipy.spatial import cKDTree
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "experiments" / "shared"))
sys.path.insert(0, str(HERE))

from retrieval_core import forward, load_srf, sample_truths
from surrogate import feature_matrix, load_surrogate, predict_ensemble


def cwc_target(params: dict) -> float:
    """Leaf-canopy CWC in kg m-2; excludes stem and sheath water."""
    return float(params["cw"]) * float(params["lai"]) * 10.0


def build_lut(samples: int, seed: int, srf: dict) -> tuple[np.ndarray, np.ndarray]:
    """Generate an 80,460-entry (by default) Sentinel-2 feature-space LUT."""
    truths = sample_truths(samples, seed)
    rng = np.random.default_rng(seed + 17)
    x = np.empty((samples, 7), dtype=np.float32)
    y = np.empty(samples, dtype=np.float32)
    started = time.perf_counter()
    for i, params in enumerate(truths):
        geometry = {
            "tts": float(rng.uniform(5, 60)),
            "tto": float(rng.uniform(0, 15)),
            "psi": float(rng.uniform(0, 180)),
        }
        reflectance = forward({**params, **geometry}, srf)
        x[i] = feature_matrix(reflectance.reshape(1, -1), geometry)[0]
        y[i] = cwc_target(params)
        if (i + 1) % 5000 == 0 or i + 1 == samples:
            print(f"LUT generation: {i + 1:,}/{samples:,}", flush=True)
    print(f"LUT generation time: {time.perf_counter() - started:.1f}s", flush=True)
    return x, y


def generate_holdout(samples: int, seed: int, srf: dict) -> tuple[np.ndarray, np.ndarray]:
    """Generate independent PROSAIL cases shared by LUT and MLP evaluation."""
    truths = sample_truths(samples, seed)
    rng = np.random.default_rng(seed + 17)
    x = np.empty((samples, 7), dtype=np.float32)
    y = np.empty(samples, dtype=np.float32)
    for i, params in enumerate(truths):
        geometry = {
            "tts": float(rng.uniform(5, 60)),
            "tto": float(rng.uniform(0, 15)),
            "psi": float(rng.uniform(0, 180)),
        }
        reflectance = forward({**params, **geometry}, srf)
        x[i] = feature_matrix(reflectance.reshape(1, -1), geometry)[0]
        y[i] = cwc_target(params)
    return x, y


def lut_predict(train_x: np.ndarray, train_y: np.ndarray, query_x: np.ndarray):
    """Standardized 1-NN lookup; returns predictions, fit time and query time."""
    scaler = StandardScaler()
    fit_started = time.perf_counter()
    train_z = scaler.fit_transform(train_x)
    tree = cKDTree(train_z)
    fit_seconds = time.perf_counter() - fit_started
    query_started = time.perf_counter()
    distances, indices = tree.query(scaler.transform(query_x), k=1, workers=1)
    query_seconds = time.perf_counter() - query_started
    return train_y[indices], distances, fit_seconds, query_seconds


def metrics(truth: np.ndarray, prediction: np.ndarray) -> dict:
    return {
        "mae_kg_m2": float(mean_absolute_error(truth, prediction)),
        "rmse_kg_m2": float(np.sqrt(mean_squared_error(truth, prediction))),
        "r2": float(r2_score(truth, prediction)),
    }


def run(args) -> dict:
    args.out.mkdir(parents=True, exist_ok=True)
    srf = load_srf(args.srf)
    lut_x, lut_y = build_lut(args.samples, args.seed, srf)
    lut_path = args.out / "cwc_lut.npz"
    np.savez_compressed(lut_path, features=lut_x, cwc_kg_m2=lut_y)

    test_x, test_y = generate_holdout(args.test_samples, args.seed + 100_003, srf)
    lut_pred, distances, index_seconds, lookup_seconds = lut_predict(lut_x, lut_y, test_x)

    model = load_surrogate(args.model)
    mlp_started = time.perf_counter()
    mlp_pred, mlp_spread = predict_ensemble(model, test_x)
    mlp_seconds = time.perf_counter() - mlp_started

    report = {
        "experiment": "04_lut_vs_surrogate",
        "method": "standardized 1-nearest-neighbour in seven-dimensional feature space",
        "srf_path": str(args.srf),
        "srf_sha256": hashlib.sha256(Path(args.srf).read_bytes()).hexdigest(),
        "lut_entries": int(len(lut_y)),
        "test_samples": int(len(test_y)),
        "features": ["B4", "B8A", "B11", "NDII", "cos_solar_zenith",
                     "cos_view_zenith", "cos_relative_azimuth"],
        "target": "leaf-canopy CWC (kg m-2)",
        "lut": {
            **metrics(test_y, lut_pred),
            "index_build_seconds": float(index_seconds),
            "lookup_seconds": float(lookup_seconds),
            "lookup_pixels_per_second": float(len(test_y) / max(lookup_seconds, 1e-12)),
            "mean_standardized_neighbour_distance": float(np.mean(distances)),
            "artifact": lut_path.name,
            "raw_array_bytes": int(lut_x.nbytes + lut_y.nbytes),
        },
        "mlp_ensemble": {
            **metrics(test_y, mlp_pred),
            "prediction_seconds": float(mlp_seconds),
            "pixels_per_second": float(len(test_y) / max(mlp_seconds, 1e-12)),
            "mean_ensemble_spread_kg_m2": float(np.mean(mlp_spread)),
        },
        "fairness": (
            "Both methods are evaluated on the same independent synthetic PROSAIL-D "
            "holdout. The LUT has its own requested number of entries; the MLP is "
            "the pre-trained Experiment 04 artifact. This is synthetic internal "
            "consistency, not independent field or real-satellite validation."
        ),
        "seed": int(args.seed),
    }
    report_path = args.out / "benchmark.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    return report


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True,
                   help="trained Experiment 04 cwc_surrogate.joblib")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--samples", type=int, default=80460)
    p.add_argument("--test-samples", type=int, default=5000)
    p.add_argument("--seed", type=int, default=42)
    return p


if __name__ == "__main__":
    args = parser().parse_args()
    if args.samples < 100 or args.test_samples < 10:
        raise SystemExit("--samples must be >=100 and --test-samples >=10")
    run(args)
