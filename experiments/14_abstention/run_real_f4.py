"""Real-data validation-only abstention evaluation (F4) on GROUNDED EO & SMAPVEX16.

Uses deployable St-5 ensemble SD as the uncertainty score on strictly site-grouped
validation/test splits (zero leakage). Explicitly empirical validation thresholding —
NOT conformal prediction and NOT a finite-sample risk guarantee.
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
from biospectra.temporal.abstention import calibrate_abstention, coverage_risk_curve  # noqa: E402


def _eval_threshold(scores: np.ndarray, errors: np.ndarray, threshold: float) -> dict:
    accept = scores <= threshold
    cov = float(np.mean(accept))
    risk = float(np.mean(errors[accept])) if np.any(accept) else float("nan")
    full_risk = float(np.mean(errors))
    return {
        "n_total": int(len(scores)),
        "n_accepted": int(np.sum(accept)),
        "coverage": cov,
        "accepted_mean_abs_error": risk,
        "full_mean_abs_error": full_risk,
        "error_reduction_pct": float(100.0 * (full_risk - risk) / full_risk) if full_risk > 0 and np.isfinite(risk) else float("nan"),
        "spearman_score_vs_error": float(pd.Series(scores).corr(pd.Series(errors), method="spearman")),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grounded-preds", type=Path, required=True)
    ap.add_argument("--smapvex-preds", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--max-risk-lai", type=float, default=0.70)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    g = pd.read_csv(args.grounded_preds)
    g["site"] = g["Plot"].astype(str).str.split("_").str[0]
    g["abs_err_lai"] = (g["pred_lai"] - g["LAI"]).abs()

    # Deterministic site-grouped 50/50 split (validation vs held-out unseen-site test!)
    sites = np.array(sorted(g["site"].unique()))
    rng = np.random.default_rng(args.seed)
    perm = rng.permutation(sites)
    val_sites = set(perm[: len(sites) // 2])
    g_val = g[g["site"].isin(val_sites)].copy()
    g_test = g[~g["site"].isin(val_sites)].copy()

    val_scores = g_val["pred_lai_sd"].to_numpy(float)
    val_errs = g_val["abs_err_lai"].to_numpy(float)
    test_scores = g_test["pred_lai_sd"].to_numpy(float)
    test_errs = g_test["abs_err_lai"].to_numpy(float)

    cal = calibrate_abstention(val_scores, val_errs, maximum_empirical_risk=args.max_risk_lai, minimum_accepted=50)
    thr = float(cal["threshold"])

    # Also test CRO+GRA specifically (unseen sites!)
    test_cg = g_test[g_test["category"].isin(["CRO", "GRA"])]

    # Cross-dataset SMAPVEX16 CWC: evaluate ensemble SD as error ranking diagnostic (no tuning!)
    s = pd.read_csv(args.smapvex_preds)
    s["abs_err_cwc_g"] = (s["pred_cwc_g_cm2"] - s["PWC_AREA_g_cm2"]).abs()
    s_non_can = s[s["CROP"] != "Canola"]
    s_sp_all = float(s["pred_cwc_sd_g_cm2"].corr(s["abs_err_cwc_g"], method="spearman"))
    s_sp_nc = float(s_non_can["pred_cwc_sd_g_cm2"].corr(s_non_can["abs_err_cwc_g"], method="spearman"))
    s_pai = s.dropna(subset=["PAI_TRUE"]).copy()
    s_pai["abs_err_lai"] = (s_pai["pred_lai"] - s_pai["PAI_TRUE"]).abs()

    # Cross-dataset transfer of the GROUNDED-calibrated LAI SD threshold to SMAPVEX16 PAI_TRUE!
    report = {
        "evidence_scope": "real-data empirical validation-only abstention (NOT conformal prediction / NOT finite-sample guarantee)",
        "target_max_empirical_risk_lai": args.max_risk_lai,
        "split": {
            "method": "site_grouped_50_50",
            "n_sites_val": int(len(val_sites)),
            "n_sites_test": int(len(sites) - len(val_sites)),
            "val_sites": sorted(val_sites),
        },
        "calibration_validation_only": {
            "threshold_lai_sd": thr,
            "val_coverage": float(cal["validation_coverage"]),
            "val_empirical_risk_mae": float(cal["validation_risk"]),
            "val_spearman_sd_vs_err": float(pd.Series(val_scores).corr(pd.Series(val_errs), method="spearman")),
        },
        "grounded_test_unseen_sites_all": _eval_threshold(test_scores, test_errs, thr),
        "grounded_test_unseen_sites_cro_gra": _eval_threshold(
            test_cg["pred_lai_sd"].to_numpy(float), test_cg["abs_err_lai"].to_numpy(float), thr
        ) if len(test_cg) else None,
        "smapvex16_transfer_pai_using_grounded_thr": _eval_threshold(
            s_pai["pred_lai_sd"].to_numpy(float), s_pai["abs_err_lai"].to_numpy(float), thr
        ) if len(s_pai) else None,
        "smapvex16_cwc_sd_diagnostic": {
            "all_n55_spearman_sd_vs_abs_err": s_sp_all,
            "non_canola_n36_spearman_sd_vs_abs_err": s_sp_nc,
            "mean_abs_err_all": float(s["abs_err_cwc_g"].mean()),
            "mean_abs_err_non_canola": float(s_non_can["abs_err_cwc_g"].mean()),
            "mean_sd_canola": float(s.loc[s["CROP"] == "Canola", "pred_cwc_sd_g_cm2"].mean()),
            "mean_sd_non_canola": float(s_non_can["pred_cwc_sd_g_cm2"].mean()),
        },
    }
    # Save compact coverage-risk curve summary (quantiles) for test set
    curve = coverage_risk_curve(test_scores, test_errs)
    np.savez_compressed(
        args.out_dir / "grounded_test_curve.npz",
        thresholds=curve["threshold"],
        coverage=curve["coverage"],
        empirical_risk=curve["risk"],
    )
    (args.out_dir / "real_f4_summary.json").write_text(json.dumps(report, indent=2, allow_nan=True) + "\n")
    print(json.dumps(report, indent=2, allow_nan=True), flush=True)


if __name__ == "__main__":
    main()
