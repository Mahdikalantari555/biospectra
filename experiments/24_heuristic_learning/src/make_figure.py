#!/usr/bin/env python3
"""Persian figure: heuristic prototype vs LUT/MLP, clean vs stress (synthetic)."""
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
HOME = Path.home()
EXP = HOME/"workspace/RS/Thesis/biospectra/experiments/24_heuristic_learning"
FONTS = HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf","Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS/f))
plt.rcParams["font.family"]="Vazirmatn"; plt.rcParams["axes.unicode_minus"]=False
df = pd.read_csv(EXP/"outputs/prototype_results.csv")
labels = {"heuristic_v1_index_ridge":"قاعده‌ای v1\nشاخص + رگرسیون",
          "heuristic_v2_gated_ridge":"قاعده‌ای v2\nدروازه NDVI",
          "heuristic_v3_gated_ridge_clipped":"قاعده‌ای v3\nدروازه + برش ویژگی",
          "mlp_128_64":"MLP",
          "lut_top40_shape":"LUT فعلی\n۴۰ همسایه"}
order = list(labels)
fig, axes = plt.subplots(1,2,figsize=(15,6.5), sharey=True)
for ax, block, title, col in [(axes[1],"clean","سنتتیک پاک","#146c43"),
                              (axes[0],"stress","طیف خراب‌شده (تنش: غبار، نویز، خطای کالیبراسیون)","#b02a37")]:
    d = df[(df.block==block)&(df.target=="CWC")].set_index("model").loc[order]
    bars = ax.bar(range(len(order)), d.rmse, 0.62, color=col)
    for bar, v in zip(bars, d.rmse):
        ax.text(bar.get_x()+bar.get_width()/2, v+0.008, f"{v:.3f}", ha="center",
                fontsize=12, fontweight="bold")
    ax.set_xticks(range(len(order))); ax.set_xticklabels([labels[o] for o in order], fontsize=11)
    ax.set_title(title, loc="right", fontsize=14, fontweight="bold")
    ax.grid(axis="y", alpha=.25); ax.set_ylim(0,0.34)
axes[1].set_ylabel("خطای CWC در شبیه‌سازی RMSE (kg/m²)", fontsize=12)
fig.suptitle("نمونه اولیه یادگیری قاعده‌ای در برابر LUT و MLP — فقط سنتتیک، نه دقت مزرعه",
             fontsize=16, fontweight="bold", x=0.98, ha="right")
fig.tight_layout(rect=[0,0,1,0.92])
out = EXP/"figures"; out.mkdir(exist_ok=True)
fig.savefig(out/"fig1-fa-heuristic-vs-lut-mlp.png", dpi=160)
print(out/"fig1-fa-heuristic-vs-lut-mlp.png")
