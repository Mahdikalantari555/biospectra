#!/usr/bin/env python3
"""Persian figure for cycle 8 from outputs/identifiability.csv."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import pandas as pd

HOME = Path.home()
CYC = HOME / ("workspace/RS/Thesis/biospectra/experiments/26_closed_loop/"
              "cycles/cycle8_identifiability")
fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(fonts / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False
FA = str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-")


def num(v, d=2):
    return f"{v:.{d}f}".translate(FA)


df = pd.read_csv(CYC / "outputs/identifiability.csv").set_index("variable")
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
COLORS = ["#3b4cc0", "#2e8b57", "#b02a37", "#e07b39", "#c9a227",
          "#7a9e43", "#4c956c", "#2c6e49", "#8e44ad", "#5b2c6f"]

fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

# right: band-sensitivity shares, stacked, annotated where >=10%
ax = axes[1]
vars_ = [("Cw", "آب برگ Cw"), ("Cab", "کلروفیل Cab"), ("LAI", "شاخص سطح برگ LAI"),
         ("Cm", "ماده خشک Cm"), ("haze", "پنهان غبار")]
for i, (v, _) in enumerate(vars_):
    left = 0.0
    for b, c in zip(BANDS, COLORS):
        w = df.loc[v, f"share_{b}"] / sum(df.loc[v, f"share_{x}"] for x in BANDS)
        ax.barh(i, w, left=left, color=c, height=0.62)
        if w >= 0.10:
            ax.text(left + w / 2, i, f"{b}\n{num(w*100,0)}٪", ha="center",
                    va="center", fontsize=8, color="white", fontweight="bold")
        left += w
ax.set_yticks(range(len(vars_)))
ax.set_yticklabels([q[1] for q in vars_], fontsize=11)
ax.set_xlim(0, 1); ax.set_xlabel("سهم باند از حساسیت طیفی (میانه آزمون)")
ax.set_title("هر پارامتر از کدام باند خوانده می‌شود؟", loc="right", fontsize=13)
ax.grid(axis="x", alpha=.25)

# left: posterior SD in prior-SD units (1 = prior, unreadable)
ax = axes[0]
order = ["Cab", "Cw", "LAI", "Cbrown", "Cm", "N", "Car", "lidfa",
         "hspot", "psoil", "rsoil", "haze", "soil_pc1", "trash_pc1"]
labels = {"haze": "پنهان غبار", "soil_pc1": "خاک PC1", "trash_pc1": "بقایا PC1"}
vals = [df.loc[v, "post_sd_recon_median"] for v in order]
cols = ["#2e6f9e" if v in ("Cab", "Cw", "LAI") else
        "#b02a37" if v in ("haze", "soil_pc1", "trash_pc1") else "#9aa5b1"
        for v in order]
bars = ax.barh(range(len(order)), vals, color=cols, height=0.62)
for i, v in enumerate(vals):
    ax.text(v + 0.015, i, num(v), va="center", fontsize=9, fontweight="bold")
ax.axvline(1.0, color="#b02a37", ls="--", lw=1.2)
ax.text(0.99, len(order) - 0.4, "سطح prior (ناخوانا)", ha="right",
        fontsize=9, color="#b02a37")
ax.set_yticks(range(len(order)))
ax.set_yticklabels([labels.get(v, v) for v in order], fontsize=10)
ax.invert_yaxis(); ax.set_xlim(0, 1.18)
ax.set_xlabel("انحراف معیار پسین (واحد: انحراف معیار prior)")
ax.set_title("شناسایی‌پذیری: چه چیزی واقعاً از ۱۰ باند خوانده می‌شود؟",
             loc="right", fontsize=13)
ax.grid(axis="x", alpha=.25)

fig.tight_layout()
out = CYC / "figures/fig_cycle8_identifiability_fa.png"
fig.savefig(out, dpi=160, bbox_inches="tight")
print(out)
