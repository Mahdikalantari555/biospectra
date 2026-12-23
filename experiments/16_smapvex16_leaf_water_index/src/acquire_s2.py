"""Fetch only point-sized Sentinel-2 L2A COG chips for SMAPVEX16 dates."""
from __future__ import annotations
import argparse, csv, json, math, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd

BANDS=("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
ASSETS={"B2":"B02","B3":"B03","B4":"B04","B5":"B05","B6":"B06","B7":"B07","B8":"B08","B8A":"B8A","B11":"B11","B12":"B12"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path); p.add_argument("--out",required=True,type=Path)
    p.add_argument("--date-col",required=True); p.add_argument("--id-col",required=True)
    p.add_argument("--lat-col",required=True); p.add_argument("--lon-col",required=True)
    p.add_argument("--target-col",default="PLANT_WATER_CONTENT_AREA")
    p.add_argument("--date-window",type=int,default=2); p.add_argument("--bbox-pad",type=float,default=.0004)
    a=p.parse_args()
    try:
        import planetary_computer as pc
        import rasterio
        from rasterio.enums import Resampling
        from rasterio.vrt import WarpedVRT
        from rasterio.windows import Window, transform as window_transform
        from rasterio.warp import transform as transform_xy
        from pystac_client import Client
        from shapely.geometry import Point, shape
    except ImportError as e:
        raise SystemExit("Install the raster extra: pip install -e 'experiments/16_smapvex16_leaf_water_index[raster]'") from e

    df=pd.read_csv(a.input)
    required=[a.date_col,a.id_col,a.lat_col,a.lon_col,a.target_col]
    missing=[c for c in required if c not in df.columns]
    if missing: raise ValueError(f"Missing columns: {missing}")
    df[a.date_col]=pd.to_datetime(df[a.date_col],errors="coerce",utc=True)
    df[a.lat_col]=pd.to_numeric(df[a.lat_col],errors="coerce")
    df[a.lon_col]=pd.to_numeric(df[a.lon_col],errors="coerce")
    df[a.target_col]=pd.to_numeric(df[a.target_col],errors="coerce")
    df=df.dropna(subset=required).copy()
    # Apply the same campaign-level exclusions as the analysis stage before querying STAC.
    plant_col=next((x for x in ("PLANT_TYPE","plant_type","plant_typ") if x in df.columns),None)
    if plant_col:
        df=df[df[plant_col].astype(str).str.strip().str.lower().isin(["leaves","leaf"])].copy()
    bad_ids={"105r-4","202r-3","202r-4"}
    df=df[~df[a.id_col].astype(str).str.strip().isin(bad_ids)].copy()
    crop_col=next((x for x in ("CROP","crop","crop_type","species") if x in df.columns),None)
    bbch_col=next((x for x in ("BBCH","bbch","growth_stage") if x in df.columns),None)
    if crop_col and bbch_col:
        crop_mask=df[crop_col].astype(str).str.contains("canola",case=False,na=False)
        bbch=pd.to_numeric(df[bbch_col],errors="coerce")
        df=df[~(crop_mask & bbch.between(60,69))].copy()
    a.out.mkdir(parents=True,exist_ok=True); chips=a.out/"chips"; chips.mkdir(exist_ok=True)
    client=Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    rows=[]; manifest={"catalog":"Microsoft Planetary Computer STAC","collection":"sentinel-2-l2a",
      "time_window_days":a.date_window,"chip_definition":"1 x 1 pixel at native B11 20 m grid; 10 m bands averaged to 20 m with area resampling",
      "scl_valid_classes":[4,5],"raw_safe_products_downloaded":False,"items":[]}
    for ix,r in df.iterrows():
        dt=r[a.date_col].to_pydatetime()
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        lat,lon=float(r[a.lat_col]),float(r[a.lon_col])
        point=Point(lon,lat); pad=a.bbox_pad
        start=(dt-timedelta(days=a.date_window)).date().isoformat()
        end=(dt+timedelta(days=a.date_window)).date().isoformat()
        search=client.search(collections=["sentinel-2-l2a"],bbox=[lon-pad,lat-pad,lon+pad,lat+pad],
                             datetime=f"{start}T00:00:00Z/{end}T23:59:59Z",limit=100)
        items=list(search.items())
        items=[it for it in items if it.geometry and shape(it.geometry).covers(point)]
        items.sort(key=lambda it:(abs((it.datetime.date()-dt.date()).days),
                                  float(it.properties.get("eo:cloud_cover",100))))
        sample_id=re.sub(r"[^A-Za-z0-9_.-]+","_",str(r[a.id_col]))
        result=None
        for item in items:
            if not all(k in item.assets for k in list(ASSETS.values())+["SCL"]): continue
            signed=pc.sign(item)
            try:
                # B11 defines the common 20 m output grid.
                with rasterio.open(signed.assets["B11"].href) as ref:
                    xs,ys=transform_xy("EPSG:4326",ref.crs,[lon],[lat])
                    row,col=ref.index(xs[0],ys[0])
                    if row<0 or col<0 or row>=ref.height or col>=ref.width: continue
                    win=Window(col,row,1,1)
                    scl_item=signed.assets["SCL"]
                    with rasterio.open(scl_item.href) as ss:
                        sx,sy=transform_xy("EPSG:4326",ss.crs,[lon],[lat])
                        sr,sc=ss.index(sx[0],sy[0])
                        if sr<0 or sc<0 or sr>=ss.height or sc>=ss.width: continue
                        scl=int(ss.read(1,window=Window(sc,sr,1,1))[0,0])
                    if scl not in (4,5): continue
                    vals=[]
                    for band,key in ASSETS.items():
                        asset=signed.assets[key]
                        with rasterio.open(asset.href) as src:
                            with WarpedVRT(src,crs=ref.crs,transform=ref.transform,
                                           width=ref.width,height=ref.height,
                                           resampling=Resampling.average) as vrt:
                                raw=float(vrt.read(1,window=win)[0,0])
                            meta=asset.extra_fields.get("raster:bands",[{}])[0]
                            scale=float(meta.get("scale",src.scales[0] if src.scales else 1.0))
                            offset=float(meta.get("offset",src.offsets[0] if src.offsets else 0.0))
                            if scale==1.0 and raw>2: scale=0.0001
                            vals.append(raw*scale+offset)
                    if not np.isfinite(vals).all() or not all(-.05<=v<=1.2 for v in vals): continue
                    profile=ref.profile.copy()
                    profile.update(driver="GTiff",height=1,width=1,count=len(BANDS),dtype="float32",
                                   transform=window_transform(win,ref.transform),compress="deflate",nodata=-9999.0)
                    chip=chips/f"{sample_id}_{item.id.replace('/','_')}.tif"
                    with rasterio.open(chip,"w",**profile) as dst:
                        dst.write(np.asarray(vals,dtype="float32").reshape(len(BANDS),1,1))
                        for bi,b in enumerate(BANDS,1): dst.set_band_description(bi,b)
                    result={"sample_id":sample_id,"field_id":sample_id,
                      "crop":str(r[crop_col]) if crop_col else "unknown","plant_type":"Leaves",
                      "BBCH":r[bbch_col] if bbch_col else None,
                      "sample_date":dt.date().isoformat(),
                      "scene_id":item.id,"scene_date":item.datetime.date().isoformat(),
                      "delta_days":int((item.datetime.date()-dt.date()).days),
                      "platform":item.properties.get("platform"),
                      "processing_baseline":item.properties.get("s2:processing_baseline"),
                      "cloud_cover":item.properties.get("eo:cloud_cover"),
                      "scl_class":scl,"qa_valid":True,"chip_path":str(chip),
                      "target_pwc_area_kg_m2":float(r[a.target_col]),
                      "latitude":lat,"longitude":lon,**{f"R_{b}":v for b,v in zip(BANDS,vals)}}
                    manifest["items"].append({"scene_id":item.id,"datetime":item.datetime.isoformat(),
                      "processing_baseline":item.properties.get("s2:processing_baseline"),
                      "platform":item.properties.get("platform"),"cloud_cover":item.properties.get("eo:cloud_cover"),
                      "chip":str(chip)})
                    break
            except Exception as exc:
                # Record per-scene failures and continue to the next date/cloud candidate.
                manifest.setdefault("scene_errors",[]).append({"scene_id":item.id,"sample_id":sample_id,"error":str(exc)[:400]})
                continue
        if result is None:
            rows.append({"sample_id":sample_id,"sample_date":dt.date().isoformat(),"qa_valid":False,"reason":"no_clear_valid_s2_match"})
        else: rows.append(result)
    out=pd.DataFrame(rows)
    out.to_csv(a.out/"spectra_matchups.csv",index=False)
    manifest["n_input_samples"]=len(df); manifest["n_valid_chips"]=int(out.get("qa_valid",pd.Series(dtype=bool)).fillna(False).sum())
    manifest["n_unmatched"]=manifest["n_input_samples"]-manifest["n_valid_chips"]
    (a.out/"acquisition_manifest.json").write_text(json.dumps(manifest,indent=2,default=str))
    print(json.dumps({k:manifest[k] for k in ("n_input_samples","n_valid_chips","n_unmatched","raw_safe_products_downloaded")},indent=2))

if __name__=="__main__": main()
