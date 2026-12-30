#!/usr/bin/env python3
"""Persian figure for cycle 7 from outputs CSVs (seed means)."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import pandas as pd

HOME = Path.home()
CYC = HOME / ("workspace/RS/Thesis/biospectra/experiments/26_closed_loop/"
              "cycles/cycle7_real_domain_shift")
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False


def num(v, d=3):
    return f"{v:.{d}f}".translate(
        str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))


dist = pd.read_csv(CYC / "outputs/domain_shift.csv") \
    .groupby("condition").mean(numeric_only=True)
adapt = pd.read_csv(CYC / "outputs/adaptation.csv") \
    .groupby("arm").mean(numeric_only=True)

fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

# right: recon RMSE + haze latent by condition (dust absorbed by haze)
ax = axes[1]
conds = [("synth_clean", "سنتتیک پاک"), ("synth_stress", "سنتتیک تنش"),
         ("real_nondust", "واقعی عادی"), ("real_dust", "واقعی روز غبار"),
         ("real_bare", "واقعی لخت"), ("real_dense", "واقعی متراکم")]
x = range(len(conds)); w = 0.38
for i, (col, lab, c, scale) in enumerate([
        ("recon_rmse_mean", "خطای بازسازی طیفی", "#2e6f9e", 1.0),
        ("haze_mean", "پنهان غبار (×۰٫۲)", "#b02a37", 0.2)]):
    vals = [dist.loc[k, col] * scale for k, _ in conds]
    bars = ax.bar([xx + (i - 0.5) * w for xx in x], vals, w, color=c, label=lab)
    for b, (k, _) in zip(bars, conds):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.0003,
                num(dist.loc[k, col], 4), ha="center", fontsize=8.5,
                fontweight="bold", color=c)
ax.set_xticks(list(x)); ax.set_xticklabels([q[1] for q in conds], fontsize=10)
ax.set_ylim(0, 0.0115)
ax.set_ylabel("مقدار (بازتاب)")
ax.set_title("باقی‌مانده روز غبار را نمی‌گیرد؛ پنهان غبار می‌گیرد",
             loc="right", fontsize=13)
ax.grid(axis="y", alpha=.25); ax.legend(fontsize=10)

# left: adaptation guards by arm (dust jump worsens, bare anchor improves)
ax = axes[0]
arms = [("no_adapt", "بدون انطباق"), ("adapt_uniform", "یکنواخت"),
        ("adapt_heuristic", "ابتکاری"), ("adapt_recon_flag", "فلگ بازسازی"),
        ("adapt_spec_flag", "فلگ طیف")]
x = range(len(arms)); w = 0.38
for i, (col, lab, c) in enumerate([
        ("real_dust_jump", "پرش CWC روز غبار", "#b02a37"),
        ("real_bare_cwc", "CWC خاک لخت (لنگر)", "#2e6f9e")]):
    vals = [adapt.loc[k, col] for k, _ in arms]
    bars = ax.bar([xx + (i - 0.5) * w for xx in x], vals, w, color=c, label=lab)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0004, num(v, 4),
                ha="center", fontsize=8.5, fontweight="bold", color=c)
ax.set_xticks(list(x)); ax.set_xticklabels([q[1] for q in arms], fontsize=10)
ax.set_ylim(0, 0.0165)
ax.set_ylabel("CWC (کیلوگرم بر متر مربع)")
ax.set_title("انطباق واقعی وزن‌دار: نگهبان‌های واقعی برحسب بازو",
             loc="right", fontsize=13)
ax.grid(axis="y", alpha=.25); ax.legend(fontsize=10)

fig.tight_layout()
out = CYC / "figures/fig_cycle7_real_domain_shift_fa.png"
fig.savefig(out, dpi=160, bbox_inches="tight")
print(out)
