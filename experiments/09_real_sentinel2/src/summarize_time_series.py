"""Windowed multi-scene summaries; memory-bounded and descriptive, never CWC validation."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd

NEGATIVE_CONTROL_TYPES={"bare_soil","non_crop","post_harvest","sparse_canopy","cloud_edge"}
RESERVOIR_SIZE=50000

def _reservoir_update(state,cwc,ndmi,score,rng,limit=RESERVOIR_SIZE):
    if not len(cwc): return
    priorities=np.concatenate([state["priority"],rng.random(len(cwc))])
    values={k:np.concatenate([state[k],v]) for k,v in
        (("cwc",cwc),("ndmi",ndmi),("score",score))}
    if len(priorities)>limit:
        keep=np.argpartition(priorities,-limit)[-limit:]
        priorities=priorities[keep]
        values={k:v[keep] for k,v in values.items()}
    state["priority"]=priorities
    state.update(values)

def summarize(run_dirs,out,zones_geojson=None,reservoir_size=RESERVOIR_SIZE):
    try:
        import rasterio
        from rasterio.features import geometry_mask
        from rasterio.warp import transform_geom
        from rasterio.windows import transform as window_transform
    except ImportError as exc:
        raise RuntimeError("Install rasterio in micromamba geo") from exc
    runs=[Path(p).resolve() for p in run_dirs]
    if not runs: raise ValueError("At least one scene run directory is required")
    if reservoir_size<100: raise ValueError("reservoir_size must be >=100")
    out=Path(out).resolve(); out.mkdir(parents=True,exist_ok=False)
    scene_rows=[]; zone_rows=[]; zones=[]
    if zones_geojson:
        doc=json.loads(Path(zones_geojson).read_text(encoding="utf-8"))
        if doc.get("type")!="FeatureCollection": raise ValueError("zones GeoJSON must be a FeatureCollection")
        for i,feature in enumerate(doc.get("features",[])):
            props=feature.get("properties") or {}; geom=feature.get("geometry")
            if not geom: continue
            zones.append((str(props.get("zone_id",props.get("id",feature.get("id",i)))),
                str(props.get("zone_type","unspecified")).lower(),geom))
    for run in runs:
        meta_path=run/"run_metadata.json"
        if not meta_path.is_file(): raise FileNotFoundError(meta_path)
        meta=json.loads(meta_path.read_text(encoding="utf-8")); counts=meta.get("counts",{})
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
            datasets=(accepted_ds,ndmi_ds,score_ds,reason_ds)
            if any(ds.crs!=cwc_ds.crs or ds.transform!=cwc_ds.transform or ds.shape!=cwc_ds.shape for ds in datasets):
                raise ValueError(f"Output rasters are not grid-aligned in {run}")
            projected=[(zone_id,zone_type,transform_geom("EPSG:4326",cwc_ds.crs,geom,precision=6))
                for zone_id,zone_type,geom in zones]
            states=[]
            for i,(zone_id,zone_type,_) in enumerate(projected):
                digest=hashlib.sha256(f"{meta.get('metadata',{}).get('product_id')}:{zone_id}".encode()).digest()
                states.append({"zone_id":zone_id,"zone_type":zone_type,"zone_pixels":0,"accepted_pixels":0,
                    "qa_rejected_pixels":0,"rng":np.random.default_rng(int.from_bytes(digest[:8],"big")),
                    "priority":np.empty(0),"cwc":np.empty(0),"ndmi":np.empty(0),"score":np.empty(0)})
            for _,window in cwc_ds.block_windows(1):
                shape=(int(window.height),int(window.width))
                cwc=cwc_ds.read(1,window=window); accepted=accepted_ds.read(1,window=window)
                ndmi=ndmi_ds.read(1,window=window); score=score_ds.read(1,window=window)
                reason=reason_ds.read(1,window=window)
                win_transform=window_transform(window,cwc_ds.transform)
                for state,(_,_,geom) in zip(states,projected):
                    mask=geometry_mask([geom],out_shape=shape,transform=win_transform,invert=True,all_touched=False)
                    nzone=int(mask.sum())
                    if not nzone: continue
                    state["zone_pixels"]+=nzone
                    state["qa_rejected_pixels"]+=int(np.count_nonzero(reason[mask]!=0))
                    keep=mask&(accepted==1)&np.isfinite(cwc)&(cwc!=-9999)&np.isfinite(ndmi)&(ndmi!=-9999)&np.isfinite(score)&(score!=-9999)
                    state["accepted_pixels"]+=int(keep.sum())
                    _reservoir_update(state,cwc[keep].astype(float),ndmi[keep].astype(float),
                        score[keep].astype(float),state["rng"],reservoir_size)
            for state in states:
                sample_n=len(state["cwc"]); c=state["cwc"]; n=state["ndmi"]; d=state["score"]
                zone_rows.append({"product_id":meta.get("metadata",{}).get("product_id"),
                    "sensing_time":meta.get("metadata",{}).get("sensing_time"),
                    "zone_id":state["zone_id"],"zone_type":state["zone_type"],
                    "negative_control":state["zone_type"] in NEGATIVE_CONTROL_TYPES,
                    "zone_pixels":state["zone_pixels"],"accepted_pixels":state["accepted_pixels"],
                    "accepted_fraction":float(state["accepted_pixels"]/state["zone_pixels"]) if state["zone_pixels"] else np.nan,
                    "qa_rejected_fraction":float(state["qa_rejected_pixels"]/state["zone_pixels"]) if state["zone_pixels"] else np.nan,
                    "quantile_sample_n":sample_n,"quantiles_approximate":state["accepted_pixels"]>sample_n,
                    "cwc_median_kg_m2":float(np.median(c)) if sample_n else np.nan,
                    "cwc_q25_kg_m2":float(np.quantile(c,.25)) if sample_n else np.nan,
                    "cwc_q75_kg_m2":float(np.quantile(c,.75)) if sample_n else np.nan,
                    "ndmi_median":float(np.median(n)) if sample_n else np.nan,
                    "domain_score_median":float(np.median(d)) if sample_n else np.nan})
    scenes=pd.DataFrame(scene_rows)
    if not scenes.empty:
        scenes["sensing_time"]=pd.to_datetime(scenes["sensing_time"],utc=True,errors="coerce")
        scenes=scenes.sort_values("sensing_time")
    scenes.to_csv(out/"scene_summaries.csv",index=False)
    zones_df=pd.DataFrame(zone_rows)
    if zones_df.empty:
        zones_df=pd.DataFrame(columns=["product_id","sensing_time","zone_id","zone_type","negative_control",
            "zone_pixels","accepted_pixels","accepted_fraction","qa_rejected_fraction","quantile_sample_n",
            "quantiles_approximate","cwc_median_kg_m2","cwc_q25_kg_m2","cwc_q75_kg_m2","ndmi_median","domain_score_median"])
        temporal=zones_df.copy()
    else:
        zones_df["sensing_time"]=pd.to_datetime(zones_df["sensing_time"],utc=True,errors="coerce")
        zones_df=zones_df.sort_values(["zone_id","sensing_time"]); temporal=zones_df.copy()
        temporal["gap_days"]=temporal.groupby("zone_id")["sensing_time"].diff().dt.total_seconds()/86400
        temporal["delta_cwc_median_kg_m2"]=temporal.groupby("zone_id")["cwc_median_kg_m2"].diff()
        temporal["delta_ndmi_median"]=temporal.groupby("zone_id")["ndmi_median"].diff()
    zones_df.to_csv(out/"zone_summaries.csv",index=False)
    if not temporal.empty:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig,ax=plt.subplots(figsize=(9,5))
            for zone_id,group in temporal.groupby("zone_id"):
                ax.plot(group["sensing_time"],group["cwc_median_kg_m2"],marker="o",label=str(zone_id))
            ax.set_xlabel("Sensing time"); ax.set_ylabel("Accepted median CWC model response (kg m$^{-2}$)")
            ax.set_title("Zone-level temporal diagnostics (not ground-truth validation)")
            ax.grid(alpha=.25)
            if temporal["zone_id"].nunique()<=12: ax.legend(fontsize="small")
            fig.autofmt_xdate(); fig.tight_layout()
            fig.savefig(out/"temporal_diagnostics.png",dpi=160); plt.close(fig)
        except ImportError:
            pass
    temporal.to_csv(out/"temporal_diagnostics.csv",index=False)
    report={"n_scenes":len(scene_rows),"n_zones":len(zones),"n_zone_scene_records":len(zone_rows),
        "quantile_method":"uniform random-priority reservoir sample; exact when accepted pixels <= reservoir_size",
        "reservoir_size_per_zone":reservoir_size,"negative_control_types":sorted(NEGATIVE_CONTROL_TYPES),
        "temporal_method":"date-sorted first differences; no interpolation or gap filling",
        "interpretation":"descriptive transfer/plausibility diagnostics only; no CWC ground-truth accuracy is estimated"}
    (out/"summary.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs",nargs="+",type=Path,required=True)
    p.add_argument("--zones-geojson",type=Path); p.add_argument("--out",type=Path,required=True)
    p.add_argument("--reservoir-size",type=int,default=RESERVOIR_SIZE)
    a=p.parse_args()
    print(json.dumps(summarize(a.runs,a.out,a.zones_geojson,a.reservoir_size),indent=2))
if __name__=="__main__": main()
