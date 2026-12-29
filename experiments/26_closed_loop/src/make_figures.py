#!/usr/bin/env python3
import json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
FONTS = Path.home()/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    font_manager.fontManager.addfont(str(FONTS/f))
plt.rcParams["font.family"] = "Vazirmatn"
EXP = Path(__file__).parent.parent
syn = pd.read_csv(EXP/"outputs/synthetic_metrics.csv")
summ = json.load(open(EXP/"outputs/summary.json"))
fa = {"constraint_only": "فقط قید فیزیکی\n(بدون بازسازی)", "closed_synth": "حلقه‌بسته\nسنتتیک",
      "closed_real": "حلقه‌بسته\n+ واقعی بدون برچسب", "closed_noprior": "حلقه‌بسته\nبدون prior"}
order = list(fa)
test = syn[syn.condition == "test"].set_index("model").loc[order]
stress = syn[syn.condition != "test"].groupby("model").mean(numeric_only=True).loc[order]
fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
x = np.arange(len(order)); w = .38
for ax, col, title, unit in [(axes[1], "cwc_rmse", "خطای آب کانوپی CWC", "kg/m²"),
                             (axes[0], "ccc_rmse", "خطای کلروفیل کانوپی CCC", "g/m²")]:
    b1 = ax.bar(x-w/2, test[col], w, color="#1b7a4d", label="سنتتیک پاک")
    b2 = ax.bar(x+w/2, stress[col], w, color="#c0392b", alpha=.75, label="تنش طیفی")
    for b in list(b1)+list(b2):
        ax.annotate(f"{b.get_height():.3f}", (b.get_x()+b.get_width()/2, b.get_height()),
                    ha="center", va="bottom", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels([fa[o] for o in order], fontsize=9)
    ax.set_title(title); ax.set_ylabel(f"RMSE ({unit})"); ax.legend(); ax.grid(axis="y", alpha=.3)
fig.suptitle("حلقه‌بسته فیزیک‌محور: بازسازی طیف و داده واقعی بدون برچسب چه اثری دارند؟ (کمتر = بهتر)",
             fontsize=13, fontweight="bold")
fig.tight_layout(); fig.savefig(EXP/"figures/fig1-fa-closed-loop-ablation.png", dpi=200)
# timing figure
labels = ["جانشین\nPROSAIL", "فقط قید", "حلقه‌بسته\nسنتتیک", "حلقه‌بسته\n+ واقعی"]
vals = [summ["surrogate"]["train_s"]/60] + [summ["timing"][a]["train_s"]/60
        for a in ["constraint_only", "closed_synth", "closed_real"]]
fig, ax = plt.subplots(figsize=(9, 4.8))
bars = ax.bar(labels, vals, color=["#7f8c8d", "#2980b9", "#1b7a4d", "#e67e22"])
for b, v in zip(bars, vals):
    ax.annotate(f"{v:.1f} دقیقه", (b.get_x()+b.get_width()/2, v), ha="center", va="bottom")
ax.set_ylabel("زمان آموزش روی CPU (دقیقه)")
ax.set_title("امکان‌سنجی CPU: زمان آموزش اندازه‌گیری‌شده روی همین ماشین", fontweight="bold")
ax.grid(axis="y", alpha=.3); fig.tight_layout()
fig.savefig(EXP/"figures/fig2-fa-cpu-timing.png", dpi=200)
print("figures done")
