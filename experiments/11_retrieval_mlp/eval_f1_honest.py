"""Honest F1 freeze audit: field/site cluster bootstrap CI (St-5 minus NDII) and Canola side-by-side metrics.

No new training is performed. Reads existing frozen St-5 evaluation CSVs and verifies whether any
GROUNDED EO S2-matchup site remained untouched by ablate_f1.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
from ablate_f1 import metrics_dict  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _metrics_ext(df: pd.DataFrame, truth_col: str, pred_col: str, cluster_col: str) -> dict:
    sub = df[[truth_col, pred_col, cluster_col, "SITE_ID"]].dropna(subset=[truth_col, pred_col])
    t = sub[truth_col].to_numpy(dtype=np.float64)
    p = sub[pred_col].to_numpy(dtype=np.float64)
    m = metrics_dict(t, p)
    m["n_fields"] = int(sub[cluster_col].nunique())
    m["n_site_ids"] = int(sub["SITE_ID"].nunique())
    m["pearson_r"] = float(np.corrcoef(t, p)[0, 1]) if len(t) >= 3 and np.std(t) > 0 and np.std(p) > 0 else float("nan")
    return m


def _spearman_safe(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3 or np.std(a) == 0.0 or np.std(b) == 0.0:
        return float("nan")
    return float(spearmanr(a, b).statistic)


def _cluster_bootstrap_delta_spearman(
    df: pd.DataFrame,
    truth_col: str,
    pred_col: str,
    baseline_col: str,
    cluster_col: str,
    *,
    n_boot: int = 10000,
    seed: int = 42,
) -> dict:
    """Paired cluster bootstrap resampling whole fields/sites with replacement."""
    sub = df[[truth_col, pred_col, baseline_col, cluster_col]].dropna().reset_index(drop=True)
    y = sub[truth_col].to_numpy(dtype=np.float64)
    p = sub[pred_col].to_numpy(dtype=np.float64)
    b = sub[baseline_col].to_numpy(dtype=np.float64)
    clusters = sub[cluster_col].astype(str).to_numpy()
    uniq = np.unique(clusters)
    groups = [np.flatnonzero(clusters == c) for c in uniq]

    sp_model = _spearman_safe(y, p)
    sp_base = _spearman_safe(y, b)
    delta_obs = sp_model - sp_base

    rng = np.random.default_rng(seed)
    deltas = np.empty(n_boot, dtype=np.float64)
    n_g = len(groups)
    for r in range(n_boot):
        pick = rng.integers(0, n_g, size=n_g)
        idx = np.concatenate([groups[int(k)] for k in pick])
        deltas[r] = _spearman_safe(y[idx], p[idx]) - _spearman_safe(y[idx], b[idx])
    finite = deltas[np.isfinite(deltas)]
    lo, hi = (float(np.percentile(finite, 2.5)), float(np.percentile(finite, 97.5))) if len(finite) else (float("nan"), float("nan"))
    return {
        "cluster_unit": cluster_col,
        "n_rows": int(len(sub)),
        "n_clusters": int(n_g),
        "n_boot": int(n_boot),
        "n_finite_boot": int(len(finite)),
        "seed": int(seed),
        "spearman_model": sp_model,
        "spearman_baseline": sp_base,
        "delta_obs": delta_obs,
        "ci95_lower": lo,
        "ci95_upper": hi,
        "covers_zero": bool(lo <= 0.0 <= hi) if np.isfinite(lo) and np.isfinite(hi) else None,
        "frac_delta_le_zero": float(np.mean(finite <= 0.0)) if len(finite) else float("nan"),
        "model_strictly_beats_baseline": bool(lo > 0.0) if np.isfinite(lo) else False,
    }


def _side_by_side_block(df: pd.DataFrame, truth_col: str, pred_col: str, *, n_boot: int, seed: int) -> dict:
    subsets = {
        "all_with_canola": df,
        "non_canola_posthoc": df[df["CROP"] != "Canola"],
        "canola_only_posthoc": df[df["CROP"] == "Canola"],
    }
    out = {}
    for label, sub in subsets.items():
        entry = {
            "metrics": _metrics_ext(sub, truth_col, pred_col, "field"),
            "index_spearman": {
                idx_name: _spearman_safe(
                    sub.dropna(subset=[truth_col, col])[truth_col].to_numpy(float),
                    sub.dropna(subset=[truth_col, col])[col].to_numpy(float),
                )
                for idx_name, col in (("NDII", "ndii"), ("NDMI", "ndmi"), ("NDWI", "ndwi"), ("NDVI", "ndvi"))
            },
            "delta_spearman_vs_NDII_by_field": _cluster_bootstrap_delta_spearman(
                sub, truth_col, pred_col, "ndii", "field", n_boot=n_boot, seed=seed
            ),
            "delta_spearman_vs_NDII_by_site_id": _cluster_bootstrap_delta_spearman(
                sub, truth_col, pred_col, "ndii", "SITE_ID", n_boot=n_boot, seed=seed + 1
            ),
        }
        out[label] = entry
    return out


def _audit_untouched_grounded_sites() -> dict:
    matchups_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/downloads/grounded_eo/s2_l2a_matchups.csv"
    qa_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/grounded_matchup_qa.csv"
    all_fr_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/downloads/grounded_eo/all_fiducial_reference_measurements.csv"
    ablation_path = ROOT / "experiments/11_retrieval_mlp/outputs/ablation_20261222_r2/ablation_summary.json"

    m = pd.read_csv(matchups_path)
    qa = pd.read_csv(qa_path)
    m["qa_valid"] = qa["qa_valid"].to_numpy()
    m["site"] = m["Plot"].astype(str).str.split("_").str[0]
    m_sites = sorted(m.loc[m["qa_valid"], "site"].unique().tolist())

    ab = json.loads(ablation_path.read_text(encoding="utf-8"))
    ab_n = int(ab["variants"]["v2_weiss_st5_direct"]["grounded_eo_lai"]["ALL_valid"]["n"])
    ab_smap_n = int(ab["variants"]["v2_weiss_st5_direct"]["smapvex16_cwc_g_cm2"]["n"])

    all_fr = pd.read_csv(all_fr_path, low_memory=False)
    all_fr["site"] = all_fr["Plot"].astype(str).str.split("_").str[0]
    unused_df = all_fr[~all_fr["site"].isin(m_sites)]
    unused_summary = [
        {"network": str(net), "site": str(st), "nlcd": str(nlcd), "n_rows": int(cnt)}
        for (net, st, nlcd), cnt in unused_df.groupby(["Network", "site", "NLCD"]).size().items()
    ]
    return {
        "grounded_matchup_qa_valid_rows": int(m["qa_valid"].sum()),
        "grounded_matchup_qa_valid_sites": int(len(m_sites)),
        "ablation_v2_grounded_rows_evaluated": ab_n,
        "ablation_v2_smapvex16_rows_evaluated": ab_smap_n,
        "untouched_grounded_matchup_sites_on_disk": 0 if ab_n == int(m["qa_valid"].sum()) else None,
        "non_matchup_sites_in_all_fiducial_csv": unused_summary,
        "all_non_matchup_sites_have_cro_or_gra": bool(
            any(x["nlcd"].lower() in ("cultivatedcrops", "grasslandherbaceous", "pasturehay") for x in unused_summary)
        ),
        "recommended_truly_untouched_holdout": (
            "External dataset never loaded by ablate_f1.py (e.g., post-2022 NEON/GROUNDED EO S2 matchups, "
            "independent public campaign such as BelSAR/FRM4VEG/SMAPVEX12-15, or the future Khuzestan "
            "destructive leaf-vs-stalk campaign) evaluated once only against hash-locked frozen F1 artifacts."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--smap-csv",
        type=Path,
        default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/eval/smapvex16_st5_predictions.csv",
    )
    ap.add_argument(
        "--s2a-model",
        type=Path,
        default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib",
    )
    ap.add_argument(
        "--s2b-model",
        type=Path,
        default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2b_80460_20261222/model.joblib",
    )
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    df = pd.read_csv(args.smap_csv)
    df["field"] = df["SITE_ID"].astype(str).str.split("-").str[0]

    report = {
        "h1_status": "CONDITIONAL PASS — model selected on evaluation data",
        "selection_disclosure": (
            "St-5 (v2_weiss_st5_direct) was selected among v0-v6 using the same SMAPVEX16 (n=55) "
            "and GROUNDED EO (n=4,160; 72/72 sites) datasets reported here. Neither dataset is an "
            "independent test set, and 'zero real-data tuning' is inaccurate (model weights were "
            "trained on synthetic PROSAIL-D only, but architecture/prior/feature selection used real data)."
        ),
        "frozen_artifacts": {
            "s2a_model": str(args.s2a_model),
            "s2a_sha256": _sha256(args.s2a_model),
            "s2b_model": str(args.s2b_model),
            "s2b_sha256": _sha256(args.s2b_model),
        },
        "bootstrap_config": {"n_boot": args.n_boot, "seed": args.seed, "primary_cluster": "field", "secondary_cluster": "SITE_ID"},
        "smapvex16_side_by_side": {
            "leaves_cwc_g_cm2": _side_by_side_block(df, "PWC_AREA_g_cm2", "pred_cwc_g_cm2", n_boot=args.n_boot, seed=args.seed),
            "leaves_plus_repro_g_cm2_secondary": _side_by_side_block(
                df, "leaves_plus_repro_g_cm2", "pred_cwc_g_cm2", n_boot=args.n_boot, seed=args.seed + 100
            ),
            "whole_recomp_g_cm2_secondary": _side_by_side_block(
                df, "whole_recomp_g_cm2", "pred_cwc_g_cm2", n_boot=args.n_boot, seed=args.seed + 200
            ),
            "pai_true_m2_m2": _side_by_side_block(df, "PAI_TRUE", "pred_lai", n_boot=args.n_boot, seed=args.seed + 300),
            "leaves_by_crop": {
                crop: _metrics_ext(sub, "PWC_AREA_g_cm2", "pred_cwc_g_cm2", "field")
                for crop, sub in df.groupby("CROP")
            },
            "leaves_by_delta_days_with_and_without_canola": {
                "dd0_all": _metrics_ext(df[df["delta_days"] == 0], "PWC_AREA_g_cm2", "pred_cwc_g_cm2", "field"),
                "dd0_non_canola": _metrics_ext(df[(df["delta_days"] == 0) & (df["CROP"] != "Canola")], "PWC_AREA_g_cm2", "pred_cwc_g_cm2", "field"),
                "dd2_all": _metrics_ext(df[df["delta_days"] != 0], "PWC_AREA_g_cm2", "pred_cwc_g_cm2", "field"),
                "dd2_non_canola": _metrics_ext(df[(df["delta_days"] != 0) & (df["CROP"] != "Canola")], "PWC_AREA_g_cm2", "pred_cwc_g_cm2", "field"),
            },
        },
        "smapvex16_vs_other_indices_leaves_all_by_field": {
            idx_name: _cluster_bootstrap_delta_spearman(
                df, "PWC_AREA_g_cm2", "pred_cwc_g_cm2", col, "field", n_boot=args.n_boot, seed=args.seed + off
            )
            for off, (idx_name, col) in enumerate((("NDII", "ndii"), ("NDMI", "ndmi"), ("NDWI", "ndwi"), ("NDVI", "ndvi")), start=10)
        },
        "untouched_holdout_audit": _audit_untouched_grounded_sites(),
    }

    out_path = args.out_dir / "summary.json"
    out_path.write_text(json.dumps(report, indent=2, allow_nan=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, allow_nan=True), flush=True)


if __name__ == "__main__":
    main()
