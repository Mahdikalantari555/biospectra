#!/usr/bin/env python3
"""Persian figure for cycle 6 from outputs/arm_metrics.csv (seed means)."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import pandas as pd

HOME = Path.home()
CYC = HOME / ("workspace/RS/Thesis/biospectra/experiments/26_closed_loop/"
              "cycles/cycle6_uncertainty_layer")
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False


def num(v, d=3):
    return f"{v:.{d}f}".translate(
        str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))


df = pd.read_csv(CYC / "outputs/arm_metrics.csv")
g = df.groupby(["arm", "condition", "target"]).mean(numeric_only=True)
fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

# right: Spearman by feature set, clean vs stress, CWC/CCC
ax = axes[1]
arms = [("spectrum_only", "فقط طیف", "#2e6f9e"),
        ("recon_latent", "بازسازی+پنهان", "#b02a37"),
        ("combined", "ترکیبی", "#7a5c00")]
groups = [("test_clean", "cwc", "CWC پاک"), ("test_clean", "ccc", "CCC پاک"),
          ("test_stress", "cwc", "CWC تنش"), ("test_stress", "ccc", "CCC تنش")]
x = range(len(groups)); w = 0.26
for i, (arm, lab, c) in enumerate(arms):
    vals = [g.loc[(arm, cond, t), "spearman"] for cond, t, _ in groups]
    bars = ax.bar([xx + (i - 1) * w for xx in x], vals, w, color=c, label=lab)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.012, num(v, 2),
                ha="center", fontsize=9, fontweight="bold")
ax.set_xticks(list(x)); ax.set_xticklabels([q[2] for q in groups], fontsize=10.5)
ax.set_ylim(0, 0.82)
ax.set_ylabel("همبستگی رتبه‌ای اسپیرمن با قدر مطلق خطا")
ax.set_title("قدرت پیش‌بینی خطا برحسب مجموعه ویژگی", loc="right", fontsize=13)
ax.grid(axis="y", alpha=.25); ax.legend(fontsize=10)

# left: flag-level actual RMSE, recon arm vs spectrum arm, CWC clean/stress
ax = axes[0]
levels = ["flag_good_rmse", "flag_caution_rmse", "flag_uncertain_rmse"]
series = [("spectrum_only", "test_clean", "فقط طیف، پاک", "#2e6f9e", "-o"),
          ("spectrum_only", "test_stress", "فقط طیف، تنش", "#2e6f9e", "--s"),
          ("recon_latent", "test_clean", "بازسازی+پنهان، پاک", "#b02a37", "-o"),
          ("recon_latent", "test_stress", "بازسازی+پنهان، تنش", "#b02a37", "--s")]
for si, (arm, cond, lab, c, style) in enumerate(series):
    vals = [g.loc[(arm, cond, "cwc"), lv] for lv in levels]
    ax.plot(range(3), vals, style, color=c, lw=2, ms=7, label=lab)
    for xx, v in enumerate(vals):
        ax.text(xx, v + [0.008, -0.016, 0.008, 0.008][si], num(v), ha="center", fontsize=9,
                fontweight="bold", color=c)
ax.set_xticks(range(3))
ax.set_xticklabels(["خوب", "احتیاط", "نامطمئن"], fontsize=11)
ax.set_ylabel("RMSE واقعی CWC در هر سطح فلگ")
ax.set_title("جدایی RMSE بین سطح‌های فلگ (CWC، بدون حذف پیکسل)",
             loc="right", fontsize=13)
ax.grid(alpha=.25); ax.legend(fontsize=9.5)
ax.set_ylim(0, 0.28)

fig.suptitle("چرخه ۶: لایه عدم‌قطعیت روی معماری منجمد — بازسازی در برابر فقط طیف",
             x=0.99, ha="right", fontsize=14.5, fontweight="bold")
fig.tight_layout()
out = CYC / "figures/fig_cycle6_uncertainty_layer_fa.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print(out)
print(g[["spearman", "coverage90", "flag_ratio"]].round(4).to_string())
