import json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
for f in Path.home().glob("workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts/*"):
    font_manager.fontManager.addfont(str(f))
plt.rcParams["font.family"] = "Vazirmatn"
fa = lambda s: s
BASE = Path(__file__).resolve().parents[1]
df = pd.read_csv(BASE/"outputs/farm_phase_index.csv", parse_dates=["dt"])
summ = json.loads((BASE/"outputs/summary.json").read_text())
COLORS = {"rest":"#b8a88a","rising":"#7fb069","peak":"#1b7a43","decline":"#d1495b"}
FA = {"rest":"استراحت","rising":"رشد آغازین","peak":"اوج پوشش","decline":"افت/برداشت"}

# fig1 archetype rule diagram
fig, ax = plt.subplots(figsize=(10,4.2))
x = np.linspace(0,12,300)
y = 0.12 + 0.75/(1+np.exp(-(x-4.2)*1.6)) - 0.72/(1+np.exp(-(x-9.6)*2.2))
ax.plot(x,y,color="#1b7a43",lw=3)
for a,b,st in [(0,2.6,"rest"),(2.6,5.6,"rising"),(5.6,8.8,"peak"),(8.8,12,"decline")]:
    ax.axvspan(a,b,color=COLORS[st],alpha=.18)
    ax.text((a+b)/2,0.93,fa(FA[st]),ha="center",fontsize=12,weight="bold")
ax.set_ylim(0,1.05); ax.set_xlabel(fa("زمان در چرخه رشد")); ax.set_ylabel(fa("سطح پوشش نرمال‌شده"))
ax.set_title(fa("الگوی کلی فاز رشد: پایین و ثابت، صعودی، بالا و ثابت، سقوط مستقیم"))
fig.tight_layout(); fig.savefig(BASE/"figures/fig1-fa-rule-archetype.png",dpi=160); plt.close(fig)

# fig2 example farms + crops states
farms = [0, 10, 100]
fig, axes = plt.subplots(3,1,figsize=(11,7),sharex=True)
for ax,f in zip(axes,farms):
    g = df[(df.farm==f)&(df.dt>="2019-01-01")]
    ax.plot(g.dt,g.gpi,color="#1b7a43",lw=1.6,label=fa("شاخص فاز"))
    ax.plot(g.dt,g.cover,color="#999999",lw=1,label=fa("پوشش ترکیبی"))
    for st,c in COLORS.items():
        gg=g[g.state_v3==st]; ax.scatter(gg.dt,gg.gpi,s=7,color=c,label=fa(FA[st]))
    ax.set_ylabel(fa(f"مزرعه {f}")); ax.set_ylim(-0.05,1.08); ax.grid(alpha=.25)
axes[0].legend(ncol=6,fontsize=8,loc="upper center",bbox_to_anchor=(.5,1.35))
fig.suptitle(fa("شاخص فاز رشد روی سه مزرعه نیشکر، ۲۰۱۹ تا ۲۰۲۶"))
fig.tight_layout(); fig.savefig(BASE/"figures/fig2-fa-example-farms.png",dpi=160); plt.close(fig)

# fig3 agreement + crop calendar
crops = pd.read_csv(BASE/"outputs/crop_candidate_states.csv")
fig, axes = plt.subplots(1,2,figsize=(12,4.6),gridspec_kw={"width_ratios":[1,1.5]})
ag = summ["agreement_exp38"]
vals=[ag["v1"]*100,ag["v2"]*100,ag["v3"]*100]
axes[0].bar([fa("فقط NDVI"),fa("+آب و NDWI"),fa("+دما و کف مطلق")],vals,color=["#999999","#7fb069","#1b7a43"])
for i,v in enumerate(vals): axes[0].text(i,v+1,f"{v:.1f}٪",ha="center")
axes[0].set_ylim(0,88); axes[0].set_ylabel(fa("توافق با فازهای آزمایش ۳۸ (٪)"))
axes[0].set_title(fa("توافق نسخه‌ها؛ مرجع خودش NDVIمحور است"))
names={0:"خاک لخت",1:"نیشکرمانند",3:"دوکشته نامزد",4:"برنج‌مانند",5:"غلات زمستانه",6:"محصول تابستانه"}
sel=[5,4,3,1,6,0]
for yi,ci in enumerate(sel):
    r=crops[crops.cluster==ci].iloc[0]
    for mm in range(1,13):
        axes[1].add_patch(plt.Rectangle((mm-0.5,yi-0.4),1,0.8,color=COLORS[r[f"m{mm}"]],alpha=.85))
axes[1].set_yticks(range(len(sel))); axes[1].set_yticklabels([fa(names[i]) for i in sel])
axes[1].set_xticks(range(1,13)); axes[1].set_xlabel(fa("ماه میلادی"))
axes[1].set_title(fa("همان قاعده روی نامزدهای محصول اطراف"))
fig.tight_layout(); fig.savefig(BASE/"figures/fig3-fa-agreement-crops.png",dpi=160); plt.close(fig)
print("figures done")
