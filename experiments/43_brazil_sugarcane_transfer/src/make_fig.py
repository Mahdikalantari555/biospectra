#!/usr/bin/env python3
"""Regenerate Exp43 Persian figure from saved matchup CSVs (no retraining)."""
import json
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/43_brazil_sugarcane_transfer"
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for fn in ["Vazirmatn-Regular.ttf", "Vazirmatn-Bold.ttf"]:
    if (fonts / fn).exists():
        font_manager.fontManager.addfont(str(fonts / fn))
plt.rcParams["font.family"] = "Vazirmatn"

d = pd.read_csv(EXP / "outputs/matchups_landsat.csv", dtype={"date": str})
d = d[d.cwc_leaf_kg_m2.notna()]
summ = json.load(open(EXP / "outputs/summary.json"))
fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
ax = axes[0]
ax.errorbar(d.cwc_leaf_kg_m2, d.cwc_pred, yerr=1.645 * d.rmse_hat, fmt="o", ms=6,
            ecolor="gray", capsize=3, color="#1b7f5a")
ax.plot([0, 3.2], [0, 3.2], "k--", lw=1); ax.set_xlim(0, 3.2); ax.set_ylim(0, 3.2)
for _, r in d.iterrows():
    if r.cwc_leaf_kg_m2 <= 3.2:
        ax.annotate(f"{r.field}\n{r.date[2:4]}-{r.date[4:6]}",
                    (r.cwc_leaf_kg_m2, r.cwc_pred), fontsize=7,
                    xytext=(3, 3), textcoords="offset points")
ax.annotate("F1 15-09: زمینی ۷٫۲۱ (پرت)", (1.9, 0.85), fontsize=8, ha="center")
mm = summ["landsat_all"]
ax.set_xlabel("آب برگ زمینی ساخته‌شده (kg/m²)"); ax.set_ylabel("برآورد لندست (kg/m²)")
ax.set_title(f"آزمون انتقال نیشکر برزیل\nn={mm['n']}  RMSE={mm['rmse']:.3f}  "
             f"سوگیری={mm['bias']:+.3f}  اسپیرمن={mm['spearman']:.2f}")
ax = axes[1]; d2 = d.sort_values("date")
ax.plot(pd.to_datetime(d2.date), d2.cwc_leaf_kg_m2, "o-", label="زمینی (برگ)")
ax.plot(pd.to_datetime(d2.date), d2.cwc_pred, "s-", label="برآورد لندست")
ax.plot(pd.to_datetime(d2.date), d2.cwc_plant_kg_m2, "^--", label="آب کل گیاه (با ساقه)")
ax.set_ylabel("kg/m²"); ax.set_title("سری زمانی نمونه‌های زمینی")
ax.legend(fontsize=8); ax.tick_params(axis="x", rotation=30)
ax = axes[2]
ax.scatter(d.lst_c, d.cwc_pred, c="#c0392b", label="برآورد CWC")
ax.scatter(d.lst_c, d.cwc_leaf_kg_m2, c="#1b7f5a", marker="s", label="زمینی CWC")
ax.set_xlabel("دمای سطح لندست (°C)"); ax.set_ylabel("CWC (kg/m²)")
ax.set_title("دمای سطح در برابر آب کانوپی"); ax.legend(fontsize=8); ax.set_ylim(-0.3, 3.2)
ax.annotate("زمینی ۷٫۲۱ (پرت)", (25.07, 3.0), fontsize=8, ha="center")
for a in axes:
    a.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(EXP / "figures/fig1-fa-brazil-transfer.png", dpi=200)
print("fig saved")
