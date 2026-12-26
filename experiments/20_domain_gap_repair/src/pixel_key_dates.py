import sys,json; sys.path.insert(0,"/home/hatch/workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/src")
from common20 import *
import importlib.util
spec=importlib.util.spec_from_file_location("run_real",EXP19/"src/run_real.py"); rr=importlib.util.module_from_spec(spec); spec.loader.exec_module(rr)
m=load_real()
dates=["2020-03-01","2020-05-15","2020-08-28","2020-09-02","2020-10-17","2021-08-28"]
# find scenes
scenes={}
for p in rr.S2.iterdir():
    if p.name.startswith("sentinel_"):
        d=json.load(open(p/"MTL.json"))["datetime"][:10]
        if d in dates and d not in scenes: scenes[d]=p
print(scenes.keys())
z=np.load(EXP19/"outputs/lut_prior.npz"); xtr,y=z["x"],z["y"]
rows=[]
for date,scene in sorted(scenes.items()):
    cube,scl,transform,crs=rr.load_scene(scene)
    ids,names=rr.farm_ids(cube.shape[:2],transform,crs)
    valid=np.isin(scl,[4,5])&np.isfinite(cube).all(axis=-1)&(ids>0)
    spec_px=cube[valid]; fid=ids[valid]
    print(date,"px",len(spec_px),flush=True)
    for mode in ["std","raw","sub3-4-5-6-7-8-9","sub1-2-3-4-5-7-8-9"]:
        pred,sd,dist,_,_=lut_predict(xtr,y,spec_px,mode)
        df=pd.DataFrame(dict(fid=fid,cwc=pred[:,2],ccc=pred[:,3],lai=pred[:,4],dist=dist,sd=sd[:,2]))
        farm=df.groupby("fid").mean(numeric_only=True)
        farm["farm"]=[names[i-1] for i in farm.index]; farm["date"]=date
        mm=farm.merge(m[["date","farm","ndvi","cwc_sl2p","ccc_sl2p","lai_sl2p"]],on=["date","farm"])
        r=evaluate(mm.assign(date=mm.date),np.column_stack([np.zeros(len(mm)),np.zeros(len(mm)),mm.cwc,mm.ccc,mm.lai]),mm.dist)
        r.update(date=date,mode=mode,nfarm=len(mm)); rows.append(r)
        print(date,mode,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
pd.DataFrame(rows).to_csv(EXP20/"outputs/pixel_key_dates.csv",index=False)
