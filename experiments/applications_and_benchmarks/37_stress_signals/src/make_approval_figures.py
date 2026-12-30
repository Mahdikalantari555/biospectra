import json, numpy as np, pandas as pd
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Polygon as MplPoly
from matplotlib.collections import PatchCollection

HOME=Path.home(); EXP=HOME/"workspace/RS/Thesis/biospectra/experiments/applications_and_benchmarks/37_stress_signals"
FIG=EXP/"figures"; fonts=HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf","Vazirmatn-Bold.ttf"]:
    if (fonts/f).exists(): font_manager.fontManager.addfont(str(fonts/f))
plt.rcParams["font.family"]="Vazirmatn"; plt.rcParams["axes.unicode_minus"]=False

fr=pd.read_csv(EXP/"outputs/farm_series_landsat.csv")
dates=np.sort(fr.date.unique()); dts=pd.to_datetime(dates,format="%Y%m%d")
def mat(col):
    piv=fr.groupby(["farm","date"])[col].median().unstack().reindex(columns=dates)
    return piv.to_numpy(float), piv.index.to_numpy()
C,farm_ids=mat("cwc"); L,_=mat("lst_c"); RH,_=mat("rmse_hat")
flag_piv=fr.groupby(["farm","date"])["flag"].first().unstack().reindex(columns=dates)
FLAG=flag_piv.to_numpy(object)

def temporal(M,sign):
    stack=np.dstack([np.roll(M,k,axis=1) for k in (1,2,3)]); stack[:,:3,:]=np.nan
    base=np.nanmedian(stack,axis=2); resid=sign*(M-base)
    scale=np.nanmedian(np.abs(resid-np.nanmedian(resid)))*1.4826+1e-6
    return resid/scale, base
def combined(C,L,RH):
    ct,_=temporal(C,-1); lt,_=temporal(L,1)
    return 0.5*np.nan_to_num(ct/(1+RH/0.12))+0.5*np.nan_to_num(lt)
S=combined(C,L,RH); THR=0.8173
# percentile per date among valid
P=np.full_like(S,np.nan)
for j in range(S.shape[1]):
    v=S[:,j]; ok=np.isfinite(C[:,j])
    if ok.sum()>10:
        order=v[ok].argsort().argsort(); P[ok,j]=100*order/(ok.sum()-1)

# 1 map: recent peak-season date Aug 2025 max farms
cand=[j for j,d in enumerate(dts) if d.year==2025 and d.month==8]
jmap=max(cand,key=lambda j: np.isfinite(C[:,j]).sum())
farms=json.load(open(HOME/"workspace/RS/Thesis/biospectra/data/Farms.geojson"))["features"]
polys=[]
for f in farms:
    g=f["geometry"]; coords=g["coordinates"][0] if g["type"]=="Polygon" else g["coordinates"][0][0]
    polys.append(np.array(coords)[:,:2])
fig,axes=plt.subplots(1,2,figsize=(13,6))
for ax,vals,title,cmap,lab in [
 (axes[0],P[:,jmap],"اولویت بازدید میدانی (درصدی همان تاریخ)","YlOrRd","درصدی اولویت"),
 (axes[1],None,"فلگ اعتماد بازیابی آب کانوپی",None,None)]:
    patches=[MplPoly(p,closed=True) for p in polys]
    if vals is not None:
        pc=PatchCollection(patches,cmap=cmap,edgecolor="none"); pc.set_array(vals); pc.set_clim(0,100)
        ax.add_collection(pc); fig.colorbar(pc,ax=ax,label=lab,shrink=.8)
    else:
        cmapf={"good":"#2e7d6b","caution":"#e0a458","uncertain":"#b03a3a"}
        for p,fl in zip(patches,FLAG[:,jmap]):
            p.set_facecolor(cmapf.get(fl,"#cccccc")); p.set_edgecolor("none"); ax.add_patch(p)
        from matplotlib.patches import Patch
        ax.legend(handles=[Patch(color=cmapf[k],label=v) for k,v in
            [("good","خوب"),("caution","احتیاط"),("uncertain","نامطمئن")]],loc="lower left",fontsize=9)
    ax.autoscale_view(); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([]); ax.set_title(title)
fig.suptitle(f"نقشه اولویت بازدید — لندست ۸/۹ یکپارچه، {dts[jmap].date()} (اوج فصل، بدون حذف مزرعه)",fontsize=14)
fig.tight_layout(rect=[0,0,1,0.94]); fig.savefig(FIG/"fig2-fa-visit-priority-map.png",dpi=200); plt.close(fig)
map_date=str(dts[jmap].date()); n_valid=int(np.isfinite(C[:,jmap]).sum())

# 2 time series 3 farms
peak=np.nanmax(np.where((dts.month>=6)&(dts.month<=10),S,np.nan),axis=1)
order=np.argsort(peak); picks=[order[-1],order[len(order)//2],order[10]]
names=["ناهنجاری بالا","معمولی","ناهنجاری پایین"]
sel=(dts.year>=2019)
fig,axes=plt.subplots(3,3,figsize=(14,8),sharex=True)
for col,(fi,nm) in enumerate(zip(picks,names)):
    for row,(M,ylab,color) in enumerate([(C,"آب کانوپی CWC (kg/m²)","#2e7d6b"),
            (L,"دمای سطح LST (°C)","#c25e3a"),(S,"امتیاز ناهنجاری ترکیبی","#5b4a8a")]):
        ax=axes[row,col]; Mp=np.where((M[fi,sel]>-10)&(M[fi,sel]<75),M[fi,sel],np.nan) if row==1 else M[fi,sel]
        ax.plot(dts[sel],Mp,".-",ms=3,lw=.8,color=color)
        ax.grid(alpha=.3)
        if col==0: ax.set_ylabel(ylab)
        if row==0: ax.set_title(f"مزرعه {nm} (کد {farm_ids[fi]})")
        if row==2: ax.axhline(THR,color="r",ls="--",lw=1,label="آستانه هشدار")
axes[2,0].legend(fontsize=8)
fig.suptitle("سری زمانی سه مزرعه نمونه — لندست ۸/۹ با باند حرارتی، ۲۰۱۹ تا ۲۰۲۶",fontsize=14)
fig.tight_layout(); fig.savefig(FIG/"fig3-fa-farm-timeseries.png",dpi=200); plt.close(fig)

# 3 injection example + magnitude sweep
rng=np.random.default_rng(20261229)
grow=np.where((dts.month>=5)&(dts.month<=10))[0]
fi=int(picks[1]); jj=None
for cand_j in grow:
    if not (2023<=dts[cand_j].year<=2025): continue
    if np.isfinite(C[fi,cand_j-6:cand_j+5]).sum()<9: continue
    Ci=C.copy(); Li=L.copy(); Ci[fi,cand_j:cand_j+2]-=0.25; Li[fi,cand_j:cand_j+2]+=3.0
    Si=combined(Ci,Li,RH)
    if Si[fi,cand_j]>THR and S[fi,cand_j]<THR: jj=int(cand_j); break
if jj is None: jj=int(grow[len(grow)//2])
sl=slice(jj-6,jj+5)
Cinj=C.copy(); Linj=L.copy(); Cinj[fi,jj:jj+2]-=0.25; Linj[fi,jj:jj+2]+=3.0
Sinj=combined(Cinj,Linj,RH)
fig,axes=plt.subplots(1,2,figsize=(13,5.5))
ax=axes[0]
ax.plot(dts[sl],S[fi,sl],"o-",label="امتیاز واقعی")
ax.plot(dts[sl],Sinj[fi,sl],"s--",color="r",label="پس از تزریق تنش مصنوعی")
ax.axhline(THR,color="gray",ls=":",label="آستانه هشدار ۰٫۸۲")
ax.axvspan(dts[jj],dts[jj+1],color="red",alpha=.08)
ax.set_ylabel("امتیاز ناهنجاری ترکیبی"); ax.grid(alpha=.3); ax.legend(fontsize=9)
ax.set_title("مثال تزریق: افت آب ۰٫۲۵ و خیز دما ۳ درجه، دو مشاهده")
ax.tick_params(axis="x",rotation=30)
# sweep
mags=[0.10,0.15,0.25,0.35]; aucs=[]; dets=[]
idx=[(int(rng.integers(0,490)),int(rng.choice(grow))) for _ in range(800)]
idx=[(a,b) for a,b in idx if np.isfinite(C[a,b]) and b>3][:600]
base=np.array([S[a,b] for a,b in idx])
for m in mags:
    Ci=C.copy(); Li=L.copy()
    for a,b in idx: Ci[a,b]-=m; Li[a,b]+=12*m
    Si=combined(Ci,Li,RH); inj=np.array([Si[a,b] for a,b in idx])
    aucs.append(float(np.mean(inj[:,None]>base[None,:])+0.5*np.mean(inj[:,None]==base[None,:])))
    dets.append(float(np.mean(inj>THR)))
ax=axes[1]; ax.plot(mags,aucs,"o-",color="#2e7d6b",label="AUC")
ax.plot(mags,dets,"s--",color="#c25e3a",label="سهم کشف در مشاهده اول")
for x,y in zip(mags,aucs): ax.annotate(f"{y:.3f}",(x,y),textcoords="offset points",xytext=(0,8),ha="center")
ax.set_xlabel("اندازه افت تزریقی آب کانوپی (kg/m²)"); ax.set_ylim(0,1.05); ax.grid(alpha=.3); ax.legend(fontsize=9)
ax.set_title("حساسیت کشف به اندازه رویداد تزریقی")
fig.suptitle("اعتبارسنجی تزریق مصنوعی روی سری واقعی لندست",fontsize=14)
fig.tight_layout(); fig.savefig(FIG/"fig4-fa-injection-validation.png",dpi=200); plt.close(fig)

# 4 ranking clean
res=pd.read_csv(EXP/"outputs/method_ranking.csv")
labels={"cwc_drop_unc":"افت آب نسبت به کهن‌الگو","lst_pop":"ناهنجاری دمای سطح","combined":"ترکیب آب و دما (جمعیتی)",
 "ndvi_dev":"انحراف NDVI","ndwi_dev":"انحراف NDWI","evi_dev":"انحراف EVI","cwsi_like":"شاخص حرارتی شبیه CWSI",
 "zscore_ti":"امتیاز z مقاوم","causal_ti":"انحراف زمانی علّی","isolation_ti":"جنگل ایزوله",
 "cwc_temporal":"افت زمانی آب کانوپی","lst_temporal":"خیز زمانی دمای سطح","combined_temporal":"ترکیب زمانی آب و دما"}
r=res.iloc[::-1]
fig,ax=plt.subplots(figsize=(11,6))
colors=["#b03a3a" if m=="combined_temporal" else "#2e7d6b" for m in r.method]
ax.barh([labels.get(m,m) for m in r.method],r.auc,color=colors)
for i,(v,d) in enumerate(zip(r.auc,r.detect_obs1)):
    ax.text(v+.008,i,f"{v:.3f}  (کشف اول {100*d:.0f}٪)",va="center",fontsize=9)
ax.axvline(.5,color="gray",ls="--",lw=1); ax.text(.5,len(r)-.3,"شانس",ha="center",fontsize=9)
ax.set_xlim(.35,1.18); ax.set_xlabel("AUC تزریق مصنوعی (بیشتر = بهتر)")
ax.set_title("رتبه‌بندی ۱۳ روش کشف سیگنال — لندست ۸/۹ یکپارچه با باند حرارتی، ۲۰۱۳ تا ۲۰۲۶")
ax.grid(axis="x",alpha=.3); fig.tight_layout()
fig.savefig(FIG/"fig5-fa-method-ranking-clean.png",dpi=200); plt.close(fig)

# 5 seasonal heatmap anomaly rate year x month
years=sorted(set(dts.year)); H=np.full((len(years),12),np.nan)
for yi,y in enumerate(years):
    for mo in range(1,13):
        cols=[j for j,d in enumerate(dts) if d.year==y and d.month==mo]
        if cols:
            sub=S[:,cols]; ok=np.isfinite(C[:,cols])
            if ok.sum()>50: H[yi,mo-1]=100*np.mean(sub[ok]>THR)
fig,ax=plt.subplots(figsize=(11,6))
im=ax.imshow(H,cmap="YlOrRd",vmin=0,vmax=np.nanmax(H),aspect="auto")
ax.set_xticks(range(12)); ax.set_xticklabels(["ژانویه","فوریه","مارس","آوریل","مه","ژوئن","ژوئیه","اوت","سپتامبر","اکتبر","نوامبر","دسامبر"],rotation=30)
ax.set_yticks(range(len(years))); ax.set_yticklabels(years)
for i in range(len(years)):
    for k in range(12):
        if np.isfinite(H[i,k]): ax.text(k,i,f"{H[i,k]:.0f}",ha="center",va="center",fontsize=8)
fig.colorbar(im,ax=ax,label="سهم مزرعه-تاریخ بالای آستانه هشدار (٪)")
ax.set_title("نرخ هشدار ناهنجاری برحسب سال و ماه — لندست ۲۰۱۳ تا ۲۰۲۶")
fig.tight_layout(); fig.savefig(FIG/"fig6-fa-seasonal-anomaly-rate.png",dpi=200); plt.close(fig)

# 6 variable table
rows=[["CWC","آب کانوپی سبز (بازیابی PGML)","kg/m²","آب برگ‌ها در واحد سطح زمین؛ ساقه را شامل نمی‌شود"],
["CCC","کلروفیل کانوپی (بازیابی PGML، سنتینل‌۲)","g/m²","کلروفیل برگ‌ها در واحد سطح؛ در لندست ضعیف است"],
["LST","دمای سطح زمین از باند حرارتی لندست","°C","دمای سطح دیده‌شده از ماهواره، نه دمای هوا"],
["امتیاز ناهنجاری","میانگین افت زمانی آب و خیز زمانی دما","بدون واحد","بزرگ‌تر یعنی افت آب و خیز دمای غیرعادی‌تر از سه مشاهده قبلی"],
["اولویت بازدید","درصدی امتیاز میان مزرعه‌های همان تاریخ","٪","۱۰۰ یعنی بالاترین اولویت بازدید آن تاریخ؛ تشخیص علت تنش نیست"],
["فلگ اعتماد","خوب / احتیاط / نامطمئن بر پایه خطای موردانتظار","—","کنار مقدار گزارش می‌شود؛ هیچ مزرعه‌ای حذف نمی‌شود"],
["AUC","توان جداسازی رویداد تزریقی از حالت عادی","۰ تا ۱","۰٫۵ یعنی شانس، ۱ یعنی جداسازی کامل در تزریق مصنوعی"]]
fig,ax=plt.subplots(figsize=(13,4.5)); ax.axis("off")
tbl=ax.table(cellText=rows,colLabels=["نماد","معنی","واحد","توضیح ساده"],loc="center",cellLoc="right",colWidths=[.13,.30,.10,.47])
tbl.auto_set_font_size(False); tbl.set_fontsize(10); tbl.scale(1,1.9)
for (i,k),cell in tbl.get_celld().items():
    if i==0: cell.set_facecolor("#2e7d6b"); cell.set_text_props(color="white",weight="bold")
ax.set_title("تعریف متغیرها",fontsize=14,pad=12)
fig.tight_layout(); fig.savefig(FIG/"fig7-fa-variable-definitions.png",dpi=200); plt.close(fig)

print(json.dumps({"map_date":map_date,"n_valid_map":n_valid,"farms_picked":[int(farm_ids[i]) for i in picks],
 "sweep_auc":aucs,"sweep_detect":dets,"inj_example_date":str(dts[jj].date())},ensure_ascii=False))
