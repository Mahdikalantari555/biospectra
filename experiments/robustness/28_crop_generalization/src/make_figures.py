import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from pathlib import Path
import arabic_reshaper
from bidi.algorithm import get_display
def fa(s): return s
import matplotlib.font_manager as fm
for f in ["Vazirmatn.ttf","Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(Path.home()/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"/f))
plt.rcParams["font.family"]="Vazirmatn"
EXP=Path.home()/"workspace/RS/Thesis/biospectra/experiments/robustness/28_crop_generalization"
z=np.load(EXP/"outputs/cluster_map.npz"); labels=z["labels"]; farm=z["farm"]; prof=z["ndvi_profiles"]; dates=z["dates"]
names={0:"لخت/روشن",1:"شبیه نیشکر",2:"کم‌پوشش",3:"دوکشته نامزد",4:"برنج‌مانند غرقابی",5:"غلات زمستانه نامزد",6:"محصول تابستانه"}
colors=["#c9b458","#1b7a43","#9db38a","#7a4fa3","#2471a3","#d4a017","#58a05c"]
fig,ax=plt.subplots(1,2,figsize=(13,6),gridspec_kw={"width_ratios":[1,1.15]})
m=np.ma.masked_where(labels<0,labels)
ax[0].imshow(m,cmap=ListedColormap(colors),vmin=0,vmax=6,interpolation="nearest")
ax[0].imshow(np.ma.masked_where(~farm,farm),cmap=ListedColormap(["#333333"]),alpha=0.55,interpolation="nearest")
ax[0].set_xticks([]);ax[0].set_yticks([]);ax[0].set_title(fa("کلاس‌های فنولوژی نامزد بیرون مزارع نیشکر (خاکستری: مزارع)"))
months=[1,2,3,4,6,7,8,10,12]
for k in range(7): ax[1].plot(months,prof[k],marker="o",color=colors[k],label=fa(f"{k} {names[k]}"))
ax[1].set_xlabel(fa("ماه"));ax[1].set_ylabel("NDVI");ax[1].grid(alpha=.3);ax[1].legend(fontsize=8,ncol=2)
ax[1].set_title(fa("مسیر فصلی NDVI هر کلاس نامزد (برچسب محصول قطعی نیست)"))
fig.tight_layout();fig.savefig(EXP/"figures/fig1-fa-candidate-map-profiles.png",dpi=160);plt.close(fig)
r=pd.read_csv(EXP/"outputs/retrieval_by_candidate.csv")
sel=r[r.date.isin([20200405,20200828])]
fig,axes=plt.subplots(1,2,figsize=(13,5.5),sharey=True)
for ax,d,title in zip(axes,[20200405,20200828],["۵ آوریل: اوج غلات زمستانه","۲۸ اوت: اوج تابستانه"]):
    s=sel[sel.date==d]
    x=np.arange(len(s)); ax.bar(x,s.cwc_med,color="#2471a3",alpha=.85)
    ax.errorbar(x,s.cwc_med,yerr=[s.cwc_med-s.cwc_p25,s.cwc_p75-s.cwc_med],fmt="none",ecolor="#333",capsize=3)
    for i,v in enumerate(s.cwc_med): ax.text(i,v+0.04,f"{v:.2f}",ha="center",fontsize=8)
    ax.set_xticks(x);ax.set_xticklabels([fa(g.replace("cluster","خوشه ").split("_")[0]) for g in s.group],rotation=35,ha="right",fontsize=8)
    ax.set_title(fa(title));ax.grid(axis="y",alpha=.3);ax.set_ylabel(fa("آب کانوپی بازیابی‌شده (kg/m²)"))
fig.suptitle(fa("انتقال مدل نیشکر به کلاس‌های نامزد اطراف: مقدارها کاندیدند، دقت مزرعه ادعا نمی‌شود"))
fig.tight_layout();fig.savefig(EXP/"figures/fig2-fa-transfer-cwc.png",dpi=160)
print("ok")
