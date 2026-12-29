#!/usr/bin/env python3
"""Readable Persian calibration figure v2 (plain-language version of fig7).

Reads existing calibration outputs only; does not recompute anything.
  outputs/uncertainty_calibration.csv / .json
  ~/workspace/RS/Thesis/data/pixel-uncertainty-sample/summary.csv
Writes figures/fig7b-fa-uncertainty-calibration-simple.png
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
FONTS = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False

bins = pd.read_csv(EXP / "outputs/uncertainty_calibration.csv")
calib = json.load(open(EXP / "outputs/uncertainty_calibration.json"))
sample = pd.read_csv(HOME / "workspace/RS/Thesis/data/pixel-uncertainty-sample/summary.csv")

CLEAN, STRESS = "#146c43", "#b02a37"
fig, axes = plt.subplots(2, 2, figsize=(15, 11))

def bin_bars(ax, var, title, xlabel):
    b = bins[bins.variable == var]
    edges = sorted(set(b.lo))
    labels = []
    for lo in edges:
        hi = b[b.lo == lo].hi.iloc[0]
        labels.append(f"{lo:g}–{hi:g}" if hi < 1 else f">{lo:g}")
    x = np.arange(len(edges))
    for block, col, lab, off in [("clean", CLEAN, "سنتتیک پاک", -0.19),
                                 ("stress", STRESS, "طیف خراب‌شده (تنش)", 0.19)]:
        bb = b[b.block == block].sort_values("lo")
        vals = [bb[bb.lo == lo].rmse.iloc[0]
                if lo in set(bb.lo) and bb[bb.lo == lo].n.iloc[0] >= 500
                else np.nan for lo in edges]  # tiny bins are not evidence
        bars = ax.bar(x + off, vals, 0.38, color=col, label=lab)
        for bar, v in zip(bars, vals):
            if np.isfinite(v):
                ax.text(bar.get_x() + bar.get_width() / 2, v + 0.006,
                        f"{v:.3f}", ha="center", fontsize=10, fontweight="bold")
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=11)
    ax.set_xlabel(xlabel, fontsize=12)
    ax.set_ylabel("خطای واقعی در شبیه‌سازی RMSE (kg/m²)", fontsize=12)
    ax.set_title(title, loc="right", fontsize=14, fontweight="bold")
    ax.grid(axis="y", alpha=.25); ax.legend(fontsize=11)
    ax.set_ylim(0, 0.26)

# top-right (first in RTL reading): spread
bin_bars(axes[0, 1], "sd_cwc",
         "۱) هرچه جواب‌های سازگار با طیف پخش‌تر، خطا بیشتر",
         "پراکندگی ۴۰ سناریوی همسایه sd (kg/m²)")
# top-left: distance
bin_bars(axes[0, 0], "dist",
         "۲) طیف ناآشناتر، خطای بیشتر؛ ولی اثرش ضعیف‌تر است",
         "فاصله طیفی تا نزدیک‌ترین سناریو")

# bottom-right: flag classes
ax = axes[1, 1]
labels = ["خوب", "قابل‌استفاده\nبا احتیاط", "نامطمئن"]
x = np.arange(3)
for key, col, lab, off in [("clean", CLEAN, "سنتتیک پاک", -0.19),
                           ("stress", STRESS, "طیف خراب‌شده (تنش)", 0.19)]:
    vals = [c["rmse"] for c in calib[key]["classes"]]
    bars = ax.bar(x + off, vals, 0.38, color=col, label=lab)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.006, f"{v:.3f}",
                ha="center", fontsize=11, fontweight="bold")
for tier in calib["tiers"]:
    ax.axhline(tier, color="#666", ls="--", lw=1.2)
    ax.text(-0.48, tier + 0.004, f"مرز {tier:g}", fontsize=10, color="#444",
            ha="left")
ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=12)
ax.set_ylabel("خطای واقعی در شبیه‌سازی RMSE (kg/m²)", fontsize=12)
ax.set_title("۳) فلگ سه‌سطحی واقعاً کم‌خطا را از پرخطا جدا می‌کند",
             loc="right", fontsize=14, fontweight="bold")
ax.grid(axis="y", alpha=.25); ax.legend(fontsize=11); ax.set_ylim(0, 0.26)

# bottom-left: sample dates flag shares + interval width
ax = axes[1, 0]
order = sample.iloc[::-1]  # season start on top
y = np.arange(len(order))
left = np.zeros(len(order))
for col_name, col, lab in [("good", "#2e7d32", "خوب"),
                           ("caution", "#f9a825", "احتیاط"),
                           ("uncertain", "#c62828", "نامطمئن")]:
    vals = order[col_name].to_numpy() * 100
    ax.barh(y, vals, left=left, color=col, label=lab)
    for yi, (v, l) in enumerate(zip(vals, left)):
        if v >= 7:
            ax.text(l + v / 2, yi, f"{v:.0f}٪", ha="center", va="center",
                    fontsize=11, fontweight="bold", color="white")
    left += vals
ax.set_yticks(y)
ax.set_yticklabels([f"{r.label}\n{r.date}" for r in order.itertuples()],
                   fontsize=11)
for yi, r in enumerate(order.itertuples()):
    ax.text(101, yi, f"پهنای بازه: {r.interval_width_median:.2f}",
            va="center", fontsize=11)
ax.set_xlim(0, 128); ax.set_xlabel("سهم پیکسل‌ها (٪)", fontsize=12)
ax.set_title("۴) چهار تاریخ نمونه: هیچ پیکسلی حذف نشده، فقط فلگ خورده",
             loc="right", fontsize=14, fontweight="bold")
ax.grid(axis="x", alpha=.25); ax.legend(fontsize=11, loc="upper center", bbox_to_anchor=(0.42, -0.14), ncol=3, frameon=False)

fig.suptitle("عدم‌قطعیت مدل از کجا می‌آید و چقدر قابل اعتماد است؟",
             x=0.99, ha="right", fontsize=17, fontweight="bold")
fig.text(0.99, 0.015,
         "«همسایه» یعنی ۴۰ سناریوی شبیه‌سازی PROSAIL با طیف نزدیک به طیف پیکسل، نه پیکسل‌های اطراف روی زمین. "
         "پراکندگی یعنی جواب‌های سازگار با طیف چقدر پخش‌اند؛ فاصله یعنی طیف پیکسل چقدر برای مدل ناآشناست. "
         "«تنش» یعنی طیف سنتتیک را عمداً با نویز، خطای کالیبراسیون، غبار و کجی طیفی خراب کردیم تا ببینیم هشدار مدل کار می‌کند یا نه. "
         "پهنای بازه یعنی سقف منهای کف بازه ۹۰٪ آب کانوپی (kg/m²). ستون سبز خالی در پنل ۲ یعنی نمونه سنتتیک پاک در آن بازه فاصله کم بود و حذف شد. همه خطاها سنتتیک‌اند؛ ادعای دقت زمینی نیست.",
         ha="right", va="bottom", fontsize=11.5, wrap=True)
fig.tight_layout(rect=[0, 0.055, 1, 0.96])
out = EXP / "figures/fig7b-fa-uncertainty-calibration-simple.png"
fig.savefig(out, dpi=180, bbox_inches="tight")
print(out)
