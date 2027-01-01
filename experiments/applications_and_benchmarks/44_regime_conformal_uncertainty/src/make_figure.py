#!/usr/bin/env python3
"""Persian figure for Exp44 from saved outputs (no hand-entered values)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments" \
             "/applications_and_benchmarks/44_regime_conformal_uncertainty"
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in fonts.glob("*.ttf"):
    fm.fontManager.addfont(str(f))
plt.rcParams["font.family"] = "Vazirmatn"

LABELS = {
    "clean": "پاک", "extreme_dust": "غبار شدید",
    "thin_cloud": "ابر نازک", "cloud_shadow": "سایه ابر",
    "wet_soil_physical": "خاک خیس فیزیکی",
    "senescence_brown": "پیری/قهوه‌ای‌شدن",
    "geometry_extreme": "هندسه حدی", "srf_shift": "جابه‌جایی SRF",
    "band_dropout_b11": "حذف B11", "band_dropout_b5": "حذف B5",
    "noise_spikes": "جهش نویز",
    "prior_baseline": "prior پایه",
    "prior_permute_lai_cab": "شکست LAI–Cab",
    "prior_permute_all": "شکست همه prior",
    "prior_soil_stage_shift": "جابه‌جایی خاک/مرحله",
}
cov = pd.read_csv(EXP / "outputs/coverage_by_group.csv")
cov = cov.set_index("group").loc[list(LABELS)]
sub = pd.read_csv(EXP / "outputs/subscores.csv").set_index("group")

fig, axes = plt.subplots(1, 2, figsize=(15, 7),
                         gridspec_kw=dict(width_ratios=[1.35, 1]))
y = np.arange(len(cov))
axes[0].barh(y - 0.2, cov.cov_old * 100, height=0.4,
             color="#8a8d93", label="لایه فعلی")
axes[0].barh(y + 0.2, cov.cov_new * 100, height=0.4,
             color="#1b7f5a", label="همدیس رژیم‌مشروط")
axes[0].axvline(90, color="#c0392b", ls="--", lw=1.5,
                label="هدف ۹۰٪")
axes[0].axvline(87, color="#c0392b", ls=":", lw=1.2)
for i, (o, n) in enumerate(zip(cov.cov_old, cov.cov_new)):
    axes[0].text(o * 100 + 0.4, i - 0.2, f"{o*100:.1f}", va="center",
                 fontsize=8, color="#555555")
    axes[0].text(n * 100 + 0.4, i + 0.2, f"{n*100:.1f}", va="center",
                 fontsize=8, fontweight="bold")
axes[0].set_yticks(y)
axes[0].set_yticklabels([LABELS[g] for g in cov.index], fontsize=10)
axes[0].invert_yaxis()
axes[0].set_xlim(70, 104)
axes[0].set_xlabel("پوشش بازه ۹۰٪ روی تست سنتتیک (٪)", fontsize=11)
axes[0].set_title("پوشش هر سناریوی تنش: فعلی در برابر رژیم‌مشروط",
                  loc="right", fontsize=13, fontweight="bold")
axes[0].legend(fontsize=10, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
axes[0].grid(axis="x", alpha=0.25)

groups = ["clean", "extreme_dust", "band_dropout_b11",
          "wet_soil_physical", "senescence_brown", "prior_baseline",
          "prior_permute_lai_cab", "prior_permute_all"]
x = np.arange(len(groups))
axes[1].bar(x - 0.2, sub.loc[groups, "aleatoric_med"], width=0.4,
            color="#d98e2b", label="آلئاتوریک (خرابی طیف)")
axes[1].bar(x + 0.2, sub.loc[groups, "epistemic_med"], width=0.4,
            color="#3a6ea5", label="معرفتی (ناآشنایی مدل)")
for i, g in enumerate(groups):
    axes[1].text(i - 0.2, sub.loc[g, "aleatoric_med"] + 0.06,
                 f"{sub.loc[g,'aleatoric_med']:.2f}", ha="center",
                 fontsize=8)
    axes[1].text(i + 0.2, sub.loc[g, "epistemic_med"] + 0.06,
                 f"{sub.loc[g,'epistemic_med']:.2f}", ha="center",
                 fontsize=8)
axes[1].set_xticks(x)
axes[1].set_xticklabels([LABELS[g] for g in groups], fontsize=9,
                        rotation=30, ha="right")
axes[1].set_ylabel("میانه زیرامتیاز (بدون واحد)", fontsize=11)
axes[1].set_title("زیرامتیازهای آلئاتوریک و معرفتی به تفکیک تنش",
                  loc="right", fontsize=13, fontweight="bold")
axes[1].legend(fontsize=10)
axes[1].grid(axis="y", alpha=0.25)

fig.suptitle("کالیبراسیون همدیس رژیم‌مشروط عدم‌قطعیت PGML منجمد "
             "(سنتتیک؛ بدون ادعای دقت زمینی)",
             fontsize=15, fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.95])
out = EXP / "figures/fig1-fa-regime-conformal.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print(out)
