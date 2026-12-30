#!/usr/bin/env python3
"""Persian figure for Exp42 from saved outputs."""
import json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/42_pgml_diagnostic_prior"
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False
FA = str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-")
def num(v, d=2):
    return f"{v:.{d}f}".translate(FA)

s = json.load(open(EXP / "outputs/summary.json"))
auc = pd.DataFrame(s["part_a"]["auc"]).set_index("pair")
arms = s["part_b"]["arms"]
base, perm = arms["baseline"], arms["permute_all"]

fig, axes = plt.subplots(1, 2, figsize=(14, 5.8))
# Panel A (right in RTL reading order visually second): AUC
pairs = [("real_dust vs real_nondust", "روز غبار\nدر برابر بقیه روزها"),
         ("cand_rice_like_aug vs farm_blocks_20200828",
          "نامزد برنج‌مانند\nدر برابر مزرعه"),
         ("cand_winter_cereal_apr vs farm_blocks_20200405",
          "نامزد غلات زمستانه\nدر برابر مزرعه"),
         ("synth_wet vs synth_dry", "خاک خیس سنتتیک\nدر برابر خشک")]
labels = [p[1] for p in pairs]
x = np.arange(len(pairs))
series = [("auc_haze", "پنهان غبار", "#b02a37"),
          ("auc_lat_rms", "حالت پنهان مزاحم", "#6f42c1"),
          ("auc_rhat", "خطای موردانتظار فلگ فعلی", "#146c43")]
for i, (col, lab, color) in enumerate(series):
    vals = [auc.loc[p[0], col] for p in pairs]
    bars = axes[1].bar(x + (i - 1) * 0.27, vals, 0.27, label=lab,
                       color=color)
    for b, v in zip(bars, vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 0.02, num(v),
                     ha="center", fontsize=10, fontweight="bold")
axes[1].axhline(0.5, color="#333", lw=1, ls="--")
axes[1].set_xticks(x); axes[1].set_xticklabels(labels, fontsize=10)
axes[1].set_ylim(0, 1.12); axes[1].grid(axis="y", alpha=.25)
axes[1].set_ylabel("توان تفکیک AUC")
axes[1].legend(fontsize=10, loc="center right", bbox_to_anchor=(0.98, 0.32))
axes[1].set_title("لایه تشخیصی کجا از فلگ فعلی جلو می‌زند؟",
                  loc="right", fontsize=13, fontweight="bold")

# Panel B: degradation when prior correlations broken
vars_ = [("CWC", "آب کانوپی CWC", "pgml"), ("CCC", "کلروفیل CCC", "pgml"),
         ("LAI", "شاخص سطح برگ LAI", "pgml"), ("Cw", "آب برگ Cw", "pgml"),
         ("Cab", "کلروفیل برگ Cab", "pgml"), ("Cm", "ماده خشک برگ Cm", "enc"),
         ("N", "ساختار برگ N", "enc"), ("lidfa", "زاویه برگ lidfa", "enc")]
names = [v[1] for v in vars_]
deg = [(perm[f"{v[0]}_{v[2]}_rmse"] / base[f"{v[0]}_{v[2]}_rmse"] - 1)
       * 100 for v in vars_]
skill = [(1 - base[f"{v[0]}_{v[2]}_rmse"]
          / base[f"{v[0]}_prior_only_rmse"]) * 100 for v in vars_]
y = np.arange(len(vars_))
bars = axes[0].barh(y, deg, 0.55, color="#146c43")
for b, v, sk in zip(bars, deg, skill):
    axes[0].text(v + 0.4, b.get_y() + b.get_height() / 2,
                 f"+{num(v,1)}٪  (مهارت نسبت به حدس prior: {num(sk,0)}٪)",
                 va="center", fontsize=10, fontweight="bold")
axes[0].set_yticks(y); axes[0].set_yticklabels(names, fontsize=11)
axes[0].invert_yaxis(); axes[0].grid(axis="x", alpha=.25)
axes[0].set_xlim(0, max(deg) * 1.75)
axes[0].set_xlabel("افزایش خطا پس از شکستن همبستگی‌های prior (٪)")
axes[0].set_title("مدل کجا از طیف می‌خواند و کجا از prior حدس می‌زند؟",
                  loc="right", fontsize=13, fontweight="bold")

fig.suptitle("لایه تشخیصی کنار PGML منجمد و آزمون شکستن prior",
             x=0.99, ha="right", fontsize=16, fontweight="bold")
fig.tight_layout()
fig.savefig(EXP / "figures/fig1-fa-diagnostic-prior.png", dpi=200,
            bbox_inches="tight")
print("saved", EXP / "figures/fig1-fa-diagnostic-prior.png")
