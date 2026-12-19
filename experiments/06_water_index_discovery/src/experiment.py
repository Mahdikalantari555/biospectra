"""Experiment 06: PROSAIL-informed Sentinel-2 water-index discovery.

CPU-first pipeline:
  06A target/SRF audit -> 06B baselines -> 06C local sensitivities
  -> 06D constrained symbolic-basis regression -> 06E falsification.
No field-validation claim is made by this synthetic experiment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import Lasso
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve()
EXP_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[3]
SHARED = REPO_ROOT / "experiments" / "shared"
sys.path.insert(0, str(SHARED))
from retrieval_core import (  # noqa: E402
    BANDS, BOUNDS, DEFAULTS, WAVELENGTHS, cwc_kg_m2, forward, load_srf, sample_truths
)

BAND_INDEX = {name: i for i, name in enumerate(BANDS)}
NUISANCE = ("lai", "cab", "car", "cm", "n", "rsoil", "psoil", "lidfa", "hspot")
SENSITIVITY_PARAMETERS = ("cw", "lai", "cab", "cm", "rsoil", "lidfa")
EPS = 1e-8


def safe_ratio(a: np.ndarray, b: np.ndarray, eps: float = EPS) -> np.ndarray:
    """Numerically protected a/b; preserves sign of non-zero denominator."""
    den = np.asarray(b, dtype=float)
    den_safe = np.where(np.abs(den) < eps, np.where(den < 0, -eps, eps), den)
    return np.asarray(a, dtype=float) / den_safe


def normalized_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return safe_ratio(a - b, a + b)


def build_indices(reflectance: np.ndarray) -> pd.DataFrame:
    """Compute named, explicitly defined Sentinel-2 indices from (..., 10) bands."""
    x = np.asarray(reflectance, dtype=float)
    if x.ndim != 2 or x.shape[1] != len(BANDS):
        raise ValueError(f"Expected (n, {len(BANDS)}) reflectance matrix")
    b = {name: x[:, i] for name, i in BAND_INDEX.items()}
    nir, swir1, swir2 = b["B8A"], b["B11"], b["B12"]
    return pd.DataFrame({
        "NDMI_B8A_B11": normalized_difference(nir, swir1),
        "NDWI_B8A_B12": normalized_difference(nir, swir2),
        "MSI_B11_B8A": safe_ratio(swir1, nir),
        # Gao GVMI definition, with the published additive constants.
        "GVMI_B8A_B11": safe_ratio((nir + 0.1) - (swir1 + 0.02),
                                    (nir + 0.1) + (swir1 + 0.02)),
        # Hunt NMDI form: (NIR - (SWIR1 - SWIR2))/(NIR + (SWIR1 - SWIR2)).
        "NMDI_B8A_B11_B12": safe_ratio(nir - (swir1 - swir2),
                                        nir + (swir1 - swir2)),
        "NDVI_B8A_B4": normalized_difference(b["B8A"], b["B4"]),
        "NDRE_B8A_B5": normalized_difference(b["B8A"], b["B5"]),
        "NDRE_B8A_B6": normalized_difference(b["B8A"], b["B6"]),
        "NDRE_B8A_B7": normalized_difference(b["B8A"], b["B7"]),
    })


def targets_from_parameters(params: list[dict[str, float]], reference_cwc: float | None = None) -> pd.DataFrame:
    """Create distinct synthetic targets. relative_cwc is dimensionless, not RWC."""
    cw = np.asarray([p["cw"] for p in params], dtype=float)
    lai = np.asarray([p["lai"] for p in params], dtype=float)
    ewt_g_cm2 = cw  # PROSAIL Cw is equivalent water thickness in cm; 1 cm water = 1 g cm-2.
    cwc = np.asarray([cwc_kg_m2(v, l) for v, l in zip(cw, lai)], dtype=float)
    ref = float(reference_cwc if reference_cwc is not None else np.median(cwc))
    if not np.isfinite(ref) or ref <= 0:
        raise ValueError("relative CWC reference must be finite and positive")
    return pd.DataFrame({
        "cw_cm": cw,
        "ewt_g_cm2": ewt_g_cm2,
        "lai": lai,
        "cwc_kg_m2": cwc,
        "relative_cwc": cwc / ref,
    })


def make_design(n: int, seed: int, srf: dict, noise_sigma: float = 0.0,
                parameter_ranges: dict | None = None,
                relative_reference_cwc: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """Independent LHS design; each row is one latent PROSAIL parameter vector."""
    params = sample_truths(n, seed)
    if parameter_ranges:
        # Optional range overrides are explicit and validated against shared bounds.
        rng = np.random.default_rng(seed + 100_003)
        for p in params:
            for key, (lo, hi) in parameter_ranges.items():
                base_lo, base_hi = BOUNDS[key]
                if not (base_lo <= lo < hi <= base_hi):
                    raise ValueError(f"Invalid override for {key}: {(lo, hi)}")
                p[key] = float(rng.uniform(lo, hi))
    spectra = np.vstack([forward(p, srf) for p in params])
    if noise_sigma:
        spectra = spectra + np.random.default_rng(seed + 17).normal(0.0, noise_sigma, spectra.shape)
    spectra = np.clip(spectra, -0.1, 1.2)
    latent = pd.DataFrame(params)
    targets = targets_from_parameters(params, reference_cwc=relative_reference_cwc)
    return latent, targets, spectra


def audit_srf(srf_path: Path, srf: dict) -> dict:
    """Structural SRF audit; provenance is supplied by the tracked ESA SRF README."""
    checks = {}
    for band in BANDS:
        wave, response = srf[band]
        checks[band] = {
            "n": int(len(wave)),
            "wavelength_min_nm": float(np.min(wave)),
            "wavelength_max_nm": float(np.max(wave)),
            "strictly_increasing": bool(np.all(np.diff(wave) > 0)),
            "finite_nonnegative_response": bool(np.isfinite(response).all() and np.all(response >= 0)),
            "integral": float(np.trapezoid(response, wave)),
        }
        if not checks[band]["strictly_increasing"] or not checks[band]["finite_nonnegative_response"] or checks[band]["integral"] <= 0:
            raise ValueError(f"SRF audit failed for {band}")
    digest = hashlib.sha256(srf_path.read_bytes()).hexdigest()
    return {
        "path": str(srf_path),
        "sha256": digest,
        "bands": checks,
        "status": "PASS",
        "provenance_note": "Use the repository's ESA Sentinel-2 MSI SRF v5 provenance record; this structural audit does not independently authenticate the source workbook.",
    }


def _feature_matrix(indices: pd.DataFrame, reflectance: np.ndarray) -> tuple[pd.DataFrame, dict]:
    """Compact symbolic grammar: base features, pair products, protected ratios, squares."""
    raw = pd.DataFrame(reflectance, columns=[f"R_{b}" for b in BANDS])
    base = pd.concat([raw, indices], axis=1)
    names = list(base.columns)
    # Build the complete feature dictionary before constructing the frame.
    # Repeated DataFrame column insertion fragments memory and slows Lasso fitting.
    columns = {name: base[name].to_numpy(copy=False) for name in names}
    selected = [
        "R_B8A", "R_B11", "R_B12", "R_B5", "R_B6", "R_B7",
        "NDMI_B8A_B11", "NDWI_B8A_B12", "MSI_B11_B8A",
        "GVMI_B8A_B11", "NMDI_B8A_B11_B12",
        "NDVI_B8A_B4", "NDRE_B8A_B5", "NDRE_B8A_B6", "NDRE_B8A_B7",
    ]
    for name in selected:
        columns[f"sq({name})"] = base[name].to_numpy() ** 2
    for i, left in enumerate(selected):
        for right in selected[i + 1:]:
            columns[f"({left})*({right})"] = (
                base[left].to_numpy() * base[right].to_numpy()
            )
    ratio_pairs = [
        ("NDMI_B8A_B11", "NDRE_B8A_B5"),
        ("NDWI_B8A_B12", "NDRE_B8A_B5"),
        ("NDMI_B8A_B11", "NDVI_B8A_B4"),
        ("R_B11", "R_B8A"),
        ("R_B12", "R_B8A"),
    ]
    for left, right in ratio_pairs:
        columns[f"({left})/({right})"] = safe_ratio(
            base[left].to_numpy(), base[right].to_numpy()
        )
    out = pd.DataFrame(columns, index=base.index)
    out = out.replace([np.inf, -np.inf], np.nan)
    out = out.loc[:, out.notna().all(axis=0)]
    metadata = {"base_features": names, "generated_features": list(out.columns),
                "grammar": "linear terms + squares + pairwise products + selected protected ratios"}
    return out, metadata


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    rho = (spearmanr(y_true, y_pred).statistic
           if len(y_true) > 2 and np.std(y_true) > EPS and np.std(y_pred) > EPS
           else np.nan)
    return {
        "n": int(len(y_true)),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(math.sqrt(mean_squared_error(y_true, y_pred))),
        "bias": float(np.mean(y_pred - y_true)),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else None,
        "spearman": float(rho) if np.isfinite(rho) else None,
    }


def fit_baseline_calibrations(indices: pd.DataFrame, targets: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Fit each 1-D baseline calibration on training data only."""
    y = targets["cwc_kg_m2"].to_numpy()
    calibrations = {}
    for name in indices:
        values = indices[name].to_numpy()
        design = np.column_stack([np.ones(len(values)), values])
        coef, *_ = np.linalg.lstsq(design, y, rcond=None)
        calibrations[name] = (float(coef[0]), float(coef[1]))
    return calibrations


def baseline_benchmark(indices: pd.DataFrame, targets: pd.DataFrame, split: str,
                       calibrations: dict[str, tuple[float, float]]) -> pd.DataFrame:
    rows = []
    y = targets["cwc_kg_m2"].to_numpy()
    for name in indices:
        values = indices[name].to_numpy()
        intercept, slope = calibrations[name]
        pred = intercept + slope * values
        row = {"split": split, "model": name, "formula": name, **_metrics(y, pred)}
        row["slope"] = float(slope)
        row["intercept"] = float(intercept)
        rows.append(row)
    return pd.DataFrame(rows)


def _symbolic_fit(x_train: pd.DataFrame, y_train: np.ndarray,
                  x_val: pd.DataFrame, y_val: np.ndarray,
                  alphas: tuple[float, ...] = (1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1)) -> dict:
    """Sparse symbolic-basis regression; expression is a sparse sum of grammar terms."""
    scaler = StandardScaler()
    xt = scaler.fit_transform(x_train.to_numpy())
    xv = scaler.transform(x_val.to_numpy())
    best = None
    sweep = []
    for alpha in alphas:
        model = Lasso(alpha=alpha, max_iter=100_000, tol=1e-4, selection="cyclic")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            model.fit(xt, y_train)
        converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
        pred = model.predict(xv)
        score = _metrics(y_val, pred)
        active_count = int(np.count_nonzero(model.coef_))
        sweep.append({"alpha": float(alpha), "validation_rmse": score["rmse"],
                      "active_terms": active_count, "converged": converged,
                      "iterations": int(model.n_iter_),
                      "dual_gap": float(model.dual_gap_)})
        # A non-converged optimizer result is never eligible for model selection.
        if not converged:
            continue
        key = (score["rmse"], active_count)
        if best is None or key < best["key"]:
            best = {"key": key, "alpha": alpha, "model": model, "metrics": score,
                    "scaler": scaler, "feature_names": list(x_train.columns)}
    if best is None:
        raise RuntimeError("No symbolic Lasso candidate converged; increase sample size or regularization.")
    pareto = [
        row for row in sweep
        if row["converged"] and not any(
            other["converged"]
            and other["validation_rmse"] <= row["validation_rmse"]
            and other["active_terms"] <= row["active_terms"]
            and (other["validation_rmse"] < row["validation_rmse"]
                 or other["active_terms"] < row["active_terms"])
            for other in sweep
        )
    ]
    coef = best["model"].coef_
    active = np.flatnonzero(np.abs(coef) > 1e-10)
    terms = []
    for idx in active:
        terms.append({
            "term": best["feature_names"][int(idx)],
            "standardized_coefficient": float(coef[idx]),
            "mean": float(best["scaler"].mean_[idx]),
            "scale": float(best["scaler"].scale_[idx]),
        })
    return {
        "alpha": float(best["alpha"]),
        "alpha_sweep": sweep,
        "pareto_frontier": pareto,
        "intercept": float(best["model"].intercept_),
        "validation_metrics": best["metrics"],
        "n_active_terms": len(terms),
        "terms": terms,
        "feature_names": best["feature_names"],
        "scaler_mean": best["scaler"].mean_.tolist(),
        "scaler_scale": best["scaler"].scale_.tolist(),
        "coefficients": best["model"].coef_.tolist(),
        "model": best["model"],
        "scaler": best["scaler"],
    }


def _predict_symbolic(fit: dict, features: pd.DataFrame) -> np.ndarray:
    selected = features.reindex(columns=fit["feature_names"])
    return fit["model"].predict(fit["scaler"].transform(selected.to_numpy()))


def _partial_corr(x: np.ndarray, y: np.ndarray, controls: np.ndarray) -> float:
    """Pearson correlation of residuals after least-squares removal of controls."""
    controls = np.asarray(controls, float)
    design = np.column_stack([np.ones(len(controls)), controls])
    rx = x - design @ np.linalg.lstsq(design, x, rcond=None)[0]
    ry = y - design @ np.linalg.lstsq(design, y, rcond=None)[0]
    if np.std(rx) < EPS or np.std(ry) < EPS:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def paired_bootstrap_difference(y: np.ndarray, candidate: np.ndarray,
                                baseline: np.ndarray, seed: int,
                                n_boot: int = 2000) -> dict:
    """Paired row bootstrap for candidate-minus-baseline error differences."""
    y = np.asarray(y, float)
    candidate = np.asarray(candidate, float)
    baseline = np.asarray(baseline, float)
    if not (y.shape == candidate.shape == baseline.shape) or y.ndim != 1 or len(y) < 2:
        raise ValueError("Paired bootstrap inputs must be same-length 1-D arrays.")
    rng = np.random.default_rng(seed)
    n = len(y)
    delta_rmse = np.empty(n_boot, dtype=float)
    delta_mae = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        ix = rng.integers(0, n, size=n)
        ec = candidate[ix] - y[ix]
        eb = baseline[ix] - y[ix]
        delta_rmse[i] = np.sqrt(np.mean(ec ** 2)) - np.sqrt(np.mean(eb ** 2))
        delta_mae[i] = np.mean(np.abs(ec)) - np.mean(np.abs(eb))
    return {
        "definition": "candidate error minus baseline error; negative favours candidate",
        "n_bootstrap": int(n_boot),
        "seed": int(seed),
        "delta_rmse_mean": float(delta_rmse.mean()),
        "delta_rmse_ci95": [float(v) for v in np.quantile(delta_rmse, [0.025, 0.975])],
        "delta_mae_mean": float(delta_mae.mean()),
        "delta_mae_ci95": [float(v) for v in np.quantile(delta_mae, [0.025, 0.975])],
    }


def sensitivity_report(latent: pd.DataFrame, targets: pd.DataFrame,
                       indices: pd.DataFrame) -> pd.DataFrame:
    """Observational/conditional sensitivity summary; not a causal derivative."""
    rows = []
    nuisance = latent[[c for c in NUISANCE if c in latent.columns]].to_numpy()
    y = targets["cwc_kg_m2"].to_numpy()
    for name in indices.columns:
        x = indices[name].to_numpy()
        rho = (spearmanr(x, y).statistic
               if np.std(x) > EPS and np.std(y) > EPS else np.nan)
        partial = _partial_corr(x, y, nuisance)
        rows.append({"feature": name, "spearman_cwc": float(rho),
                     "partial_pearson_cwc_given_nuisance": partial,
                     "mean": float(np.mean(x)), "std": float(np.std(x))})
    return pd.DataFrame(rows).sort_values("partial_pearson_cwc_given_nuisance",
                                          key=lambda s: s.abs(), ascending=False)


def paired_local_sensitivity(base_params: list[dict], srf: dict, n: int, seed: int) -> pd.DataFrame:
    """Finite-difference reflectance response while varying one latent parameter at a time."""
    rng = np.random.default_rng(seed)
    chosen = rng.choice(len(base_params), size=min(n, len(base_params)), replace=False)
    rows = []
    for sample_id in chosen:
        base = dict(base_params[int(sample_id)])
        for parameter in SENSITIVITY_PARAMETERS:
            lo, hi = BOUNDS[parameter]
            delta = max((hi - lo) * 0.01, 1e-5)
            low = dict(base); high = dict(base)
            low[parameter] = max(lo, base[parameter] - delta)
            high[parameter] = min(hi, base[parameter] + delta)
            width = high[parameter] - low[parameter]
            if width <= 0:
                continue
            r_low = forward(low, srf)
            r_high = forward(high, srf)
            deriv = (r_high - r_low) / width
            rows.append({"sample": int(sample_id), "parameter": parameter,
                         "delta_parameter": float(width),
                         "mean_abs_dreflectance_per_unit": float(np.mean(np.abs(deriv))),
                         **{f"dR_{band}": float(deriv[i]) for i, band in enumerate(BANDS)}})
    return pd.DataFrame(rows)


def robustness_test(fit: dict, srf: dict, n: int, seed: int,
                    noise_levels: tuple[float, ...],
                    srf_variants: dict[str, dict] | None = None) -> pd.DataFrame:
    """Frozen-expression falsification on independent draws; no refitting on perturbation arms."""
    params = sample_truths(n, seed)
    clean = np.vstack([forward(p, srf) for p in params])
    targets = targets_from_parameters(params)
    rows = []

    def score_arm(name: str, observed: np.ndarray, level: float = 1.0,
                  target_frame: pd.DataFrame = targets) -> None:
        observed = np.clip(np.asarray(observed, float), -0.1, 1.2)
        features, _ = _feature_matrix(build_indices(observed), observed)
        pred = _predict_symbolic(fit, features)
        rows.append({"perturbation": name, "level": float(level),
                     **_metrics(target_frame["cwc_kg_m2"].to_numpy(), pred)})

    for noise in noise_levels:
        observed = clean.copy()
        if noise:
            observed += np.random.default_rng(seed + int(noise * 1e7) + 71).normal(0, noise, clean.shape)
        score_arm("white_reflectance_noise", observed, noise)

    # Geometry: same biophysical target, changed illumination/view geometry.
    changed = []
    for p in params:
        q = dict(p)
        q["tts"] = float(np.clip(q.get("tts", 30.0) + 8.0, 0, 80))
        q["tto"] = float(np.clip(q.get("tto", 0.0) + 5.0, 0, 20))
        q["psi"] = float(np.clip(q.get("psi", 0.0) + 25.0, 0, 180))
        changed.append(q)
    score_arm("geometry_shift_tts8_tto5_psi25",
              np.vstack([forward(p, srf) for p in changed]))

    # Soil/background mismatch while preserving Cw and LAI labels.
    soil_changed = []
    for p in params:
        q = dict(p)
        q["rsoil"] = float(np.clip(q["rsoil"] * 1.5, *BOUNDS["rsoil"]))
        q["psoil"] = float(np.clip(q["psoil"] + 0.2, *BOUNDS["psoil"]))
        soil_changed.append(q)
    score_arm("soil_background_shift", np.vstack([forward(p, srf) for p in soil_changed]))

    # Leaf structural/biochemical mismatch; labels remain the original Cw x LAI.
    structure_changed = []
    for p in params:
        q = dict(p)
        q["n"] = float(np.clip(q["n"] + 0.35, *BOUNDS["n"]))
        q["cm"] = float(np.clip(q["cm"] * 1.5, *BOUNDS["cm"]))
        structure_changed.append(q)
    score_arm("leaf_structure_shift", np.vstack([forward(p, srf) for p in structure_changed]))

    # Joint-distribution shift: impose a positive Cw-LAI rank correlation not present
    # in the independent LHS training design; recompute the true CWC labels.
    correlated = [dict(p) for p in params]
    cw_sorted = sorted(p["cw"] for p in params)
    lai_order = sorted(range(len(params)), key=lambda i: params[i]["lai"])
    for rank, sample_index in enumerate(lai_order):
        correlated[sample_index]["cw"] = cw_sorted[rank]
    correlated_targets = targets_from_parameters(correlated)
    score_arm("cw_lai_positive_rank_correlation_shift",
              np.vstack([forward(p, srf) for p in correlated]),
              target_frame=correlated_targets)

    # Official Sentinel-2A/B/C SRF differences, if sibling v5 files are present.
    for platform, variant_srf in (srf_variants or {}).items():
        observed = np.vstack([forward(p, variant_srf) for p in params])
        score_arm(f"official_srf_{platform.lower()}", observed)
    return pd.DataFrame(rows)


def apply_candidate_raster(reflectance_path: Path, candidate_path: Path,
                           output_path: Path) -> dict:
    """Apply a frozen candidate to a 10-band S2 BOA stack in bounded raster windows."""
    try:
        import rasterio
    except ImportError as exc:
        raise RuntimeError("Raster application requires rasterio; install the experiment raster extra in geo.") from exc
    if reflectance_path.resolve() == output_path.resolve():
        raise ValueError("Output GeoTIFF must not overwrite the input reflectance stack.")
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {output_path}")
    if not reflectance_path.is_file() or not candidate_path.is_file():
        raise FileNotFoundError("Reflectance input or candidate JSON does not exist.")
    payload = json.loads(candidate_path.read_text(encoding="utf-8"))
    if payload.get("target") != "green_canopy_CWC_kg_m2":
        raise ValueError("Candidate JSON is not a green-canopy CWC model.")
    terms = payload.get("terms", [])
    if not terms:
        raise ValueError("Candidate JSON contains no active symbolic terms.")
    with rasterio.open(reflectance_path) as src:
        if src.count != len(BANDS):
            raise ValueError(f"Expected {len(BANDS)} bands in order {BANDS}; got {src.count}")
        if any(src.descriptions[i] and src.descriptions[i] != BANDS[i] for i in range(len(BANDS))):
            raise ValueError(f"Band descriptions do not match {BANDS}: {src.descriptions}")
        profile = src.profile.copy()
        profile.update(count=1, dtype="float32", nodata=-9999.0, compress="deflate")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(output_path, "w", **profile) as dst:
            for _, window in src.block_windows(1):
                cube = src.read(window=window, out_dtype="float32")
                valid = np.all(np.isfinite(cube), axis=0)
                if src.nodata is not None:
                    valid &= np.all(cube != src.nodata, axis=0)
                valid &= np.all((cube >= -0.1) & (cube <= 1.2), axis=0)
                out = np.full(valid.shape, -9999.0, dtype=np.float32)
                if np.any(valid):
                    flat = cube.reshape(len(BANDS), -1).T
                    selected = flat[valid.ravel()]
                    features, _ = _feature_matrix(build_indices(selected), selected)
                    prediction = np.full(len(selected), float(payload["intercept"]), dtype=float)
                    for term in terms:
                        name = term["term"]
                        if name not in features:
                            raise ValueError(f"Candidate feature {name!r} is not available in the raster feature grammar.")
                        prediction += float(term["standardized_coefficient"]) * (
                            features[name].to_numpy() - float(term["mean"])
                        ) / float(term["scale"])
                    out.ravel()[valid.ravel()] = prediction.astype(np.float32)
                dst.write(out, 1, window=window)
            dst.set_band_description(1, "Synthetic_CWC_candidate_kg_m2")
            dst.update_tags(
                target="green-leaf CWC (kg m-2 ground)",
                model_source=str(candidate_path),
                evidence="PROSAIL synthetic training only; not field validated",
                interpretation="Exploratory application; values outside the training domain may be unreliable",
            )
    return {"output": str(output_path), "target": "green-leaf CWC kg m-2",
            "evidence": "synthetic-only; no field validation"}


def _write_json(path: Path, data: dict) -> None:
    def clean(obj):
        if isinstance(obj, dict): return {str(k): clean(v) for k, v in obj.items() if k != "model" and k != "scaler"}
        if isinstance(obj, (list, tuple)): return [clean(v) for v in obj]
        if isinstance(obj, (np.integer,)): return int(obj)
        if isinstance(obj, (np.floating,)): return float(obj) if np.isfinite(obj) else None
        if isinstance(obj, float) and not math.isfinite(obj): return None
        if isinstance(obj, Path): return str(obj)
        return obj
    path.write_text(json.dumps(clean(data), indent=2, allow_nan=False), encoding="utf-8")


def run(args: argparse.Namespace) -> dict:
    started = time.monotonic()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    srf = load_srf(args.srf)
    match = re.search(r"s2([abc])", args.srf.name.lower())
    if match and args.srf_platform != f"S2{match.group(1).upper()}":
        raise ValueError(f"--srf-platform {args.srf_platform} conflicts with SRF filename {args.srf.name}")
    srf_audit = audit_srf(args.srf, srf)
    _write_json(out / "srf_audit.json", srf_audit)

    # Independent designs by construction; noisy replicas are never shared across splits.
    train_latent, train_y, train_r = make_design(args.samples, args.seed, srf)
    relative_reference = float(train_y["cwc_kg_m2"].median())
    val_latent, val_y, val_r = make_design(
        args.validation_samples, args.seed + 10_000, srf,
        relative_reference_cwc=relative_reference)
    test_latent, test_y, test_r = make_design(
        args.test_samples, args.seed + 20_000, srf,
        relative_reference_cwc=relative_reference)

    train_idx = build_indices(train_r)
    val_idx = build_indices(val_r)
    test_idx = build_indices(test_r)
    baseline_calibrations = fit_baseline_calibrations(train_idx, train_y)
    baseline = pd.concat([
        baseline_benchmark(train_idx, train_y, "train", baseline_calibrations),
        baseline_benchmark(val_idx, val_y, "validation", baseline_calibrations),
        baseline_benchmark(test_idx, test_y, "locked_test", baseline_calibrations),
    ], ignore_index=True)
    baseline.to_csv(out / "baseline_benchmark.csv", index=False)

    train_features, grammar = _feature_matrix(train_idx, train_r)
    val_features, _ = _feature_matrix(val_idx, val_r)
    test_features, _ = _feature_matrix(test_idx, test_r)
    fit = _symbolic_fit(train_features, train_y["cwc_kg_m2"].to_numpy(),
                        val_features, val_y["cwc_kg_m2"].to_numpy())
    test_pred = _predict_symbolic(fit, test_features)
    symbolic_test = _metrics(test_y["cwc_kg_m2"].to_numpy(), test_pred)
    symbolic_test["model"] = "sparse_symbolic_basis"
    symbolic_test["alpha"] = fit["alpha"]
    symbolic_test["n_active_terms"] = fit["n_active_terms"]
    validation_baselines = baseline[baseline["split"] == "validation"].sort_values("rmse")
    best_baseline_name = str(validation_baselines.iloc[0]["model"])
    best_baseline_intercept, best_baseline_slope = baseline_calibrations[best_baseline_name]
    best_baseline_pred = (best_baseline_intercept
                          + best_baseline_slope * test_idx[best_baseline_name].to_numpy())
    best_baseline_metrics = _metrics(test_y["cwc_kg_m2"].to_numpy(), best_baseline_pred)
    paired_comparison = paired_bootstrap_difference(
        test_y["cwc_kg_m2"].to_numpy(), test_pred, best_baseline_pred,
        seed=args.seed + 50_000)
    model_comparison = {
        "baseline_selected_on_validation": best_baseline_name,
        "baseline_locked_test_metrics": best_baseline_metrics,
        "symbolic_locked_test_metrics": symbolic_test,
        "paired_bootstrap": paired_comparison,
        "interpretation": "A negative candidate-minus-baseline error difference favours the symbolic candidate. The locked test is not used for model selection.",
    }
    _write_json(out / "model_comparison.json", model_comparison)
    _write_json(out / "symbolic_candidate.json", {
        "target": "green_canopy_CWC_kg_m2",
        "validation_metrics": fit["validation_metrics"],
        "locked_test_metrics": symbolic_test,
        "alpha": fit["alpha"], "intercept": fit["intercept"],
        "alpha_sweep": fit["alpha_sweep"], "pareto_frontier": fit["pareto_frontier"],
        "n_active_terms": fit["n_active_terms"], "terms": fit["terms"],
        "grammar": grammar,
        "warning": "Sparse symbolic-basis regression (linear combination of enumerated terms), not unrestricted genetic-programming symbolic regression.",
    })

    sens_idx = pd.concat([train_idx, val_idx], ignore_index=True)
    sens_y = pd.concat([train_y, val_y], ignore_index=True)
    sens_latent = pd.concat([train_latent, val_latent], ignore_index=True)
    sensitivity_report(sens_latent, sens_y, sens_idx).to_csv(out / "feature_sensitivity.csv", index=False)
    if args.sensitivity_samples:
        base_params = train_latent.to_dict(orient="records")
        paired_local_sensitivity(base_params, srf, args.sensitivity_samples,
                                 args.seed + 30_000).to_csv(out / "local_parameter_sensitivity.csv", index=False)

    srf_variants = {}
    for platform_name in ("S2B", "S2C"):
        sibling_name = re.sub(r"s2[a-c]", platform_name.lower(), args.srf.name, count=1)
        sibling = args.srf.with_name(sibling_name)
        if sibling.is_file() and sibling.resolve() != args.srf.resolve():
            srf_variants[platform_name] = load_srf(sibling)
    robustness = robustness_test(fit, srf, args.robustness_samples, args.seed + 40_000,
                                 tuple(args.noise_levels), srf_variants=srf_variants)
    robustness.to_csv(out / "robustness.csv", index=False)

    # Target comparison: train one independent sparse model per target; all evaluated on locked test.
    target_rows = []
    target_fits = {}
    for target in ("ewt_g_cm2", "cwc_kg_m2", "relative_cwc"):
        if target == "cwc_kg_m2":
            tf = fit
            pred = test_pred
        else:
            tf = _symbolic_fit(train_features, train_y[target].to_numpy(),
                               val_features, val_y[target].to_numpy())
            pred = _predict_symbolic(tf, test_features)
        metrics = _metrics(test_y[target].to_numpy(), pred)
        target_rows.append({"target": target, **metrics,
                            "alpha": tf["alpha"], "active_terms": tf["n_active_terms"]})
        target_fits[target] = {
            "alpha": tf["alpha"], "intercept": tf["intercept"],
            "alpha_sweep": tf["alpha_sweep"],
            "validation_metrics": tf["validation_metrics"],
            "locked_test_metrics": metrics, "n_active_terms": tf["n_active_terms"],
            "terms": tf["terms"], "pareto_frontier": tf["pareto_frontier"],
        }
    pd.DataFrame(target_rows).to_csv(out / "target_comparison.csv", index=False)
    _write_json(out / "target_candidates.json", target_fits)

    elapsed = time.monotonic() - started
    metadata = {
        "experiment": "06_water_index_discovery",
        "status": "executed_synthetic",
        "seed": args.seed,
        "sample_counts": {"train": args.samples, "validation": args.validation_samples,
                          "locked_test": args.test_samples, "robustness": args.robustness_samples},
        "sensitivity_samples": args.sensitivity_samples,
        "parameter_design": "independent Latin hypercube over uniform shared PROSAIL retrieval bounds",
        "parameter_bounds": {key: list(value) for key, value in BOUNDS.items()},
        "fixed_geometry_degrees": {key: DEFAULTS[key] for key in ("tts", "tto", "psi")},
        "srf_audit": srf_audit,
        "srf_platform": args.srf_platform,
        "official_srf_variants_tested": list(srf_variants),
        "python": sys.version,
        "platform": platform.platform(),
        "elapsed_seconds": round(elapsed, 3),
        "target_definition": "CWC_green = Cw_cm * LAI * 10; green-leaf water only; excludes stems and sheaths.",
        "target_units": {"cw_cm": "cm", "ewt_g_cm2": "g cm-2", "cwc_kg_m2": "kg m-2 ground", "relative_cwc": "dimensionless ratio to training-design median CWC"},
        "split_policy": "Independent LHS designs with distinct seeds; no noisy replica leakage. Baseline affine calibrations and relative-CWC reference are fitted on training only and reused unchanged on validation/test.",
        "relative_cwc_training_reference_kg_m2": relative_reference,
        "symbolic_method": "Lasso over enumerated physically restricted basis terms; not unrestricted GP.",
        "symbolic_locked_test": symbolic_test,
        "model_comparison": model_comparison,
        "target_comparison": target_rows,
        "limitations": [
            "All target labels are generated by PROSAIL; results measure internal recovery within the selected forward-model domain.",
            "No independent field EWT/CWC validation is included.",
            "Relative_CWC is a synthetic normalized canopy-water ratio, not physiological RWC.",
            "CWC excludes stalk and sheath water.",
            "Geometry perturbation is a controlled synthetic test, not a sensor/platform validation.",
            "The locked test is used once for final reporting; do not retune on its results.",
        ],
    }
    _write_json(out / "run_metadata.json", metadata)
    return metadata


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srf", type=Path, default=SHARED / "sentinel2_srf_v5" / "srf_v5_s2a_msi.csv")
    p.add_argument("--srf-platform", choices=("S2A", "S2B", "S2C"), default="S2A")
    p.add_argument("--samples", type=int, default=512, help="independent training LHS samples")
    p.add_argument("--validation-samples", type=int, default=256)
    p.add_argument("--test-samples", type=int, default=512, help="locked final synthetic test")
    p.add_argument("--robustness-samples", type=int, default=256)
    p.add_argument("--sensitivity-samples", type=int, default=32, help="paired local perturbation bases; 0 disables")
    p.add_argument("--noise-levels", type=float, nargs="+", default=(0.0, 0.001, 0.003, 0.005))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, help="new output directory for discovery run")
    p.add_argument("--apply-reflectance", type=Path, help="apply a frozen candidate to a 10-band BOA GeoTIFF")
    p.add_argument("--candidate-json", type=Path, help="symbolic_candidate.json from a completed discovery run")
    p.add_argument("--apply-out", type=Path, help="output GeoTIFF path for frozen candidate application")
    return p


def main() -> None:
    args = parser().parse_args()
    if args.apply_reflectance is not None:
        if args.candidate_json is None or args.apply_out is None:
            raise SystemExit("--apply-reflectance requires --candidate-json and --apply-out")
        result = apply_candidate_raster(args.apply_reflectance, args.candidate_json, args.apply_out)
        print(json.dumps(result, indent=2))
        return
    for name in ("samples", "validation_samples", "test_samples", "robustness_samples"):
        if getattr(args, name) < 8:
            raise SystemExit(f"--{name.replace('_', '-')} must be >= 8")
    if args.sensitivity_samples < 0 or any(v < 0 for v in args.noise_levels):
        raise SystemExit("Sensitivity count and noise levels must be non-negative")
    if args.out is None:
        raise SystemExit("--out is required for a discovery run")
    if not args.srf.is_file():
        raise SystemExit(f"SRF file not found: {args.srf}")
    result = run(args)
    print(json.dumps({k: v for k, v in result.items()
                       if k in ("status", "elapsed_seconds", "symbolic_locked_test",
                                "model_comparison", "target_comparison")}, indent=2))


if __name__ == "__main__":
    main()
