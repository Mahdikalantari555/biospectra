"""Presentation-ready PNG figures (a–d) for Experiment 18 (L1/L2 only; no accuracy claims)."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import PatchCollection
from matplotlib.patches import Patch, Polygon as MplPolygon

from frozen_lut import BANDS

BANDS_12 = ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B9", "B11", "B12")
BAND_LABELS = {
    "B1": "B1 (443 nm, 60 m)", "B2": "B2 (490 nm, 10 m)", "B3": "B3 (560 nm, 10 m)",
    "B4": "B4 (665 nm, 10 m)", "B5": "B5 (705 nm, 20 m)", "B6": "B6 (740 nm, 20 m)",
    "B7": "B7 (783 nm, 20 m)", "B8": "B8 (842 nm, 10 m)", "B8A": "B8A (865 nm, 20 m)",
    "B9": "B9 (945 nm, 60 m)", "B11": "B11 (1610 nm, 20 m)", "B12": "B12 (2190 nm, 20 m)",
}
PALETTE = {
    "blue": "#0072B2", "orange": "#E69F00", "vermilion": "#D55E00",
    "green": "#009E73", "purple": "#CC79A7", "sky": "#56B4E9",
    "ink": "#1A1A1A", "muted": "#6E6E6E", "synth": "#C47A6A",
}


def _configure_style() -> None:
    plt.rcParams.update({
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.labelsize": 9.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": True,
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#DDDDDD",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })


def _polygon_patches(geoms_32639: list[tuple[dict, int]]) -> list[MplPolygon]:
    patches = []
    for geom, _ in geoms_32639:
        if geom["type"] == "Polygon":
            patches.append(MplPolygon(np.asarray(geom["coordinates"][0])[:, :2], closed=True))
        elif geom["type"] == "MultiPolygon":
            for poly in geom["coordinates"]:
                patches.append(MplPolygon(np.asarray(poly[0])[:, :2], closed=True))
    return patches


def _fmt_date_axis(ax: plt.Axes) -> None:
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.grid(axis="both", alpha=0.22, linewidth=0.6)


def make_fig_a_map(
    out_path: Path,
    rep_meta: dict,
    cwc_grid: np.ndarray,
    sd_grid: np.ndarray,
    abstain_grid: np.ndarray,
    bounds_20,
    geoms_32639: list[tuple[dict, int]],
    tau_sd: float,
) -> None:
    _configure_style()
    extent_km = [
        bounds_20.left / 1000.0,
        bounds_20.right / 1000.0,
        bounds_20.bottom / 1000.0,
        bounds_20.top / 1000.0,
    ]
    patches_km = []
    for p in _polygon_patches(geoms_32639):
        patches_km.append(MplPolygon(p.get_xy() / 1000.0, closed=True))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 6.4), sharex=True, sharey=True)
    for ax in (ax1, ax2):
        ax.set_facecolor("#F2F3F5")

    cwc_vmax = float(np.nanpercentile(cwc_grid, 99)) if np.isfinite(cwc_grid).any() else 1.5
    cwc_vmax = max(cwc_vmax, 0.5)
    im1 = ax1.imshow(
        cwc_grid, extent=extent_km, origin="upper", cmap="viridis",
        vmin=0.0, vmax=cwc_vmax, interpolation="nearest",
    )
    ax1.add_collection(PatchCollection(patches_km, facecolor="none", edgecolor="#222222", linewidths=0.28, alpha=0.55))
    cb1 = fig.colorbar(im1, ax=ax1, fraction=0.044, pad=0.025)
    cb1.set_label(r"CWC$_{\mathrm{green}}$ (kg m$^{-2}$)")
    ax1.set_title(
        f"A. CWC$_{{\\mathrm{{green}}}}$ = 10·Cw·LAI ({rep_meta['date']}, {rep_meta['platform']})\n"
        f"mean={rep_meta['pooled_mean_cwc']:.3f} kg m$^{{-2}}$ | n={rep_meta['n_valid_pixels']:,} valid px",
        fontsize=10.2,
    )

    sd_vmax = max(float(np.nanpercentile(sd_grid, 99)) if np.isfinite(sd_grid).any() else 0.4, tau_sd * 1.15)
    im2 = ax2.imshow(
        sd_grid, extent=extent_km, origin="upper", cmap="magma_r",
        vmin=0.0, vmax=sd_vmax, interpolation="nearest",
    )
    # Mark abstained pixels subtly with cyan overlay contour/pixels
    if np.any(abstain_grid):
        ov = np.zeros((*abstain_grid.shape, 4), dtype=float)
        ov[abstain_grid] = [0.0, 0.62, 0.85, 0.55]
        ax2.imshow(ov, extent=extent_km, origin="upper", interpolation="nearest")
    ax2.add_collection(PatchCollection(
        [MplPolygon(p.get_xy(), closed=True) for p in patches_km],
        facecolor="none", edgecolor="#222222", linewidths=0.28, alpha=0.55,
    ))
    cb2 = fig.colorbar(im2, ax=ax2, fraction=0.044, pad=0.025)
    cb2.set_label(r"LUT$_{\mathrm{top40}}$ spread SD (kg m$^{-2}$)")
    cb2.ax.axhline(tau_sd, color="#009EE0", linewidth=2.0)
    cb2.ax.text(1.08, tau_sd, f"τ={tau_sd:.3f}", transform=cb2.ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=8, color="#006A99", fontweight="bold")
    ax2.set_title(
        f"B. LUT$_{{\\mathrm{{top40}}}}$ Spread & Abstention (cyan: SD > {tau_sd:.3f})\n"
        f"mean SD={rep_meta['pooled_mean_cwc_sd']:.3f} | abstained={100*rep_meta['pooled_abstained_frac']:.1f}% ({rep_meta['n_abstained_pixels']:,} px)",
        fontsize=10.2,
    )

    # Scale bar (2 km) in panel A
    sb_x0 = extent_km[0] + 0.6
    sb_y0 = extent_km[2] + 0.55
    ax1.plot([sb_x0, sb_x0 + 2.0], [sb_y0, sb_y0], color="black", lw=2.8)
    ax1.text(sb_x0 + 1.0, sb_y0 + 0.25, "2 km", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    ax2.legend(
        handles=[Patch(facecolor=(0.0, 0.62, 0.85, 0.55), edgecolor="#006A99", label=f"Abstained (SD > {tau_sd:.3f} kg m⁻²)")],
        loc="lower right", fontsize=8,
    )
    for ax in (ax1, ax2):
        ax.set_xlabel("Easting (km, UTM 39N / EPSG:32639)")
        ax.set_aspect("equal")
    ax1.set_ylabel("Northing (km, UTM 39N / EPSG:32639)")

    fig.suptitle(
        f"Khuzestan Sugarcane (490 Active Polygons) — Representative Peak-Canopy Date: {rep_meta['date']} "
        f"(Frozen LUT$_{{\\mathrm{{top40}}}}$, L1/L2 Unvalidated — No Field Truth)",
        fontsize=11.4, fontweight="bold", y=0.985,
    )
    fig.text(
        0.5, 0.012,
        "Scope: leaf-canopy CWC_green only (excludes stems/sheaths). Uncertainty is uncalibrated synthetic LUT dispersion, not field error bars. "
        f"PB {rep_meta['pb_str']}, SZA={rep_meta['sza_deg']:.1f}°, clear SCL={{4,5}} fraction={100*rep_meta['clear_frac_in_farms']:.1f}%.",
        ha="center", fontsize=8.2, color=PALETTE["muted"],
    )
    fig.subplots_adjust(left=0.06, right=0.95, bottom=0.09, top=0.87, wspace=0.14)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def make_fig_b_time_series(
    out_path: Path,
    regional_df: pd.DataFrame,
    farm_date_df: pd.DataFrame,
    farm_summary_df: pd.DataFrame,
    tau_sd: float,
    period_abstain_thr: float,
) -> dict:
    _configure_style()
    prim = regional_df[regional_df["is_primary_date"]].copy().sort_values("date")
    prim["dt"] = pd.to_datetime(prim["date"])
    dups = regional_df[~regional_df["is_primary_date"]].copy()
    dups["dt"] = pd.to_datetime(dups["date"])

    # Pick 3 representative individual farms deterministically (high coverage, p10/p50/p90 of temporal-mean CWC_green)
    cov_ok = farm_summary_df[farm_summary_df["date_coverage_frac"] >= 0.90].sort_values("mean_cwc_green")
    if len(cov_ok) < 3:
        cov_ok = farm_summary_df.sort_values("mean_cwc_green")
    idxs = [int(0.10 * (len(cov_ok) - 1)), int(0.50 * (len(cov_ok) - 1)), int(0.90 * (len(cov_ok) - 1))]
    selected_farms = cov_ok.iloc[idxs].copy()
    farm_labels = ["p10 farm", "p50 farm", "p90 farm"]
    farm_colors = [PALETTE["green"], PALETTE["purple"], PALETTE["vermilion"]]

    fig, (ax, ax_abs) = plt.subplots(
        2, 1, figsize=(13.6, 7.6), sharex=True, gridspec_kw={"height_ratios": [3.2, 1.05]},
    )

    dts = prim["dt"].to_numpy()
    reg_mean = prim["farm_mean_cwc_green"].to_numpy(float)
    reg_p25 = prim["farm_p25_cwc_green"].to_numpy(float)
    reg_p75 = prim["farm_p75_cwc_green"].to_numpy(float)
    reg_sd = prim["farm_mean_cwc_sd"].to_numpy(float)
    pooled_mean = prim["pooled_mean_cwc_green"].to_numpy(float)
    abs_frac = prim["pooled_abstained_frac_cwc_q90"].to_numpy(float)

    # Shade abstention periods where abstained-pixel fraction >= period_abstain_thr
    in_abs = abs_frac >= period_abstain_thr
    shaded_any = False
    for i, flag in enumerate(in_abs):
        if flag:
            left = dts[i] - np.timedelta64(2, "D")
            right = dts[i] + np.timedelta64(2, "D")
            lbl = f"Abstention period (≥{100*period_abstain_thr:.0f}% px SD > {tau_sd:.3f})" if not shaded_any else None
            ax.axvspan(left, right, color="#F4A261", alpha=0.19, lw=0, label=lbl, zorder=0)
            ax_abs.axvspan(left, right, color="#F4A261", alpha=0.19, lw=0, zorder=0)
            shaded_any = True

    # Abstention band on SAME axis: regional mean ± regional mean LUT_top40 spread
    ax.fill_between(
        dts, np.maximum(0.0, reg_mean - reg_sd), reg_mean + reg_sd,
        color=PALETTE["orange"], alpha=0.18, lw=0,
        label=r"Abstention/spread band: farm mean $\pm$ mean LUT$_{\mathrm{top40}}$ SD", zorder=1,
    )
    # IQR across farms
    ax.fill_between(
        dts, reg_p25, reg_p75,
        color=PALETTE["blue"], alpha=0.22, lw=0,
        label="Across-farm IQR (p25–p75, n ≤ 490)", zorder=2,
    )

    # 3 individual farm polygons
    prim_dirs = set(prim["scene_dir"].tolist())
    for (_, frow), flbl, fcol in zip(selected_farms.iterrows(), farm_labels, farm_colors):
        sub = farm_date_df[(farm_date_df["farm_idx"] == frow["farm_idx"]) & (farm_date_df["scene_dir"].isin(prim_dirs))].sort_values("date")
        sub_dt = pd.to_datetime(sub["date"])
        ax.plot(
            sub_dt, sub["mean_cwc_green"], color=fcol, lw=1.05, alpha=0.78,
            label=f"{flbl}: {frow['Farm']} (blk {frow['block']}, cov {100*frow['date_coverage_frac']:.0f}%)",
            zorder=3,
        )

    # Pooled-pixel mean & Regional farm-mean curve
    ax.plot(dts, pooled_mean, color="#2C3E50", lw=1.1, ls=":", alpha=0.85, label="Pooled-pixel mean (all valid px)", zorder=4)
    ax.plot(dts, reg_mean, color=PALETTE["blue"], lw=2.1, marker="o", ms=3.2, label="Regional farm mean (96 primary dates)", zorder=5)

    # Mark flagged >5% cloud date & duplicate PB 03.00 sibling
    c5 = prim[prim["exceeds_5pct_cloud"]]
    if len(c5):
        ax.scatter(
            pd.to_datetime(c5["date"]), c5["farm_mean_cwc_green"],
            marker="^", s=72, facecolor="white", edgecolor="#B22222", lw=1.7, zorder=6,
            label="Flagged: 2020-07-14 (cloud 6.1% > 5%)",
        )
    if len(dups):
        ax.scatter(
            dups["dt"], dups["farm_mean_cwc_green"],
            marker="D", s=60, facecolor="white", edgecolor="#444444", lw=1.5, zorder=6,
            label="Duplicate sibling: 2021-12-26 PB 03.00",
        )

    ax.set_ylabel(r"CWC$_{\mathrm{green}}$ (kg m$^{-2}$)")
    ax.set_ylim(bottom=0.0)
    ax.set_title(
        "Full Individual-Date Khuzestan Time Series — 96 Unique Dates (No Monthly Averaging, 490 Active Farms)",
        fontsize=11.0, fontweight="bold", pad=8,
    )
    ax.legend(loc="upper left", ncol=2, fontsize=7.9)
    _fmt_date_axis(ax)

    # Lower aligned panel: abstained pixel fraction & farm count
    ax_abs.bar(dts, 100.0 * abs_frac, width=3.5, color=PALETTE["vermilion"], alpha=0.72, label=f"Abstained px (SD > {tau_sd:.3f})")
    ax_abs.axhline(100.0 * period_abstain_thr, color="#A83200", ls="--", lw=1.1, label=f"Period flag ({100*period_abstain_thr:.0f}%)")
    ax_abs.set_ylabel("Abstained px (%)")
    ax_abs.set_ylim(0, max(25.0, float(np.nanmax(100.0 * abs_frac)) * 1.18))
    ax_abs.legend(loc="upper left", fontsize=7.8)
    _fmt_date_axis(ax_abs)

    ax_n = ax_abs.twinx()
    ax_n.spines["top"].set_visible(False)
    ax_n.plot(dts, prim["n_farms_valid"], color=PALETTE["blue"], lw=1.0, alpha=0.65, ls="-")
    ax_n.set_ylabel("Valid farms (n)", color=PALETTE["blue"], fontsize=8.8)
    ax_n.set_ylim(0, 520)
    ax_n.tick_params(axis="y", labelcolor=PALETTE["blue"])
    ax_abs.set_xlabel("Acquisition date (2020–2021, Sentinel-2A/2B L2A, T39RTQ)")

    fig.text(
        0.5, 0.01,
        "No accuracy claims (L1/L2 unvalidated). Frozen Exp 17 LUT_top40 (S2A v5 SRF). SCL={4,5} applied at runtime; winter valid-px dips reflect SCL 7 (Unclassified). "
        "Shaded abstention band = uncalibrated LUT spread.",
        ha="center", fontsize=8.1, color=PALETTE["muted"],
    )
    fig.subplots_adjust(left=0.065, right=0.935, bottom=0.085, top=0.935, hspace=0.14)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return {
        "selected_farms": selected_farms[["farm_idx", "Farm", "block", "mean_cwc_green", "date_coverage_frac"]].to_dict(orient="records"),
        "n_abstention_period_dates": int(np.sum(in_abs)),
        "period_abstain_thr": float(period_abstain_thr),
    }


def make_fig_c_12band_series(
    out_path: Path,
    regional_df: pd.DataFrame,
) -> None:
    _configure_style()
    prim = regional_df[regional_df["is_primary_date"]].copy().sort_values("date")
    dts = pd.to_datetime(prim["date"]).to_numpy()
    n_min = int(prim["n_pixels_valid"].min())
    n_med = int(prim["n_pixels_valid"].median())
    n_max = int(prim["n_pixels_valid"].max())

    fig, axes = plt.subplots(3, 4, figsize=(15.5, 9.6), sharex=True)
    for ax, band in zip(axes.ravel(), BANDS_12):
        if band not in BANDS:
            ax.set_facecolor("#F5F5F5")
            for sp in ax.spines.values():
                sp.set_visible(True)
                sp.set_linestyle("--")
                sp.set_color("#AAAAAA")
            ax.text(
                0.5, 0.5,
                f"{BAND_LABELS[band]}\n\nNot present in s2_output/\n(excluded from 10-band frozen LUT)",
                ha="center", va="center", transform=ax.transAxes,
                fontsize=8.6, color="#555555", fontweight="medium",
            )
            ax.set_yticks([])
            ax.set_title(BAND_LABELS[band], fontsize=9.8, color="#666666")
            continue

        rmean = prim[f"real_mean_{band}"].to_numpy(float)
        rp25 = prim[f"real_p25_{band}"].to_numpy(float)
        rp75 = prim[f"real_p75_{band}"].to_numpy(float)
        nom = prim[f"nom_{band}"].to_numpy(float)
        bias = float(np.mean(rmean - nom))

        ax.fill_between(dts, rp25, rp75, color=PALETTE["blue"], alpha=0.20, lw=0, label="Real IQR (p25–p75)")
        ax.plot(dts, nom, color=PALETTE["synth"], lw=1.45, alpha=0.72, ls="--", label="Nominal PROSAIL-D")
        ax.plot(dts, rmean, color=PALETTE["ink"], lw=1.85, label="Real mean (96 dates)")

        c5 = prim[prim["exceeds_5pct_cloud"]]
        if len(c5):
            ax.scatter(pd.to_datetime(c5["date"]), c5[f"real_mean_{band}"], marker="^", s=26,
                       facecolor="white", edgecolor="#B22222", lw=1.0, zorder=5)

        ax.set_title(f"{BAND_LABELS[band]}  |  mean Δ={bias:+.3f}", fontsize=9.4, fontweight="bold")
        ax.grid(alpha=0.22, lw=0.55)
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
        ymax = max(float(np.nanmax(rp75)), float(np.nanmax(nom))) * 1.12
        ymin = max(0.0, min(float(np.nanmin(rp25)), float(np.nanmin(nom))) - 0.015)
        ax.set_ylim(ymin, ymax)
        ax.text(
            0.02, 0.94, f"n={n_med//1000}k px\n({n_min//1000}k–{n_max//1000}k)",
            transform=ax.transAxes, va="top", ha="left", fontsize=7.1, color=PALETTE["muted"],
            bbox={"boxstyle": "round,pad=0.18", "facecolor": "white", "edgecolor": "#E0E0E0", "alpha": 0.85},
        )

    for ax in axes[:, 0]:
        ax.set_ylabel("BOA / SDR reflectance")
    for ax in axes[2, :]:
        ax.set_xlabel("Date (YY-MM, all 96 dates)")

    handles, labels = axes[0, 1].get_legend_handles_labels()
    fig.legend(
        handles + [plt.Line2D([], [], marker="^", ls="", markerfacecolor="white", markeredgecolor="#B22222", label="2020-07-14 (cloud 6.1% > 5%)")],
        labels + ["2020-07-14 (cloud 6.1% > 5%)"],
        loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.945), fontsize=8.8,
    )
    fig.suptitle(
        "Real Khuzestan Sentinel-2 L2A vs. Nominal PROSAIL-D Reflectance (B1–B12 excl. B10; No Monthly Bins)",
        fontsize=12.0, fontweight="bold", y=0.985,
    )
    fig.text(
        0.5, 0.01,
        "Nominal PROSAIL-D: LAI=3.0, Cw=0.015 cm, Cab=40 µg cm⁻², Cbrown=0, psoil=0.5, rsoil=1.0, evaluated at each scene's MTL.json SZA (tto=0, psi=0) with S2A/S2B v5 SRF. "
        "L1/L2 domain comparison only.",
        ha="center", fontsize=8.1, color=PALETTE["muted"],
    )
    fig.subplots_adjust(left=0.05, right=0.985, bottom=0.065, top=0.885, wspace=0.20, hspace=0.30)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def make_fig_d_domain_gap(
    out_path: Path,
    regional_df: pd.DataFrame,
) -> None:
    _configure_style()
    prim = regional_df[regional_df["is_primary_date"]].copy().sort_values("date")
    dups = regional_df[~regional_df["is_primary_date"]].copy()
    dts = pd.to_datetime(prim["date"]).to_numpy()
    focus = [("B4", "B4 (665 nm, Red)", PALETTE["vermilion"]),
             ("B8A", "B8A (865 nm, NIR narrow)", PALETTE["green"]),
             ("B11", "B11 (1610 nm, SWIR1)", PALETTE["blue"])]

    fig = plt.figure(figsize=(13.2, 7.6))
    gs = fig.add_gridspec(3, 2, width_ratios=[4.2, 1.15], hspace=0.24, wspace=0.14)
    axes_ts = [fig.add_subplot(gs[i, 0]) for i in range(3)]
    axes_bx = [fig.add_subplot(gs[i, 1], sharey=axes_ts[i]) for i in range(3)]

    for i, (band, label, col) in enumerate(focus):
        ax = axes_ts[i]
        ab = axes_bx[i]
        dr_mean = prim[f"gap_mean_{band}"].to_numpy(float)
        dr_p25 = prim[f"real_p25_{band}"].to_numpy(float) - prim[f"nom_{band}"].to_numpy(float)
        dr_p75 = prim[f"real_p75_{band}"].to_numpy(float) - prim[f"nom_{band}"].to_numpy(float)

        ax.axhline(0.0, color="#333333", lw=1.0, ls="--", zorder=1)
        ax.fill_between(dts, dr_p25, dr_p75, color=col, alpha=0.18, lw=0, label="Real IQR − nominal")
        ax.plot(dts, dr_mean, color=col, lw=1.9, marker="o", ms=3.0, label="Mean(real − nominal)")

        c5 = prim[prim["exceeds_5pct_cloud"]]
        if len(c5):
            ax.scatter(pd.to_datetime(c5["date"]), c5[f"gap_mean_{band}"], marker="^", s=55,
                       facecolor="white", edgecolor="#111111", lw=1.3, zorder=5, label="2020-07-14 (cloud >5%)")
        if len(dups):
            ax.scatter(pd.to_datetime(dups["date"]), dups[f"gap_mean_{band}"], marker="D", s=46,
                       facecolor="white", edgecolor="#444444", lw=1.3, zorder=5, label="2021-12-26 PB 03.00")

        frac_pos = 100.0 * float(np.mean(dr_mean > 0.0))
        ax.set_ylabel(f"Δ{band} (R)")
        ax.set_title(
            f"{label}: mean Δ={np.mean(dr_mean):+.4f}, median={np.median(dr_mean):+.4f}, "
            f"range [{np.min(dr_mean):+.3f}, {np.max(dr_mean):+.3f}], {frac_pos:.0f}% dates > 0",
            fontsize=9.6, fontweight="bold", loc="left",
        )
        _fmt_date_axis(ax)
        if i == 0:
            ax.legend(loc="upper right", ncol=2, fontsize=7.6)
        if i < 2:
            ax.tick_params(axis="x", labelbottom=False)
        else:
            ax.set_xlabel("Acquisition date (2020–2021, 96 primary dates, no monthly binning)")

        # Right-hand distribution strip (date-level mean offsets)
        ab.axhline(0.0, color="#333333", lw=1.0, ls="--", zorder=1)
        bp = ab.boxplot([dr_mean], tick_labels=[band], widths=0.52, patch_artist=True,
                        medianprops={"color": "white", "lw": 1.6})
        bp["boxes"][0].set_facecolor(col)
        bp["boxes"][0].set_alpha(0.75)
        ab.grid(axis="y", alpha=0.22, lw=0.55)
        ab.tick_params(axis="y", labelleft=False)
        if i == 0:
            ab.set_title("96-date\nΔR spread", fontsize=9.0, fontweight="bold")

    fig.suptitle(
        "Domain-Gap Summary — Real Sentinel-2 L2A Minus Nominal PROSAIL-D (B4, B8A, B11)",
        fontsize=11.8, fontweight="bold", y=0.975,
    )
    fig.text(
        0.5, 0.012,
        "Positive ΔR = real regional mean brighter than nominal PROSAIL-D (LAI=3, Cbrown=0, psoil=0.5, rsoil=1.0 at scene SZA). "
        "Highlights persistent visible/SWIR brightness and NIR depression domain gap (L1/L2 diagnostic; no local truth).",
        ha="center", fontsize=8.1, color=PALETTE["muted"],
    )
    fig.subplots_adjust(left=0.068, right=0.975, bottom=0.085, top=0.91)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
