"""Build the un-forced 7-criteria target-selection matrix (proposal §5.2) and REPORT_SUMMARY.md."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from common import CANDIDATES, CANDIDATE_META

REF_COMPAT = {
    "LAI": ("GROUNDED_EO(n=4160,non-cane,sel-exp)+SMAPVEX16_PAI(n=48)+EcoFi_lai(check_geo)", "selection_exposed_external;no_local_khuzestan_truth"),
    "Cab": ("EcoFi_spad(proxy_only_no_lab_Cab)", "no_direct_Cab_ref;no_local_khuzestan_truth"),
    "Cw": ("none_locally(Exp05_Dryad_HTTP401_cancelled)", "no_local_ref_data;stem_water_excluded"),
    "CWC_green": ("SMAPVEX16_Leaves(n=55,non-cane,sel-exp);Hajeb2023_is_LSM_pct_wb_NOT_CWC", "selection_exposed_external;stem_water_excluded;no_local_khuzestan_truth"),
    "Cm": ("none_direct(EcoFi_mslv_is_T_ha_biomass)", "no_direct_LMA_ref;no_local_khuzestan_truth"),
    "CCC": ("derived_from_Cab_x_LAI(no_direct_khuzestan_CCC)", "no_direct_CCC_ref;no_local_khuzestan_truth"),
}


def build_decision_matrix(
    out_dir: Path,
    wp1_res: dict,
    wp2_res: dict,
    wp3_res: dict,
    wp0_res: dict,
) -> pd.DataFrame:
    """Emit raw metrics, within-candidate relative ranks, risk flags, and pending qualitative columns."""
    wp1_sens = pd.read_csv(out_dir / "wp1" / "candidate_sensitivity_summary.csv").set_index("candidate")
    se_df = wp2_res["candidate_se"]
    eq_df = wp2_res["equifinality"].set_index("candidate") if not wp2_res["equifinality"].empty else pd.DataFrame()
    m_df = wp3_res["metrics"]

    rows = []
    for cand in CANDIDATES:
        meta = CANDIDATE_META[cand]
        se_c6 = se_df[(se_df["scenario"] == "clean_reference") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "CORE_6") & (se_df["candidate"] == cand)]["unreg_delta_method_se"]
        se_c9 = se_df[(se_df["scenario"] == "clean_reference") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "CANOPY_9") & (se_df["candidate"] == cand)]["unreg_delta_method_se"]
        se_f15_map = se_df[(se_df["scenario"] == "combined_stress") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "FULL_15") & (se_df["candidate"] == cand)]["map_delta_method_se"]
        span = max(meta["max"] - meta["min"], 1e-12)

        sub_id = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == cand) & (m_df["arm"] == "test_id_sigma003")]
        best_row = sub_id.sort_values("rmse").iloc[0] if not sub_id.empty else None
        idx_row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "best_index") & (m_df["candidate"] == cand) & (m_df["arm"] == "test_id_sigma003")]
        s2b_row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == cand) & (m_df["arm"] == "test_s2b_transfer") & (m_df["model"] == (best_row["model"] if best_row is not None else ""))]
        ood_row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == cand) & (m_df["arm"] == "test_ood_high_lai_6_8") & (m_df["model"] == (best_row["model"] if best_row is not None else ""))]
        weed_row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == cand) & (m_df["arm"] == "test_weed_crop_share") & (m_df["model"] == (best_row["model"] if best_row is not None else ""))]

        ref_note, flags = REF_COMPAT[cand]
        flags_list = [flags, "rank_deficient_unreg_at_FULL14_15"]
        if cand in ("Cw", "CWC_green"):
            flags_list.append("distinguish_from_Hajeb2023_LSM_pct_wb")

        rows.append({
            "candidate": cand,
            "unit": meta["unit"],
            "scale": meta["scale"],
            "type": meta["type"],
            "stem_sheath_water": meta["stem_sheath_water"],
            # 1. sensor_sensitivity (WP1)
            "wp1_mean_top_band_ST": float(wp1_sens.loc[cand, "mean_top_band_ST"]),
            "wp1_top_band_ST": str(wp1_sens.loc[cand, "top_band_ST"]),
            "wp1_max_abs_band_PRCC": float(wp1_sens.loc[cand, "max_abs_band_PRCC"]),
            # 2. identifiability (WP2)
            "wp2_core6_rel_se": float(se_c6.iloc[0] / span) if len(se_c6) and pd.notna(se_c6.iloc[0]) else None,
            "wp2_canopy9_rel_se": float(se_c9.iloc[0] / span) if len(se_c9) and pd.notna(se_c9.iloc[0]) else None,
            "wp2_comb_full15_map_rel_se": float(se_f15_map.iloc[0] / span) if len(se_f15_map) and pd.notna(se_f15_map.iloc[0]) else None,
            "wp2_equifinality_p90_rel": float(eq_df.loc[cand, "p90_rel_delta_of_span"]) if (not eq_df.empty and cand in eq_df.index) else None,
            # WP3 diagnostic retrieval
            "wp3_best_model_bands10": str(best_row["model"]) if best_row is not None else None,
            "wp3_test_id_rmse": float(best_row["rmse"]) if best_row is not None else None,
            "wp3_test_id_nrmse_range": float(best_row["nrmse_range"]) if best_row is not None else None,
            "wp3_test_id_r2": float(best_row["r2"]) if best_row is not None else None,
            "wp3_test_id_spearman": float(best_row["spearman_rho"]) if best_row is not None else None,
            "wp3_best_index_r2": float(idx_row["r2"].iloc[0]) if not idx_row.empty else None,
            "wp3_s2b_transfer_r2": float(s2b_row["r2"].iloc[0]) if not s2b_row.empty else None,
            "wp3_ood_high_lai_r2": float(ood_row["r2"].iloc[0]) if not ood_row.empty else None,
            "wp3_weed_crop_share_r2": float(weed_row["r2"].iloc[0]) if not weed_row.empty else None,
            # 3-7. Remaining proposal §5.2 criteria
            "simulation_realism": "pending_user_review",
            "reference_data_compatibility": ref_note,
            "temporal_behaviour": "pending_user_review",
            "practical_relevance": "pending_user_review",
            "cpu_feasibility": "cpu_feasible_verified",
            "risk_flags": ";".join(flags_list),
            "decision_status": "OPEN_pending_user_review",
        })

    dm = pd.DataFrame(rows)
    dm["rank_wp1_ST"] = dm["wp1_mean_top_band_ST"].rank(ascending=False).astype(int)
    dm["rank_wp2_equifinality"] = dm["wp2_equifinality_p90_rel"].rank(ascending=True)
    dm["rank_wp3_test_id_r2"] = dm["wp3_test_id_r2"].rank(ascending=False).astype(int)
    dm["rank_wp3_nrmse_range"] = dm["wp3_test_id_nrmse_range"].rank(ascending=True).astype(int)

    dm.to_csv(out_dir / "target_decision_matrix.csv", index=False)

    # Markdown report summary
    lines = [
        "# Stage-1 Target Feasibility & Screening — Output Summary",
        "",
        "> **Target decision: OPEN (`pending_user_review`).** No pass/fail cutoffs, weights, or composite scores are hard-coded.",
        "> **Evidence class:** `synthetic_prosail_d` + `real_s2_l2a_inventory_no_truth` + `prior_experiment_synthesis` + literature review. Not field validation.",
        "",
        "## Candidate Screening Matrix (Raw Metrics & Relative Ranks)",
        "",
        "| Candidate | Unit | Scale | WP1 ST (rank) | WP2 C9 rel SE | WP2 Eq p90 | WP3 Best Model | ID R² (rank) | ID nRMSE | Idx R² | S2B R² | High-LAI R² | Weed R² |",
        "|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in dm.to_dict(orient="records"):
        fmt = lambda v, d=3: f"{v:.{d}f}" if pd.notna(v) else "n/a"
        lines.append(
            f"| `{r['candidate']}` | {r['unit']} | {r['scale']} "
            f"| {fmt(r['wp1_mean_top_band_ST'])} ({r['rank_wp1_ST']}) "
            f"| {fmt(r['wp2_canopy9_rel_se'])} | {fmt(r['wp2_equifinality_p90_rel'])} "
            f"| `{r['wp3_best_model_bands10']}` | {fmt(r['wp3_test_id_r2'])} ({r['rank_wp3_test_id_r2']}) "
            f"| {fmt(r['wp3_test_id_nrmse_range'])} | {fmt(r['wp3_best_index_r2'])} "
            f"| {fmt(r['wp3_s2b_transfer_r2'])} | {fmt(r['wp3_ood_high_lai_r2'])} | {fmt(r['wp3_weed_crop_share_r2'])} |"
        )
    lines.extend([
        "",
        "## Reference-Data & Risk Flags",
        "",
    ])
    for r in dm.to_dict(orient="records"):
        lines.append(f"- **`{r['candidate']}`:** {r['reference_data_compatibility']} | Flags: `{r['risk_flags']}`")
    lines.extend([
        "",
        "## Key WP0 Sentinel-2 L2A Fact",
        f"- Screened tile-`39RTQ` scenes (2020–2021): **{wp0_res['summary']['s2_l2a_screening'].get('total_screened', 'n/a')}** "
        f"(only 3 downloaded at `cloud_fraction <= 0.0`; relaxing to `<= 0.01` unlocks 93, `<= 0.05` unlocks 96).",
        "",
        "See `wp0/`, `wp1/`, `wp2/`, `wp3/`, and `figures/` for full machine-readable tables and 12 diagnostic plots.",
    ])
    (out_dir / "REPORT_SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dm
