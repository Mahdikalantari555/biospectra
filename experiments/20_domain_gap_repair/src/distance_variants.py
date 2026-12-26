import sys; sys.path.insert(0,"/home/hatch/workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/src")
from common20 import *
m=load_real(); X=m[BANDS].to_numpy(float); print(len(m))
rows=[]
for arm in ["lut_prior","lut_broad"]:
    z=np.load(EXP19/f"outputs/{arm}.npz"); xtr,y=z["x"],z["y"]
    print(arm,"ymean",y.mean(0).round(4))
    for mode in ["std","raw","log","shape","sub3-4-5-6-7-8-9","sub2-3-4-5-6-7-8-9","sub0-1-2-3-4-5-6-7-8","sub3-5-7-8","sub7-8-9","w0.2-0.2-0.2-1-1-1-1-1-1-0.5"]:
        for weight in (["inv"] if mode!="std" else ["inv","uniform","gauss","inv2"]):
            p,sd,dist,_,_=lut_predict(xtr,y,X,mode,weight=weight)
            r=evaluate(m,p,dist); r.update(arm=arm,mode=mode,weight=weight); rows.append(r)
            print(arm,mode,weight,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
pd.DataFrame(rows).to_csv(EXP20/"outputs/variant_distance.csv",index=False)
