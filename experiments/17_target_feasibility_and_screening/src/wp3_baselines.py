"""WP3 — Single-date baselines (indices, vectorized LUT, 12x5n lbfgs MLP, ExtraTrees)."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from common import (
    BANDS,
    BROAD_14_RANGES,
    CANDIDATES,
    CANDIDATE_META,
    DEFAULT_GEOMETRY,
    FULL_14,
    INDEX_NAMES,
    NOMINAL,
    PROSAIL_11_RANGES,
    WAVELENGTH_NM,
    WEED,
    candidate_matrix_from_df,
    compute_indices_array,
    ident,
)

ALPHAS = (0.0, 1e-4, 1e-3, 1e-2, 0.1, 1.0)


def _run_spectra_and_bands(
    df: pd.DataFrame,
    srf_primary: dict,
    srf_secondary: dict | None = None,
    weed_fractions: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Simulate PROSAIL-D bands (optionally mixing generic weed in band space)."""
    n = len(df)
    specs = np.empty((n, WAVELENGTH_NM.size), dtype=float)
    records = df.to_dict(orient="records")
    for i, rec in enumerate(records):
        geom = {
            "tts": float(rec.get("tts", DEFAULT_GEOMETRY["tts"])),
            "tto": float(rec.get("tto", DEFAULT_GEOMETRY["tto"])),
            "psi": float(rec.get("psi", DEFAULT_GEOMETRY["psi"])),
        }
        specs[i] = ident.run_prosail_d_spectrum(rec, geometry=geom)

    b1 = ident.convolve_spectra(WAVELENGTH_NM, specs, srf_primary)
    b2 = ident.convolve_spectra(WAVELENGTH_NM, specs, srf_secondary) if srf_secondary is not None else None

    if weed_fractions is not None:
        fw = np.asarray(weed_fractions, dtype=float)
        if np.any(fw > 0):
            specs_w = np.empty((n, WAVELENGTH_NM.size), dtype=float)
            for i, rec in enumerate(records):
                if fw[i] <= 0:
                    specs_w[i] = 0.0
                    continue
                wp = dict(WEED)
                wp["psoil"] = float(rec["psoil"])
                wp["rsoil"] = float(rec["rsoil"])
                geom = {
                    "tts": float(rec.get("tts", DEFAULT_GEOMETRY["tts"])),
                    "tto": float(rec.get("tto", DEFAULT_GEOMETRY["tto"])),
                    "psi": float(rec.get("psi", DEFAULT_GEOMETRY["psi"])),
                }
                specs_w[i] = ident.run_prosail_d_spectrum(wp, geometry=geom)
            bw1 = ident.convolve_spectra(WAVELENGTH_NM, specs_w, srf_primary)
            b1 = (1.0 - fw[:, None]) * b1 + fw[:, None] * bw1
            if b2 is not None:
                bw2 = ident.convolve_spectra(WAVELENGTH_NM, specs_w, srf_secondary)
                b2 = (1.0 - fw[:, None]) * b2 + fw[:, None] * bw2
    return b1, b2


def _add_noise(bands: np.ndarray, sigma: float, rng: np.random.Generator) -> tuple[np.ndarray, int]:
    if sigma <= 0.0:
        return bands.copy(), int(np.sum(np.any((bands < 0.0) | (bands > 1.0), axis=1)))
    noisy = bands + rng.normal(0.0, sigma, size=bands.shape)
    oor = int(np.sum(np.any((noisy < 0.0) | (noisy > 1.0), axis=1)))
    return noisy, oor


def sample_corr_shifted_design(bounds: dict, n: int, rho: float, seed: int) -> pd.DataFrame:
    """LHS design where (Cw, LAI) follow a Gaussian copula with target rank correlation rho."""
    df = ident.sample_lhs(bounds, n, seed)
    rng = np.random.default_rng(seed + 7919)
    cov = np.array([[1.0, rho], [rho, 1.0]], dtype=float)
    z = rng.multivariate_normal([0.0, 0.0], cov, size=n)
    u = norm.cdf(z)
    cw_lo, cw_hi = bounds["Cw"]
    lai_lo, lai_hi = bounds["LAI"]
    df["Cw"] = cw_lo + u[:, 0] * (cw_hi - cw_lo)
    df["LAI"] = lai_lo + u[:, 1] * (lai_hi - lai_lo)
    return df


def _build_features(bands: np.ndarray, df_params: pd.DataFrame, feature_set: str) -> np.ndarray:
    if feature_set == "bands_10":
        return bands
    tts = df_params["tts"].to_numpy(float) if "tts" in df_params.columns else np.full(len(bands), DEFAULT_GEOMETRY["tts"])
    cos_sza = np.cos(np.deg2rad(tts))[:, None]
    if feature_set == "bands_10_plus_sza":
        return np.hstack([bands, cos_sza])
    if feature_set == "bands_10_plus_full_geom":
        tto = df_params["tto"].to_numpy(float) if "tto" in df_params.columns else np.full(len(bands), DEFAULT_GEOMETRY["tto"])
        psi = df_params["psi"].to_numpy(float) if "psi" in df_params.columns else np.full(len(bands), DEFAULT_GEOMETRY["psi"])
        return np.hstack([bands, cos_sza, np.cos(np.deg2rad(tto))[:, None], np.cos(np.deg2rad(psi))[:, None]])
    raise ValueError(f"Unknown feature_set: {feature_set}")


def vectorized_lut_predict(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_query: np.ndarray,
    k: int,
    chunk_size: int = 256,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Chunked vectorized top-k inverse-distance LUT retrieval.

    Returns: pred_mean, pred_sd, pred_p05, pred_p95, recon_rmse (standardized feature distance).
    """
    n_tr = x_train.shape[0]
    k_eff = max(1, min(int(k), n_tr))
    scaler = StandardScaler().fit(x_train)
    xt = scaler.transform(x_train)
    xq = scaler.transform(x_query)
    xt_norm2 = np.sum(xt * xt, axis=1)[None, :]

    n_q = xq.shape[0]
    pred_mean = np.empty(n_q, dtype=float)
    pred_sd = np.empty(n_q, dtype=float)
    pred_p05 = np.empty(n_q, dtype=float)
    pred_p95 = np.empty(n_q, dtype=float)
    recon_rmse = np.empty(n_q, dtype=float)

    for start in range(0, n_q, chunk_size):
        end = min(start + chunk_size, n_q)
        qc = xq[start:end]
        qc_norm2 = np.sum(qc * qc, axis=1)[:, None]
        d2 = np.maximum(0.0, qc_norm2 + xt_norm2 - 2.0 * (qc @ xt.T))
        top_idx = np.argpartition(d2, kth=k_eff - 1, axis=1)[:, :k_eff]
        top_d = np.sqrt(np.take_along_axis(d2, top_idx, axis=1))
        top_y = y_train[top_idx]
        w = 1.0 / (top_d + 1e-6)
        w = w / np.sum(w, axis=1, keepdims=True)
        mu = np.sum(w * top_y, axis=1)
        var = np.sum(w * (top_y - mu[:, None]) ** 2, axis=1)
        pred_mean[start:end] = mu
        pred_sd[start:end] = np.sqrt(np.maximum(0.0, var))
        pred_p05[start:end] = np.percentile(top_y, 5, axis=1)
        pred_p95[start:end] = np.percentile(top_y, 95, axis=1)
        recon_rmse[start:end] = np.min(top_d, axis=1) / np.sqrt(x_train.shape[1])
    return pred_mean, pred_sd, pred_p05, pred_p95, recon_rmse


def _fit_index_models(
    idx_train: np.ndarray,
    y_train: np.ndarray,
    idx_val: np.ndarray,
    y_val: np.ndarray,
) -> tuple[str, dict, pd.DataFrame]:
    """Fit linear/deg-2 Ridge per predeclared index on train; select (degree, alpha) & best index on val."""
    rows = []
    fitted = {}
    for j, iname in enumerate(INDEX_NAMES):
        xt = idx_train[:, j]
        xv = idx_val[:, j]
        tr_ok = np.isfinite(xt)
        va_ok = np.isfinite(xv)
        best = None
        for deg in (1, 2):
            design_tr = xt[tr_ok, None] if deg == 1 else np.column_stack([xt[tr_ok], xt[tr_ok] ** 2])
            design_va = xv[va_ok, None] if deg == 1 else np.column_stack([xv[va_ok], xv[va_ok] ** 2])
            sc = StandardScaler().fit(design_tr)
            zt = sc.transform(design_tr)
            zv = sc.transform(design_va)
            for alpha in ALPHAS:
                reg = Ridge(alpha=alpha)
                reg.fit(zt, y_train[tr_ok])
                pv = reg.predict(zv)
                rmse_v = float(np.sqrt(mean_squared_error(y_val[va_ok], pv)))
                if best is None or rmse_v < best["val_rmse"]:
                    best = {"degree": deg, "alpha": alpha, "val_rmse": rmse_v, "scaler": sc, "reg": reg}
        fitted[iname] = best
        rows.append({
            "index": iname,
            "selected_degree": best["degree"],
            "selected_alpha": best["alpha"],
            "val_rmse": best["val_rmse"],
        })
    tbl = pd.DataFrame(rows).sort_values("val_rmse").reset_index(drop=True)
    best_index = str(tbl.iloc[0]["index"])
    return best_index, fitted, tbl


def _predict_index(fitted_entry: dict, idx_col: np.ndarray) -> np.ndarray:
    out = np.full(len(idx_col), np.nan, dtype=float)
    ok = np.isfinite(idx_col)
    if not np.any(ok):
        return out
    deg = fitted_entry["degree"]
    design = idx_col[ok, None] if deg == 1 else np.column_stack([idx_col[ok], idx_col[ok] ** 2])
    out[ok] = fitted_entry["reg"].predict(fitted_entry["scaler"].transform(design))
    return out


def _fit_mlp_ensemble(
    x_train: np.ndarray,
    y_train: np.ndarray,
    n_members: int,
    max_iter: int,
    seed: int,
) -> dict:
    sc_x = StandardScaler().fit(x_train)
    sc_y = StandardScaler().fit(y_train[:, None])
    xt = sc_x.transform(x_train)
    yt = sc_y.transform(y_train[:, None]).ravel()
    members = []
    n_hit_max = 0
    ss = np.random.SeedSequence(seed).spawn(n_members)
    for m_idx in range(n_members):
        m_seed = int(ss[m_idx].generate_state(1)[0])
        mlp = MLPRegressor(
            hidden_layer_sizes=(5,),
            activation="tanh",
            solver="lbfgs",
            alpha=1e-3,
            max_iter=max_iter,
            random_state=m_seed,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            mlp.fit(xt, yt)
        if getattr(mlp, "n_iter_", 0) >= max_iter:
            n_hit_max += 1
        members.append(mlp)
    return {"sc_x": sc_x, "sc_y": sc_y, "members": members, "n_hit_max_iter": n_hit_max, "n_members": n_members}


def _predict_mlp_ensemble(bundle: dict, x_query: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    xq = bundle["sc_x"].transform(x_query)
    preds = np.vstack([
        bundle["sc_y"].inverse_transform(m.predict(xq)[:, None]).ravel()
        for m in bundle["members"]
    ])
    return np.median(preds, axis=0), np.std(preds, axis=0, ddof=1) if preds.shape[0] > 1 else np.zeros(xq.shape[0])


def _compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    cand_name: str,
    y_sd: np.ndarray | None = None,
    p05: np.ndarray | None = None,
    p95: np.ndarray | None = None,
) -> dict:
    ok = np.isfinite(y_true) & np.isfinite(y_pred)
    yt = y_true[ok]
    yp = y_pred[ok]
    n = int(len(yt))
    if n == 0:
        return {"n": 0, "rmse": None, "mae": None, "bias": None, "nrmse_range": None, "nrmse_std": None, "r2": None, "pearson_r": None, "spearman_rho": None, "non_physical_frac": None}
    meta = CANDIDATE_META[cand_name]
    span = max(meta["max"] - meta["min"], 1e-12)
    sd_true = float(np.std(yt, ddof=1)) if n > 1 else np.nan
    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    mae = float(mean_absolute_error(yt, yp))
    bias = float(np.mean(yp - yt))
    r2 = float(r2_score(yt, yp)) if n > 1 and np.var(yt) > 0 else None
    pr = float(np.corrcoef(yt, yp)[0, 1]) if n > 1 and np.std(yt) > 0 and np.std(yp) > 0 else None
    sp = float(spearmanr(yt, yp).statistic) if n > 1 and np.std(yt) > 0 and np.std(yp) > 0 else None
    non_phys = float(np.mean((yp < 0.0) | (yp > meta["max"])))
    out = {
        "n": n,
        "rmse": rmse,
        "mae": mae,
        "bias": bias,
        "nrmse_range": float(rmse / span),
        "nrmse_std": float(rmse / sd_true) if np.isfinite(sd_true) and sd_true > 0 else None,
        "r2": r2,
        "pearson_r": pr,
        "spearman_rho": sp,
        "non_physical_frac": non_phys,
    }
    if y_sd is not None:
        sd_ok = y_sd[ok]
        err = np.abs(yp - yt)
        sp_u = float(spearmanr(sd_ok, err).statistic) if n > 1 and np.std(sd_ok) > 0 else None
        out["mean_pred_sd"] = float(np.mean(sd_ok))
        out["sd_vs_abs_err_spearman"] = sp_u if (sp_u is not None and np.isfinite(sp_u)) else None
        out["ratio_mae_to_mean_sd"] = float(mae / np.mean(sd_ok)) if np.mean(sd_ok) > 0 else None
    if p05 is not None and p95 is not None:
        out["emp_90_interval_coverage_diag"] = float(np.mean((yt >= p05[ok]) & (yt <= p95[ok])))
    return out


def _paired_bootstrap_delta_rmse(
    y_true: np.ndarray,
    pred_model: np.ndarray,
    pred_ref: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    ok = np.isfinite(y_true) & np.isfinite(pred_model) & np.isfinite(pred_ref)
    yt, pm, pr = y_true[ok], pred_model[ok], pred_ref[ok]
    n = len(yt)
    if n < 5:
        return {"delta_rmse": None, "ci_lo": None, "ci_hi": None}
    em2 = (pm - yt) ** 2
    er2 = (pr - yt) ** 2
    point = float(np.sqrt(np.mean(em2)) - np.sqrt(np.mean(er2)))
    rng = np.random.default_rng(seed)
    deltas = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        deltas[b] = np.sqrt(np.mean(em2[idx])) - np.sqrt(np.mean(er2[idx]))
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    return {"delta_rmse": point, "ci_lo": float(lo), "ci_hi": float(hi)}


def run_wp3(
    out_dir: Path,
    srfs: dict[str, tuple[dict, Path, str]],
    n_train: int = 4000,
    n_val: int = 1000,
    n_test: int = 1500,
    n_stress: int = 500,
    n_mlp_members: int = 12,
    mlp_max_iter: int = 400,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    """Execute WP3 and write metrics, predictions, bootstrap CIs, and convergence logs under out_dir/wp3/."""
    wp3_dir = out_dir / "wp3"
    wp3_dir.mkdir(parents=True, exist_ok=True)
    srf_s2a = srfs["S2A"][0]
    srf_s2b = srfs["S2B"][0]
    k_lut = max(10, min(50, int(round(0.01 * n_train))))

    ss = np.random.SeedSequence(seed + 5000).spawn(20)
    rng_noise = lambda idx: np.random.default_rng(ss[idx])

    # ---- Primary 14-param broad datasets (no weed) ----
    df_tr = ident.sample_lhs(BROAD_14_RANGES, n_train, int(ss[0].generate_state(1)[0]))
    df_va = ident.sample_lhs(BROAD_14_RANGES, n_val, int(ss[1].generate_state(1)[0]))
    df_te = ident.sample_lhs(BROAD_14_RANGES, n_test, int(ss[2].generate_state(1)[0]))

    b_tr_clean, _ = _run_spectra_and_bands(df_tr, srf_s2a)
    b_va_clean, _ = _run_spectra_and_bands(df_va, srf_s2a)
    b_te_s2a_clean, b_te_s2b_clean = _run_spectra_and_bands(df_te, srf_s2a, srf_secondary=srf_s2b)

    b_tr, oor_tr = _add_noise(b_tr_clean, 0.003, rng_noise(3))
    b_va, _ = _add_noise(b_va_clean, 0.003, rng_noise(4))
    b_te_003, oor_te_003 = _add_noise(b_te_s2a_clean, 0.003, rng_noise(5))
    b_te_005, _ = _add_noise(b_te_s2a_clean, 0.005, rng_noise(6))
    b_te_s2b, _ = _add_noise(b_te_s2b_clean, 0.003, rng_noise(7))

    # Extrapolated OOD & correlation-shift & weed test sets
    ood_high_lai_bounds = {**BROAD_14_RANGES, "LAI": (6.0, 8.0)}
    df_high_lai = ident.sample_lhs(ood_high_lai_bounds, n_stress, int(ss[8].generate_state(1)[0]))
    b_high_lai_c, _ = _run_spectra_and_bands(df_high_lai, srf_s2a)
    b_high_lai, _ = _add_noise(b_high_lai_c, 0.003, rng_noise(8))

    df_corr_pos = sample_corr_shifted_design(BROAD_14_RANGES, n_stress, rho=0.7, seed=int(ss[9].generate_state(1)[0]))
    b_corr_pos_c, _ = _run_spectra_and_bands(df_corr_pos, srf_s2a)
    b_corr_pos, _ = _add_noise(b_corr_pos_c, 0.003, rng_noise(9))

    df_corr_neg = sample_corr_shifted_design(BROAD_14_RANGES, n_stress, rho=-0.7, seed=int(ss[10].generate_state(1)[0]))
    b_corr_neg_c, _ = _run_spectra_and_bands(df_corr_neg, srf_s2a)
    b_corr_neg, _ = _add_noise(b_corr_neg_c, 0.003, rng_noise(10))

    df_weed = ident.sample_lhs({**BROAD_14_RANGES, "weed_fraction": (0.0, 0.5)}, n_stress, int(ss[11].generate_state(1)[0]))
    b_weed_c, _ = _run_spectra_and_bands(df_weed[list(FULL_14)], srf_s2a, weed_fractions=df_weed["weed_fraction"].to_numpy())
    b_weed, _ = _add_noise(b_weed_c, 0.003, rng_noise(11))

    y_tr_all = candidate_matrix_from_df(df_tr)
    y_va_all = candidate_matrix_from_df(df_va)
    y_te_all = candidate_matrix_from_df(df_te)
    y_high_all = candidate_matrix_from_df(df_high_lai)
    y_cp_all = candidate_matrix_from_df(df_corr_pos)
    y_cn_all = candidate_matrix_from_df(df_corr_neg)
    y_weed_crop = candidate_matrix_from_df(df_weed, weed_target="crop_share")
    y_weed_total = candidate_matrix_from_df(df_weed, weed_target="total_pixel")

    dense_mask = (df_te["LAI"].to_numpy(float) >= 4.0) & (df_te["LAI"].to_numpy(float) <= 6.0)

    idx_tr = compute_indices_array(b_tr)
    idx_va = compute_indices_array(b_va)

    arms_broad = [
        ("test_id_sigma003", b_te_003, df_te, y_te_all, None),
        ("test_id_noiseless", b_te_s2a_clean, df_te, y_te_all, None),
        ("test_id_sigma005", b_te_005, df_te, y_te_all, None),
        ("test_s2b_transfer", b_te_s2b, df_te, y_te_all, None),
        ("test_dense_slice_in_domain", b_te_003[dense_mask], df_te.iloc[dense_mask], y_te_all.iloc[dense_mask].reset_index(drop=True), None),
        ("test_ood_high_lai_6_8", b_high_lai, df_high_lai, y_high_all, None),
        ("test_ood_corr_shift_pos", b_corr_pos, df_corr_pos, y_cp_all, None),
        ("test_ood_corr_shift_neg", b_corr_neg, df_corr_neg, y_cn_all, None),
        ("test_weed_crop_share", b_weed, df_weed, y_weed_crop, "crop_share"),
        ("test_weed_total_pixel", b_weed, df_weed, y_weed_total, "total_pixel"),
    ]

    metrics_rows = []
    index_tbl_rows = []
    bootstrap_rows = []
    conv_rows = []
    strat_rows = []
    pred_exports = {"LAI_true": y_te_all["LAI"].to_numpy(float)}
    best_model_by_cand = {}

    for cand in CANDIDATES:
        yt_tr = y_tr_all[cand].to_numpy(float)
        yt_va = y_va_all[cand].to_numpy(float)
        best_idx_name, idx_models, idx_tbl = _fit_index_models(idx_tr, yt_tr, idx_va, yt_va)
        idx_tbl.insert(0, "candidate", cand)
        index_tbl_rows.append(idx_tbl)

        # Evaluate best predeclared index on all arms
        best_idx_preds_id = None
        for arm_name, b_arm, _, y_arm_df, _ in arms_broad:
            if len(b_arm) == 0:
                continue
            i_arm = compute_indices_array(b_arm)
            j_best = INDEX_NAMES.index(best_idx_name)
            yp_idx = _predict_index(idx_models[best_idx_name], i_arm[:, j_best])
            if arm_name == "test_id_sigma003":
                best_idx_preds_id = yp_idx
            m = _compute_metrics(y_arm_df[cand].to_numpy(float), yp_idx, cand)
            metrics_rows.append({
                "regime": "broad_14", "feature_set": "best_index", "candidate": cand,
                "model": f"Index:{best_idx_name}", "arm": arm_name, **m,
            })

        # Evaluate LUT, MLP_12x5n, ExtraTrees on primary bands_10 + geometry ablation on test_id_sigma003
        for fset in ("bands_10", "bands_10_plus_sza", "bands_10_plus_full_geom"):
            x_tr_f = _build_features(b_tr, df_tr, fset)
            mlp_bundle = _fit_mlp_ensemble(x_tr_f, yt_tr, n_members=n_mlp_members, max_iter=mlp_max_iter, seed=seed + CANDIDATES.index(cand) * 100 + len(fset))
            conv_rows.append({
                "regime": "broad_14", "feature_set": fset, "candidate": cand,
                "n_members": mlp_bundle["n_members"],
                "n_hit_max_iter": mlp_bundle["n_hit_max_iter"],
                "max_iter": mlp_max_iter,
            })
            et = ExtraTreesRegressor(n_estimators=160, min_samples_leaf=2, max_features=1.0, random_state=seed, n_jobs=-1)
            et.fit(x_tr_f, yt_tr)

            target_arms = arms_broad if fset == "bands_10" else [arms_broad[0], arms_broad[3]]
            for arm_name, b_arm, df_arm, y_arm_df, _ in target_arms:
                if len(b_arm) == 0:
                    continue
                x_q = _build_features(b_arm, df_arm, fset)
                yt_a = y_arm_df[cand].to_numpy(float)

                # LUT
                lut_mu, lut_sd, lut_p05, lut_p95, lut_recon = vectorized_lut_predict(x_tr_f, yt_tr, x_q, k=k_lut)
                m_lut = _compute_metrics(yt_a, lut_mu, cand, y_sd=lut_sd, p05=lut_p05, p95=lut_p95)
                m_lut["mean_recon_rmse_std"] = float(np.mean(lut_recon))
                metrics_rows.append({"regime": "broad_14", "feature_set": fset, "candidate": cand, "model": f"LUT_top{k_lut}", "arm": arm_name, **m_lut})

                # MLP
                mlp_med, mlp_sd = _predict_mlp_ensemble(mlp_bundle, x_q)
                m_mlp = _compute_metrics(yt_a, mlp_med, cand, y_sd=mlp_sd)
                metrics_rows.append({"regime": "broad_14", "feature_set": fset, "candidate": cand, "model": f"MLP_{n_mlp_members}x5n", "arm": arm_name, **m_mlp})

                # ExtraTrees
                et_pred = et.predict(x_q)
                m_et = _compute_metrics(yt_a, et_pred, cand)
                metrics_rows.append({"regime": "broad_14", "feature_set": fset, "candidate": cand, "model": "ExtraTrees", "arm": arm_name, **m_et})

                if fset == "bands_10" and arm_name == "test_id_sigma003":
                    # Bootstrap vs best index
                    for mlabel, preds in ((f"LUT_top{k_lut}", lut_mu), (f"MLP_{n_mlp_members}x5n", mlp_med), ("ExtraTrees", et_pred)):
                        bs = _paired_bootstrap_delta_rmse(yt_a, preds, best_idx_preds_id, n_boot=n_boot, seed=seed + 31)
                        bootstrap_rows.append({
                            "candidate": cand, "model": mlabel, "ref_index": best_idx_name,
                            "arm": arm_name, **bs,
                        })
                    # Save best model predictions + uncertainty for diagnostic plots
                    choices = [
                        (f"LUT_top{k_lut}", m_lut["rmse"], lut_mu, lut_sd),
                        (f"MLP_{n_mlp_members}x5n", m_mlp["rmse"], mlp_med, mlp_sd),
                        ("ExtraTrees", m_et["rmse"], et_pred, None),
                    ]
                    best_name, _, best_p, best_sd = min(choices, key=lambda t: t[1])
                    best_model_by_cand[cand] = best_name
                    pred_exports[f"{cand}_true"] = yt_a
                    pred_exports[f"{cand}_pred_best"] = best_p
                    pred_exports[f"{cand}_pred_mlp"] = mlp_med
                    pred_exports[f"{cand}_sd_mlp"] = mlp_sd
                    pred_exports[f"{cand}_pred_lut"] = lut_mu
                    pred_exports[f"{cand}_sd_lut"] = lut_sd
                    pred_exports[f"{cand}_pred_idx"] = best_idx_preds_id
                    # Stratified RMSE by LAI and rsoil bins
                    lai_arr = df_arm["LAI"].to_numpy(float)
                    rsoil_arr = df_arm["rsoil"].to_numpy(float)
                    for bin_lbl, mask in (
                        ("LAI_<1", lai_arr < 1.0),
                        ("LAI_1-3", (lai_arr >= 1.0) & (lai_arr < 3.0)),
                        ("LAI_>3", lai_arr >= 3.0),
                        ("rsoil_low", rsoil_arr < 0.85),
                        ("rsoil_mid", (rsoil_arr >= 0.85) & (rsoil_arr <= 1.15)),
                        ("rsoil_high", rsoil_arr > 1.15),
                    ):
                        if np.sum(mask) >= 3:
                            strat_rows.append({
                                "candidate": cand, "model": best_name, "arm": arm_name,
                                "stratum": bin_lbl,
                                **_compute_metrics(yt_a[mask], best_p[mask], cand),
                            })
                if fset == "bands_10" and arm_name == "test_weed_crop_share":
                    fw_arr = df_arm["weed_fraction"].to_numpy(float)
                    for bin_lbl, mask in (
                        ("f_weed_0-0.15", fw_arr < 0.15),
                        ("f_weed_0.15-0.35", (fw_arr >= 0.15) & (fw_arr < 0.35)),
                        ("f_weed_0.35-0.50", fw_arr >= 0.35),
                    ):
                        if np.sum(mask) >= 3:
                            strat_rows.append({
                                "candidate": cand, "model": f"MLP_{n_mlp_members}x5n", "arm": arm_name,
                                "stratum": bin_lbl,
                                **_compute_metrics(yt_a[mask], mlp_med[mask], cand),
                            })

    # ---- Secondary 9-param clean -> stress attribution table ----
    clean_bounds = dict(PROSAIL_11_RANGES)
    clean_bounds["psoil"] = (NOMINAL["psoil"], NOMINAL["psoil"])
    clean_bounds["rsoil"] = (NOMINAL["rsoil"], NOMINAL["rsoil"])
    clean_bounds.update({k: (DEFAULT_GEOMETRY[k], DEFAULT_GEOMETRY[k]) for k in ("tts", "tto", "psi")})

    df_c_tr = ident.sample_lhs(clean_bounds, n_train, int(ss[12].generate_state(1)[0]))
    df_c_te = ident.sample_lhs(clean_bounds, n_stress, int(ss[13].generate_state(1)[0]))
    df_s_geom = ident.sample_lhs({**clean_bounds, "tts": (15.0, 60.0), "tto": (0.0, 12.0), "psi": (0.0, 180.0)}, n_stress, int(ss[14].generate_state(1)[0]))
    df_s_soil = ident.sample_lhs({**clean_bounds, "psoil": (0.0, 1.0), "rsoil": (0.5, 1.5)}, n_stress, int(ss[15].generate_state(1)[0]))
    df_s_weed = ident.sample_lhs({**clean_bounds, "weed_fraction": (0.0, 0.5)}, n_stress, int(ss[16].generate_state(1)[0]))
    df_s_comb = ident.sample_lhs({**BROAD_14_RANGES, "weed_fraction": (0.0, 0.5)}, n_stress, int(ss[17].generate_state(1)[0]))

    bc_tr, _ = _run_spectra_and_bands(df_c_tr, srf_s2a)
    bc_tr_n, _ = _add_noise(bc_tr, 0.003, rng_noise(12))
    stress_arms = []
    for s_idx, (slbl, sdf, has_weed) in enumerate([
        ("clean_holdout", df_c_te, False),
        ("stress_geometry", df_s_geom, False),
        ("stress_soil", df_s_soil, False),
        ("stress_weed_crop_share", df_s_weed, True),
        ("stress_combined_crop_share", df_s_comb, True),
    ]):
        wf = sdf["weed_fraction"].to_numpy() if has_weed else None
        sb, _ = _run_spectra_and_bands(sdf[list(FULL_14)], srf_s2a, weed_fractions=wf)
        sb_n, _ = _add_noise(sb, 0.003, rng_noise(13 + (s_idx % 5)))
        stress_arms.append((slbl, sb_n, candidate_matrix_from_df(sdf, weed_target="crop_share")))

    yc_tr_all = candidate_matrix_from_df(df_c_tr)
    for cand in CANDIDATES:
        yt_c_tr = yc_tr_all[cand].to_numpy(float)
        et_c = ExtraTreesRegressor(n_estimators=160, min_samples_leaf=2, max_features=1.0, random_state=seed, n_jobs=-1)
        et_c.fit(bc_tr_n, yt_c_tr)
        for slbl, sb_n, ys_df in stress_arms:
            yt_s = ys_df[cand].to_numpy(float)
            p_et = et_c.predict(sb_n)
            metrics_rows.append({
                "regime": "clean_9_to_stress", "feature_set": "bands_10", "candidate": cand,
                "model": "ExtraTrees", "arm": slbl, **_compute_metrics(yt_s, p_et, cand),
            })

    metrics_df = pd.DataFrame(metrics_rows)
    index_df = pd.concat(index_tbl_rows, ignore_index=True)
    bootstrap_df = pd.DataFrame(bootstrap_rows)
    conv_df = pd.DataFrame(conv_rows)
    strat_df = pd.DataFrame(strat_rows)
    preds_df = pd.DataFrame(pred_exports)

    metrics_df.to_csv(wp3_dir / "wp3_metrics.csv", index=False)
    index_df.to_csv(wp3_dir / "wp3_index_selection_val.csv", index=False)
    bootstrap_df.to_csv(wp3_dir / "wp3_paired_bootstrap.csv", index=False)
    conv_df.to_csv(wp3_dir / "wp3_mlp_convergence.csv", index=False)
    strat_df.to_csv(wp3_dir / "wp3_stratified_metrics.csv", index=False)
    preds_df.to_csv(wp3_dir / "wp3_test_id_predictions.csv", index=False)

    summary = {
        "evidence_class": "synthetic_prosail_d",
        "n_train": n_train, "n_val": n_val, "n_test": n_test, "n_stress": n_stress,
        "k_lut": k_lut, "n_mlp_members": n_mlp_members, "mlp_max_iter": mlp_max_iter,
        "n_boot": n_boot,
        "train_noisy_out_of_0_1_rows": oor_tr,
        "test_id_sigma003_out_of_0_1_rows": oor_te_003,
        "best_model_by_candidate_bands10": best_model_by_cand,
        "total_mlp_max_iter_hits": int(conv_df["n_hit_max_iter"].sum()),
        "total_mlp_members_trained": int(conv_df["n_members"].sum()),
    }
    (wp3_dir / "wp3_summary.json").write_text(json.dumps(summary, indent=2))
    return {
        "summary": summary,
        "metrics": metrics_df,
        "index_selection": index_df,
        "bootstrap": bootstrap_df,
        "convergence": conv_df,
        "stratified": strat_df,
        "predictions": preds_df,
    }
