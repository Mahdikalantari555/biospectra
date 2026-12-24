"""Generate 12 diagnostic PNG figures for Experiment 17 (explicit units & evidence labels)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import BANDS, BAND_CENTERS_NM, CANDIDATES, INDEX_NAMES

PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]


def _save(fig: plt.Figure, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def generate_all_plots(
    out_dir: Path,
    srfs: dict[str, tuple[dict, Path, str]],
    wp0_res: dict,
    wp1_res: dict,
    wp2_res: dict,
    wp3_res: dict,
    dm_df: pd.DataFrame,
) -> list[str]:
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved = []

    # 01 — S2 L2A availability
    thr_df = wp0_res["s2_thresholds"]
    sr_sum = wp0_res["summary"]["s2_l2a_screening"]
    if not thr_df.empty:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.4))
        sub = thr_df[thr_df["cloud_fraction_max"] <= 0.25]
        ax1.plot(sub["cloud_fraction_max"] * 100, sub["n_scenes"], marker="o", color=PALETTE[0], label="Total")
        ax1.plot(sub["cloud_fraction_max"] * 100, sub["n_s2a"], marker="s", color=PALETTE[1], linestyle="--", label="S2A")
        ax1.plot(sub["cloud_fraction_max"] * 100, sub["n_s2b"], marker="^", color=PALETTE[2], linestyle="--", label="S2B")
        ax1.set_xlabel("Max RoI cloud fraction (%)")
        ax1.set_ylabel("Qualifying scenes (2020–2021, T39RTQ)")
        ax1.set_title("A. Scene count vs cloud threshold")
        ax1.grid(alpha=0.25)
        ax1.legend()

        monthly = sr_sum.get("monthly_cloud_le_0_05", {})
        months = list(range(1, 13))
        s2a_m = [monthly.get(m, {}).get("S2A", 0) for m in months]
        s2b_m = [monthly.get(m, {}).get("S2B", 0) for m in months]
        ax2.bar(months, s2a_m, color=PALETTE[1], label="S2A")
        ax2.bar(months, s2b_m, bottom=s2a_m, color=PALETTE[2], label="S2B")
        ax2.set_xticks(months)
        ax2.set_xlabel("Month")
        ax2.set_ylabel("Scenes (cloud <= 5%)")
        ax2.set_title(f"B. Monthly distribution (n={sum(s2a_m)+sum(s2b_m)}, 2020–2021)")
        ax2.legend()
        fig.suptitle("Sentinel-2 L2A Khuzestan Availability — Real Inventory (no truth)", fontsize=11, y=1.02)
        p = fig_dir / "01_s2_l2a_availability.png"
        _save(fig, p); saved.append(p.name)

    # 02 — Spectral signatures: candidate sweeps + S2A SRF overlay
    curves = wp1_res["curves"]
    srf_s2a = srfs["S2A"][0]
    fig, axes = plt.subplots(2, 3, figsize=(14, 7.5), sharex=True, sharey=True)
    for ax, param in zip(axes.ravel(), ("LAI", "Cab", "Cw", "Cm", "N", "Cbrown")):
        for b, (wl, resp) in srf_s2a.items():
            rn = resp / max(resp.max(), 1e-9)
            ax.fill_between(wl, 0, rn * 0.08, alpha=0.10, color="gray")
        sub = curves[curves["sweep"] == param]
        levels = list(dict.fromkeys(sub["level"]))
        colors = plt.cm.viridis(np.linspace(0.1, 0.9, len(levels)))
        for lvl, c in zip(levels, colors):
            g = sub[sub["level"] == lvl]
            ax.plot(g["wavelength_nm"], g["reflectance"], color=c, lw=1.5, label=lvl)
        ax.set_title(f"{param} sweep")
        ax.grid(alpha=0.2)
        ax.legend(fontsize=7, loc="upper right", frameon=True)
    for ax in axes[1, :]: ax.set_xlabel("Wavelength (nm)")
    for ax in axes[:, 0]: ax.set_ylabel("SDR reflectance")
    fig.suptitle("PROSAIL-D 400–2500 nm Spectral Signatures & S2A v5 Bands (synthetic)", fontsize=12, y=1.01)
    p = fig_dir / "02_spectral_signatures_candidates.png"
    _save(fig, p); saved.append(p.name)

    # 03 — Confounders (soil, weed, sza) + real S2B farm medians (no truth)
    s2_spec = wp0_res["s2_farm_spectra"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 7.5), sharex=True, sharey=True)
    for ax, sw, ttl in [
        (axes[0, 0], "rsoil", "Soil brightness (rsoil)"),
        (axes[0, 1], "psoil", "Soil moisture/mixing (psoil)"),
        (axes[1, 0], "weed_mixture", "Weed linear mixture (f_weed)"),
        (axes[1, 1], "tts", "Solar zenith angle (tts, deg) + Real S2B"),
    ]:
        sub = curves[curves["sweep"] == sw]
        levels = list(dict.fromkeys(sub["level"]))
        colors = plt.cm.plasma(np.linspace(0.1, 0.85, len(levels)))
        for lvl, c in zip(levels, colors):
            g = sub[sub["level"] == lvl]
            ax.plot(g["wavelength_nm"], g["reflectance"], color=c, lw=1.5, label=lvl)
        if sw == "tts" and not s2_spec.empty:
            act = s2_spec[s2_spec["farm_group"] == "active_cultivated"]
            b_x = [BAND_CENTERS_NM[b] for b in BANDS]
            for (_, r), mk in zip(act.iterrows(), ("o", "s", "^")):
                ys = [r[f"R_{b}_median"] for b in BANDS]
                ax.scatter(b_x, ys, s=34, marker=mk, edgecolor="k", lw=0.6, zorder=5,
                           label=f"S2B {r['date']} (SZA {r['sza_deg']:.0f}°, no truth)")
        ax.set_title(ttl)
        ax.grid(alpha=0.2)
        ax.legend(fontsize=7, loc="upper right")
    for ax in axes[1, :]: ax.set_xlabel("Wavelength (nm)")
    for ax in axes[:, 0]: ax.set_ylabel("Reflectance")
    fig.suptitle("Confounder Signatures vs Real PB04-Corrected S2B Farm Medians (synthetic + real, no truth)", fontsize=11, y=1.01)
    p = fig_dir / "03_spectral_signatures_confounders_and_real_s2b.png"
    _save(fig, p); saved.append(p.name)

    # 04 — Local scaled sensitivity + Global Sobol ST + combined-stress PRCC
    loc = wp1_res["local"]
    nom_loc = loc[loc["regime"] == "nominal"]
    scaled_cols = [f"dR_d{p}_scaled" for p in ("Cw", "LAI", "Cab", "Car", "Cbrown", "Cm", "N", "lidfa", "hspot", "psoil", "rsoil", "tts", "tto", "psi")]
    mat_loc = nom_loc.set_index("band")[scaled_cols].to_numpy(float).T
    sobol_b = wp1_res["sobol"][wp1_res["sobol"]["output_type"] == "band"]
    piv_st = sobol_b.pivot(index="parameter", columns="output", values="ST")[list(BANDS)]
    prcc_w = wp1_res["prcc"][(wp1_res["prcc"]["pool"] == "combined_stress_15_with_weed") & (wp1_res["prcc"]["output_type"] == "band")]
    piv_pr = prcc_w.pivot(index="parameter", columns="output", values="prcc")[list(BANDS)]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.8))
    im0 = axes[0].imshow(mat_loc, aspect="auto", cmap="RdBu_r", vmin=-np.max(np.abs(mat_loc)), vmax=np.max(np.abs(mat_loc)))
    axes[0].set_xticks(range(len(BANDS))); axes[0].set_xticklabels(BANDS, rotation=45, fontsize=8)
    axes[0].set_yticks(range(len(scaled_cols))); axes[0].set_yticklabels([c.replace("dR_d", "").replace("_scaled", "") for c in scaled_cols], fontsize=8)
    axes[0].set_title("A. Local scaled dR/dx (nominal)")
    fig.colorbar(im0, ax=axes[0], shrink=0.75)

    im1 = axes[1].imshow(piv_st.to_numpy(float), aspect="auto", cmap="viridis", vmin=0, vmax=1)
    axes[1].set_xticks(range(len(BANDS))); axes[1].set_xticklabels(BANDS, rotation=45, fontsize=8)
    axes[1].set_yticks(range(len(piv_st.index))); axes[1].set_yticklabels(piv_st.index, fontsize=8)
    axes[1].set_title("B. Global Sobol ST (clean 14)")
    fig.colorbar(im1, ax=axes[1], shrink=0.75)

    im2 = axes[2].imshow(piv_pr.to_numpy(float), aspect="auto", cmap="RdBu_r", vmin=-1, vmax=1)
    axes[2].set_xticks(range(len(BANDS))); axes[2].set_xticklabels(BANDS, rotation=45, fontsize=8)
    axes[2].set_yticks(range(len(piv_pr.index))); axes[2].set_yticklabels(piv_pr.index, fontsize=8)
    axes[2].set_title("C. Global PRCC (15 params incl. weed)")
    fig.colorbar(im2, ax=axes[2], shrink=0.75)
    fig.suptitle("WP1 Sensitivity — Local Jacobian, Saltelli–Sobol ST, and Weed-Mixed PRCC (synthetic PROSAIL-D)", fontsize=11, y=1.01)
    p = fig_dir / "04_sensitivity_local_global.png"
    _save(fig, p); saved.append(p.name)

    # 05 — Identifiability diagnostics (cond across scenarios/LAI, cosine, equifinality)
    diag = wp2_res["diagnostics"]
    eq_df = wp2_res["equifinality"]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.0))
    c9 = diag[diag["subset"] == "CANOPY_9"]
    piv_c9 = c9.pivot(index="scenario", columns="lai_regime", values="condition_number_unreg")
    im = axes[0].imshow(np.log10(piv_c9.to_numpy(float)), aspect="auto", cmap="magma")
    axes[0].set_xticks(range(len(piv_c9.columns))); axes[0].set_xticklabels(piv_c9.columns, rotation=30, fontsize=8)
    axes[0].set_yticks(range(len(piv_c9.index))); axes[0].set_yticklabels(piv_c9.index, fontsize=8)
    for ii in range(piv_c9.shape[0]):
        for jj in range(piv_c9.shape[1]):
            axes[0].text(jj, ii, f"{np.log10(piv_c9.iat[ii, jj]):.1f}", ha="center", va="center", color="white", fontsize=8)
    axes[0].set_title("A. log10(cond) — CANOPY_9 unreg.")
    fig.colorbar(im, ax=axes[0], shrink=0.75)

    cos_clean = wp2_res["cosine"].get("clean_reference")
    if cos_clean:
        cm = np.asarray(cos_clean["cosine_similarity"], dtype=float)
        pl = cos_clean["parameters"]
        im_c = axes[1].imshow(cm, aspect="auto", cmap="RdBu_r", vmin=-1, vmax=1)
        axes[1].set_xticks(range(len(pl))); axes[1].set_xticklabels(pl, rotation=60, fontsize=7)
        axes[1].set_yticks(range(len(pl))); axes[1].set_yticklabels(pl, fontsize=7)
        axes[1].set_title("B. Jacobian cosine sim. (FULL_14)")
        fig.colorbar(im_c, ax=axes[1], shrink=0.75)

    if not eq_df.empty:
        axes[2].barh(eq_df["candidate"], eq_df["median_rel_delta_of_span"], color=PALETTE[0], alpha=0.85, label="Median |Δtarget|/span")
        axes[2].scatter(eq_df["p90_rel_delta_of_span"], eq_df["candidate"], color=PALETTE[1], s=50, zorder=5, label="p90 |Δtarget|/span")
        axes[2].set_xlabel("Relative latent gap for noisy-twin pairs")
        axes[2].set_title("C. Equifinality (σ=0.003 twin pairs)")
        axes[2].legend(fontsize=8)
        axes[2].grid(axis="x", alpha=0.25)
    fig.suptitle("WP2 Identifiability Diagnostics (synthetic PROSAIL-D, local & twin-pair)", fontsize=11, y=1.01)
    p = fig_dir / "05_identifiability_diagnostics.png"
    _save(fig, p); saved.append(p.name)

    # 06 — SRF platform comparison (S2A vs S2B vs S2C diffs + WP3 transfer R2)
    srf_diff = wp1_res["srf_diff"]
    srf_b = srf_diff[srf_diff["feature_type"] == "band"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.4))
    x = np.arange(len(BANDS))
    w = 0.36
    b_ab = srf_b[srf_b["comparison"] == "S2A_vs_S2B"].set_index("feature").loc[list(BANDS)]
    b_ac = srf_b[srf_b["comparison"] == "S2A_vs_S2C"].set_index("feature").loc[list(BANDS)]
    ax1.bar(x - w / 2, b_ab["p95_abs_diff"], width=w, color=PALETTE[0], label="S2A vs S2B (p95)")
    ax1.bar(x + w / 2, b_ac["p95_abs_diff"], width=w, color=PALETTE[1], label="S2A vs S2C (p95)")
    ax1.set_xticks(x); ax1.set_xticklabels(BANDS, rotation=30)
    ax1.set_ylabel("|ΔR| (reflectance units)")
    ax1.set_title("A. Official v5 SRF difference (p95 |ΔR|)")
    ax1.legend(); ax1.grid(axis="y", alpha=0.25)

    m_df = wp3_res["metrics"]
    r2_s2a, r2_s2b = [], []
    for c in CANDIDATES:
        bm = wp3_res["summary"]["best_model_by_candidate_bands10"][c]
        r2_s2a.append(m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == c) & (m_df["model"] == bm) & (m_df["arm"] == "test_id_sigma003")]["r2"].iloc[0])
        r2_s2b.append(m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == c) & (m_df["model"] == bm) & (m_df["arm"] == "test_s2b_transfer")]["r2"].iloc[0])
    xc = np.arange(len(CANDIDATES))
    ax2.bar(xc - w / 2, r2_s2a, width=w, color=PALETTE[0], label="S2A -> S2A")
    ax2.bar(xc + w / 2, r2_s2b, width=w, color=PALETTE[2], label="S2A -> S2B transfer")
    ax2.set_xticks(xc); ax2.set_xticklabels(CANDIDATES, rotation=20)
    ax2.set_ylabel("R²")
    ax2.set_title("B. Cross-platform retrieval R² (best bands_10 model)")
    ax2.legend(); ax2.grid(axis="y", alpha=0.25)
    fig.suptitle("Sentinel-2A / 2B / 2C Platform SRF Comparison (synthetic PROSAIL-D)", fontsize=11, y=1.02)
    p = fig_dir / "06_srf_platform_comparison.png"
    _save(fig, p); saved.append(p.name)

    # 07 — WP3 RMSE/R2 comparison across baseline families + geometry ablation
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8))
    sub_id = m_df[(m_df["regime"] == "broad_14") & (m_df["arm"] == "test_id_sigma003") & (m_df["feature_set"].isin(["best_index", "bands_10"]))]
    model_labels = list(dict.fromkeys(sub_id["model"].apply(lambda s: "BestIndex" if s.startswith("Index:") else s)))
    w = 0.2
    for mi, mkey in enumerate(model_labels):
        vals = []
        for c in CANDIDATES:
            ms = sub_id[sub_id["candidate"] == c]
            row = ms[ms["model"].str.startswith("Index:")] if mkey == "BestIndex" else ms[ms["model"] == mkey]
            vals.append(row["r2"].iloc[0] if not row.empty else np.nan)
        ax1.bar(xc + (mi - 1.5) * w, vals, width=w, color=PALETTE[mi % len(PALETTE)], label=mkey)
    ax1.axhline(0, color="k", lw=0.8)
    ax1.set_xticks(xc); ax1.set_xticklabels(CANDIDATES, rotation=20)
    ax1.set_ylabel("Synthetic test R² (σ=0.003)")
    ax1.set_title("A. Baseline comparison (14-param broad, bands_10)")
    ax1.legend(fontsize=8); ax1.grid(axis="y", alpha=0.25)

    # Geometry ablation for MLP
    mlp_name = f"MLP_{wp3_res['summary']['n_mlp_members']}x5n"
    for fi, (fset, flbl) in enumerate([
        ("bands_10", "10 bands"),
        ("bands_10_plus_sza", "10 bands + cos_sza (MTL.json)"),
        ("bands_10_plus_full_geom", "10 bands + full geom (MTD_TL)"),
    ]):
        vals = [
            m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == fset) & (m_df["candidate"] == c) & (m_df["model"] == mlp_name) & (m_df["arm"] == "test_id_sigma003")]["r2"].iloc[0]
            for c in CANDIDATES
        ]
        ax2.bar(xc + (fi - 1) * 0.25, vals, width=0.25, color=PALETTE[fi], label=flbl)
    ax2.axhline(0, color="k", lw=0.8)
    ax2.set_xticks(xc); ax2.set_xticklabels(CANDIDATES, rotation=20)
    ax2.set_ylabel("MLP R²")
    ax2.set_title("B. Geometry-feature ablation (aligned w/ Data/s2_l2a)")
    ax2.legend(fontsize=8); ax2.grid(axis="y", alpha=0.25)
    fig.suptitle("WP3 Single-Date Baselines & Geometry Ablation (synthetic PROSAIL-D)", fontsize=11, y=1.02)
    p = fig_dir / "07_wp3_rmse_comparison.png"
    _save(fig, p); saved.append(p.name)

    # 08 — WP3 stress degradation (OOD, corr-shift, weed, clean->stress)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.0))
    arms_show = ["test_id_sigma003", "test_dense_slice_in_domain", "test_ood_high_lai_6_8", "test_ood_corr_shift_pos", "test_ood_corr_shift_neg", "test_weed_crop_share", "test_weed_total_pixel"]
    mat_r2 = np.full((len(CANDIDATES), len(arms_show)), np.nan)
    for ci, c in enumerate(CANDIDATES):
        bm = wp3_res["summary"]["best_model_by_candidate_bands10"][c]
        for ai, a in enumerate(arms_show):
            row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == c) & (m_df["model"] == bm) & (m_df["arm"] == a)]
            if not row.empty:
                mat_r2[ci, ai] = row["r2"].iloc[0]
    im1 = ax1.imshow(np.clip(mat_r2, -1.0, 1.0), aspect="auto", cmap="RdYlGn", vmin=-1.0, vmax=1.0)
    ax1.set_xticks(range(len(arms_show))); ax1.set_xticklabels([a.replace("test_", "") for a in arms_show], rotation=35, ha="right", fontsize=7.5)
    ax1.set_yticks(range(len(CANDIDATES))); ax1.set_yticklabels(CANDIDATES, fontsize=9)
    for ci in range(len(CANDIDATES)):
        for ai in range(len(arms_show)):
            if np.isfinite(mat_r2[ci, ai]):
                ax1.text(ai, ci, f"{mat_r2[ci, ai]:.2f}", ha="center", va="center", fontsize=7.2)
    ax1.set_title("A. Broad-14 best model R² across stress arms (clipped [-1,1])")
    fig.colorbar(im1, ax=ax1, shrink=0.75)

    s_arms = ["clean_holdout", "stress_geometry", "stress_soil", "stress_weed_crop_share", "stress_combined_crop_share"]
    mat_cs = np.full((len(CANDIDATES), len(s_arms)), np.nan)
    for ci, c in enumerate(CANDIDATES):
        for ai, a in enumerate(s_arms):
            row = m_df[(m_df["regime"] == "clean_9_to_stress") & (m_df["candidate"] == c) & (m_df["arm"] == a)]
            if not row.empty:
                mat_cs[ci, ai] = row["r2"].iloc[0]
    im2 = ax2.imshow(np.clip(mat_cs, -1.0, 1.0), aspect="auto", cmap="RdYlGn", vmin=-1.0, vmax=1.0)
    ax2.set_xticks(range(len(s_arms))); ax2.set_xticklabels(s_arms, rotation=30, ha="right", fontsize=8)
    ax2.set_yticks(range(len(CANDIDATES))); ax2.set_yticklabels(CANDIDATES, fontsize=9)
    for ci in range(len(CANDIDATES)):
        for ai in range(len(s_arms)):
            if np.isfinite(mat_cs[ci, ai]):
                ax2.text(ai, ci, f"{mat_cs[ci, ai]:.2f}", ha="center", va="center", fontsize=7.5)
    ax2.set_title("B. Clean-9 -> stress ExtraTrees R² (clipped [-1,1])")
    fig.colorbar(im2, ax=ax2, shrink=0.75)
    fig.suptitle("WP3 Stress, Extrapolation & Weed Degradation (synthetic PROSAIL-D)", fontsize=11, y=1.02)
    p = fig_dir / "08_wp3_stress_degradation.png"
    _save(fig, p); saved.append(p.name)

    # 09 — Predicted vs truth grid (best bands_10 model)
    preds = wp3_res["predictions"]
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 8.0))
    for ax, c in zip(axes.ravel(), CANDIDATES):
        yt = preds[f"{c}_true"]
        yp = preds[f"{c}_pred_best"]
        bm = wp3_res["summary"]["best_model_by_candidate_bands10"][c]
        lo, hi = float(min(yt.min(), yp.min())), float(max(yt.max(), yp.max()))
        ax.scatter(yt, yp, s=10, alpha=0.35, color=PALETTE[0], edgecolors="none")
        ax.plot([lo, hi], [lo, hi], "k--", lw=1.0)
        row = m_df[(m_df["regime"] == "broad_14") & (m_df["feature_set"] == "bands_10") & (m_df["candidate"] == c) & (m_df["model"] == bm) & (m_df["arm"] == "test_id_sigma003")].iloc[0]
        ax.set_title(f"{c} ({bm})\nR²={row['r2']:.3f}, RMSE={row['rmse']:.4g}")
        ax.set_xlabel("True"); ax.set_ylabel("Predicted")
        ax.grid(alpha=0.2)
    fig.suptitle("WP3 Predicted vs True — test_id σ=0.003 (synthetic PROSAIL-D, bands_10)", fontsize=12, y=1.01)
    p = fig_dir / "09_wp3_pred_vs_truth_grid.png"
    _save(fig, p); saved.append(p.name)

    # 10 — Uncertainty spread diagnostic (LUT & MLP SD vs |error| — UNCALIBRATED)
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.8))
    for ax, c in zip(axes.ravel(), CANDIDATES):
        yt = preds[f"{c}_true"]
        err_l = np.abs(preds[f"{c}_pred_lut"] - yt)
        sd_l = preds[f"{c}_sd_lut"]
        err_m = np.abs(preds[f"{c}_pred_mlp"] - yt)
        sd_m = preds[f"{c}_sd_mlp"]
        ax.scatter(sd_l, err_l, s=10, alpha=0.35, color=PALETTE[0], label="LUT SD")
        ax.scatter(sd_m, err_m, s=10, alpha=0.35, color=PALETTE[1], label="MLP SD")
        lim = float(max(np.max(sd_l), np.max(sd_m), 1e-6))
        ax.plot([0, lim], [0, lim], "k--", lw=0.9, label="y=x")
        ax.set_title(c)
        ax.set_xlabel("Model spread SD (uncalibrated)")
        ax.set_ylabel("|error|")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.2)
    fig.suptitle("WP3 Spread vs |Error| — Diagnostic Only, NOT Calibrated Uncertainty (synthetic)", fontsize=11, y=1.01)
    p = fig_dir / "10_wp3_uncertainty_diagnostic.png"
    _save(fig, p); saved.append(p.name)

    # 11 — Target decision matrix visual summary (normalized ranks only, no composite)
    cols = ["wp1_mean_top_band_ST", "wp2_canopy9_rel_se", "wp2_equifinality_p90_rel", "wp3_test_id_r2", "wp3_s2b_transfer_r2", "wp3_weed_crop_share_r2"]
    col_lbls = ["WP1 ST\n(↑ better)", "WP2 C9 rel SE\n(↓ better)", "WP2 Eq p90\n(↓ better)", "WP3 ID R²\n(↑ better)", "WP3 S2B R²\n(↑ better)", "WP3 Weed R²\n(↑ better)"]
    raw = dm_df[cols].to_numpy(float)
    rank_norm = np.zeros_like(raw)
    for j, asc in enumerate((False, True, True, False, False, False)):
        s = pd.Series(raw[:, j]).rank(ascending=asc, method="average")
        rank_norm[:, j] = (s.to_numpy() - 1.0) / max(len(CANDIDATES) - 1, 1)
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    im = ax.imshow(rank_norm, aspect="auto", cmap="RdYlGn_r", vmin=0, vmax=1)
    ax.set_xticks(range(len(cols))); ax.set_xticklabels(col_lbls, fontsize=8.5)
    ax.set_yticks(range(len(CANDIDATES))); ax.set_yticklabels(dm_df["candidate"], fontsize=9.5)
    for i in range(len(CANDIDATES)):
        for j in range(len(cols)):
            val = raw[i, j]
            txt = f"{val:.3f}" if np.isfinite(val) else "n/a"
            ax.text(j, i, txt, ha="center", va="center", fontsize=8.5, color="black")
    ax.set_title("Target Screening Matrix — Raw Values Shaded by Relative Rank (NO composite score; decision OPEN)")
    fig.colorbar(im, ax=ax, shrink=0.8, label="Rank (0=best, 1=worst)")
    p = fig_dir / "11_target_decision_matrix.png"
    _save(fig, p); saved.append(p.name)

    # 12 — EcoFi agronomic record counts & S2 L2A real band boxplot context
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.4))
    eco_counts = wp0_res["summary"].get("ecofi_summary", {}).get("key_variable_counts", {})
    if eco_counts:
        ks = list(eco_counts.keys())
        vs = [eco_counts[k] for k in ks]
        ax1.barh(ks, vs, color=PALETTE[2])
        ax1.set_xlabel("Observation rows in EcoFi CIRAD")
        ax1.set_title("A. Staged EcoFi sugarcane traits (needs geo-audit)")
        ax1.grid(axis="x", alpha=0.25)
    else:
        ax1.text(0.5, 0.5, "EcoFi data absent", ha="center", va="center")
        ax1.set_axis_off()

    if not s2_spec.empty:
        act = s2_spec[s2_spec["farm_group"] == "active_cultivated"]
        fal = s2_spec[s2_spec["farm_group"] == "fallow"]
        bx = np.arange(len(BANDS))
        for (_, r), c in zip(act.iterrows(), PALETTE[:3]):
            ax2.plot(bx, [r[f"R_{b}_median"] for b in BANDS], marker="o", color=c, label=f"Active {r['date']}")
        for (_, r), c in zip(fal.iterrows(), PALETTE[:3]):
            ax2.plot(bx, [r[f"R_{b}_median"] for b in BANDS], marker="x", linestyle="--", color=c, alpha=0.7, label=f"Fallow {r['date']}")
        ax2.set_xticks(bx); ax2.set_xticklabels(BANDS, rotation=30)
        ax2.set_ylabel("Median BOA reflectance (PB04 fixed)")
        ax2.set_title("B. Real S2B R11 farms (no ground truth)")
        ax2.legend(fontsize=7)
        ax2.grid(alpha=0.25)
    fig.suptitle("External Sugarcane Context & Real S2B Signatures (contextual, no local truth)", fontsize=11, y=1.02)
    p = fig_dir / "12_ecofi_and_real_s2b_context.png"
    _save(fig, p); saved.append(p.name)

    return saved
