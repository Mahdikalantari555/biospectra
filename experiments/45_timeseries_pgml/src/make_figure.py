#!/usr/bin/env python3
"""Persian figure for Exp45 from saved summaries + synthetic series."""
import json
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/45_timeseries_pgml"
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False
FA = str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-")
def num(v, d=3): return f"{v:.{d}f}".translate(FA)

s1 = json.load(open(EXP / "outputs/summary_seed20270101.json"))
s2 = json.load(open(EXP / "outputs/summary_seed777.json"))
arms = [("single", "تک‌تاریخی\nمنجمد"), ("smoother", "هموارساز زمانی\nوزن‌دار با عدم‌قطعیت"),
        ("phase_prior", "prior مشروط\nبه فاز"), ("global_prior", "انقباض سراسری\n(کنترل)"),
        ("context", "زمینه\nچندتاریخی")]
fig, axes = plt.subplots(1, 3, figsize=(16, 5.6),
                         gridspec_kw={"width_ratios": [1.25, 1, 1.3]})
# A: RMSE both seeds
x = np.arange(len(arms))
for i, (s, lab) in enumerate([(s1, "بذر اصلی"), (s2, "بذر دوم")]):
    vals = [s["synthetic"][a]["cwc_rmse_test"] for a, _ in arms]
    bars = axes[2].bar(x + (i - 0.5) * 0.38, vals, 0.38, label=lab,
                       color=["#6c757d", "#146c43"][i])
    for b, v in zip(bars, vals):
        axes[2].text(b.get_x() + b.get_width() / 2, v + 0.003, num(v),
                     ha="center", fontsize=9, fontweight="bold")
axes[2].set_xticks(x); axes[2].set_xticklabels([a[1] for a in arms], fontsize=9)
axes[2].set_ylabel("خطای آب کانوپی (کیلوگرم بر مترمربع)", fontsize=10)
axes[2].set_title("الف) خطای سنتتیک مسیر فنولوژی، دو بذر", fontsize=12, loc="right")
axes[2].legend(fontsize=9); axes[2].set_ylim(0, 0.17); axes[2].grid(axis="y", alpha=0.3)
# B: real jitter + step retained
labels = ["تک‌تاریخی", "هموارساز", "prior فازی", "زمینه"]
keys = ["single", "smoother", "phase_prior", "context"]
jit = [s1["real"]["jitter_median_per10d"][k] for k in keys]
bars = axes[1].bar(np.arange(4), jit, 0.55, color="#0d6efd")
for b, v in zip(bars, jit):
    axes[1].text(b.get_x() + b.get_width() / 2, v + 0.002, num(v),
                 ha="center", fontsize=10, fontweight="bold")
axes[1].set_xticks(np.arange(4)); axes[1].set_xticklabels(labels, fontsize=10)
axes[1].set_ylabel("پرش میانه ده‌روزه (کیلوگرم بر مترمربع)", fontsize=10)
axes[1].set_title("ب) پرش‌پذیری واقعی ۹۶ تاریخ (کمتر بهتر)", fontsize=12, loc="right")
axes[1].grid(axis="y", alpha=0.3)
# C: example trajectory
d = np.load(EXP / "outputs/synthetic_series.npz")
truth, single, sm = d["truth"], d["single"], d["smoother"]
gain = np.sqrt(np.mean((single-truth)**2,axis=1)) - np.sqrt(np.mean((sm-truth)**2,axis=1))
f = int(np.argsort(gain)[len(gain)//2])  # median-gain farm, representative
t = np.arange(truth.shape[1])
axes[0].plot(t, truth[f], color="#212529", lw=2, label="حقیقت سنتتیک")
axes[0].plot(t, single[f], color="#b02a37", lw=1, alpha=0.7, label="تک‌تاریخی")
axes[0].plot(t, sm[f], color="#146c43", lw=2, label="هموارساز زمانی")
axes[0].set_xlabel("شماره تاریخ (۹۶ تاریخ واقعی ۲۰۲۰ تا ۲۰۲۱)", fontsize=10)
axes[0].set_ylabel("آب کانوپی (کیلوگرم بر مترمربع)", fontsize=10)
axes[0].set_title("ج) نمونه مسیر یک مزرعه سنتتیک", fontsize=12, loc="right")
axes[0].legend(fontsize=9); axes[0].grid(alpha=0.3)
fig.tight_layout()
out = EXP / "figures/fig1-fa-timeseries-pgml.png"
fig.savefig(out, dpi=160); print(out)
