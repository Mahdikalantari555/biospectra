"""Farm-boundary masking and interoperable GIS exports for F5."""
from __future__ import annotations
import csv, hashlib, json, math, os, re, shutil, tempfile
from pathlib import Path
from typing import Mapping, Sequence
import numpy as np


def load_farm_geometry(path, *, id_field=None, farm_id=None):
    data=json.loads(Path(path).read_text(encoding="utf-8")); props={}
    if data.get("type")=="FeatureCollection":
        features=data.get("features") or []
        if id_field:
            if farm_id is None: raise ValueError("farm_id is required with farm_id_field")
            features=[f for f in features if str((f.get("properties") or {}).get(id_field))==str(farm_id)]
        elif len(features)!=1: raise ValueError("GeoJSON must contain one feature or an explicit farm selector")
        if len(features)!=1: raise ValueError(f"Expected one selected feature, found {len(features)}")
        feature=features[0]; geom=feature.get("geometry"); props=dict(feature.get("properties") or {})
    elif data.get("type")=="Feature":
        geom=data.get("geometry"); props=dict(data.get("properties") or {})
        if id_field and str(props.get(id_field))!=str(farm_id): raise ValueError("Feature does not match farm selector")
    else: geom=data
    if not isinstance(geom,dict) or geom.get("type") not in ("Polygon","MultiPolygon") or not geom.get("coordinates"):
        raise ValueError("farm geometry must be a non-empty Polygon or MultiPolygon")
    return geom,props


def rasterize_farm_mask(geometry, geometry_crs, grid_crs, grid_transform, grid_shape, *, all_touched=False):
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.transform import Affine
    from rasterio.warp import transform_geom
    shape=tuple(map(int,grid_shape)); tr=np.asarray(grid_transform,dtype=float)
    if len(shape)!=2 or min(shape)<=0: raise ValueError("grid_shape must be positive (height,width)")
    if tr.shape!=(6,) or not np.isfinite(tr).all(): raise ValueError("grid_transform must contain six finite GDAL coefficients")
    src=rasterio.crs.CRS.from_user_input(geometry_crs); dst=rasterio.crs.CRS.from_user_input(grid_crs)
    geom=geometry if src==dst else transform_geom(src,dst,geometry,precision=-1)
    mask=geometry_mask([geom],out_shape=shape,transform=Affine.from_gdal(*tr),
                       all_touched=all_touched,invert=True)
    if not mask.any(): raise ValueError("farm polygon does not intersect analysis grid")
    return np.asarray(mask,dtype=bool)


def apply_farm_boundary(series, farm_mask):
    mask=np.asarray(farm_mask,dtype=bool); qa=np.asarray(series["qa_valid"],dtype=bool)
    if qa.ndim!=3 or qa.shape[1:]!=mask.shape: raise ValueError("farm mask must match QA spatial dimensions")
    out=dict(series); out["qa_valid"]=qa.copy() & mask[None]
    refl=np.asarray(series["reflectance"],dtype=np.float32).copy()
    if refl.shape[:3]!=qa.shape: raise ValueError("reflectance and QA shapes differ")
    refl[:,~mask,:]=np.nan; out["reflectance"]=refl
    scl=np.asarray(series["scl"]).copy()
    if scl.shape!=qa.shape: raise ValueError("SCL and QA shapes differ")
    scl[:,~mask]=0; out["scl"]=scl
    geom={}
    for key,value in series["geometry"].items():
        a=np.asarray(value).copy()
        if a.ndim==3 and a.shape==qa.shape:
            if a.dtype==np.bool_: a &= mask[None]
            else: a[:,~mask]=np.nan
        geom[key]=a
    out["geometry"]=geom; out["farm_mask"]=mask.copy()
    return out


def _dates(values,n):
    days=[str(np.datetime64(v,"D")) for v in values]
    if len(days)!=n or "NaT" in days: raise ValueError("one valid date is required per time slice")
    if days!=sorted(days) or len(set(days))!=len(days): raise ValueError("dates must be strictly increasing and unique")
    return days


def _write_stack(path,array,days,crs,transform,units,name,farm_id,nodata):
    import rasterio
    from rasterio.transform import Affine
    a=np.asarray(array,dtype=np.float32)
    profile=dict(driver="GTiff",height=a.shape[1],width=a.shape[2],count=a.shape[0],dtype="float32",
        crs=rasterio.crs.CRS.from_user_input(crs),transform=Affine.from_gdal(*transform),
        nodata=nodata,compress="deflate",predictor=3,BIGTIFF="IF_SAFER")
    with rasterio.open(path,"w",**profile) as dst:
        for i,day in enumerate(days,1):
            band=a[i-1].copy(); band[~np.isfinite(band)]=nodata; dst.write(band,i)
            dst.set_band_description(i,f"{name}_{day}"); dst.update_tags(i,date=day,variable=name,units=units)
        dst.update_tags(schema="biospectra-f5-gis-1",variable=name,units=units,farm_id=str(farm_id),
                        time_axis="band",date_order="ascending")


def _write_csv(path,arrays,days,crs,transform,mask,farm_id):
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import transform as transform_coords
    affine=Affine.from_gdal(*transform); h,w=mask.shape; names=list(arrays); n=0
    fields=["farm_id","date","row","col","x","y","longitude","latitude",*names]
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields); writer.writeheader()
        for ti,day in enumerate(days):
            for r0 in range(0,h,128):
                r1=min(h,r0+128); valid=np.zeros((r1-r0,w),bool)
                for values in arrays.values(): valid |= np.isfinite(values[ti,r0:r1])
                rows,cols=np.nonzero(mask[r0:r1]&valid); rows+=r0
                if not rows.size: continue
                xs,ys=rasterio.transform.xy(affine,rows,cols,offset="center")
                lon,lat=transform_coords(crs,"EPSG:4326",xs,ys)
                for j,(row,col) in enumerate(zip(rows,cols)):
                    rec={"farm_id":str(farm_id),"date":day,"row":int(row),"col":int(col),
                         "x":f"{xs[j]:.3f}","y":f"{ys[j]:.3f}","longitude":f"{lon[j]:.8f}","latitude":f"{lat[j]:.8f}"}
                    for name,values in arrays.items():
                        v=float(values[ti,row,col]); rec[name]=f"{v:.8g}" if math.isfinite(v) else ""
                    writer.writerow(rec); n+=1
    return n


def export_f5_gis_outputs(output_dir,variables:Mapping[str,np.ndarray],dates:Sequence[str],grid:Mapping,farm_mask,
                          *,farm_id:str,units:Mapping[str,str]|None=None,nodata=-9999.0):
    """Atomically publish dated multi-band GeoTIFFs, farm mask, pixel CSV and checksummed metadata."""
    import rasterio
    target=Path(output_dir)
    if target.exists(): raise FileExistsError(f"Refusing to overwrite GIS output directory: {target}")
    if not variables: raise ValueError("at least one variable is required")
    shape=tuple(map(int,grid["shape"])); mask=np.asarray(farm_mask,dtype=bool)
    if len(shape)!=2 or mask.shape!=shape: raise ValueError("farm_mask must match grid shape")
    if not np.isfinite(nodata): raise ValueError("nodata must be finite")
    crs=str(grid["crs"]); rasterio.crs.CRS.from_user_input(crs)
    transform=[float(v) for v in grid["transform"]]
    if len(transform)!=6 or not np.isfinite(transform).all(): raise ValueError("invalid GDAL transform")
    first=np.asarray(next(iter(variables.values())))
    if first.ndim!=3 or first.shape[1:]!=shape: raise ValueError("variables must have shape (time,height,width)")
    days=_dates(dates,first.shape[0]); clean={}
    for name,value in variables.items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}",name): raise ValueError(f"invalid variable name: {name!r}")
        a=np.asarray(value,dtype=np.float32)
        if a.shape!=first.shape: raise ValueError(f"{name} shape differs from other variables")
        a=a.copy(); a[:,~mask]=np.nan; clean[name]=a
    target.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=f".{target.name}.staging-",dir=target.parent))
    try:
        for name,a in clean.items():
            _write_stack(stage/f"{name}.tif",a,days,crs,transform,str((units or {}).get(name,"unspecified")),name,farm_id,float(nodata))
        from rasterio.transform import Affine
        with rasterio.open(stage/"farm_mask.tif","w",driver="GTiff",height=shape[0],width=shape[1],count=1,
            dtype="uint8",crs=rasterio.crs.CRS.from_user_input(crs),transform=Affine.from_gdal(*transform),
            nodata=0,compress="deflate") as dst:
            dst.write(mask.astype(np.uint8),1); dst.set_band_description(1,"farm_boundary_mask")
            dst.update_tags(schema="biospectra-f5-gis-1",farm_id=str(farm_id),pixel_semantics="pixel-center; all_touched=false")
        row_count=_write_csv(stage/"pixel_timeseries.csv",clean,days,crs,transform,mask,farm_id)
        files={p.name:{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(stage.iterdir())}
        meta={"schema_version":"biospectra-f5-gis-1","farm_id":str(farm_id),"crs":crs,"transform_gdal":transform,
          "shape":list(shape),"dates":days,"time_axis":"GeoTIFF bands in ascending date order","nodata_float":float(nodata),
          "farm_mask_pixels":int(mask.sum()),"pixel_timeseries_rows":int(row_count),
          "variables":{k:{"units":str((units or {}).get(k,"unspecified")),"dtype":"float32","file":f"{k}.tif"} for k in clean},
          "files":files,"coordinate_columns":{"x_y":f"projected pixel centers in {crs}","longitude_latitude":"EPSG:4326 pixel centers"}}
        (stage/"gis_metadata.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        os.replace(stage,target); return meta
    except Exception:
        shutil.rmtree(stage,ignore_errors=True); raise
