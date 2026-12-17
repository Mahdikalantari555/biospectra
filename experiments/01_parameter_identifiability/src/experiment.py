"""Experiment 01: synthetic Sentinel-2 identifiability of PROSAIL Cw and Cab.

This module deliberately separates spectral-response handling and diagnostics
from the optional PROSAIL forward model so core tests can run without PROSAIL.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import qmc

BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
WAVELENGTH_NM = np.arange(400.0, 2501.0, 1.0)

# Broad exploratory ranges, not calibrated crop-specific priors.
PARAMETER_RANGES = {
    "Cw": (0.005, 0.030),       # PROSPECT equivalent water thickness; check package units
    "Cab": (10.0, 80.0),        # commonly microgram / cm2
    "LAI": (0.2, 6.0),          # m2 leaf / m2 ground
    "N": (1.0, 2.5),            # PROSPECT structure parameter
    "Cm": (0.002, 0.020),       # dry matter content; check package units
    "lidfa": (30.0, 70.0),      # mean leaf inclination parameter (degrees)
    "hspot": (0.01, 0.50),
    "psoil": (0.0, 1.0),
}
TARGETS = ("Cw", "Cab")
DEFAULT_FIXED = {
    "Cw": 0.015, "Cab": 40.0, "LAI": 3.0, "N": 1.5, "Cm": 0.008,
    "lidfa": 50.0, "hspot": 0.10, "psoil": 0.5,
}


def load_srf(path: str | Path, expected_bands: Iterable[str] = BANDS) -> dict:
    """Load SRF CSV with columns band,wavelength_nm,response."""
    frame = pd.read_csv(path)
    required = {"band", "wavelength_nm", "response"}
    missing_cols = required.difference(frame.columns)
    if missing_cols:
        raise ValueError(f"SRF CSV missing columns: {sorted(missing_cols)}")
    frame = frame.dropna(subset=["band", "wavelength_nm", "response"]).copy()
    frame["band"] = frame["band"].astype(str)
    frame["wavelength_nm"] = pd.to_numeric(frame["wavelength_nm"], errors="raise")
    frame["response"] = pd.to_numeric(frame["response"], errors="raise")
    if (frame["response"] < 0).any():
        raise ValueError("SRF response values must be non-negative.")
    result = {}
    for band, group in frame.groupby("band"):
        group = group.sort_values("wavelength_nm")
        wave = group["wavelength_nm"].to_numpy(dtype=float)
        response = group["response"].to_numpy(dtype=float)
        if len(wave) < 2 or np.any(np.diff(wave) <= 0):
            raise ValueError(f"SRF band {band} needs >=2 unique sorted wavelengths.")
        if not np.isfinite(response).all() or np.trapezoid(response, wave) <= 0:
            raise ValueError(f"SRF band {band} has invalid/zero response.")
        result[band] = (wave, response)
    missing = set(expected_bands).difference(result)
    if missing:
        raise ValueError(f"SRF is missing required bands: {sorted(missing)}")
    return result


def gaussian_demo_srf() -> dict:
    """Approximate SRFs for software smoke tests only; never scientific SRFs."""
    centers = {
        "B2": (492.0, 66.0), "B3": (560.0, 36.0), "B4": (665.0, 31.0),
        "B5": (704.0, 15.0), "B6": (740.0, 15.0), "B7": (783.0, 20.0),
        "B8": (842.0, 106.0), "B8A": (865.0, 21.0),
        "B11": (1610.0, 90.0), "B12": (2190.0, 180.0),
    }
    output = {}
    for band, (center, fwhm) in centers.items():
        sigma = fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))
        wave = np.arange(center - 3 * sigma, center + 3 * sigma + 1, 1.0)
        response = np.exp(-0.5 * ((wave - center) / sigma) ** 2)
        output[band] = (wave, response)
    return output


def convolve_spectra(
    wavelengths_nm: np.ndarray, spectra: np.ndarray, srf: dict
) -> np.ndarray:
    """Integrate spectra against each SRF; spectra shape is (n_samples, n_wavelengths)."""
    wavelengths_nm = np.asarray(wavelengths_nm, dtype=float)
    spectra = np.asarray(spectra, dtype=float)
    if spectra.ndim == 1:
        spectra = spectra[None, :]
    if spectra.shape[1] != len(wavelengths_nm):
        raise ValueError("Spectral axis does not match wavelength array.")
    output = []
    for band, (wave, response) in srf.items():
        if wave.min() < wavelengths_nm.min() or wave.max() > wavelengths_nm.max():
            raise ValueError(f"SRF {band} extends outside simulated spectrum.")
        weights = np.interp(wavelengths_nm, wave, response, left=0.0, right=0.0)
        area = np.trapezoid(weights, wavelengths_nm)
        if area <= 0:
            raise ValueError(f"SRF {band} has no overlap with simulated spectrum.")
        output.append(np.trapezoid(spectra * weights[None, :], wavelengths_nm, axis=1) / area)
    return np.column_stack(output)


def finite_difference_sensitivity(
    forward: Callable[[np.ndarray], np.ndarray],
    parameters: np.ndarray,
    steps: np.ndarray,
) -> np.ndarray:
    """Central finite-difference Jacobian; rows=outputs, columns=parameters."""
    x = np.asarray(parameters, dtype=float)
    h = np.asarray(steps, dtype=float)
    if x.ndim != 1 or h.shape != x.shape or np.any(h <= 0):
        raise ValueError("parameters and positive steps must be same-length vectors.")
    columns = []
    for index in range(len(x)):
        delta = np.zeros_like(x)
        delta[index] = h[index]
        columns.append((np.asarray(forward(x + delta)) - np.asarray(forward(x - delta))) / (2 * h[index]))
    return np.column_stack(columns)


def identifiability_diagnostics(jacobian: np.ndarray) -> dict:
    """Diagnostics for a range-scaled Jacobian (outputs x parameters)."""
    jac = np.asarray(jacobian, dtype=float)
    if jac.ndim != 2 or not np.isfinite(jac).all():
        raise ValueError("Jacobian must be a finite 2-D matrix.")
    norms = np.linalg.norm(jac, axis=0)
    safe = np.where(norms > 0, norms, 1.0)
    unit = jac / safe
    corr = np.eye(jac.shape[1])
    for i in range(jac.shape[1]):
        for j in range(i + 1, jac.shape[1]):
            corr[i, j] = corr[j, i] = float(np.clip(unit[:, i] @ unit[:, j], -1, 1))
    singular = np.linalg.svd(jac, compute_uv=False)
    tol = (singular[0] * max(jac.shape) * np.finfo(float).eps) if len(singular) else 0.0
    rank = int(np.sum(singular > tol))
    condition = (
        float(singular[0] / singular[-1])
        if len(singular) and singular[-1] > 0
        else None
    )
    return {
        "absolute_column_correlation": float(abs(corr[0, 1])) if jac.shape[1] >= 2 else None,
        "signed_column_correlation": float(corr[0, 1]) if jac.shape[1] >= 2 else None,
        "correlation_matrix": corr.tolist(),
        "singular_values": singular.tolist(),
        "rank": rank,
        "condition_number": condition,
        "condition_number_is_infinite": condition is None,
        "column_norms": norms.tolist(),
    }


def normalized_rmse(observed, predicted, scale: float) -> float:
    if scale <= 0:
        raise ValueError("scale must be positive.")
    return float(np.sqrt(np.mean((np.asarray(observed) - np.asarray(predicted)) ** 2)) / scale)


def sample_parameters(n_samples: int, seed: int, scenario: str) -> pd.DataFrame:
    """Latin-hypercube sample; A varies targets, B also LAI, C all parameters."""
    if n_samples < 8:
        raise ValueError("Use at least 8 samples for a meaningful split.")
    names = list(PARAMETER_RANGES)
    active = {
        "A": ["Cw", "Cab"],
        "B": ["Cw", "Cab", "LAI"],
        "C": names,
    }[scenario]
    sampler = qmc.LatinHypercube(d=len(active), seed=seed)
    unit = sampler.random(n=n_samples)
    values = {}
    for i, name in enumerate(active):
        low, high = PARAMETER_RANGES[name]
        values[name] = qmc.scale(unit[:, i : i + 1], low, high).ravel()
    frame = pd.DataFrame(values)
    for name, value in DEFAULT_FIXED.items():
        if name not in frame:
            frame[name] = value
    return frame[list(PARAMETER_RANGES)]


def run_prosail(parameters: dict) -> np.ndarray:
    """Run PROSAIL (PROSPECT-5 + 4SAIL) and return reflectance on 400–2500 nm."""
    try:
        import prosail
    except ImportError as exc:
        raise RuntimeError(
            "PROSAIL is not installed. Install with: pip install '.[prosail]'"
        ) from exc
    spectrum = prosail.run_prosail(
        n=float(parameters["N"]),
        cab=float(parameters["Cab"]),
        car=8.0,
        cbrown=0.0,
        cw=float(parameters["Cw"]),
        cm=float(parameters["Cm"]),
        lai=float(parameters["LAI"]),
        lidfa=float(parameters["lidfa"]),
        hspot=float(parameters["hspot"]),
        tts=30.0,
        tto=0.0,
        psi=0.0,
        ant=0.0,
        alpha=40.0,
        prospect_version="5",
        typelidf=2,
        rsoil=1.0,
        psoil=float(parameters["psoil"]),
        factor="SDR",
    )
    spectrum = np.asarray(spectrum, dtype=float).reshape(-1)
    if len(spectrum) != len(WAVELENGTH_NM):
        raise RuntimeError(
            f"Expected {len(WAVELENGTH_NM)} wavelengths (400–2500 nm), got {len(spectrum)}."
        )
    if not np.isfinite(spectrum).all():
        raise RuntimeError("PROSAIL returned non-finite reflectance.")
    return spectrum


def simulate_dataset(frame: pd.DataFrame, srf: dict) -> pd.DataFrame:
    rows = []
    for record in frame.to_dict(orient="records"):
        spectrum = run_prosail(record)
        bands = convolve_spectra(WAVELENGTH_NM, spectrum, srf)[0]
        rows.append({**record, **{f"R_{b}": float(v) for b, v in zip(srf, bands)}})
    return pd.DataFrame(rows)


def sensitivity_at_nominal(srf: dict) -> tuple[pd.DataFrame, dict]:
    base = DEFAULT_FIXED.copy()
    target_names = list(TARGETS)
    ranges = [PARAMETER_RANGES[name] for name in target_names]
    steps = np.array([(hi - lo) * 0.01 for lo, hi in ranges])

    def forward(x):
        params = base.copy()
        params.update(dict(zip(target_names, x)))
        return convolve_spectra(WAVELENGTH_NM, run_prosail(params), srf)[0]

    x = np.array([base[name] for name in target_names], dtype=float)
    jac = finite_difference_sensitivity(forward, x, steps)
    scaled_jac = jac * np.array([hi - lo for lo, hi in ranges])[None, :]
    diagnostics = identifiability_diagnostics(scaled_jac)
    rows = []
    for band_index, band in enumerate(srf):
        rows.append({
            "band": band,
            "dR_dCw": float(jac[band_index, 0]),
            "dR_dCab": float(jac[band_index, 1]),
            "range_scaled_dR_dCw": float(scaled_jac[band_index, 0]),
            "range_scaled_dR_dCab": float(scaled_jac[band_index, 1]),
        })
    return pd.DataFrame(rows), diagnostics


def retrieval_benchmark(
    data: pd.DataFrame, srf: dict, noise_std: float, seed: int
) -> dict:
    """Retrieve Cw/Cab with nuisance parameters fixed to nominal values."""
    rng = np.random.default_rng(seed)
    reflectance_cols = [f"R_{band}" for band in srf]
    matrix = data[reflectance_cols].to_numpy(dtype=float)
    # This is direct nonlinear inversion, not a trained model or LUT.
    # Every generated synthetic case is evaluated; there is no train/test split.
    test_idx = np.arange(len(data))
    if len(test_idx) == 0:
        raise ValueError("No synthetic cases were supplied.")
    nominal = DEFAULT_FIXED.copy()
    bounds = [PARAMETER_RANGES[name] for name in TARGETS]
    lower = np.array([x[0] for x in bounds])
    upper = np.array([x[1] for x in bounds])
    estimates, truths, spectral_errors = [], [], []
    for idx in test_idx:
        observed = matrix[idx] + rng.normal(0.0, noise_std, size=matrix.shape[1])

        def residual(x):
            params = nominal.copy()
            params.update(dict(zip(TARGETS, x)))
            predicted = convolve_spectra(
                WAVELENGTH_NM, run_prosail(params), srf
            )[0]
            return predicted - observed

        fit = least_squares(
            residual,
            x0=np.array([nominal[name] for name in TARGETS]),
            bounds=(lower, upper),
            max_nfev=100,
        )
        estimates.append(fit.x)
        truths.append(data.loc[idx, list(TARGETS)].to_numpy(dtype=float))
        spectral_errors.append(float(np.sqrt(np.mean(fit.fun**2))))
    estimates = np.asarray(estimates)
    truths = np.asarray(truths)
    return {
        "n_synthetic_cases": int(len(data)),
        "n_retrieved": int(len(test_idx)),
        "noise_std_reflectance": float(noise_std),
        "Cw": {
            "MAE": float(np.mean(np.abs(estimates[:, 0] - truths[:, 0]))),
            "RMSE": float(np.sqrt(np.mean((estimates[:, 0] - truths[:, 0]) ** 2))),
            "bias": float(np.mean(estimates[:, 0] - truths[:, 0])),
            "R2": float(1 - np.sum((estimates[:, 0] - truths[:, 0]) ** 2) /
                        max(np.sum((truths[:, 0] - truths[:, 0].mean()) ** 2), 1e-12)),
        },
        "Cab": {
            "MAE": float(np.mean(np.abs(estimates[:, 1] - truths[:, 1]))),
            "RMSE": float(np.sqrt(np.mean((estimates[:, 1] - truths[:, 1]) ** 2))),
            "bias": float(np.mean(estimates[:, 1] - truths[:, 1])),
            "R2": float(1 - np.sum((estimates[:, 1] - truths[:, 1]) ** 2) /
                        max(np.sum((truths[:, 1] - truths[:, 1].mean()) ** 2), 1e-12)),
        },
        "mean_spectral_rmse": float(np.mean(spectral_errors)),
        "note": "Synthetic holdout only; nuisance parameters fixed at nominal values during inversion.",
    }


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")


def run_experiment(args) -> None:
    if args.demo_srf:
        srf = gaussian_demo_srf()
        srf_mode = "approximate_gaussian_demo_only"
        print("WARNING: using approximate Gaussian SRFs; results are not scientific Sentinel-2 retrieval results.")
    else:
        if not args.srf:
            raise SystemExit("Provide --srf with official SRF CSV, or explicitly use --demo-srf for a smoke test.")
        srf = load_srf(args.srf)
        srf_mode = "user_supplied_srf"

    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "experiment": "01_parameter_identifiability",
        "seed": args.seed,
        "samples": args.samples,
        "scenario": args.scenario,
        "srf_mode": srf_mode,
        "srf_path": str(args.srf) if args.srf else None,
        "python": sys.version,
        "platform": platform.platform(),
        "wavelength_range_nm": [400, 2500],
        "targets": list(TARGETS),
        "nuisance_parameters": [x for x in PARAMETER_RANGES if x not in TARGETS],
        "scientific_status": "synthetic_only_no_ground_truth",
    }
    frame = sample_parameters(args.samples, args.seed, args.scenario)
    simulated = simulate_dataset(frame, srf)
    simulated.to_csv(output / "synthetic_samples.csv", index=False)
    sensitivity, diagnostics = sensitivity_at_nominal(srf)
    sensitivity.to_csv(output / "sensitivity.csv", index=False)
    write_json(output / "identifiability.json", diagnostics)
    metrics = retrieval_benchmark(simulated, srf, args.noise_std, args.seed + 1)
    write_json(output / "retrieval_metrics.json", metrics)
    write_json(output / "run_metadata.json", metadata)
    print(f"Experiment completed. Outputs: {output.resolve()}")
    print(json.dumps({"identifiability": diagnostics, "retrieval": metrics}, indent=2))


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run the synthetic identifiability experiment.")
    run.add_argument("--srf", type=Path)
    run.add_argument("--demo-srf", action="store_true")
    run.add_argument("--samples", type=int, default=300)
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--scenario", choices=["A", "B", "C"], default="A")
    run.add_argument("--noise-std", type=float, default=0.001)
    run.add_argument("--out", type=Path, required=True)
    run.set_defaults(func=run_experiment)
    return parser


if __name__ == "__main__":
    arguments = build_parser().parse_args()
    arguments.func(arguments)
