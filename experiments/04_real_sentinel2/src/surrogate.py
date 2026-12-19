"""Synthetic-PROSAIL-trained Sentinel-2 canopy-water surrogate."""
from __future__ import annotations
from pathlib import Path
import joblib
import numpy as np

FEATURE_NAMES = ("B4", "B8A", "B11", "NDII", "cos_solar_zenith", "cos_view_zenith", "cos_relative_azimuth")
MODEL_SCHEMA = "biospectra-cwc-surrogate-v1"


def calculate_indices(reflectance: np.ndarray) -> np.ndarray:
    """Return NDII, MSI and NDVI from rows in the ten-band experiment order."""
    x = np.asarray(reflectance, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 10:
        raise ValueError("reflectance must have shape (n_pixels, 10)")
    b4, b8a, b11 = x[:, 2], x[:, 7], x[:, 8]
    eps = 1e-8
    ndii = (b8a - b11) / np.maximum(np.abs(b8a + b11), eps)
    msi = b11 / np.maximum(np.abs(b8a), eps)
    ndvi = (b8a - b4) / np.maximum(np.abs(b8a + b4), eps)
    return np.column_stack((ndii, msi, ndvi))


def feature_matrix(reflectance: np.ndarray, geometry: dict) -> np.ndarray:
    """Build B4/B8A/B11/NDII plus acquisition-angle cosine features."""
    x = np.asarray(reflectance, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 10:
        raise ValueError("reflectance must have shape (n_pixels, 10)")
    required = ("tts", "tto", "psi")
    if any(k not in geometry for k in required):
        raise ValueError(f"geometry must contain {required}")
    angles = np.deg2rad([float(geometry[k]) for k in required])
    angle_features = np.cos(angles)
    ndii = calculate_indices(x)[:, 0]
    features = np.column_stack((x[:, 2], x[:, 7], x[:, 8], ndii,
                                np.tile(angle_features, (len(x), 1))))
    if not np.isfinite(features).all():
        raise ValueError("Non-finite model features")
    return features.astype(np.float32, copy=False)


def predict_ensemble(bundle: dict, features: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return ensemble mean and between-network SD (not a calibrated interval)."""
    if bundle.get("schema") != MODEL_SCHEMA:
        raise ValueError("Unsupported or incompatible CWC model artifact")
    x = np.asarray(features, dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != len(FEATURE_NAMES):
        raise ValueError(f"features must have shape (n, {len(FEATURE_NAMES)})")
    if tuple(bundle.get("feature_names", ())) != FEATURE_NAMES:
        raise ValueError("Model feature contract does not match this experiment")
    models = bundle.get("models", [])
    if len(models) < 2:
        raise ValueError("Model artifact must contain an ensemble of at least two networks")
    predictions = np.vstack([np.asarray(model.predict(x), dtype=float).reshape(-1) for model in models])
    if not np.isfinite(predictions).all():
        raise ValueError("The surrogate produced non-finite predictions")
    # PROSAIL training domain: Cw 0.0001–0.05 cm and LAI 0.05–8.
    mean = np.clip(predictions.mean(axis=0), 0.00005, 4.0)
    spread = predictions.std(axis=0, ddof=1)
    return mean.astype(np.float32), spread.astype(np.float32)


def load_surrogate(path: str | Path) -> dict:
    bundle = joblib.load(Path(path))
    if not isinstance(bundle, dict) or bundle.get("schema") != MODEL_SCHEMA:
        raise ValueError(f"Not a compatible Experiment 04 model: {path}")
    if tuple(bundle.get("feature_names", ())) != FEATURE_NAMES:
        raise ValueError("Surrogate feature schema mismatch")
    if len(bundle.get("models", [])) < 2:
        raise ValueError("Surrogate ensemble is incomplete")
    return bundle
