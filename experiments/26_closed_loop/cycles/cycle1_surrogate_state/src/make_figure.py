#!/usr/bin/env python3
"""Persian figure for cycle 1: per-band surrogate RMSE vs endmember floor."""
import json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import numpy as np, pandas as pd

HOME = Path.home(); CYC = Path(__file__).parents[1]
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False
FA = str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-")
def num(v, d=3): return f"{v:.{d}f}".translate(FA)

tab = pd.read_csv(CYC / "outputs/surrogate_arms.csv").set_index("arm")
summ = json.load(open(CYC / "outputs/summary.json"))
bands = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
old = [tab.loc["old13_128_35", f"rmse_{b}"] for b in bands]
full = [tab.loc["full_128_35", f"rmse_{b}"] for b in bands]
floor = summ["endmember_floor"]["per_band_rmse"]

fig, axes = plt.subplots(1, 2, figsize=(13, 5.4),
                         gridspec_kw=dict(width_ratios=[1.9, 1]))
x = np.arange(len(bands)); w = 0.27
for vals, col, lab, off in [(old, "#8a8d93", "حالت ناقص قبلی", -w),
                            (full, "#146c43", "حالت کامل ثبت‌شده", 0),
                            (floor, "#b02a37", "کف ذاتی طیف خاک/بقایا", w)]:
    bars = axes[0].bar(x + off, vals, w, color=col, label=lab)
    for b, v in zip(bars, vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 0.0007, num(v),
                     ha="center", fontsize=8, rotation=90)
axes[0].axhline(0.01, color="#333", ls="--", lw=1.2)
axes[0].text(9.4, 0.0108, "هدف ۰٫۰۱", ha="right", fontsize=10)
axes[0].set_xticks(x); axes[0].set_xticklabels(bands)
axes[0].set_ylabel("خطای بازسازی طیف (RMSE)")
axes[0].set_ylim(0, 0.042); axes[0].grid(axis="y", alpha=.25)
axes[0].legend(fontsize=10)
axes[0].set_title("خطای جانشین به تفکیک باند", loc="right", fontsize=13)

arms = ["old13_128_35", "full_128_35", "full_256_80", "fullctx_256_80"]
labs = ["قبلی\n۱۳ ورودی", "کامل\n۲۱ ورودی", "کامل بزرگ‌تر\n۸۰ دور", "کامل+ماه/مرحله\n۸۰ دور"]
vals = [tab.loc[a, "test_rmse"] for a in arms]
cols = ["#8a8d93", "#146c43", "#e0a800", "#6f42c1"]
bars = axes[1].bar(labs, vals, 0.62, color=cols)
for b, v in zip(bars, vals):
    axes[1].text(b.get_x() + b.get_width() / 2, v + 0.0007, num(v, 4),
                 ha="center", fontsize=11, fontweight="bold")
axes[1].axhline(summ["endmember_floor"]["overall_rmse"], color="#b02a37",
                ls="--", lw=1.4)
axes[1].text(3.4, summ["endmember_floor"]["overall_rmse"] + 0.0008,
             "کف ذاتی ۰٫۰۲۰۹", ha="right", fontsize=10, color="#b02a37")
axes[1].axhline(0.01, color="#333", ls=":", lw=1.2)
axes[1].set_ylim(0, 0.032); axes[1].grid(axis="y", alpha=.25)
axes[1].set_title("خطای کلی آزمون", loc="right", fontsize=13)

fig.suptitle("چرخه ۱: حالت کامل کمک می‌کند، اما کف خطا از طیف خاک ثبت‌نشده است",
             x=0.99, ha="right", fontsize=15, fontweight="bold")
fig.tight_layout()
out = CYC / "figures/fig_cycle1_surrogate_floor_fa.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print(out)
