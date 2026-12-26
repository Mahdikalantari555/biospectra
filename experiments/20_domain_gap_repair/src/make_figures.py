#!/usr/bin/env python3
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt
import numpy as np, pandas as pd
from pathlib import Path
HOME=Path.home(); EXP=HOME/"workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
FONTS=HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf","Vazirmatn-Bold.ttf"]: fm.fontManager.addfont(str(FONTS/f))
plt.rcParams["font.family"]="Vazirmatn"; plt.rcParams["axes.unicode_minus"]=False
def num(x,d=2): return f"{x:.{d}f}".translate(str.maketrans("0123456789.-","۰۱۲۳۴۵۶۷۸۹٫-"))
OUT,FIG=EXP/"outputs",EXP/"figures"; FIG.mkdir(exist_ok=True)
# fig1 progression
labels=["روش قبلی\n(prior)","هدف تخت +\nprior نسخه ۲","اختلاط خاک لخت\n(دامنه‌سازی)","SL2P\n(مدل مستقل)"]
cwc=[0.219,0.363,0.447,0.565]; ccc=[0.368,0.438,0.702,0.672]
fig,axes=plt.subplots(1,2,figsize=(13,5.4))
for ax,vals,title,unit in zip(axes,[cwc,ccc],["آب کانوپی CWC","کلروفیل کانوپی CCC"],["kg/m²","g/m²"]):
    cols=["#8a8d93","#5b8db8","#146c43","#b02a37"]
    bars=ax.bar(range(4),vals,0.62,color=cols)
    for b,v in zip(bars,vals): ax.text(b.get_x()+b.get_width()/2,v+0.015,num(v,3),ha="center",fontsize=12,fontweight="bold")
    ax.set_xticks(range(4)); ax.set_xticklabels(labels,fontsize=10)
    ax.set_title(f"{title} ({unit})",loc="right",fontsize=13); ax.set_ylim(0,max(vals)*1.18); ax.grid(axis="y",alpha=.25)
fig.suptitle("اصلاح کم‌برآوردی با مدل‌سازی اختلاط خاک لخت در طیف مزرعه",x=0.99,ha="right",fontsize=15,fontweight="bold")
fig.tight_layout(); fig.savefig(FIG/"fig1-fa-progression.png",dpi=200); plt.close(fig)
# fig2 seasonal
reg=pd.read_csv(OUT/"final_regional.csv",parse_dates=["date"])
old=pd.read_csv(HOME/"workspace/RS/Thesis/biospectra/experiments/19_prior_constrained_inversion/outputs/real_regional.csv",parse_dates=["date"])
fig,axes=plt.subplots(2,1,figsize=(13,8),sharex=True)
for ax,new,oldc,sl,ylab in [(axes[0],"cwc","cwc_B","cwc_sl2p","آب کانوپی CWC (kg/m²)"),
                            (axes[1],"ccc","ccc_B","ccc_sl2p","کلروفیل کانوپی CCC (g/m²)")]:
    ax.plot(old.date,old[oldc],color="#8a8d93",ls="--",lw=1.8,label="روش قبلی")
    ax.plot(reg.date,reg[new],color="#146c43",lw=2.4,label="روش اصلاح‌شده (اختلاط خاک)")
    ax.plot(reg.date,reg[sl],color="#b02a37",ls=":",lw=2,label="SL2P (نه حقیقت زمینی)")
    ax.set_ylabel(ylab); ax.grid(alpha=.25); ax.legend(fontsize=10,loc="upper left")
fig.suptitle("مسیر فصلی میانگین منطقه‌ای، ۴۹۰ مزرعه و ۹۶ تاریخ",x=0.99,ha="right",fontsize=15,fontweight="bold")
fig.tight_layout(); fig.savefig(FIG/"fig2-fa-seasonal-final.png",dpi=200); plt.close(fig)
# fig3 bare anchor + dense
cats=["مزرعه تقریباً لخت\n(NDVI<۰٫۱۵)","پوشش متراکم\n(NDVI>۰٫۷)"]
ours=[0.031,0.857]; sl2p=[0.344,0.951]
fig,ax=plt.subplots(figsize=(9,5.4)); x=np.arange(2)
for i,(vals,lab,col) in enumerate([(ours,"روش اصلاح‌شده ما","#146c43"),(sl2p,"SL2P","#b02a37")]):
    bars=ax.bar(x+(i-0.5)*0.38,vals,0.38,label=lab,color=col)
    for b,v in zip(bars,vals): ax.text(b.get_x()+b.get_width()/2,v+0.02,num(v,3),ha="center",fontsize=12,fontweight="bold")
ax.set_xticks(x); ax.set_xticklabels(cats,fontsize=11); ax.set_ylabel("آب کانوپی CWC (kg/m²)")
ax.set_title("لنگر خاک لخت: کف مصنوعی SL2P در برابر روش ما",loc="right",fontsize=14,fontweight="bold")
ax.set_ylim(0,1.1); ax.grid(axis="y",alpha=.25); ax.legend()
fig.tight_layout(); fig.savefig(FIG/"fig3-fa-bare-anchor.png",dpi=200); plt.close(fig)
print("figs done")
