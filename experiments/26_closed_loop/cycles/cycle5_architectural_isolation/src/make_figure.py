#!/usr/bin/env python3
"""Persian figure for cycle 5 from outputs/arm_metrics.csv (seed means)."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import pandas as pd

HOME = Path.home()
CYC = HOME / ("workspace/RS/Thesis/biospectra/experiments/26_closed_loop/"
              "cycles/cycle5_architectural_isolation")
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False


def num(v, d=4):
    return f"{v:.{d}f}".translate(
        str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))


df = pd.read_csv(CYC / "outputs/arm_metrics.csv")
g = df.groupby("arm").mean(numeric_only=True)
order = ["constraint_only", "w0.02_full", "w0.15_full_ref",
         "w0.15_selective", "frozen_latnet_spec", "frozen_latnet_cond"]
labels = ["فقط قید", "وزن ۰٫۰۲\nکامل", "وزن ۰٫۱۵\nکامل",
          "وزن ۰٫۱۵\nانتخابی", "منجمد+پنهان\nفقط طیف", "منجمد+پنهان\nمشروط"]
colors = ["#8a8d93", "#5b8db8", "#2e6f9e", "#b02a37", "#146c43", "#0b5136"]
fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))
ax = axes[1]
vals = [g.loc[a, "recon_rmse"] for a in order]
bars = ax.bar(labels, vals, 0.62, color=colors)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, v + 0.0006, num(v),
            ha="center", fontsize=10.5, fontweight="bold")
ax.axhline(0.01, color="#333", lw=1.2, ls=":")
ax.text(5.4, 0.0105, "هدف ۰٫۰۱", ha="right", fontsize=11)
ax.set_ylabel("خطای بازسازی طیف آزمون")
ax.set_title("بازسازی (میانگین ۲ بذر)", loc="right", fontsize=13)
ax.grid(axis="y", alpha=.25)
ax.tick_params(axis="x", labelsize=9.5)
ax = axes[0]
base = g.loc["constraint_only"]
metrics = [("cwc_rmse", "CWC", "#146c43"), ("ccc_rmse", "CCC", "#1d6fb8"),
           ("par_Cab_rmse", "Cab", "#b02a37"), ("par_LAI_rmse", "LAI", "#7a5c00")]
x = range(len(order)); w = 0.19
for i, (col, lab, c) in enumerate(metrics):
    rel = [100 * (g.loc[a, col] / base[col] - 1) for a in order]
    ax.bar([xx + (i - 1.5) * w for xx in x], rel, w, color=c, label=lab)
ax.axhline(0, color="#333", lw=1.2)
ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=9.5)
ax.set_ylabel("تغییر خطا نسبت به فقط‌قید (٪)")
ax.set_title("خطای هدف و پارامتر نسبت به فقط‌قید", loc="right", fontsize=13)
ax.grid(axis="y", alpha=.25); ax.legend(fontsize=10, ncol=4)
fig.suptitle("چرخه ۵: ایزولاسیون معماری — رمزگذار منجمد و شبکه پنهان جدا",
             x=0.99, ha="right", fontsize=14.5, fontweight="bold")
fig.tight_layout()
out = CYC / "figures/fig_cycle5_architectural_isolation_fa.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print(out)
print(g.loc[order, ["recon_rmse", "cwc_rmse", "ccc_rmse", "par_Cab_rmse",
                    "par_Cw_rmse", "par_LAI_rmse"]].round(4).to_string())
