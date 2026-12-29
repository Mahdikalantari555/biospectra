#!/usr/bin/env python3
"""Persian figures for Exp22 from outputs/*.csv (built from data)."""
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/22_mlp_hybrid"
OUT, FIG = EXP / "outputs", EXP / "figures"
FONTS = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"; plt.rcParams["axes.unicode_minus"] = False

def num(x, d=3):
    return f"{x:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))

LABELS = {"lut_top40": "LUT\n(روش فعلی)", "mlp_old": "MLP قبلی", "extratrees": "ExtraTrees",
          "mlp_spectra_single": "MLP طیف\n(تنظیم‌شده)", "mlp_spectra_ens": "MLP طیف\nآنسامبل",
          "mlp_hybrid_single": "MLP هیبرید", "mlp_hybrid_ens": "هیبرید\nآنسامبل",
          "mlp_spectra_idx_ens": "طیف+شاخص\nآنسامبل"}
ORDER = list(LABELS)
COLORS = {"lut_top40": "#146c43", "mlp_old": "#8a8d93", "extratrees": "#b8a24a",
          "mlp_spectra_single": "#7fb3d5", "mlp_spectra_ens": "#5b8db8",
          "mlp_hybrid_single": "#e08a4c", "mlp_hybrid_ens": "#c25e1e", "mlp_spectra_idx_ens": "#2a9d8f"}

syn = pd.read_csv(OUT / "synthetic_metrics.csv")
clean = syn[syn.condition == "test"].set_index("model")
stress = syn[syn.condition != "test"].groupby("model").mean(numeric_only=True)

# fig1: synthetic RMSE clean vs stress, CWC + CCC
fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
for ax, target, unit in [(axes[1], "cwc", "kg/m²"), (axes[0], "ccc", "g/m²")]:
    x = np.arange(len(ORDER))
    for off, df, lab, alpha in [(-0.2, clean, "سنتتیک پاک", 1.0), (0.2, stress, "میانگین آزمون تنش", 0.55)]:
        vals = [df.loc[m, f"{target}_rmse"] for m in ORDER]
        bars = ax.bar(x + off, vals, 0.4, color=[COLORS[m] for m in ORDER],
                      alpha=alpha, label=lab, edgecolor="white")
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.004, num(v), ha="center", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels([LABELS[m] for m in ORDER], fontsize=9)
    ax.set_ylabel(f"خطای سنتتیک RMSE ({unit})"); ax.grid(axis="y", alpha=.25)
    ax.set_title("آب کانوپی CWC" if target == "cwc" else "کلروفیل کانوپی CCC",
                 loc="right", fontsize=13)
    ax.set_ylim(0, max(vals)*1.22); ax.legend(fontsize=10, loc="upper left")
fig.suptitle("مقایسه سنتتیک: MLP هیبرید در برابر LUT و مدل‌های قبلی (کمتر = بهتر)",
             x=0.99, ha="right", fontsize=15, fontweight="bold")
fig.tight_layout(); fig.savefig(FIG / "fig1-fa-synthetic-rmse.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# fig2: ablation on validation + interval coverage/width on test
abl = pd.read_csv(OUT / "feature_ablation_val.csv")
ABL_LABELS = {"spectra": "فقط طیف", "spectra_idx": "طیف + شاخص‌ها",
              "spectra_lutpred": "طیف+LUT",
              "spectra_idx_lutpred": "طیف+شاخص+LUT",
              "hybrid_full": "هیبرید کامل", "lut_only": "فقط ویژگی LUT",
              "lut_top40": "LUT تنها"}
fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
ax = axes[1]
x = np.arange(len(abl))
bars = ax.bar(x, abl.cwc_rmse, 0.62, color="#5b8db8")
for b, v in zip(bars, abl.cwc_rmse):
    ax.text(b.get_x() + b.get_width() / 2, v + 0.002, num(v), ha="center", fontsize=10, fontweight="bold")
ax.set_xticks(x); ax.set_xticklabels([ABL_LABELS[k] for k in abl.kind], fontsize=9, rotation=18, ha="left")
ax.set_ylabel("خطای اعتبارسنجی CWC RMSE (kg/m²)"); ax.grid(axis="y", alpha=.25)
ax.set_title("کدام ویژگی به MLP کمک می‌کند؟ (اعتبارسنجی)", loc="right", fontsize=13)
ax = axes[0]
models = ["lut_top40", "mlp_spectra_ens", "mlp_hybrid_ens"]
cov = [clean.loc[m, "cwc_cov90"] * 100 for m in models]
wid = [clean.loc[m, "cwc_width"] for m in models]
x = np.arange(len(models))
bars = ax.bar(x - 0.2, cov, 0.4, color="#146c43", label="پوشش بازه ۹۰٪ (٪)")
for b, v in zip(bars, cov):
    ax.text(b.get_x() + b.get_width() / 2, v + 1, num(v, 1), ha="center", fontsize=10, fontweight="bold")
ax.axhline(90, color="#888", ls="--", lw=1)
ax.set_ylim(0, 108); ax.set_ylabel("پوشش بازه (٪)"); ax.grid(axis="y", alpha=.25)
ax2 = ax.twinx()
bars2 = ax2.bar(x + 0.2, wid, 0.4, color="#c25e1e", alpha=.75, label="پهنای میانه بازه (kg/m²)")
for b, v in zip(bars2, wid):
    ax2.text(b.get_x() + b.get_width() / 2, v + 0.01, num(v, 2), ha="center", fontsize=10)
ax2.set_ylabel("پهنای میانه بازه CWC (kg/m²)")
ax.set_xticks(x); ax.set_xticklabels([LABELS[m] for m in models], fontsize=10)
ax.set_title("بازه عدم‌قطعیت: پوشش و پهنا (تست سنتتیک)", loc="right", fontsize=13)
h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
ax.legend(h1 + h2, l1 + l2, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
fig.suptitle("ابلیشن ویژگی‌ها و کیفیت بازه عدم‌قطعیت", x=0.99, ha="right",
             fontsize=15, fontweight="bold")
fig.tight_layout(); fig.savefig(FIG / "fig2-fa-ablation-interval.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# fig3: real seasonal regional CWC
reg = pd.read_csv(OUT / "real_regional_cwc.csv", parse_dates=["date"])
fig, ax = plt.subplots(figsize=(14, 5.8))
ax.plot(reg.date, reg.lut_top40, color="#146c43", lw=2.4, label="LUT (روش فعلی)")
ax.plot(reg.date, reg.mlp_hybrid_ens, color="#c25e1e", lw=2.4, label="MLP هیبرید آنسامبل")
ax.plot(reg.date, reg.mlp_spectra_ens, color="#5b8db8", lw=1.8, ls="--", label="MLP فقط طیف")
ax.plot(reg.date, reg.mlp_spectra_idx_ens, color="#2a9d8f", lw=2.0, label="MLP طیف+شاخص آنسامبل")
ax.plot(reg.date, reg.mlp_old, color="#8a8d93", lw=1.6, ls=":", label="MLP قبلی")
ax.plot(reg.date, reg.sl2p, color="#b02a37", lw=1.6, ls="-.", label="SL2P (نه حقیقت زمینی)")
ax.axvline(pd.Timestamp("2020-09-02"), color="#b02a37", alpha=.4, lw=1)
ax.annotate("روز غبار", xy=(pd.Timestamp("2020-09-02"), reg.cwc_max() if "cwc_max" in reg else 0.75),
            xytext=(8, 0), textcoords="offset points", fontsize=11)
ax.set_ylabel("میانگین منطقه‌ای آب کانوپی CWC (kg/m²)"); ax.grid(alpha=.25)
ax.legend(fontsize=10, ncol=3, loc="upper left")
ax.set_title("مسیر فصلی واقعی، ۴۹۰ مزرعه و ۹۶ تاریخ: هیبرید نزدیک LUT می‌ماند؟",
             loc="right", fontsize=14, fontweight="bold")
fig.tight_layout(); fig.savefig(FIG / "fig3-fa-real-seasonal.png", dpi=200, bbox_inches="tight")
plt.close(fig)
print("figures done")
