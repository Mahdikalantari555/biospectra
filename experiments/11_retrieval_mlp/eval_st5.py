"""Evaluate frozen F1 Ma-2025 St-5 model on SMAPVEX16 (n=55) and GROUNDED EO (n=4,160).

Saves evaluation JSON and per-row predictions CSVs (with ensemble median & SD) for F3/F4 downstream use.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
sys.path.insert(0, str(ROOT / "experiments" / "shared"))
from ablate_f1 import BANDS, BAND_IDX, _safe_nd, extract_feature_set, load_real_eval_datasets, metrics_dict  # noqa: E402


def _predict_med_sd(ests: list, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    preds = np.stack([np.asarray(e.predict(x), dtype=np.float64).ravel() for e in ests])
    return np.median(preds, axis=0), np.std(preds, axis=0, ddof=1)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _metrics_ext(truth: np.ndarray, pred: np.ndarray) -> dict:
    m = metrics_dict(truth, pred)
    mask = np.isfinite(truth) & np.isfinite(pred)
    t, p = np.asarray(truth)[mask], np.asarray(pred)[mask]
    m["pearson_r"] = float(np.corrcoef(t, p)[0, 1]) if len(t) >= 3 and np.std(t) > 0 and np.std(p) > 0 else float("nan")
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    bundle = joblib.load(args.model)
    ests = bundle["estimators"]
    g_df, s_df, _ = load_real_eval_datasets()
    assert g_df is not None and s_df is not None

    # --- 1. SMAPVEX16 Manitoba Leaves (n=55 complete-geometry) ---
    s_refl = s_df[list(BANDS)].to_numpy(dtype=np.float64)
    s_geom = s_df[["sza_deg", "vza_deg", "raa_deg"]].to_numpy(dtype=np.float64)
    x_s = extract_feature_set(s_refl, s_geom, "st5")

    cwc_pred, cwc_sd = _predict_med_sd(ests["cwc_green_g_cm2"], x_s)
    lai_pred, lai_sd = _predict_med_sd(ests["lai_m2_m2"], x_s)
    cw_pred, cw_sd = _predict_med_sd(ests["cw_cm"], x_s)

    s_df["pred_cwc_g_cm2"] = cwc_pred
    s_df["pred_cwc_sd_g_cm2"] = cwc_sd
    s_df["pred_lai"] = lai_pred
    s_df["pred_lai_sd"] = lai_sd
    s_df["pred_cw_cm"] = cw_pred
    s_df["pred_cw_sd_cm"] = cw_sd
    s_df["ndmi"] = _safe_nd(s_refl[:, BAND_IDX["B8"]], s_refl[:, BAND_IDX["B11"]])
    s_df["ndii"] = _safe_nd(s_refl[:, BAND_IDX["B8A"]], s_refl[:, BAND_IDX["B11"]])
    s_df["ndwi"] = _safe_nd(s_refl[:, BAND_IDX["B8A"]], s_refl[:, BAND_IDX["B12"]])
    s_df["ndvi"] = _safe_nd(s_refl[:, BAND_IDX["B8"]], s_refl[:, BAND_IDX["B4"]])

    # Join recomputed sub-organ water totals from NSIDC Vers4 (NEVER raw Whole.PWC_AREA!)
    v4_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/downloads/nsidc/smapvex16_manitoba_vegetation/SV16M_V_CropBiomass_Vers4.csv"
    v4 = pd.read_csv(v4_path)
    dcol = next(c for c in v4.columns if "DATE" in c.upper())
    v4["ground_date"] = pd.to_datetime(v4[dcol], errors="coerce").dt.strftime("%Y-%m-%d")
    parts = v4[v4["PLANT_TYPE"] != "Whole"].copy()
    whole_recomp = parts.groupby(["SITE_ID", "ground_date"], as_index=False)["PLANT_WATER_CONTENT_AREA"].sum().rename(
        columns={"PLANT_WATER_CONTENT_AREA": "whole_recomp_pwc_kg_m2"}
    )
    lf_parts = parts[parts["PLANT_TYPE"].isin(["Leaves", "Fruit", "Flowers"])].groupby(["SITE_ID", "ground_date"], as_index=False)["PLANT_WATER_CONTENT_AREA"].sum().rename(
        columns={"PLANT_WATER_CONTENT_AREA": "leaves_plus_repro_pwc_kg_m2"}
    )
    s_df = s_df.merge(whole_recomp, on=["SITE_ID", "ground_date"], how="left")
    s_df = s_df.merge(lf_parts, on=["SITE_ID", "ground_date"], how="left")
    s_df["whole_recomp_g_cm2"] = s_df["whole_recomp_pwc_kg_m2"] / 10.0
    s_df["leaves_plus_repro_g_cm2"] = s_df["leaves_plus_repro_pwc_kg_m2"] / 10.0
    s_df.to_csv(args.out_dir / "smapvex16_st5_predictions.csv", index=False)

    non_canola = s_df["CROP"] != "Canola"
    dd0 = s_df["delta_days"] == 0
    smap_summary = {
        "leaves_all_n55": _metrics_ext(s_df["PWC_AREA_g_cm2"], s_df["pred_cwc_g_cm2"]),
        "leaves_dd0": _metrics_ext(s_df.loc[dd0, "PWC_AREA_g_cm2"], s_df.loc[dd0, "pred_cwc_g_cm2"]),
        "leaves_dd2": _metrics_ext(s_df.loc[~dd0, "PWC_AREA_g_cm2"], s_df.loc[~dd0, "pred_cwc_g_cm2"]),
        "leaves_non_canola": _metrics_ext(s_df.loc[non_canola, "PWC_AREA_g_cm2"], s_df.loc[non_canola, "pred_cwc_g_cm2"]),
        "leaves_plus_repro_all": _metrics_ext(s_df["leaves_plus_repro_g_cm2"], s_df["pred_cwc_g_cm2"]),
        "whole_recomp_all_secondary": _metrics_ext(s_df["whole_recomp_g_cm2"], s_df["pred_cwc_g_cm2"]),
        "by_crop_leaves": {
            crop: _metrics_ext(sub["PWC_AREA_g_cm2"], sub["pred_cwc_g_cm2"])
            for crop, sub in s_df.groupby("CROP")
        },
        "pai_true": _metrics_ext(s_df["PAI_TRUE"], s_df["pred_lai"]),
        "index_baselines_vs_leaves": {
            name: {
                "spearman_cwc": float(spearmanr(s_df["PWC_AREA_g_cm2"], s_df[col]).statistic),
                "pearson_cwc": float(np.corrcoef(s_df["PWC_AREA_g_cm2"], s_df[col])[0, 1]),
            }
            for name, col in (("NDMI_B8_B11", "ndmi"), ("NDII_B8A_B11", "ndii"), ("NDWI_B8A_B12", "ndwi"), ("NDVI_B8_B4", "ndvi"))
        },
    }

    # --- 2. GROUNDED EO single-date LAI (+ CWC/Cw saved for F3/F4) ---
    g_cols = [c for c in BANDS]
    g_refl = g_df[g_cols].to_numpy(dtype=np.float64)
    g_geom = np.column_stack([
        g_df["SZA"].to_numpy(float), g_df["VZA"].to_numpy(float), g_df["raa_deg"].to_numpy(float)
    ])
    g_lai_true = g_df["LAI"].to_numpy(float)
    ok = (
        np.all(np.isfinite(g_refl), axis=1) & np.all(np.isfinite(g_geom), axis=1) & np.isfinite(g_lai_true)
        & np.all((g_refl >= -0.1) & (g_refl <= 1.2), axis=1)
        & (g_geom[:, 0] >= 0) & (g_geom[:, 0] <= 90)
        & (g_geom[:, 1] >= 0) & (g_geom[:, 1] <= 90)
        & (g_geom[:, 2] >= 0) & (g_geom[:, 2] <= 180)
    )
    x_g = extract_feature_set(g_refl[ok], g_geom[ok], "st5")
    g_lai_pred, g_lai_sd = _predict_med_sd(ests["lai_m2_m2"], x_g)
    g_cwc_pred, g_cwc_sd = _predict_med_sd(ests["cwc_green_g_cm2"], x_g)
    g_cw_pred, g_cw_sd = _predict_med_sd(ests["cw_cm"], x_g)

    g_out = g_df.loc[ok, ["Network", "Plot", "NLCD", "category", "Date", "LAI", "LAI_u", "FAPAR", "FCOVER", "SZA", "VZA", "raa_deg", "B4", "B8", "B8A", "B11", "B12"]].copy()
    g_out["date_iso"] = pd.to_datetime(g_out["Date"], format="%d/%m/%Y %H:%M", errors="coerce").dt.strftime("%Y-%m-%d")
    g_out["pred_lai"] = g_lai_pred
    g_out["pred_lai_sd"] = g_lai_sd
    g_out["pred_cwc_g_cm2"] = g_cwc_pred
    g_out["pred_cwc_sd_g_cm2"] = g_cwc_sd
    g_out["pred_cw_cm"] = g_cw_pred
    g_out["pred_cw_sd_cm"] = g_cw_sd
    g_out["ndii"] = _safe_nd(g_refl[ok, BAND_IDX["B8A"]], g_refl[ok, BAND_IDX["B11"]])
    g_out["ndmi"] = _safe_nd(g_refl[ok, BAND_IDX["B8"]], g_refl[ok, BAND_IDX["B11"]])
    g_out.to_csv(args.out_dir / "grounded_eo_st5_predictions.csv", index=False)

    g_summary = {"ALL_valid": _metrics_ext(g_out["LAI"], g_out["pred_lai"])}
    for cat in ("CRO", "GRA", "other"):
        sub = g_out[g_out["category"] == cat]
        if len(sub):
            g_summary[cat] = _metrics_ext(sub["LAI"], sub["pred_lai"])

    report = {
        "model_path": str(args.model),
        "model_sha256": _sha256(args.model),
        "sensor": bundle.get("sensor"),
        "srf_sha256": bundle.get("srf_sha256"),
        "caveat": "GROUNDED EO lacks platform column; S2A SRF applied to all rows. SMAPVEX16 uses PC PB 02.12/03.00 proxy COGs.",
        "smapvex16": smap_summary,
        "grounded_eo_lai": g_summary,
    }
    (args.out_dir / "eval_st5_summary.json").write_text(json.dumps(report, indent=2, allow_nan=True) + "\n")
    print(json.dumps(report, indent=2, allow_nan=True), flush=True)


if __name__ == "__main__":
    main()
