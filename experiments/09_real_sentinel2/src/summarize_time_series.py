"""Summarize multiple Experiment 09 scene runs without inventing CWC validation labels."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

NEGATIVE_CONTROL_TYPES={"bare_soil","non_crop","post_harvest","sparse_canopy","cloud_edge"}

def summarize(run_dirs, out, zones_geojson=None):
    try:
        import rasterio
        from rasterio.features import geometry_mask
        from rasterio.warp import transform_geom
    except ImportError as exc:
        raise RuntimeError("Install rasterio in micromamba geo") from exc
    runs=[Path(p).resolve() for p in run_dirs]
    if not runs: raise ValueError("At least one scene run directory is required")
    out=Path(out).resolve(); out.mkdir(parents=True,exist_ok=False)
    scene_rows=[]; zone_rows=[]
    zones=[]
    if zones_geojson:
        doc=json.loads(Path(zones_geojson).read_text(encoding="utf-8"))
        if doc.get("type")!="FeatureCollection": raise ValueError("zones GeoJSON must be a FeatureCollection")
        for i,feature in enumerate(doc.get("features",[])):
            props=feature.get("properties") or {}
            geom=feature.get("geometry")
            if not geom: continue
            zone_id=str(props.get("zone_id",props.get("id",feature.get("id",i))))
            zone_type=str(props.get("zone_type","unspecified")).lower()
            zones.append((zone_id,zone_type,geom))
    for run in runs:
        meta_path=run/"run_metadata.json"
        if not meta_path.is_file(): raise FileNotFoundError(meta_path)
        meta=json.loads(meta_path.read_text(encoding="utf-8"))
        counts=meta.get("counts",{})
        scene_rows.append({"run_directory":str(run),"product_id":meta.get("metadata",{}).get("product_id"),
            "sensing_time":meta.get("metadata",{}).get("sensing_time"),"platform":meta.get("metadata",{}).get("platform"),
            "processing_baseline":meta.get("metadata",{}).get("processing_baseline"),
            "accepted_fraction":meta.get("accepted_fraction"),"pixels":counts.get("pixels"),
            "accepted_pixels":counts.get("accepted"),"invalid_pixels":counts.get("invalid_or_nodata"),
            "scl_masked_pixels":counts.get("scl_masked"),"cloud_edge_buffered_pixels":counts.get("cloud_edge_buffered"),
            "ood_abstained_pixels":counts.get("ood_abstained")})
        if not zones: continue
        required=[run/"cwc.tif",run/"accepted.tif",run/"ndmi.tif",run/"domain_score.tif",run/"reason.tif"]
        missing=[str(p) for p in required if not p.is_file()]
        if missing: raise FileNotFoundError("Scene output rasters missing: "+", ".join(missing))
        with rasterio.open(required[0]) as cwc_ds, rasterio.open(required[1]) as accepted_ds, \
             rasterio.open(required[2]) as ndmi_ds, rasterio.open(required[3]) as score_ds, \
             rasterio.open(required[4]) as reason_ds:
            if any(ds.crs!=cwc_ds.crs or ds.transform!=cwc_ds.transform or ds.shape!=cwc_ds.shape
                   for ds in (accepted_ds,ndmi_ds,score_ds,reason_ds)):
                raise ValueError(f"Output rasters are not grid-aligned in {run}")
            cwc=cwc_ds.read(1); accepted=accepted_ds.read(1); ndmi=ndmi_ds.read(1)
            score=score_ds.read(1); reason=reason_ds.read(1)
            for zone_id,zone_type,geom in zones:
                projected=transform_geom("EPSG:4326",cwc_ds.crs,geom,precision=6)
                mask=geometry_mask([projected],out_shape=cwc_ds.shape,transform=cwc_ds.transform,
                    invert=True,all_touched=False)
                zone_pixels=int(mask.sum())
                keep=mask&(accepted==1)&np.isfinite(cwc)&(cwc!=-9999)
                c= cwc[keep]; n=ndmi[keep]; d=score[keep]
                zone_rows.append({"product_id":meta.get("metadata",{}).get("product_id"),
                    "sensing_time":meta.get("metadata",{}).get("sensing_time"),
                    "zone_id":zone_id,"zone_type":zone_type,
                    "negative_control":zone_type in NEGATIVE_CONTROL_TYPES,
                    "zone_pixels":zone_pixels,"accepted_pixels":int(keep.sum()),
                    "accepted_fraction":float(keep.sum()/zone_pixels) if zone_pixels else np.nan,
                    "cwc_median_kg_m2":float(np.median(c)) if len(c) else np.nan,
                    "cwc_q25_kg_m2":float(np.quantile(c,.25)) if len(c) else np.nan,
                    "cwc_q75_kg_m2":float(np.quantile(c,.75)) if len(c) else np.nan,
                    "ndmi_median":float(np.median(n)) if len(n) else np.nan,
                    "domain_score_median":float(np.median(d[np.isfinite(d)])) if np.isfinite(d).any() else np.nan,
                    "ood_or_qa_fraction":float(np.mean(reason[mask]!=0)) if zone_pixels else np.nan})
    scenes=pd.DataFrame(scene_rows)
    if not scenes.empty:
        scenes["sensing_time"]=pd.to_datetime(scenes["sensing_time"],utc=True,errors="coerce")
        scenes=scenes.sort_values("sensing_time")
    scenes.to_csv(out/"scene_summaries.csv",index=False)
    zones_df=pd.DataFrame(zone_rows)
    if zones_df.empty:
        zones_df=pd.DataFrame(columns=["product_id","sensing_time","zone_id","zone_type","negative_control",
            "zone_pixels","accepted_pixels","accepted_fraction","cwc_median_kg_m2","cwc_q25_kg_m2",
            "cwc_q75_kg_m2","ndmi_median","domain_score_median","ood_or_qa_fraction"])
        temporal=zones_df.copy()
    else:
        zones_df["sensing_time"]=pd.to_datetime(zones_df["sensing_time"],utc=True,errors="coerce")
        zones_df=zones_df.sort_values(["zone_id","sensing_time"])
        temporal=zones_df.copy()
        temporal["gap_days"]=temporal.groupby("zone_id")["sensing_time"].diff().dt.total_seconds()/86400
        temporal["delta_cwc_median_kg_m2"]=temporal.groupby("zone_id")["cwc_median_kg_m2"].diff()
        temporal["delta_ndmi_median"]=temporal.groupby("zone_id")["ndmi_median"].diff()
    zones_df.to_csv(out/"zone_summaries.csv",index=False)
    temporal.to_csv(out/"temporal_diagnostics.csv",index=False)
    report={"n_scenes":len(scene_rows),"n_zones":len(zones),"n_zone_scene_records":len(zone_rows),
        "negative_control_types":sorted(NEGATIVE_CONTROL_TYPES),
        "temporal_method":"date-sorted first differences; no interpolation or gap filling",
        "interpretation":"descriptive transfer/plausibility diagnostics only; no CWC ground-truth accuracy is estimated"}
    (out/"summary.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs",nargs="+",type=Path,required=True)
    p.add_argument("--zones-geojson",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(summarize(a.runs,a.out,a.zones_geojson),indent=2))
if __name__=="__main__": main()
