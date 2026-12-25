"""Orchestrator for Experiment 18 — Frozen LUT_top40 Khuzestan Presentation Package."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from frozen_lut import (  # noqa: E402
    BANDS,
    DEFAULT_SRF_DIR,
    REPO_ROOT,
    build_frozen_lut,
    collect_env_info,
    derive_and_verify_thresholds,
    ensure_fresh_output_dir,
    json_default,
    load_all_s2_srfs,
    nominal_prosail_for_scene,
    peak_rss_mb,
    predict_lut_exact,
)
from plots import (  # noqa: E402
    make_fig_a_map,
    make_fig_b_time_series,
    make_fig_c_12band_series,
    make_fig_d_domain_gap,
)
from verify_data import (  # noqa: E402
    DEFAULT_FARMS_GEOJSON,
    DEFAULT_S2_OUTPUT_DIR,
    SCL_NAMES,
    read_scene_farm_bands,
    verify_s2_and_farms,
)


def aggregate_per_farm(
    farm_ids_valid: np.ndarray,
    total_px_per_farm: np.ndarray,
    preds: dict[str, np.ndarray],
    tau_cwc_q90: float,
    tau_cwc_q75: float,
    tau_ccc_q90: float,
    tau_recon_q99: float,
) -> dict[str, np.ndarray]:
    """Vectorized exact per-farm aggregations via bincount for farms 1..N (0-indexed out)."""
    n_farms = len(total_px_per_farm)
    ids0 = farm_ids_valid - 1
    n_valid = np.bincount(ids0, minlength=n_farms).astype(np.int64)
    has_val = n_valid > 0
    denom = np.where(has_val, n_valid, 1).astype(np.float64)

    def _mean(vals: np.ndarray) -> np.ndarray:
        s = np.bincount(ids0, weights=vals, minlength=n_farms)
        return np.where(has_val, s / denom, np.nan)

    abs_q90 = (preds["cwc_sd"] > tau_cwc_q90).astype(np.float64)
    abs_q75 = (preds["cwc_sd"] > tau_cwc_q75).astype(np.float64)
    abs_ccc = (preds["ccc_sd"] > tau_ccc_q90).astype(np.float64)
    ood_r99 = (preds["recon_rmse_std"] > tau_recon_q99).astype(np.float64)

    return {
        "n_valid_pixels": n_valid,
        "n_total_pixels": total_px_per_farm.astype(np.int64),
        "valid_pixel_frac": n_valid / np.maximum(total_px_per_farm, 1),
        "date_covered": has_val,
        "mean_cwc_green": _mean(preds["cwc_mu"]),
        "mean_cwc_sd": _mean(preds["cwc_sd"]),
        "abstained_frac_cwc_q90": _mean(abs_q90),
        "abstained_frac_cwc_q75": _mean(abs_q75),
        "mean_ccc": _mean(preds["ccc_mu"]),
        "mean_ccc_sd": _mean(preds["ccc_sd"]),
        "abstained_frac_ccc_q90": _mean(abs_ccc),
        "mean_recon_rmse_std": _mean(preds["recon_rmse_std"]),
        "ood_recon_q99_frac": _mean(ood_r99),
    }


def _select_representative_scene(regional_df: pd.DataFrame) -> pd.Series:
    """Deterministically pick the clearest peak-canopy grand-growth date (Jul–Sep, primary, <=5% cloud)."""
    dt = pd.to_datetime(regional_df["date"])
    cands = regional_df[
        regional_df["is_primary_date"]
        & (~regional_df["exceeds_5pct_cloud"])
        & dt.dt.month.isin([7, 8, 9])
        & (regional_df["clear_frac_in_farms"] >= 0.98)
    ]
    if cands.empty:
        cands = regional_df[regional_df["is_primary_date"] & (~regional_df["exceeds_5pct_cloud"])]
    # Pick highest farm-mean CWC_green among top-clear Jul-Sep grand-growth dates
    return cands.sort_values(["farm_mean_cwc_green", "clear_frac_in_farms", "date"], ascending=[False, False, True]).iloc[0]


def _write_compact_tables(
    out_dir: Path,
    verify_sum: dict,
    thr_info: dict,
    regional_df: pd.DataFrame,
    farm_sum_df: pd.DataFrame,
    dup_df: pd.DataFrame,
    rep_meta: dict,
) -> None:
    tab_dir = out_dir / "tables"
    tab_dir.mkdir(parents=True, exist_ok=True)
    prim = regional_df[regional_df["is_primary_date"]].copy()

    # 1. Per-band real-vs-nominal domain-gap summary (96 primary dates)
    gap_rows = []
    for band in BANDS:
        rm = prim[f"real_mean_{band}"].to_numpy(float)
        nm = prim[f"nom_{band}"].to_numpy(float)
        dr = rm - nm
        gap_rows.append({
            "band": band,
            "real_mean_across_dates": float(np.mean(rm)),
            "real_min_date": float(np.min(rm)),
            "real_max_date": float(np.max(rm)),
            "nom_mean_across_dates": float(np.mean(nm)),
            "offset_mean_real_minus_nom": float(np.mean(dr)),
            "offset_median": float(np.median(dr)),
            "offset_p25": float(np.percentile(dr, 25)),
            "offset_p75": float(np.percentile(dr, 75)),
            "offset_min": float(np.min(dr)),
            "offset_max": float(np.max(dr)),
            "pct_dates_real_gt_nom": float(100.0 * np.mean(dr > 0.0)),
        })
    gap_df = pd.DataFrame(gap_rows)
    gap_df.to_csv(tab_dir / "band_domain_gap_summary.csv", index=False)

    # 2. Compact abstention summary across all 96 primary dates + 97 dirs
    abs_rows = [
        {
            "metric": "CWC_green_sd_lut > q90 (PRIMARY)",
            "threshold": thr_info["tau_sd_cwc_q90"],
            "unit": "kg m-2",
            "pooled_all_primary_px_pct": float(100.0 * prim["n_abstained_cwc_q90"].sum() / prim["n_pixels_valid"].sum()),
            "date_median_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q90"].median()),
            "date_min_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q90"].min()),
            "date_max_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q90"].max()),
            "farm_mean_across_farms_pct": float(100.0 * farm_sum_df["mean_abstained_frac_cwc_q90"].mean()),
        },
        {
            "metric": "CWC_green_sd_lut > q75 (sensitivity)",
            "threshold": thr_info["tau_sd_cwc_q75_sensitivity"],
            "unit": "kg m-2",
            "pooled_all_primary_px_pct": float(100.0 * prim["n_abstained_cwc_q75"].sum() / prim["n_pixels_valid"].sum()),
            "date_median_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q75"].median()),
            "date_min_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q75"].min()),
            "date_max_pct": float(100.0 * prim["pooled_abstained_frac_cwc_q75"].max()),
            "farm_mean_across_farms_pct": float(100.0 * farm_sum_df["mean_abstained_frac_cwc_q75"].mean()),
        },
        {
            "metric": "CCC_sd_lut > q90 (secondary)",
            "threshold": thr_info["tau_sd_ccc_q90"],
            "unit": "g m-2",
            "pooled_all_primary_px_pct": float(100.0 * prim["n_abstained_ccc_q90"].sum() / prim["n_pixels_valid"].sum()),
            "date_median_pct": float(100.0 * prim["pooled_abstained_frac_ccc_q90"].median()),
            "date_min_pct": float(100.0 * prim["pooled_abstained_frac_ccc_q90"].min()),
            "date_max_pct": float(100.0 * prim["pooled_abstained_frac_ccc_q90"].max()),
            "farm_mean_across_farms_pct": float(100.0 * farm_sum_df["mean_abstained_frac_ccc_q90"].mean()),
        },
        {
            "metric": "recon_rmse_std > q99 (OOD diagnostic)",
            "threshold": thr_info["tau_recon_q99_diag"],
            "unit": "std units",
            "pooled_all_primary_px_pct": float(100.0 * prim["n_ood_recon_q99"].sum() / prim["n_pixels_valid"].sum()),
            "date_median_pct": float(100.0 * prim["pooled_ood_recon_q99_frac"].median()),
            "date_min_pct": float(100.0 * prim["pooled_ood_recon_q99_frac"].min()),
            "date_max_pct": float(100.0 * prim["pooled_ood_recon_q99_frac"].max()),
            "farm_mean_across_farms_pct": float(100.0 * farm_sum_df["mean_ood_recon_q99_frac"].mean()),
        },
    ]
    abs_df = pd.DataFrame(abs_rows)
    abs_df.to_csv(tab_dir / "abstention_summary.csv", index=False)

    # 3. Markdown compact summary card
    lines = [
        "# Experiment 18 — Compact Summary Table (L1/L2 Only — No Accuracy Claims)",
        "",
        "> **Anchor:** `CWC_green = 10·Cw·LAI` (**`kg m⁻²`**, leaf-green only; excludes stems/sheaths; prompt unit typo `g cm⁻²` corrected).  ",
        "> **Secondary:** `CCC = 0.01·Cab·LAI` (**`g m⁻²`**). **Model:** Frozen Exp 17 `LUT_top40` (S2A v5 SRF, no MLP rerun).  ",
        "> **Uncertainty:** `LUT_top40` spread (uncalibrated synthetic dispersion). **Owner rule:** all 490 `Farms.geojson` polygons active (`status` unused).",
        "",
        "## 1. Scene Inventory & Data Verification",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Downloaded dirs / unique dates | **{verify_sum['n_downloaded_dirs']} / {verify_sum['n_unique_dates']}** (`{verify_sum['date_min']}` to `{verify_sum['date_max']}`) |",
        f"| Screened scenes / excluded | {verify_sum['n_screened_scenes']} (`{verify_sum['n_screened_unique_dates']}` dates) / {verify_sum['n_screened_excluded']} |",
        f"| Tile / Relative orbit | `{', '.join(verify_sum['tiles'])}` / `{verify_sum['relative_orbits']}` |",
        f"| Platforms / Processing baselines | `{verify_sum['platforms']}` / `{verify_sum['processing_baselines']}` |",
        f"| Cloud limit in `run_summary.json` | `{verify_sum['run_summary_scl_cloud_limit_fraction']}` (10%, NOT 5%) — `2020-07-14` (`0.0609`) retained & flagged |",
        f"| `cloud_mask_applied` in archive | `{verify_sum['run_summary_cloud_mask_applied']}` (masked to `SCL ∈ {{4,5}}` at runtime) |",
        f"| Duplicate date | `2021-12-26` (`PB 03.00` + `PB 04.00`; `PB 04.00` primary) |",
        f"| Missing bands / assets | `B1`, `B9`, `B10`, `qa60.tif`, `MTD_TL.xml` (view angles), `BOA_ADD_OFFSET` key |",
        f"| Primary-date gaps (min/med/p90/max) | {verify_sum['primary_gap_days_min_med_p90_max'][0]:.0f} / {verify_sum['primary_gap_days_min_med_p90_max'][1]:.0f} / {verify_sum['primary_gap_days_min_med_p90_max'][2]:.0f} / {verify_sum['primary_gap_days_min_med_p90_max'][3]:.0f} days |",
        f"| Active farm polygons / 20 m pixels | **{verify_sum['n_farms']}** (`0` invalid, `0` overlaps, `0` empty) / **{verify_sum['total_farm_pixels_20m']:,}** ({verify_sum['total_farm_area_ha_raster']:.1f} ha) |",
        f"| Representative map date (Fig A) | `{rep_meta['date']}` (`{rep_meta['platform']}`, PB `{rep_meta['pb_str']}`, SZA `{rep_meta['sza_deg']:.1f}°`, clear `{100*rep_meta['clear_frac_in_farms']:.1f}%`) |",
        "",
        "## 2. Per-Band Real vs. Nominal PROSAIL-D Offset (96 Primary Dates)",
        "",
        "| Band | Real Mean | Nominal Mean | Mean (Real−Nom) | Median Δ | IQR (p25, p75) | Range | Dates > 0 |",
        "|---|---:|---:|---:|---:|---|---|---:|",
    ]
    for r in gap_rows:
        lines.append(
            f"| `{r['band']}` | {r['real_mean_across_dates']:.4f} | {r['nom_mean_across_dates']:.4f} "
            f"| {r['offset_mean_real_minus_nom']:+.4f} | {r['offset_median']:+.4f} "
            f"| [{r['offset_p25']:+.4f}, {r['offset_p75']:+.4f}] "
            f"| [{r['offset_min']:+.4f}, {r['offset_max']:+.4f}] | {r['pct_dates_real_gt_nom']:.0f}% |"
        )
    lines.extend([
        "",
        "## 3. Per-Farm Summary Stats (490 Polygons, 96 Primary Dates)",
        "",
        "| Stat | Farm Date Coverage (%) | Mean `CWC_green` (kg m⁻²) | Mean LUT SD (kg m⁻²) | Mean Abstained q90 (%) | Mean `CCC` (g m⁻²) | Mean `recon_rmse_std` |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for lbl, q in [("Min", 0.0), ("p25", 0.25), ("Median", 0.50), ("Mean", -1.0), ("p75", 0.75), ("Max", 1.0)]:
        def _val(col: str) -> float:
            s = farm_sum_df[col]
            return float(s.mean() if q < 0 else s.quantile(q))
        lines.append(
            f"| {lbl} | {100*_val('date_coverage_frac'):.1f} | {_val('mean_cwc_green'):.3f} "
            f"| {_val('mean_cwc_sd'):.3f} | {100*_val('mean_abstained_frac_cwc_q90'):.1f} "
            f"| {_val('mean_ccc'):.3f} | {_val('mean_recon_rmse_std'):.3f} |"
        )
    lines.extend([
        "",
        "## 4. Abstention & Out-of-Hull Diagnostic Rates (96 Primary Dates)",
        "",
        "| Rule | Threshold | Pooled Px (%) | Date Median (%) | Date Range (%) | Farm-Mean Avg (%) |",
        "|---|---:|---:|---:|---|---:|",
    ])
    for r in abs_rows:
        lines.append(
            f"| {r['metric']} | `{r['threshold']:.4f}` {r['unit']} "
            f"| {r['pooled_all_primary_px_pct']:.2f}% | {r['date_median_pct']:.2f}% "
            f"| [{r['date_min_pct']:.2f}%, {r['date_max_pct']:.2f}%] | {r['farm_mean_across_farms_pct']:.2f}% |"
        )
    if not dup_df.empty:
        lines.extend([
            "",
            "## 5. Duplicate Date `2021-12-26` (`PB 04.00 − PB 03.00`)",
            f"- Clear-overlap pixels: **{int(dup_df['n_clear_overlap'].iloc[0]):,}**; SCL disagreements inside farms: **{int(dup_df['n_scl_disagree_in_farms'].iloc[0]):,}** / {verify_sum['total_farm_pixels_20m']:,}.",
            f"- Mean reflectance shift range: `{dup_df['mean_diff_high_minus_low'].min():+.5f}` (`B12`) to `{dup_df['mean_diff_high_minus_low'].max():+.5f}` (`B2`).",
        ])
    (tab_dir / "compact_summary_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args) -> dict:
    t0 = time.perf_counter()
    timings = {}
    out_dir = ensure_fresh_output_dir(args.out, force=args.force)
    for sub in ("verification", "per_farm", "regional", "tables", "maps", "figures"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. Verify archive & Farms.geojson
    t_s = time.perf_counter()
    ver = verify_s2_and_farms(s2_dir=Path(args.s2_dir), farms_path=Path(args.farms))
    scene_df = ver["scene_df"]
    farm_meta_df = ver["farm_meta_df"]
    farm_raster = ver["farm_raster"]
    total_px_per_farm = farm_meta_df["n_pixels_20m"].to_numpy(dtype=np.int64)
    in_farm = farm_raster > 0
    scene_df.to_csv(out_dir / "verification" / "scene_inventory_97.csv", index=False)
    farm_meta_df.to_csv(out_dir / "verification" / "farm_metadata_490.csv", index=False)
    ver["duplicate_comparison"].to_csv(out_dir / "verification" / "duplicate_20211226_pb04_vs_pb03.csv", index=False)
    (out_dir / "verification" / "verification_summary.json").write_text(
        json.dumps(ver["summary"], indent=2, default=json_default), encoding="utf-8"
    )
    timings["verify_s"] = round(time.perf_counter() - t_s, 3)

    # 2. Build exact frozen Exp 17 LUT_top40 + verify exact repro & derive thresholds
    t_s = time.perf_counter()
    srfs = load_all_s2_srfs(DEFAULT_SRF_DIR)
    lut = build_frozen_lut(srfs, seed=42, n_train=4000, k=40, noise_sigma=0.003)
    thr_info = derive_and_verify_thresholds(lut)
    (out_dir / "frozen_lut_provenance.json").write_text(
        json.dumps(thr_info, indent=2, default=json_default), encoding="utf-8"
    )
    tau_cwc_q90 = thr_info["tau_sd_cwc_q90"]
    tau_cwc_q75 = thr_info["tau_sd_cwc_q75_sensitivity"]
    tau_ccc_q90 = thr_info["tau_sd_ccc_q90"]
    tau_recon_q99 = thr_info["tau_recon_q99_diag"]
    timings["build_lut_s"] = round(time.perf_counter() - t_s, 3)

    # 3. Run LUT_top40 per pixel on ALL 97 verified scenes
    t_s = time.perf_counter()
    farm_date_chunks = []
    scl_rows = []
    reg_rows = []

    for i, srow in scene_df.iterrows():
        sdir = Path(srow["scene_path"])
        sd = read_scene_farm_bands(sdir, srow["pb_float"], farm_raster, ver["shape_20"])
        preds = predict_lut_exact(lut, sd["refl_valid"], workers=args.workers)
        fagg = aggregate_per_farm(
            sd["farm_ids_valid"], total_px_per_farm, preds,
            tau_cwc_q90, tau_cwc_q75, tau_ccc_q90, tau_recon_q99,
        )

        # Save per-farm chunk
        chunk = pd.DataFrame({
            "scene_dir": srow["scene_dir"],
            "date": srow["date"],
            "is_primary_date": bool(srow["is_primary_date"]),
            "platform": srow["platform"],
            "pb_str": srow["pb_str"],
            "farm_idx": farm_meta_df["farm_idx"].to_numpy(),
            "Farm": farm_meta_df["Farm"].to_numpy(),
            "block": farm_meta_df["block"].to_numpy(),
            **fagg,
        })
        farm_date_chunks.append(chunk)

        # SCL row
        sc_row = {"scene_dir": srow["scene_dir"], "date": srow["date"], "pb_str": srow["pb_str"], "is_primary_date": bool(srow["is_primary_date"])}
        for k_cls in range(12):
            sc_row[f"scl_{k_cls}_{SCL_NAMES[k_cls]}"] = int(sd["scl_counts"][k_cls])
        sc_row["n_dn0_nan_in_farm"] = sd["n_dn0_nan_in_farm"]
        sc_row["n_refl_oor_in_clear"] = sd["n_refl_oor_in_clear"]
        sc_row["n_refl_lt0_in_clear"] = sd["n_refl_lt0_in_clear"]
        sc_row["n_refl_gt1_in_clear"] = sd["n_refl_gt1_in_clear"]
        scl_rows.append(sc_row)

        # Nominal PROSAIL-D 10-band spectrum at scene SZA + platform SRF
        nom_bands = nominal_prosail_for_scene(srow["platform"], srow["sza_deg"], srfs)
        rv = sd["refl_valid"]
        r_mean = np.mean(rv, axis=0)
        r_q = np.quantile(rv, [0.25, 0.50, 0.75], axis=0)

        # Farm-mean-based regional stats (aggregate farm first, then across farms)
        fm_cwc = fagg["mean_cwc_green"]
        fm_ok = np.isfinite(fm_cwc)
        fm_sd = fagg["mean_cwc_sd"]
        fm_abs = fagg["abstained_frac_cwc_q90"]
        fm_ccc = fagg["mean_ccc"]

        # Pooled-pixel stats
        n_val = int(sd["n_valid_pixels"])
        n_abs90 = int(np.sum(preds["cwc_sd"] > tau_cwc_q90))
        n_abs75 = int(np.sum(preds["cwc_sd"] > tau_cwc_q75))
        n_abs_ccc = int(np.sum(preds["ccc_sd"] > tau_ccc_q90))
        n_ood99 = int(np.sum(preds["recon_rmse_std"] > tau_recon_q99))

        rr = {
            "scene_dir": srow["scene_dir"],
            "date": srow["date"],
            "is_primary_date": bool(srow["is_primary_date"]),
            "is_duplicate_date": bool(srow["is_duplicate_date"]),
            "exceeds_5pct_cloud": bool(srow["exceeds_5pct_cloud"]),
            "platform": srow["platform"],
            "pb_str": srow["pb_str"],
            "sza_deg": float(srow["sza_deg"]),
            "manifest_cloud_fraction": float(srow["manifest_cloud_fraction"]),
            "clear_frac_in_farms": float(sd["n_clear_scl"] / sd["n_farm_pixels"]),
            "valid_frac_in_farms": float(n_val / sd["n_farm_pixels"]),
            "n_pixels_valid": n_val,
            "n_refl_oor_masked": sd["n_refl_oor_in_clear"],
            "n_farms_valid": int(np.sum(fm_ok)),
            "farm_mean_cwc_green": float(np.nanmean(fm_cwc)),
            "farm_sd_cwc_green": float(np.nanstd(fm_cwc, ddof=1)),
            "farm_p25_cwc_green": float(np.nanpercentile(fm_cwc, 25)),
            "farm_p50_cwc_green": float(np.nanpercentile(fm_cwc, 50)),
            "farm_p75_cwc_green": float(np.nanpercentile(fm_cwc, 75)),
            "farm_mean_cwc_sd": float(np.nanmean(fm_sd)),
            "farm_mean_abstained_frac_cwc_q90": float(np.nanmean(fm_abs)),
            "farm_mean_ccc": float(np.nanmean(fm_ccc)),
            "pooled_mean_cwc_green": float(np.mean(preds["cwc_mu"])),
            "pooled_sd_cwc_green": float(np.std(preds["cwc_mu"], ddof=1)),
            "pooled_p25_cwc_green": float(np.percentile(preds["cwc_mu"], 25)),
            "pooled_p50_cwc_green": float(np.percentile(preds["cwc_mu"], 50)),
            "pooled_p75_cwc_green": float(np.percentile(preds["cwc_mu"], 75)),
            "pooled_mean_cwc_sd": float(np.mean(preds["cwc_sd"])),
            "pooled_mean_ccc": float(np.mean(preds["ccc_mu"])),
            "pooled_mean_ccc_sd": float(np.mean(preds["ccc_sd"])),
            "pooled_mean_recon_rmse_std": float(np.mean(preds["recon_rmse_std"])),
            "n_abstained_cwc_q90": n_abs90,
            "n_abstained_cwc_q75": n_abs75,
            "n_abstained_ccc_q90": n_abs_ccc,
            "n_ood_recon_q99": n_ood99,
            "pooled_abstained_frac_cwc_q90": float(n_abs90 / max(n_val, 1)),
            "pooled_abstained_frac_cwc_q75": float(n_abs75 / max(n_val, 1)),
            "pooled_abstained_frac_ccc_q90": float(n_abs_ccc / max(n_val, 1)),
            "pooled_ood_recon_q99_frac": float(n_ood99 / max(n_val, 1)),
        }
        for j, band in enumerate(BANDS):
            rr[f"real_mean_{band}"] = float(r_mean[j])
            rr[f"real_p25_{band}"] = float(r_q[0, j])
            rr[f"real_p50_{band}"] = float(r_q[1, j])
            rr[f"real_p75_{band}"] = float(r_q[2, j])
            rr[f"nom_{band}"] = float(nom_bands[j])
            rr[f"gap_mean_{band}"] = float(r_mean[j] - nom_bands[j])
        reg_rows.append(rr)
        if (i + 1) % 20 == 0 or (i + 1) == len(scene_df):
            print(f"[{i+1:02d}/{len(scene_df)}] {srow['date']} PB{srow['pb_str']} valid={n_val:,} "
                  f"fmCWC={rr['farm_mean_cwc_green']:.3f} abs90={100*rr['pooled_abstained_frac_cwc_q90']:.1f}% "
                  f"({time.perf_counter()-t_s:.1f}s)", flush=True)

    timings["lut_97_scenes_s"] = round(time.perf_counter() - t_s, 3)

    t_s = time.perf_counter()
    farm_date_df = pd.concat(farm_date_chunks, ignore_index=True)
    regional_df = pd.DataFrame(reg_rows)
    scl_df = pd.DataFrame(scl_rows)

    # Per-farm summary across the 96 unique primary dates
    fd_prim = farm_date_df[farm_date_df["is_primary_date"]].copy()
    fgrp = fd_prim.groupby("farm_idx", sort=True)
    farm_sum_df = farm_meta_df.merge(
        fgrp.agg(
            n_dates_covered=("date_covered", "sum"),
            n_primary_dates=("date_covered", "count"),
            total_valid_pixel_obs=("n_valid_pixels", "sum"),
            mean_valid_pixel_frac=("valid_pixel_frac", "mean"),
            mean_cwc_green=("mean_cwc_green", "mean"),
            sd_cwc_green=("mean_cwc_green", "std"),
            min_cwc_green=("mean_cwc_green", "min"),
            max_cwc_green=("mean_cwc_green", "max"),
            mean_cwc_sd=("mean_cwc_sd", "mean"),
            mean_abstained_frac_cwc_q90=("abstained_frac_cwc_q90", "mean"),
            mean_abstained_frac_cwc_q75=("abstained_frac_cwc_q75", "mean"),
            mean_ccc=("mean_ccc", "mean"),
            mean_ccc_sd=("mean_ccc_sd", "mean"),
            mean_abstained_frac_ccc_q90=("abstained_frac_ccc_q90", "mean"),
            mean_recon_rmse_std=("mean_recon_rmse_std", "mean"),
            mean_ood_recon_q99_frac=("ood_recon_q99_frac", "mean"),
        ).reset_index(),
        on="farm_idx",
        how="left",
    )
    farm_sum_df["date_coverage_frac"] = farm_sum_df["n_dates_covered"] / farm_sum_df["n_primary_dates"]

    farm_date_df.to_csv(out_dir / "per_farm" / "farm_date_metrics.csv.gz", index=False, compression="gzip")
    farm_sum_df.to_csv(out_dir / "per_farm" / "farm_summary_490.csv", index=False)
    regional_df.to_csv(out_dir / "regional" / "regional_time_series_97.csv", index=False)
    scl_df.to_csv(out_dir / "verification" / "scl_counts_by_scene.csv", index=False)

    # 4. Recompute single representative peak-canopy scene for full 2D map (Fig a)
    rep_row = _select_representative_scene(regional_df)
    rep_srow = scene_df[scene_df["scene_dir"] == rep_row["scene_dir"]].iloc[0]
    sd_rep = read_scene_farm_bands(Path(rep_srow["scene_path"]), rep_srow["pb_float"], farm_raster, ver["shape_20"])
    pred_rep = predict_lut_exact(lut, sd_rep["refl_valid"], workers=args.workers)
    cwc_grid = np.full(ver["shape_20"], np.nan, dtype=np.float32)
    sd_grid = np.full(ver["shape_20"], np.nan, dtype=np.float32)
    abstain_grid = np.zeros(ver["shape_20"], dtype=bool)
    mask_2d = np.zeros(ver["shape_20"], dtype=bool)
    mask_2d[in_farm] = sd_rep["valid_mask_in_farm"]
    cwc_grid[mask_2d] = pred_rep["cwc_mu"].astype(np.float32)
    sd_grid[mask_2d] = pred_rep["cwc_sd"].astype(np.float32)
    abstain_grid[mask_2d] = pred_rep["cwc_sd"] > tau_cwc_q90
    np.savez_compressed(
        out_dir / "maps" / "rep_date_cwc_spread.npz",
        cwc_green=cwc_grid, cwc_sd=sd_grid, abstained_q90=abstain_grid, farm_raster=farm_raster,
    )
    rep_meta = {
        "scene_dir": str(rep_row["scene_dir"]),
        "date": str(rep_row["date"]),
        "platform": str(rep_row["platform"]),
        "pb_str": str(rep_row["pb_str"]),
        "sza_deg": float(rep_row["sza_deg"]),
        "clear_frac_in_farms": float(rep_row["clear_frac_in_farms"]),
        "n_valid_pixels": int(rep_row["n_pixels_valid"]),
        "n_abstained_pixels": int(rep_row["n_abstained_cwc_q90"]),
        "pooled_mean_cwc": float(rep_row["pooled_mean_cwc_green"]),
        "pooled_mean_cwc_sd": float(rep_row["pooled_mean_cwc_sd"]),
        "pooled_abstained_frac": float(rep_row["pooled_abstained_frac_cwc_q90"]),
    }

    # 5. Summary tables
    _write_compact_tables(out_dir, ver["summary"], thr_info, regional_df, farm_sum_df, ver["duplicate_comparison"], rep_meta)
    timings["aggregate_tables_s"] = round(time.perf_counter() - t_s, 3)

    # 6. Figures (a–d)
    t_s = time.perf_counter()
    # Choose abstention-period shading threshold transparently from actual primary distribution
    prim_abs = regional_df.loc[regional_df["is_primary_date"], "pooled_abstained_frac_cwc_q90"].to_numpy(float)
    period_thr = 0.25 if np.any(prim_abs >= 0.25) else (0.10 if np.any(prim_abs >= 0.10) else 0.05)

    fig_a = out_dir / "figures" / "fig_a_khuzestan_cwc_map.png"
    fig_b = out_dir / "figures" / "fig_b_cwc_time_series.png"
    fig_c = out_dir / "figures" / "fig_c_real_vs_synth_12bands.png"
    fig_d = out_dir / "figures" / "fig_d_domain_gap_b4_b8a_b11.png"

    make_fig_a_map(fig_a, rep_meta, cwc_grid, sd_grid, abstain_grid, ver["bounds_20"], ver["geoms_32639"], tau_cwc_q90)
    fig_b_info = make_fig_b_time_series(fig_b, regional_df, farm_date_df, farm_sum_df, tau_cwc_q90, period_thr)
    make_fig_c_12band_series(fig_c, regional_df)
    make_fig_d_domain_gap(fig_d, regional_df)
    timings["plots_s"] = round(time.perf_counter() - t_s, 3)

    git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()
    meta = {
        "experiment": "18_khuzestan_cwc_presentation",
        "status": "executed_l1_l2_only_no_accuracy_claims",
        "evidence_classes": ["real_s2_l2a_unvalidated_l1_l2", "synthetic_prosail_d_nominal_comparison"],
        "command": " ".join(sys.argv),
        "git_head": git_head,
        "environment": collect_env_info(),
        "seed": 42,
        "srf_provenance": {k: {"path": str(v[1]), "sha256": v[2]} for k, v in srfs.items()},
        "frozen_model": "Exp17 LUT_top40 (S2A v5 SRF, n_train=4000, k=40, sigma=0.003, no MLP rerun)",
        "thresholds": thr_info,
        "representative_map_date": rep_meta,
        "fig_b_selection": fig_b_info,
        "total_runtime_seconds": round(time.perf_counter() - t0, 3),
        "timings_seconds": timings,
        "peak_rss_mb": round(peak_rss_mb(), 2),
        "figures": [p.name for p in (fig_a, fig_b, fig_c, fig_d)],
        "owner_rules_enforced": [
            "All 490 Farms.geojson polygons treated as active; 'status' attribute never read/used.",
            "No accuracy claims, no new reference datasets, no MLP rerun, read-only outside outputs/.",
        ],
    }
    (out_dir / "run_metadata.json").write_text(json.dumps(meta, indent=2, default=json_default), encoding="utf-8")
    print(f"DONE in {meta['total_runtime_seconds']:.2f}s | peak RSS {meta['peak_rss_mb']:.1f} MB | out={out_dir}", flush=True)
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--s2-dir", default=str(DEFAULT_S2_OUTPUT_DIR))
    ap.add_argument("--farms", default=str(DEFAULT_FARMS_GEOJSON))
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=-1)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
