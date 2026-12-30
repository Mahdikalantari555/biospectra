#!/usr/bin/env python3
"""Persian figure for cycle 2 from outputs/*.csv."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import pandas as pd

HOME = Path.home()
CYC = HOME / ("workspace/RS/Thesis/biospectra/experiments/26_closed_loop/"
              "cycles/cycle2_pure_surrogate_latent")
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False


def num(v, d=4):
    return f"{v:.{d}f}".translate(
        str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))


oracle = pd.read_csv(CYC / "outputs/oracle_recon.csv")
arms = pd.read_csv(CYC / "outputs/pure_surrogate_arms.csv")
fig, axes = plt.subplots(1, 2, figsize=(13, 5.4),
                         gridspec_kw=dict(width_ratios=[1.6, 1]))
series = [("true_canopy", "true_shadow_haze", "#146c43", "o-",
           "کانوپی واقعی + سایه/غبار واقعی"),
          ("surrogate_canopy", "true_shadow_haze", "#1d6fb8", "s-",
           "کانوپی جانشین + سایه/غبار واقعی"),
          ("surrogate_canopy", "mean_shadow_haze", "#b02a37", "^--",
           "کانوپی جانشین + سایه/غبار میانگین")]
for canopy, sh, col, style, lab in series:
    d = oracle[(oracle.canopy == canopy) & (oracle.shadow_haze == sh)]
    axes[1].plot(d.k_per_endmember, d.rmse_vs_obs, style, color=col,
                 lw=2.4, label=lab)
    for _, r in (d.iterrows() if canopy != "true_canopy" else []):
        axes[1].annotate(num(r.rmse_vs_obs), (r.k_per_endmember,
                         r.rmse_vs_obs), textcoords="offset points",
                         xytext=(0, 8), ha="center", fontsize=9, color=col)
axes[1].axhline(0.01, color="#333", lw=1.2, ls=":")
axes[1].text(5, 0.0104, "هدف ۰٫۰۱", ha="right", fontsize=11)
axes[1].set_xlabel("مؤلفه PCA برای هر طیف پایانی (خاک، بقایا، ساقه)")
axes[1].set_ylabel("خطای بازسازی طیف مشاهده‌شده")
axes[1].grid(alpha=.25); axes[1].legend(fontsize=10)
axes[1].set_title("بازسازی اوراکل برحسب بعد پنهان", loc="right", fontsize=13)

labels = ["جانشین خالص\n۱۲۸×۲، ۳۵ دور", "جانشین خالص\n۲۵۶×۲، ۸۰ دور"]
bars = axes[0].bar(labels, arms.test_rmse, 0.55,
                   color=["#8a8d93", "#146c43"])
for b, v in zip(bars, arms.test_rmse):
    axes[0].text(b.get_x() + b.get_width() / 2, v + 0.0004, num(v),
                 ha="center", fontsize=12, fontweight="bold")
axes[0].axhline(0.01, color="#333", lw=1.2, ls=":")
axes[0].text(0.02, 0.0104, "هدف ۰٫۰۱", ha="left", fontsize=11)
axes[0].set_ylim(0, 0.0115)
axes[0].set_ylabel("خطای طیفی آزمون")
axes[0].grid(axis="y", alpha=.25)
axes[0].set_title("جانشین کانوپی خالص PROSAIL", loc="right", fontsize=13)
fig.suptitle("چرخه ۲: رمزگشای تجزیه‌شده به زیر ۰٫۰۱ می‌رسد؟",
             x=0.99, ha="right", fontsize=15, fontweight="bold")
fig.tight_layout()
out = CYC / "figures/fig_cycle2_pure_oracle_fa.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print(out)
