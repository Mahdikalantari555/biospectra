"""Exact reproduction of Experiment 17 frozen LUT_top40 via cKDTree (zero approximation)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.preprocessing import StandardScaler

EXP18_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP18_ROOT.parents[1]
EXP17_SRC = REPO_ROOT / "experiments" / "17_target_feasibility_and_screening" / "src"
if str(EXP17_SRC) not in sys.path:
    sys.path.append(str(EXP17_SRC))

from common import (  # noqa: E402
    BANDS,
    BROAD_14_RANGES,
    CANDIDATE_META,
    DEFAULT_SRF_DIR,
    NOMINAL,
    WAVELENGTH_NM,
    candidate_matrix_from_df,
    collect_env_info,
    ensure_fresh_output_dir,
    ident,
    json_default,
    load_all_s2_srfs,
    peak_rss_mb,
)
from wp3_baselines import _add_noise, _run_spectra_and_bands  # noqa: E402

EXP17_PREDS_CSV = (
    REPO_ROOT
    / "experiments"
    / "17_target_feasibility_and_screening"
    / "outputs"
    / "main_20261224"
    / "wp3"
    / "wp3_test_id_predictions.csv"
)
EXP17_METRICS_CSV = (
    REPO_ROOT
    / "experiments"
    / "17_target_feasibility_and_screening"
    / "outputs"
    / "main_20261224"
    / "wp3"
    / "wp3_metrics.csv"
)


def build_frozen_lut(
    srfs: dict[str, tuple[dict, Path, str]],
    seed: int = 42,
    n_train: int = 4000,
    n_test_verify: int = 1500,
    k: int = 40,
    noise_sigma: float = 0.003,
) -> dict:
    """Rebuild Experiment 17's exact S2A-trained LUT_top40 + cKDTree index."""
    srf_s2a = srfs["S2A"][0]
    ss = np.random.SeedSequence(seed + 5000).spawn(20)
    df_tr = ident.sample_lhs(BROAD_14_RANGES, n_train, int(ss[0].generate_state(1)[0]))
    b_tr_clean, _ = _run_spectra_and_bands(df_tr, srf_s2a)
    b_tr, _ = _add_noise(b_tr_clean, noise_sigma, np.random.default_rng(ss[3]))
    y_tr = candidate_matrix_from_df(df_tr)

    scaler = StandardScaler().fit(b_tr)
    x_tr_std = scaler.transform(b_tr)
    tree = cKDTree(x_tr_std, leafsize=32)

    # Rebuild exact Exp 17 test_id_sigma003 query solely for provenance check & recon_rmse quantiles
    df_te = ident.sample_lhs(BROAD_14_RANGES, n_test_verify, int(ss[2].generate_state(1)[0]))
    b_te_clean, _ = _run_spectra_and_bands(df_te, srf_s2a)
    b_te, _ = _add_noise(b_te_clean, noise_sigma, np.random.default_rng(ss[5]))

    return {
        "tree": tree,
        "scaler": scaler,
        "x_tr_std": x_tr_std,
        "b_tr": b_tr,
        "y_cwc": y_tr["CWC_green"].to_numpy(dtype=np.float64),
        "y_ccc": y_tr["CCC"].to_numpy(dtype=np.float64),
        "b_te_exp17": b_te,
        "k": int(k),
        "seed": int(seed),
        "n_train": int(n_train),
        "noise_sigma": float(noise_sigma),
        "srf_platform": "S2A",
        "srf_path": str(srfs["S2A"][1]),
        "srf_sha256": str(srfs["S2A"][2]),
        "bands": tuple(BANDS),
    }


def predict_lut_exact(
    lut: dict,
    x_query: np.ndarray,
    workers: int = -1,
    chunk_size: int = 100000,
) -> dict[str, np.ndarray]:
    """Exact top-k inverse-distance LUT retrieval via cKDTree (matches wp3_baselines.py)."""
    q = np.asarray(x_query, dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != len(lut["bands"]):
        raise ValueError(f"Expected shape (n, {len(lut['bands'])}), got {q.shape}.")
    n_q = q.shape[0]
    k_eff = int(lut["k"])
    y_cwc_all = lut["y_cwc"]
    y_ccc_all = lut["y_ccc"]
    inv_sqrt_d = 1.0 / np.sqrt(float(len(lut["bands"])))

    cwc_mu = np.empty(n_q, dtype=np.float64)
    cwc_sd = np.empty(n_q, dtype=np.float64)
    cwc_p05 = np.empty(n_q, dtype=np.float64)
    cwc_p95 = np.empty(n_q, dtype=np.float64)
    ccc_mu = np.empty(n_q, dtype=np.float64)
    ccc_sd = np.empty(n_q, dtype=np.float64)
    recon_rmse = np.empty(n_q, dtype=np.float64)

    if n_q == 0:
        return {
            "cwc_mu": cwc_mu, "cwc_sd": cwc_sd, "cwc_p05": cwc_p05, "cwc_p95": cwc_p95,
            "ccc_mu": ccc_mu, "ccc_sd": ccc_sd, "recon_rmse_std": recon_rmse,
        }

    q_std = lut["scaler"].transform(q)
    tree: cKDTree = lut["tree"]

    for start in range(0, n_q, chunk_size):
        end = min(start + chunk_size, n_q)
        top_d, top_idx = tree.query(q_std[start:end], k=k_eff, workers=workers)
        if k_eff == 1:
            top_d = top_d[:, None]
            top_idx = top_idx[:, None]
        w = 1.0 / (top_d + 1e-6)
        w /= np.sum(w, axis=1, keepdims=True)

        yc = y_cwc_all[top_idx]
        mu_c = np.sum(w * yc, axis=1)
        var_c = np.sum(w * (yc - mu_c[:, None]) ** 2, axis=1)
        cwc_mu[start:end] = mu_c
        cwc_sd[start:end] = np.sqrt(np.maximum(0.0, var_c))
        cwc_p05[start:end] = np.percentile(yc, 5, axis=1)
        cwc_p95[start:end] = np.percentile(yc, 95, axis=1)

        yg = y_ccc_all[top_idx]
        mu_g = np.sum(w * yg, axis=1)
        var_g = np.sum(w * (yg - mu_g[:, None]) ** 2, axis=1)
        ccc_mu[start:end] = mu_g
        ccc_sd[start:end] = np.sqrt(np.maximum(0.0, var_g))
        recon_rmse[start:end] = top_d[:, 0] * inv_sqrt_d

    return {
        "cwc_mu": cwc_mu,
        "cwc_sd": cwc_sd,
        "cwc_p05": cwc_p05,
        "cwc_p95": cwc_p95,
        "ccc_mu": ccc_mu,
        "ccc_sd": ccc_sd,
        "recon_rmse_std": recon_rmse,
    }


def derive_and_verify_thresholds(
    lut: dict,
    exp17_preds_path: Path = EXP17_PREDS_CSV,
    exp17_metrics_path: Path = EXP17_METRICS_CSV,
) -> dict:
    """Verify bit-for-bit reproduction of Exp 17 LUT_top40 and derive frozen abstention thresholds."""
    p17 = pd.read_csv(exp17_preds_path)
    m17 = pd.read_csv(exp17_metrics_path)
    repro = predict_lut_exact(lut, lut["b_te_exp17"], workers=-1)

    max_diff_cwc_mu = float(np.max(np.abs(repro["cwc_mu"] - p17["CWC_green_pred_lut"].to_numpy())))
    max_diff_cwc_sd = float(np.max(np.abs(repro["cwc_sd"] - p17["CWC_green_sd_lut"].to_numpy())))
    max_diff_ccc_mu = float(np.max(np.abs(repro["ccc_mu"] - p17["CCC_pred_lut"].to_numpy())))
    max_diff_ccc_sd = float(np.max(np.abs(repro["ccc_sd"] - p17["CCC_sd_lut"].to_numpy())))
    if max(max_diff_cwc_mu, max_diff_cwc_sd, max_diff_ccc_mu, max_diff_ccc_sd) > 1e-11:
        raise RuntimeError(
            "Frozen LUT failed exact reproduction check against Exp 17: "
            f"cwc_mu={max_diff_cwc_mu}, cwc_sd={max_diff_cwc_sd}, "
            f"ccc_mu={max_diff_ccc_mu}, ccc_sd={max_diff_ccc_sd}"
        )

    cwc_sd_ref = p17["CWC_green_sd_lut"].to_numpy(dtype=np.float64)
    cwc_err_ref = np.abs(p17["CWC_green_pred_lut"].to_numpy(dtype=np.float64) - p17["CWC_green_true"].to_numpy(dtype=np.float64))
    ccc_sd_ref = p17["CCC_sd_lut"].to_numpy(dtype=np.float64)
    recon_ref = repro["recon_rmse_std"]

    tau_cwc_q90 = float(np.quantile(cwc_sd_ref, 0.90))
    tau_cwc_q75 = float(np.quantile(cwc_sd_ref, 0.75))
    tau_ccc_q90 = float(np.quantile(ccc_sd_ref, 0.90))
    tau_recon_q95 = float(np.quantile(recon_ref, 0.95))
    tau_recon_q99 = float(np.quantile(recon_ref, 0.99))

    row_cwc = m17[
        (m17["model"] == "LUT_top40")
        & (m17["candidate"] == "CWC_green")
        & (m17["feature_set"] == "bands_10")
        & (m17["arm"] == "test_id_sigma003")
    ].iloc[0]
    row_ccc = m17[
        (m17["model"] == "LUT_top40")
        & (m17["candidate"] == "CCC")
        & (m17["feature_set"] == "bands_10")
        & (m17["arm"] == "test_id_sigma003")
    ].iloc[0]

    keep90 = cwc_sd_ref <= tau_cwc_q90
    return {
        "anchor_target": "CWC_green",
        "anchor_formula": "10 * Cw * LAI",
        "anchor_unit": "kg m-2",
        "anchor_unit_correction_note": (
            "Task prompt wrote '(10*Cw*LAI, g cm^-2)'; dimensionally Cw (cm = g cm^-2) * LAI (m^2 m^-2) = g cm^-2, "
            "and factor 10 converts g cm^-2 -> kg m^-2 (1 g cm^-2 = 10 kg m^-2)."
        ),
        "secondary_target": "CCC",
        "secondary_formula": "0.01 * Cab * LAI",
        "secondary_unit": "g m-2",
        "uncertainty_estimator": "LUT_top40 inverse-distance weighted SD (uncalibrated synthetic dispersion)",
        "primary_abstention_rule": "CWC_green_sd_lut > tau_sd_cwc_q90",
        "tau_sd_cwc_q90": tau_cwc_q90,
        "tau_sd_cwc_q75_sensitivity": tau_cwc_q75,
        "tau_sd_ccc_q90": tau_ccc_q90,
        "tau_recon_q95_diag": tau_recon_q95,
        "tau_recon_q99_diag": tau_recon_q99,
        "exp17_cwc_id_n": int(len(cwc_sd_ref)),
        "exp17_cwc_emp_90_p05_p95_coverage": float(row_cwc["emp_90_interval_coverage_diag"]),
        "exp17_cwc_emp_1645sd_coverage": float(np.mean(cwc_err_ref <= 1.645 * cwc_sd_ref)),
        "exp17_cwc_emp_1sd_coverage": float(np.mean(cwc_err_ref <= cwc_sd_ref)),
        "exp17_cwc_rmse_all": float(row_cwc["rmse"]),
        "exp17_cwc_rmse_kept_q90": float(np.sqrt(np.mean(cwc_err_ref[keep90] ** 2))),
        "exp17_cwc_rmse_abstained_q90": float(np.sqrt(np.mean(cwc_err_ref[~keep90] ** 2))),
        "exp17_cwc_sd_quantiles": {
            str(q): float(np.quantile(cwc_sd_ref, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0)
        },
        "exp17_ccc_emp_90_p05_p95_coverage": float(row_ccc["emp_90_interval_coverage_diag"]),
        "exp17_recon_quantiles": {
            str(q): float(np.quantile(recon_ref, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0)
        },
        "exact_repro_max_abs_diff": {
            "CWC_green_pred_lut": max_diff_cwc_mu,
            "CWC_green_sd_lut": max_diff_cwc_sd,
            "CCC_pred_lut": max_diff_ccc_mu,
            "CCC_sd_lut": max_diff_ccc_sd,
        },
        "cwc_candidate_meta": CANDIDATE_META["CWC_green"],
        "ccc_candidate_meta": CANDIDATE_META["CCC"],
    }


def nominal_prosail_for_scene(
    platform: str,
    sza_deg: float,
    srfs: dict[str, tuple[dict, Path, str]],
) -> np.ndarray:
    """Return nominal PROSAIL-D 10-band SDR reflectance at scene SZA (tto=0, psi=0) with platform SRF."""
    plat_key = "S2A" if "2A" in str(platform).upper() else "S2B"
    geom = {"tts": float(sza_deg), "tto": 0.0, "psi": 0.0}
    spec = ident.run_prosail_d_spectrum(NOMINAL, geometry=geom)
    return ident.convolve_spectra(WAVELENGTH_NM, spec, srfs[plat_key][0])[0]
