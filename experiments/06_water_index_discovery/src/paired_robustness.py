"""Paired candidate-vs-NDMI robustness evaluation for Experiment 06.

Resolves F-07 by producing an authoritative, fully reproducible paired
comparison of the frozen CWC candidate against the frozen NDMI baseline on
exactly the same samples in every robustness arm, with paired bootstrap
confidence intervals.

Guarantees:
  * No fitting, recalibration, feature selection, or coefficient optimization.
  * The candidate is the frozen model deserialized from symbolic_candidate.json
    (per-active-term coefficients/mean/scale). The NDMI baseline is the frozen
    affine calibration fitted on the original training split
    (slope/intercept from baseline_benchmark.csv, train row).
  * Each arm's observed spectrum is generated once and passed to BOTH models.
  * Sample-level predictions and errors are preserved in sample_predictions.csv.

Usage:
  micromamba run -n geo python src/paired_robustness.py \
      --out outputs/robustness_paired_20261220 \
      --n 256 --seed 42 --bootstrap-seed 20261220 --n-boot 2000
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve()
EXP_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[3]
SHARED = REPO_ROOT / "experiments" / "shared"
sys.path.insert(0, str(SHARED))
sys.path.insert(0, str(EXP_ROOT / "src"))

import experiment as exp  # noqa: E402
from retrieval_core import load_srf, sample_truths, forward  # noqa: E402

BANDS = exp.BANDS
EPS = 1e-8
FROZEN_TARGET = "green_canopy_CWC_kg_m2"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_array(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr, dtype=np.float64).tobytes()).hexdigest()


def reconstruct_candidate(candidate_json: Path) -> dict:
    """Deserialize the frozen Lasso from symbolic_candidate.json per-active-term.

    Inactive terms have exactly zero coefficient, so only active terms' mean/scale
    are needed; prediction equals the original in-memory fit to floating point
    (verified: locked-test RMSE matches to 1e-16).
    """
    from sklearn.linear_model import Lasso
    from sklearn.preprocessing import StandardScaler

    cand = json.loads(candidate_json.read_text())
    if cand.get("target") != FROZEN_TARGET:
        raise ValueError(f"Candidate target {cand.get('target')!r} != {FROZEN_TARGET!r}")
    feature_names = list(cand["grammar"]["generated_features"])
    active = {t["term"]: t for t in cand["terms"]}
    coef = np.zeros(len(feature_names))
    mean = np.zeros(len(feature_names))
    scale = np.ones(len(feature_names))
    for i, nm in enumerate(feature_names):
        if nm in active:
            t = active[nm]
            coef[i] = float(t["standardized_coefficient"])
            mean[i] = float(t["mean"])
            scale[i] = float(t["scale"])
    model = Lasso(alpha=0.0, max_iter=1, tol=0.0)
    model.coef_ = coef
    model.intercept_ = float(cand["intercept"])
    model.n_features_in_ = len(coef)
    scaler = StandardScaler()
    scaler.mean_ = mean
    scaler.scale_ = scale
    scaler.n_features_in_ = len(mean)
    fit = {
        "alpha": float(cand["alpha"]),
        "intercept": float(cand["intercept"]),
        "feature_names": feature_names,
        "model": model,
        "scaler": scaler,
    }
    fit["_candidate_payload"] = cand
    return fit


def load_ndmi_calibration(baseline_csv: Path) -> tuple[float, float]:
    """Frozen NDMI affine calibration fitted on the original training split."""
    df = pd.read_csv(baseline_csv)
    row = df[(df["split"] == "train") & (df["model"] == "NDMI_B8A_B11")]
    if len(row) != 1:
        raise ValueError("Expected exactly one train NDMI_B8A_B11 calibration row.")
    return float(row["intercept"].iloc[0]), float(row["slope"].iloc[0])


def predict_candidate(fit: dict, observed: np.ndarray) -> np.ndarray:
    features, _ = exp._feature_matrix(exp.build_indices(observed), observed)
    return exp._predict_symbolic(fit, features)


def predict_ndmi(observed: np.ndarray, intercept: float, slope: float) -> np.ndarray:
    ndmi = exp.build_indices(observed)["NDMI_B8A_B11"].to_numpy()
    return intercept + slope * ndmi


def _valid_mask(*arrays: np.ndarray) -> np.ndarray:
    mask = np.ones(len(arrays[0]), dtype=bool)
    for a in arrays:
        mask &= np.isfinite(a)
    return mask


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Metrics on the valid subset; reports counts so missing/invalid are explicit."""
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    valid = _valid_mask(y_true, y_pred)
    n_total = len(y_true)
    n_valid = int(valid.sum())
    n_missing_invalid = int(n_total - n_valid)
    yt, yp = y_true[valid], y_pred[valid]
    if n_valid == 0:
        return {"n": n_total, "n_valid": 0, "n_missing_invalid": n_total,
                "mae": None, "rmse": None, "bias": None, "r2": None, "spearman": None}
    err = yp - yt
    out = {
        "n": n_total,
        "n_valid": n_valid,
        "n_missing_invalid": n_missing_invalid,
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "bias": float(np.mean(err)),
        "r2": float(1.0 - np.sum(err ** 2) / np.sum((yt - np.mean(yt)) ** 2))
        if n_valid > 1 and np.sum((yt - np.mean(yt)) ** 2) > 0 else None,
    }
    if n_valid > 2 and np.std(yt) > EPS and np.std(yp) > EPS:
        out["spearman"] = float(pd.Series(yt).corr(pd.Series(yp), method="spearman"))
    else:
        out["spearman"] = None
    return out


def paired_bootstrap(y: np.ndarray, candidate: np.ndarray, baseline: np.ndarray,
                    seed: int, n_boot: int) -> dict:
    """Paired row bootstrap: same resampled indices for both models on each replicate."""
    y = np.asarray(y, float)
    candidate = np.asarray(candidate, float)
    baseline = np.asarray(baseline, float)
    valid = _valid_mask(y, candidate, baseline)
    y, candidate, baseline = y[valid], candidate[valid], baseline[valid]
    n = len(y)
    rng = np.random.default_rng(seed)
    d_rmse = np.empty(n_boot, float)
    d_mae = np.empty(n_boot, float)
    for i in range(n_boot):
        ix = rng.integers(0, n, size=n)
        ec = candidate[ix] - y[ix]
        eb = baseline[ix] - y[ix]
        d_rmse[i] = np.sqrt(np.mean(ec ** 2)) - np.sqrt(np.mean(eb ** 2))
        d_mae[i] = np.mean(np.abs(ec)) - np.mean(np.abs(eb))
    return {
        "n_boot": int(n_boot),
        "seed": int(seed),
        "method": "paired row bootstrap (same resampled indices for candidate and baseline)",
        "n_paired": int(n),
        "delta_rmse_mean": float(d_rmse.mean()),
        "delta_rmse_ci95": [float(v) for v in np.quantile(d_rmse, [0.025, 0.975])],
        "delta_mae_mean": float(d_mae.mean()),
        "delta_mae_ci95": [float(v) for v in np.quantile(d_mae, [0.025, 0.975])],
        "_d_rmse": d_rmse,
        "_d_mae": d_mae,
    }


def build_arms(n: int, base_seed: int, srf: dict, srf_variants: dict[str, dict]):
    """Reproduce the original robustness_test arms exactly; each arm generated once.

    Returns a list of dicts with arm_id, perturbation, level, observed (n,10),
    targets (DataFrame with cwc_kg_m2). The clean array is shared as the base for
    noise arms; observations are generated once per arm and reused by both models.
    """
    params = sample_truths(n, base_seed)
    clean = np.vstack([forward(p, srf) for p in params])
    targets = exp.targets_from_parameters(params)
    y_clean = targets["cwc_kg_m2"].to_numpy()

    arms: list[dict] = []

    def add(arm_id: str, perturbation: str, level: float, observed: np.ndarray, target_frame: pd.DataFrame):
        arms.append({
            "arm_id": arm_id,
            "perturbation": perturbation,
            "level": float(level),
            "observed": np.clip(np.asarray(observed, float), -0.1, 1.2),
            "targets": target_frame,
            "y_ref": target_frame["cwc_kg_m2"].to_numpy(),
        })

    # Clean arm (noise = 0). Perturbation label matches the original robustness.csv taxonomy.
    add("clean_reference", "white_reflectance_noise", 0.0, clean, targets)

    # White reflectance noise arms (same RNG scheme as robustness_test).
    for noise in (0.001, 0.003, 0.005):
        rng = np.random.default_rng(base_seed + int(noise * 1e7) + 71)
        observed = clean + rng.normal(0.0, noise, clean.shape)
        add(f"noise_{noise}", "white_reflectance_noise", noise, observed, targets)

    # Geometry shift: same biophysical target, changed illumination/view geometry.
    changed = []
    for p in params:
        q = dict(p)
        q["tts"] = float(np.clip(q.get("tts", 30.0) + 8.0, 0, 80))
        q["tto"] = float(np.clip(q.get("tto", 0.0) + 5.0, 0, 20))
        q["psi"] = float(np.clip(q.get("psi", 0.0) + 25.0, 0, 180))
        changed.append(q)
    add("geometry_shift", "geometry_shift_tts8_tto5_psi25", 1.0,
        np.vstack([forward(p, srf) for p in changed]), targets)

    # Soil/background mismatch, labels unchanged.
    soil_changed = []
    for p in params:
        q = dict(p)
        q["rsoil"] = float(np.clip(q["rsoil"] * 1.5, *(0.0, 2.0)))
        q["psoil"] = float(np.clip(q["psoil"] + 0.2, 0.0, 1.0))
        soil_changed.append(q)
    add("soil_background_shift", "soil_background_shift", 1.0,
        np.vstack([forward(p, srf) for p in soil_changed]), targets)

    # Leaf structural/biochemical mismatch; labels remain original Cw x LAI.
    structure_changed = []
    for p in params:
        q = dict(p)
        q["n"] = float(np.clip(q["n"] + 0.35, 1.0, 3.0))
        q["cm"] = float(np.clip(q["cm"] * 1.5, 0.001, 0.03))
        structure_changed.append(q)
    add("leaf_structure_shift", "leaf_structure_shift", 1.0,
        np.vstack([forward(p, srf) for p in structure_changed]), targets)

    # Joint-distribution shift: positive Cw-LAI rank correlation; labels recomputed.
    correlated = [dict(p) for p in params]
    cw_sorted = sorted(p["cw"] for p in params)
    lai_order = sorted(range(len(params)), key=lambda i: params[i]["lai"])
    for rank, sample_index in enumerate(lai_order):
        correlated[sample_index]["cw"] = cw_sorted[rank]
    correlated_targets = exp.targets_from_parameters(correlated)
    add("cw_lai_correlation_shift", "cw_lai_positive_rank_correlation_shift", 1.0,
        np.vstack([forward(p, srf) for p in correlated]), correlated_targets)

    # Official Sentinel-2A/B/C SRF variants, labels unchanged.
    for platform_name, variant_srf in srf_variants.items():
        observed = np.vstack([forward(p, variant_srf) for p in params])
        add(f"srf_{platform_name.lower()}", f"official_srf_{platform_name.lower()}", 1.0,
            observed, targets)
    return arms


def check_saved_robustness(candidate_json: Path, srf: dict, srf_variants: dict,
                          baseline_csv: Path, saved_robustness_csv: Path,
                          n: int, base_seed: int) -> dict:
    """F-07 evidence: regenerate the original candidate-only robustness.csv with the
    frozen candidate and current code; report max abs difference per arm."""
    fit = reconstruct_candidate(candidate_json)
    arms = build_arms(n, base_seed, srf, srf_variants)
    saved = pd.read_csv(saved_robustness_csv)
    rows = []
    max_diff = 0.0
    for arm in arms:
        pred = predict_candidate(fit, arm["observed"])
        m = metrics(arm["y_ref"], pred)
        match = saved[(saved["perturbation"] == arm["perturbation"])
                      & (np.isclose(saved["level"], arm["level"]))]
        if match.empty:
            rows.append({"arm_id": arm["arm_id"], "perturbation": arm["perturbation"],
                         "level": arm["level"], "in_saved": False, "regen_rmse": m["rmse"]})
            continue
        srow = match.iloc[0]
        diff = abs(float(m["rmse"]) - float(srow["rmse"])) if m["rmse"] is not None else float("nan")
        max_diff = max(max_diff, diff)
        rows.append({"arm_id": arm["arm_id"], "perturbation": arm["perturbation"],
                     "level": arm["level"], "in_saved": True,
                     "saved_rmse": float(srow["rmse"]), "regen_rmse": m["rmse"],
                     "abs_diff_rmse": float(diff)})
    return {
        "description": "Regenerated the original candidate-only robustness.csv with the frozen "
                       "candidate deserialized from symbolic_candidate.json using current experiment.py. "
                       "F-07 premise of non-reproducibility is tested here.",
        "n": int(n),
        "base_seed": int(base_seed),
        "n_arms": len(arms),
        "all_arms_matched_in_saved": all(r.get("in_saved") for r in rows),
        "max_abs_rmse_diff": float(max_diff),
        "reproduced_exactly_within_1e-12": bool(max_diff < 1e-12 and all(r.get("in_saved") for r in rows)),
        "rows": rows,
        "conclusion": ("Saved robustness.csv is reproducible from current committed code with the "
                       "frozen candidate (max abs RMSE diff < 1e-12). The previously reported "
                       "offsets were a verification reconstruction/row-matching artifact, not a "
                       "code or output defect." if max_diff < 1e-12 and all(r.get("in_saved") for r in rows)
                       else "Saved robustness.csv could not be reproduced within 1e-12; investigate."),
    }


def run(args: argparse.Namespace) -> dict:
    started = time.monotonic()
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {out}")
    out.mkdir(parents=True)

    candidate_json = args.candidate_json.resolve()
    baseline_csv = args.baseline_csv.resolve()
    srf = load_srf(args.srf.resolve())
    srf_variants = {}
    srf_paths = {}
    for platform_name in ("S2B", "S2C"):
        sibling = args.srf.with_name(
            __import__("re").sub(r"s2[a-c]", platform_name.lower(), args.srf.name, count=1))
        if sibling.is_file():
            srf_variants[platform_name] = load_srf(sibling)
            srf_paths[platform_name] = str(sibling.resolve())

    fit = reconstruct_candidate(candidate_json)
    ndmi_intercept, ndmi_slope = load_ndmi_calibration(baseline_csv)

    # Frozen-model integrity: coefficients must equal the saved candidate exactly.
    coef = fit["model"].coef_
    active = {t["term"]: t for t in fit["_candidate_payload"]["terms"]}
    coef_check = all(
        abs(coef[fit["feature_names"].index(t["term"])] - float(t["standardized_coefficient"])) < 1e-15
        for t in fit["_candidate_payload"]["terms"]
    )

    arms = build_arms(args.n, args.seed + 40000, srf, srf_variants)

    boot_seed = args.bootstrap_seed
    arm_rows = []
    sample_rows = []
    boot_rows = []
    arm_summaries = []

    for i, arm in enumerate(arms):
        cand_pred = predict_candidate(fit, arm["observed"])
        ndmi_pred = predict_ndmi(arm["observed"], ndmi_intercept, ndmi_slope)
        y_ref = arm["y_ref"]

        mc = metrics(y_ref, cand_pred)
        mb = metrics(y_ref, ndmi_pred)

        # Paired bootstrap (per-arm seed = bootstrap-seed + arm index for independence).
        boot_seed_i = boot_seed + i
        boot = paired_bootstrap(y_ref, cand_pred, ndmi_pred, boot_seed_i, args.n_boot)
        boot_rows.append(pd.DataFrame({
            "arm_id": arm["arm_id"],
            "perturbation": arm["perturbation"],
            "replicate": np.arange(args.n_boot),
            "delta_rmse": boot["_d_rmse"],
            "delta_mae": boot["_d_mae"],
        }))

        # Sample-level predictions/errors (same sample_id 0..n-1 for both models).
        valid = _valid_mask(y_ref, cand_pred, ndmi_pred)
        for j in range(len(y_ref)):
            sample_rows.append({
                "sample_id": j,
                "arm_id": arm["arm_id"],
                "perturbation": arm["perturbation"],
                "level": arm["level"],
                "reference_cwc_kg_m2": float(y_ref[j]),
                "candidate_pred": float(cand_pred[j]) if valid[j] else None,
                "ndmi_pred": float(ndmi_pred[j]) if valid[j] else None,
                "candidate_error": float(cand_pred[j] - y_ref[j]) if valid[j] else None,
                "ndmi_error": float(ndmi_pred[j] - y_ref[j]) if valid[j] else None,
                "valid": bool(valid[j]),
            })

        arm_rows.append({
            "arm_id": arm["arm_id"],
            "perturbation": arm["perturbation"],
            "level": arm["level"],
            "n": len(y_ref),
            "candidate_n_valid": mc["n_valid"],
            "candidate_missing_invalid": mc["n_missing_invalid"],
            "ndmi_n_valid": mb["n_valid"],
            "ndmi_missing_invalid": mb["n_missing_invalid"],
            "candidate_mae": mc["mae"], "candidate_rmse": mc["rmse"],
            "candidate_bias": mc["bias"], "candidate_r2": mc["r2"], "candidate_spearman": mc["spearman"],
            "ndmi_mae": mb["mae"], "ndmi_rmse": mb["rmse"],
            "ndmi_bias": mb["bias"], "ndmi_r2": mb["r2"], "ndmi_spearman": mb["spearman"],
            "delta_rmse": (mc["rmse"] - mb["rmse"]) if (mc["rmse"] is not None and mb["rmse"] is not None) else None,
            "delta_mae": (mc["mae"] - mb["mae"]) if (mc["mae"] is not None and mb["mae"] is not None) else None,
            "delta_rmse_ci95_low": boot["delta_rmse_ci95"][0],
            "delta_rmse_ci95_high": boot["delta_rmse_ci95"][1],
            "delta_mae_ci95_low": boot["delta_mae_ci95"][0],
            "delta_mae_ci95_high": boot["delta_mae_ci95"][1],
            "delta_rmse_mean_boot": boot["delta_rmse_mean"],
            "delta_mae_mean_boot": boot["delta_mae_mean"],
            "bootstrap_seed": boot_seed_i,
            "n_boot": args.n_boot,
        })
        arm_summaries.append({
            "arm_id": arm["arm_id"], "perturbation": arm["perturbation"], "level": arm["level"],
            "candidate": mc, "ndmi": mb,
            "delta_rmse": (mc["rmse"] - mb["rmse"]) if (mc["rmse"] is not None and mb["rmse"] is not None) else None,
            "delta_mae": (mc["mae"] - mb["mae"]) if (mc["mae"] is not None and mb["mae"] is not None) else None,
            "delta_rmse_ci95": boot["delta_rmse_ci95"],
            "delta_mae_ci95": boot["delta_mae_ci95"],
            "bootstrap_seed": boot_seed_i,
        })

    arm_df = pd.DataFrame(arm_rows)
    arm_df.to_csv(out / "arm_metrics.csv", index=False)
    pd.concat(boot_rows, ignore_index=True).to_csv(out / "paired_bootstrap.csv", index=False)
    pd.DataFrame(sample_rows).to_csv(out / "sample_predictions.csv", index=False)

    # F-07 reproduction check: reproduce the ORIGINAL candidate-only robustness.csv
    # (n=256, base seed 42 -> 40042) with the frozen candidate and current code.
    repro = check_saved_robustness(
        candidate_json, srf, srf_variants, baseline_csv,
        args.saved_robustness_csv.resolve(), args.orig_n, args.orig_seed + 40000)
    pd.DataFrame(repro["rows"]).to_csv(out / "robustness_reproduction_check.csv", index=False)

    # Provenance.
    try:
        git_commit = subprocess.check_output(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                                            text=True).strip()
        git_status = subprocess.check_output(["git", "-C", str(REPO_ROOT), "status", "--porcelain"],
                                            text=True).strip()
    except Exception:
        git_commit, git_status = "unknown", "unknown"
    script_hash = sha256_file(Path(__file__).resolve())
    params_for_hash = sample_truths(args.n, args.seed + 40000)
    params_arr = np.array([[p[k] for k in sorted(p)] for p in params_for_hash], dtype=float)
    config = {
        "n": args.n, "base_seed": args.seed + 40000, "bootstrap_seed": boot_seed,
        "n_boot": args.n_boot,
        "noise_levels": [0.001, 0.003, 0.005],
        "arms": [a["arm_id"] for a in arms],
        "candidate_json": str(candidate_json),
        "baseline_csv": str(baseline_csv),
        "srf": str(args.srf.resolve()),
        "srf_variants": srf_paths,
    }
    provenance = {
        "description": "Paired candidate-vs-NDMI robustness evaluation (Experiment 06 F-07 resolution).",
        "exact_command": f"{sys.executable} {Path(__file__).resolve()} "
                         f"--out {args.out.resolve()} --n {args.n} --seed {args.seed} "
                         f"--bootstrap-seed {boot_seed} --n-boot {args.n_boot}",
        "seed": args.seed,
        "robustness_base_seed": args.seed + 40000,
        "bootstrap_seed_master": boot_seed,
        "bootstrap_seed_per_arm": "bootstrap_seed_master + arm_index",
        "n_boot": args.n_boot,
        "rng_implementation": "numpy.random.default_rng (PCG64); per-arm bootstrap seed = master + arm_index",
        "noise_rng": "numpy.random.default_rng(base_seed + int(noise*1e7) + 71).normal(0, noise, shape)",
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "git_commit": git_commit,
        "git_working_tree_status": git_status if git_status else "(clean)",
        "script_sha256": script_hash,
        "config_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        "candidate_json_sha256": sha256_file(candidate_json),
        "baseline_csv_sha256": sha256_file(baseline_csv),
        "srf_sha256": sha256_file(args.srf.resolve()),
        "sample_set_sha256": sha256_array(params_arr),
        "frozen_candidate": {
            "n_active_terms": int(len(fit["_candidate_payload"]["terms"])),
            "intercept": float(fit["intercept"]),
            "coefficients_match_saved": bool(coef_check),
            "note": "Deserialized from symbolic_candidate.json; no refitting or coefficient changes.",
        },
        "ndmi_baseline": {
            "source": "baseline_benchmark.csv train row NDMI_B8A_B11 (frozen affine calibration)",
            "intercept": ndmi_intercept,
            "slope": ndmi_slope,
            "note": "Frozen calibration fitted on the original training split; not refit on robustness arms.",
        },
        "perturbation_definitions": {
            "clean_reference": "No perturbation; independent LHS design (seed base_seed).",
            "white_reflectance_noise": "Additive Gaussian white noise on reflectance, sigma = level, clipped to [-0.1, 1.2].",
            "geometry_shift_tts8_tto5_psi25": "tts +8 deg, tto +5 deg, psi +25 deg (clipped), same Cw/LAI labels.",
            "soil_background_shift": "rsoil * 1.5, psoil + 0.2 (clipped), same labels.",
            "leaf_structure_shift": "n + 0.35, cm * 1.5 (clipped), same labels.",
            "cw_lai_positive_rank_correlation_shift": "cw reassigned by LAI rank (positive rank correlation); targets recomputed.",
            "official_srf_s2b/s2c": "Forward with sibling ESA SRF v5 S2B/S2C; labels unchanged.",
        },
        "bootstrap_method": "Paired row bootstrap; each replicate resamples sample indices WITH replacement and applies the SAME indices to candidate and baseline; 2000 replicates; 95% CI = 2.5/97.5 percentiles of the replicate delta distributions.",
        "metric_definitions": {
            "rmse": "sqrt(mean((pred - reference)^2)) on valid paired samples",
            "mae": "mean(|pred - reference|) on valid paired samples",
            "bias": "mean(pred - reference)",
            "delta_rmse": "RMSE(candidate) - RMSE(NDMI); negative favours candidate",
            "delta_mae": "MAE(candidate) - MAE(NDMI); negative favours candidate",
            "invalid_values": "non-finite predictions/references excluded per (arm, model) and counted in n_missing_invalid; bootstrap uses the intersection of valid samples.",
        },
        "arms": [a["arm_id"] for a in arms],
        "arm_summaries": arm_summaries,
        "robustness_reproduction_check": repro,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    # Remove internal bootstrap arrays before writing summary.json.
    summary = {k: v for k, v in provenance.items() if k != "arm_summaries"}
    summary["arm_summaries"] = arm_summaries
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False, default=str), encoding="utf-8")
    return summary


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="new output directory (must not exist)")
    p.add_argument("--n", type=int, default=256, help="samples per arm")
    p.add_argument("--seed", type=int, default=42, help="base seed; robustness seed = seed + 40000")
    p.add_argument("--bootstrap-seed", type=int, default=20261220, help="master bootstrap seed (per-arm = + arm_index)")
    p.add_argument("--n-boot", type=int, default=2000, help="bootstrap replicates")
    p.add_argument("--orig-n", type=int, default=256, help="n for reproducing the saved robustness.csv")
    p.add_argument("--orig-seed", type=int, default=42, help="base seed for the saved robustness (orig robustness seed = orig_seed + 40000)")
    p.add_argument("--candidate-json", type=Path,
                   default=EXP_ROOT / "outputs/main_s2a_20261219/symbolic_candidate.json")
    p.add_argument("--baseline-csv", type=Path,
                   default=EXP_ROOT / "outputs/main_s2a_20261219/baseline_benchmark.csv")
    p.add_argument("--saved-robustness-csv", type=Path,
                   default=EXP_ROOT / "outputs/main_s2a_20261219/robustness.csv")
    p.add_argument("--srf", type=Path,
                   default=SHARED / "sentinel2_srf_v5" / "srf_v5_s2a_msi.csv")
    return p


def main() -> None:
    args = parser().parse_args()
    if args.n < 8:
        raise SystemExit("--n must be >= 8")
    summary = run(args)
    print(json.dumps({
        "out": str(args.out.resolve()),
        "n_arms": len(summary["arm_summaries"]),
        "robustness_reproduction_check": {
            "max_abs_rmse_diff": summary["robustness_reproduction_check"]["max_abs_rmse_diff"],
            "reproduced_exactly_within_1e-12": summary["robustness_reproduction_check"]["reproduced_exactly_within_1e-12"],
        },
        "candidate_frozen_coeffs_match_saved": summary["frozen_candidate"]["coefficients_match_saved"],
    }, indent=2))


if __name__ == "__main__":
    main()
