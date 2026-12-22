"""Extended F4 real-data abstention diagnostic: Ensemble SD vs Feature-Space Mahalanobis OOD.

Strictly site-grouped 50/50 validation/test split (zero leakage). Evaluates multiple empirical
LAI risk caps (0.40, 0.50, 0.60, 0.70) AND compares deployable St-5 ensemble SD vs validation-fitted
Mahalanobis distance in St-5 feature space (B4, B8A, B11, NDII, cos_sza, cos_vza, cos_raa).
Explicitly empirical validation thresholding — NOT conformal prediction or finite-sample guarantee.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
from ablate_f1 import BANDS, extract_feature_set  # noqa: E402
from biospectra.temporal.abstention import calibrate_abstention  # noqa: E402


def _eval_at(scores: np.ndarray, errors: np.ndarray, thr: float | None) -> dict:
    if thr is None:
        return {"n_total": int(len(scores)), "n_accepted": 0, "coverage": 0.0, "accepted_mae": None, "full_mae": float(np.mean(errors)), "error_reduction_pct": None}
    acc = scores <= thr
    cov = float(np.mean(acc))
    full_mae = float(np.mean(errors))
    acc_mae = float(np.mean(errors[acc])) if np.any(acc) else None
    red = float(100.0 * (full_mae - acc_mae) / full_mae) if acc_mae is not None and full_mae > 0 else None
    return {
        "n_total": int(len(scores)),
        "n_accepted": int(np.sum(acc)),
        "coverage": cov,
        "accepted_mae": acc_mae,
        "full_mae": full_mae,
        "error_reduction_pct": red,
    }


def _fit_mahalanobis(x_ref: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mu = np.mean(x_ref, axis=0)
    cov = np.cov(x_ref, rowvar=False) + 1e-6 * np.eye(x_ref.shape[1])
    inv_cov = np.linalg.inv(cov)
    return mu, inv_cov


def _mahal_score(x: np.ndarray, mu: np.ndarray, inv_cov: np.ndarray) -> np.ndarray:
    d = x - mu[None, :]
    return np.sqrt(np.maximum(0.0, np.sum((d @ inv_cov) * d, axis=1)))


def _st5_matrix(df: pd.DataFrame, sza_col: str, vza_col: str, raa_col: str) -> np.ndarray:
    refl = df[list(BANDS)].to_numpy(dtype=np.float64) if "B2" in df.columns else None
    if refl is None:
        # Build minimal 10-col array with B4(2), B8A(7), B11(8) populated (only cols used by st5)
        refl = np.zeros((len(df), 10), dtype=np.float64)
        refl[:, 2] = df["B4"].to_numpy(dtype=np.float64)
        refl[:, 7] = df["B8A"].to_numpy(dtype=np.float64)
        refl[:, 8] = df["B11"].to_numpy(dtype=np.float64)
    geom = df[[sza_col, vza_col, raa_col]].to_numpy(dtype=np.float64)
    return extract_feature_set(refl, geom, "st5")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grounded-preds", type=Path, required=True)
    ap.add_argument("--smapvex-preds", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    g = pd.read_csv(args.grounded_preds)
    g["site"] = g["Plot"].astype(str).str.split("_").str[0]
    g["abs_err_lai"] = (g["pred_lai"] - g["LAI"]).abs()
    x_g = _st5_matrix(g, "SZA", "VZA", "raa_deg")

    sites = np.array(sorted(g["site"].unique()))
    rng = np.random.default_rng(args.seed)
    perm = rng.permutation(sites)
    val_mask = g["site"].isin(set(perm[: len(sites) // 2])).to_numpy()
    te_mask = ~val_mask

    # Fit Mahalanobis distance strictly on VALIDATION sites (zero test leakage!)
    mu, inv_cov = _fit_mahalanobis(x_g[val_mask])
    g["mahal_ood"] = _mahal_score(x_g, mu, inv_cov)

    # Also score SMAPVEX16 with validation-fitted Mahalanobis OOD
    s = pd.read_csv(args.smapvex_preds)
    x_s = _st5_matrix(s, "sza_deg", "vza_deg", "raa_deg")
    s["mahal_ood"] = _mahal_score(x_s, mu, inv_cov)
    s["abs_err_cwc_g"] = (s["pred_cwc_g_cm2"] - s["PWC_AREA_g_cm2"]).abs()
    s_pai = s.dropna(subset=["PAI_TRUE"]).copy()
    s_pai["abs_err_lai"] = (s_pai["pred_lai"] - s_pai["PAI_TRUE"]).abs()

    risk_caps = [0.40, 0.50, 0.60, 0.70]
    comparison = {}
    for score_name, col in (("ensemble_sd", "pred_lai_sd"), ("mahalanobis_ood_val_fit", "mahal_ood")):
        val_sc = g.loc[val_mask, col].to_numpy(float)
        val_er = g.loc[val_mask, "abs_err_lai"].to_numpy(float)
        te_sc = g.loc[te_mask, col].to_numpy(float)
        te_er = g.loc[te_mask, "abs_err_lai"].to_numpy(float)
        sp_val = float(pd.Series(val_sc).corr(pd.Series(val_er), method="spearman"))
        sp_te = float(pd.Series(te_sc).corr(pd.Series(te_er), method="spearman"))
        caps = {}
        for cap in risk_caps:
            cal = calibrate_abstention(val_sc, val_er, maximum_empirical_risk=cap, minimum_accepted=50)
            thr = cal["threshold"]
            caps[f"cap_{cap:.2f}"] = {
                "status": cal["status"],
                "threshold": float(thr) if thr is not None else None,
                "val_coverage": float(cal["validation_coverage"]),
                "val_mae": float(cal["validation_risk"]) if cal["validation_risk"] is not None else None,
                "test_unseen_sites": _eval_at(te_sc, te_er, float(thr) if thr is not None else None),
            }
        comparison[score_name] = {
            "val_spearman_score_vs_abs_err": sp_val,
            "test_spearman_score_vs_abs_err": sp_te,
            "risk_caps": caps,
        }

    # Check SMAPVEX16 CWC error ranking + Canola vs non-Canola spread ratio
    s_can = s[s["CROP"] == "Canola"]
    s_nc = s[s["CROP"] != "Canola"]
    out = {
        "evidence_scope": "REAL_DATA_EMPIRICAL_ABSTENTION_DIAGNOSTIC (NOT conformal prediction / NOT finite-sample risk guarantee)",
        "split": {"method": "site_grouped_50_50", "n_val": int(val_mask.sum()), "n_test": int(te_mask.sum()), "n_sites_val": int(len(sites) // 2), "n_sites_test": int(len(sites) - len(sites) // 2)},
        "grounded_lai_score_comparison": comparison,
        "smapvex16_diagnostics": {
            "pai_spearman_sd_vs_err": float(s_pai["pred_lai_sd"].corr(s_pai["abs_err_lai"], method="spearman")),
            "pai_spearman_mahal_vs_err": float(s_pai["mahal_ood"].corr(s_pai["abs_err_lai"], method="spearman")),
            "cwc_all_n55_spearman_sd_vs_err": float(s["pred_cwc_sd_g_cm2"].corr(s["abs_err_cwc_g"], method="spearman")),
            "cwc_all_n55_spearman_mahal_vs_err": float(s["mahal_ood"].corr(s["abs_err_cwc_g"], method="spearman")),
            "cwc_non_canola_spearman_sd_vs_err": float(s_nc["pred_cwc_sd_g_cm2"].corr(s_nc["abs_err_cwc_g"], method="spearman")),
            "cwc_non_canola_spearman_mahal_vs_err": float(s_nc["mahal_ood"].corr(s_nc["abs_err_cwc_g"], method="spearman")),
            "canola_mae_g_cm2": float(s_can["abs_err_cwc_g"].mean()),
            "canola_mean_sd_g_cm2": float(s_can["pred_cwc_sd_g_cm2"].mean()),
            "canola_mae_to_sd_ratio": float(s_can["abs_err_cwc_g"].mean() / s_can["pred_cwc_sd_g_cm2"].mean()),
            "non_canola_mae_g_cm2": float(s_nc["abs_err_cwc_g"].mean()),
            "non_canola_mean_sd_g_cm2": float(s_nc["pred_cwc_sd_g_cm2"].mean()),
            "non_canola_mae_to_sd_ratio": float(s_nc["abs_err_cwc_g"].mean() / s_nc["pred_cwc_sd_g_cm2"].mean()),
            "canola_mean_mahal": float(s_can["mahal_ood"].mean()),
            "non_canola_mean_mahal": float(s_nc["mahal_ood"].mean()),
        },
    }
    (args.out_dir / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2), flush=True)


if __name__ == "__main__":
    main()
