#!/usr/bin/env python3
"""Candidate non-sugarcane phenology classes outside farm polygons + LUT transfer test.
No invented crop labels: classes are phenology candidates with uncertainty."""
import json, time
from pathlib import Path
import numpy as np, pandas as pd, rasterio
from rasterio.features import rasterize
from rasterio.enums import Resampling
from sklearn.cluster import KMeans
from scipy import ndimage
HOME=Path.home(); REPO=HOME/"workspace/RS/Thesis/biospectra"
EXP=REPO/"experiments/robustness/28_crop_generalization"
import sys; sys.path.insert(0,str(REPO/"experiments/20_domain_gap_repair/src"))
from common20 import lut_predict; OUT=EXP/"outputs"; FIG=EXP/"figures"
SCENES=HOME/"workspace/thesis-review/s2-data/s2_output"
BAND_FILES=["blue","green","red","rededge05","rededge06","rededge07","nir08","nir08a","swir16","swir22"]
# monthly-ish 2020 dates available in archive (verified by glob below)
WANT=["20200116","20200215","20200301","20200405","20200510","20200614","20200719","20200828","20201017","20201121","20201226"]
def scene_dirs():
    ds={}
    for p in SCENES.glob("sentinel_*"):
        ds[p.name.split("_")[1]]=p
    return ds
def read_scene(p):
    # 20 m grid from nir08a
    with rasterio.open(p/"nir08a.tif") as s: shape=s.shape; transform=s.transform; crs=s.crs
    x=np.empty(shape+(10,),dtype=np.float32)
    for i,b in enumerate(BAND_FILES):
        with rasterio.open(p/f"{b}.tif") as s:
            x[:,:,i]=s.read(1,out_shape=shape,resampling=Resampling.average)/10000.0
    with rasterio.open(p/"scl.tif") as s: scl=s.read(1,out_shape=shape,resampling=Resampling.nearest)
    return x,scl,transform,crs
def main():
    t0=time.time(); ds=scene_dirs(); dates=[d for d in WANT if d in ds]
    print("dates",dates,flush=True)
    # farm mask on first scene grid (all scenes same crop grid; verified by shape assert)
    x0,scl0,tr,crs=read_scene(ds[dates[0]]); shape=x0.shape[:2]
    farms=json.load(open(REPO/"data/Farms.geojson"))
    # geojson coords: check CRS by magnitude; transform if lon/lat
    from rasterio.warp import transform_geom
    geoms=[]
    for f in farms["features"]:
        g=f["geometry"]; c=g["coordinates"][0][0]
        if abs(c[0])<180: g=transform_geom("EPSG:4326",str(crs),g)
        geoms.append(g)
    farm=rasterize([(g,1) for g in geoms],out_shape=shape,transform=tr,fill=0)>0
    farm_d=ndimage.binary_dilation(farm,iterations=2)
    print("shape",shape,"farm frac",farm.mean(),flush=True)
    ndvi_t=[]; mndwi_t=[]; bright_t=[]; valid_t=[]; spectra={}
    for d in dates:
        x,scl,_,_=read_scene(ds[d]); assert x.shape[:2]==shape
        ndvi=(x[:,:,6]-x[:,:,2])/(x[:,:,6]+x[:,:,2]+1e-6)
        mndwi=(x[:,:,1]-x[:,:,8])/(x[:,:,1]+x[:,:,8]+1e-6)
        valid=np.isin(scl,[4,5])&(x[:,:,0]>0)&(x[:,:,0]<0.6)
        ndvi_t.append(np.where(valid,ndvi,np.nan)); mndwi_t.append(np.where(valid,mndwi,np.nan))
        bright_t.append(np.where(valid,x[:,:,:3].mean(2),np.nan)); valid_t.append(valid)
        spectra[d]=x
    ndvi_t=np.stack(ndvi_t); mndwi_t=np.stack(mndwi_t); bright_t=np.stack(bright_t)
    # block aggregate 5x5 (100 m)
    H,W=shape; bh,bw=H//5,W//5
    def blocks(a):
        a=a[:,:bh*5,:bw*5].reshape(a.shape[0],bh,5,bw,5)
        return np.nanmedian(a,axis=(2,4))
    nb=blocks(ndvi_t); mb=blocks(mndwi_t); bb=blocks(bright_t)
    farmb=blocks(farm_d[None].astype(float))[0]>0.2
    # features: monthly NDVI (nan->interp per block), max mndwi summer, brightness
    X=nb.reshape(len(dates),-1).T; M=mb.reshape(len(dates),-1).T; B=bb.reshape(len(dates),-1).T
    ok=(~farmb.ravel())&(np.isfinite(X).sum(1)>=8)
    Xi=X.copy()
    for j in range(X.shape[1]):
        col=Xi[:,j]; m=np.isfinite(col)
        if m.sum()>=2: Xi[~m,j]=np.interp(np.where(~m)[0],np.where(m)[0],col[m])
    feat=np.column_stack([Xi, np.nanmax(M[:,4:7],axis=1), np.nanmean(B,axis=1)])
    feat=np.nan_to_num(feat,nan=0.0)
    km=KMeans(n_clusters=7,n_init=10,random_state=0).fit(feat[ok])
    labels=np.full(len(X),-1); labels[ok]=km.labels_
    # characterize clusters
    rows=[]
    months=np.array([int(d[4:6]) for d in dates])
    for k in range(7):
        sel=labels==k; prof=np.median(Xi[sel],axis=0)
        rows.append(dict(cluster=k,n_blocks=int(sel.sum()),area_ha=float(sel.sum()*1.0),
            ndvi_jan=prof[0],ndvi_mar=prof[2],ndvi_apr=prof[3],ndvi_jun=prof[4],ndvi_aug=prof[6],ndvi_oct=prof[7],ndvi_dec=prof[8],
            peak_month=int(months[np.argmax(prof)]),peak_ndvi=float(prof.max()),
            summer_mndwi=float(np.median(np.nanmax(M[sel][:,4:7],axis=1))),
            brightness=float(np.median(np.nanmean(B[sel],axis=1))),
            profile=";".join(f"{v:.2f}" for v in prof)))
    cdf=pd.DataFrame(rows)
    # heuristic candidate naming by phenology only
    def name(r):
        if r.peak_ndvi<0.25: return "bare_bright_candidate"
        if r.summer_mndwi>0.15 and r.ndvi_aug>0.45: return "rice_like_flooded_summer_candidate"
        if r.peak_month<=5 and r.ndvi_aug<0.35: return "winter_cereal_like_candidate"
        if r.ndvi_aug>0.5 and r.ndvi_oct>0.45: return "perennial_or_sugarcane_like_candidate"
        if r.peak_month>=7: return "summer_crop_candidate"
        return "mixed_other_candidate"
    cdf["candidate"]=cdf.apply(name,axis=1)
    print(cdf.to_string(index=False),flush=True)
    # LUT v3.1 retrieval on block-median spectra, sample dates
    z=np.load(REPO/"experiments/25_pgml/outputs/lut_v31.npz"); lx,ly=z["x"],z["y"]
    # sugarcane reference: farm blocks
    farm_sel=farmb.ravel()
    results=[]
    label_map=labels.reshape(bh,bw)
    for d in ["20200301","20200405","20200828","20201017"]:
        if d not in spectra: continue
        x=spectra[d]
        xb=x[:bh*5,:bw*5].reshape(bh,5,bw,5,10)
        xbm=np.nanmedian(xb,axis=(1,3)).reshape(-1,10)
        pred,sd,dmin,idx,dist=lut_predict(lx,ly,np.nan_to_num(xbm),"shape")
        rmse_hat=np.sqrt(0.645*sd[:,2]**2+1.099*np.maximum(dmin-0.05,0)**2+0.0013)
        flag=np.where(rmse_hat<=0.12,0,np.where(rmse_hat<=0.18,1,2))
        groups=[("sugarcane_farms_ref",farm_sel)]+[(f"cluster{int(r.cluster)}_{r.candidate}",labels==r.cluster) for r in cdf.itertuples()]
        for gname,sel in groups:
            if sel.sum()<20: continue
            results.append(dict(date=d,group=gname,n=int(sel.sum()),
                cwc_med=float(np.median(pred[sel,2])),cwc_p25=float(np.percentile(pred[sel,2],25)),cwc_p75=float(np.percentile(pred[sel,2],75)),
                ccc_med=float(np.median(pred[sel,3])),dist_med=float(np.median(dmin[sel])),sd_med=float(np.median(sd[sel,2])),
                flag_good=float((flag[sel]==0).mean()),flag_caution=float((flag[sel]==1).mean()),flag_uncertain=float((flag[sel]==2).mean())))
    rdf=pd.DataFrame(results)
    cdf.to_csv(OUT/"clusters.csv",index=False); rdf.to_csv(OUT/"retrieval_by_candidate.csv",index=False)
    np.savez_compressed(OUT/"cluster_map.npz",labels=label_map,farm=farmb,dates=np.array(dates),
                        ndvi_profiles=np.array([np.median(Xi[labels==k],axis=0) for k in range(7)]))
    print(rdf.round(3).to_string(index=False))
    json.dump(dict(runtime_s=round(time.time()-t0,1),dates=dates,shape=list(shape),farm_frac=float(farm.mean()),
                   note="candidate phenology classes only, no crop labels; LUT v3.1 shape-distance; flag approx without MLP-LUT disagreement term"),
              open(OUT/"summary.json","w"),indent=1)
if __name__=="__main__": main()
