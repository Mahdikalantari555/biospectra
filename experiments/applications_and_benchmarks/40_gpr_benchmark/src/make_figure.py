#!/usr/bin/env python3
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, pandas as pd
from matplotlib import font_manager
for f in Path.home().glob('workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts/*'):
    font_manager.fontManager.addfont(str(f))
plt.rcParams['font.family']='Vazirmatn'
def fa(s): return s
EXP = Path.home()/"workspace/RS/Thesis/biospectra/experiments/applications_and_benchmarks/40_gpr_benchmark"
s = json.loads((EXP/"outputs/summary.json").read_text())
syn = pd.read_csv(EXP/"outputs/gpr_synthetic.csv").set_index('condition')
# reference Exp25 numbers (locked test v3.1)
refs = {  # clean cwc, clean ccc, stress cwc, stress ccc
 'PGML': (0.126,0.264,0.151,0.313), 'MLP': (0.126,0.262,0.156,0.323),
 'LUT': (0.135,0.278,0.156,0.326), 'ExtraTrees': (0.135,0.293,0.156,0.348),
 'GPR': (syn.loc['clean','cwc_rmse'], syn.loc['clean','ccc_rmse'],
         syn.loc['stress_mean','cwc_rmse'], syn.loc['stress_mean','ccc_rmse'])}
names = list(refs); fa_names = ['PGML','MLP '+fa('ساده'),'LUT','ExtraTrees','GPR']
fig, axes = plt.subplots(1,3, figsize=(15,4.6))
for ax, (ci,si,title,unit) in zip(axes[:2], [(0,2,'آب کانوپی CWC','kg/m²'),(1,3,'کلروفیل کانوپی CCC','g/m²')]):
    x = np.arange(len(names)); w=0.38
    clean=[refs[n][ci] for n in names]; stress=[refs[n][si] for n in names]
    b1=ax.bar(x-w/2,clean,w,color='#2a7f62',label=fa('پاک'))
    b2=ax.bar(x+w/2,stress,w,color='#e08a3c',label=fa('تنش طیفی'))
    for b in list(b1)+list(b2): ax.annotate(f"{b.get_height():.3f}",(b.get_x()+b.get_width()/2,b.get_height()),ha='center',va='bottom',fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(fa_names,fontsize=9)
    ax.set_title(fa(title)+f" RMSE ({unit})",fontsize=11)
    ax.set_ylim(0,max(stress)*1.22); ax.grid(axis='y',alpha=.3); ax.legend(fontsize=9)
ax=axes[2]
conds=['clean','stress_mean']; labels=[fa('پاک'),fa('تنش طیفی')]
cov=[syn.loc[c,'cwc_cov90']*100 for c in conds]
wid=[syn.loc[c,'cwc_width90'] for c in conds]
x=np.arange(2)
b=ax.bar(x,cov,0.5,color='#4a6fa5')
ax.axhline(90,color='crimson',ls='--',label=fa('هدف ۹۰٪'))
for i,(c,w_) in enumerate(zip(cov,wid)):
    ax.annotate(f"{c:.1f}%\n"+fa('پهنا')+f" {w_:.2f}",(i,c),ha='center',va='bottom',fontsize=9)
ax.set_xticks(x); ax.set_xticklabels(labels)
ax.set_ylim(0,115); ax.set_title(fa('پوشش بازه ۹۰٪ GPR برای آب کانوپی'),fontsize=11)
ax.grid(axis='y',alpha=.3); ax.legend(fontsize=9)
fig.suptitle(fa('بنچمارک GPR ادبیات روی پروتکل سنتتیک v3.1 — تست قفل‌شده'),fontsize=13)
fig.tight_layout()
fig.savefig(EXP/"figures/fig1-fa-gpr-benchmark.png",dpi=160)
print("saved")
