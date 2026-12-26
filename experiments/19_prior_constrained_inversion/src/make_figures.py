#!/usr/bin/env python3
"""Persian figures for Experiment 19, built with code from the outputs."""
import json
from pathlib import Path

import arabic_reshaper
import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from bidi.algorithm import get_display

REPO = Path.home() / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/19_prior_constrained_inversion"
OUT, FIG = EXP / "outputs", EXP / "figures"
FIG.mkdir(exist_ok=True)
FONTS = Path.home() / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False


def fa(s):
    # Vazirmatn + matplotlib raqm shaping handles RTL; reshaping again
    # would double-shape and reverse the text (checked visually).
    return str(s)


def num(x, dec=2):
    return f"{x:.{dec}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))


# ---- Fig 1: synthetic R2, prior vs broad, three truth worlds
d = pd.read_csv(OUT / "synthetic_metrics.csv")
fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), sharey=True)
truth_labels = {"truth_prior": "حقیقت داخل prior", "truth_broad": "حقیقت پهن",
                "truth_shifted": "prior جابه‌جا (اشتباه)"}
for ax, tgt, unit in zip(axes, ["CWC_green", "CCC"],
                         ["آب کانوپی CWC", "کلروفیل کانوپی CCC"]):
    sub = d[(d.target == tgt) & (d.method == "LUT_top40")]
    x = np.arange(3)
    for i, (arm, lab, col) in enumerate([
            ("A_broad", "LUT بازه پهن قبلی", "#8a8d93"),
            ("B_prior", "LUT با prior نیشکر", "#146c43")]):
        vals = [sub[(sub.truth == t) & (sub.arm == arm)].r2.iloc[0]
                for t in truth_labels]
        bars = ax.bar(x + (i - 0.5) * 0.38, vals, 0.38, label=fa(lab), color=col)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.02, num(v),
                    ha="center", fontsize=11, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([fa(v) for v in truth_labels.values()], fontsize=11)
    ax.set_title(fa(unit), loc="right", fontsize=13)
    ax.set_ylim(0, 1.08); ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=10, loc="lower left")
axes[0].set_ylabel(fa("R² در شبیه‌سازی"))
fig.suptitle(fa("اثر priorهای مستند نیشکر بر بازیابی آب و کلروفیل کانوپی (شبیه‌سازی)"),
             x=0.99, ha="right", fontsize=14, fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "fig1-fa-synthetic-prior-vs-broad.png", dpi=200)
plt.close(fig)

# ---- Fig 2: real seasonal regional means, both arms + SL2P
reg = pd.read_csv(OUT / "real_regional.csv", parse_dates=["date"])
fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)
for ax, cols, ylab in [
        (axes[0], [("cwc_A", "LUT پهن قبلی", "#8a8d93", "--"),
                   ("cwc_B", "LUT با prior نیشکر", "#146c43", "-"),
                   ("cwc_sl2p", "SL2P (مدل مستقل، نه حقیقت زمینی)", "#b02a37", ":")],
         "آب کانوپی CWC (kg/m²)"),
        (axes[1], [("ccc_A", "LUT پهن قبلی", "#8a8d93", "--"),
                   ("ccc_B", "LUT با prior نیشکر", "#7b2d8b", "-"),
                   ("ccc_sl2p", "SL2P", "#b02a37", ":")],
         "کلروفیل کانوپی CCC (g/m²)")]:
    for col, lab, color, ls in cols:
        ax.plot(reg.date, reg[col], label=fa(lab), color=color, ls=ls, lw=2)
    ax.set_ylabel(fa(ylab)); ax.grid(alpha=.25); ax.legend(fontsize=10)
    dust = reg[reg.date == "2020-09-02"]
    if len(dust):
        ax.axvline(dust.date.iloc[0], color="#e07a1f", alpha=.6)
axes[0].annotate(fa("روز غبار ۲۰۲۰-۰۹-۰۲"),
                 xy=(pd.Timestamp("2020-09-02"), reg.cwc_B.max()),
                 fontsize=10, color="#e07a1f", ha="right")
axes[1].set_xlabel(fa("تاریخ تصویر سنتینل-۲"))
fig.suptitle(fa("اجرای واقعی امیرکبیر ۲۰۲۰–۲۰۲۱: میانگین منطقه‌ای ۴۹۰ مزرعه، با و بدون prior"),
             x=0.99, ha="right", fontsize=14, fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "fig2-fa-real-seasonal-prior.png", dpi=200)
plt.close(fig)

# ---- Fig 3: prior distributions vs broad ranges (normalized)
pri = pd.read_csv(OUT / "prior_summary.csv")
broad = {"N": (1, 2.5), "Cab": (10, 80), "Car": (3, 20), "Cbrown": (0, 0.5),
         "Cw": (0.005, 0.03), "Cm": (0.002, 0.02), "LAI": (0.2, 6),
         "lidfa": (30, 70), "hspot": (0.01, 0.5), "psoil": (0, 1),
         "rsoil": (0.5, 1.5)}
params = list(broad)
fig, ax = plt.subplots(figsize=(13, 6))
y = np.arange(len(params))
for i, p in enumerate(params):
    lo, hi = broad[p]
    row = pri[pri.param == p].iloc[0]
    ax.barh(i, 1.0, height=0.55, color="#d7dbe0")
    a = (row.p05 - lo) / (hi - lo); b = (row.p95 - lo) / (hi - lo)
    ax.barh(i, b - a, left=a, height=0.55, color="#146c43")
    m = (row.p50 - lo) / (hi - lo)
    ax.plot([m, m], [i - 0.32, i + 0.32], color="black", lw=2)
    ax.text(1.02, i, f"{num(row.p05, 3)} – {num(row.p95, 3)}",
            va="center", fontsize=10)
ax.set_yticks(y); ax.set_yticklabels(params, fontsize=12)
ax.invert_yaxis(); ax.set_xlim(0, 1.35)
ax.set_xlabel(fa("جای بازه prior (سبز، صدک ۵ تا ۹۵) در بازه پهن قبلی (خاکستری)"))
ax.set_title(fa("priorهای مستند نیشکر در برابر بازه‌های پهن قبلی"),
             loc="center", fontsize=14, fontweight="bold")
ax.grid(axis="x", alpha=.25)
fig.tight_layout()
fig.savefig(FIG / "fig3-fa-prior-ranges.png", dpi=200)
plt.close(fig)
print("figures written:", sorted(p.name for p in FIG.glob("*.png")))
