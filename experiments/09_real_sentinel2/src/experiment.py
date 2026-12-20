"""Experiment 09: QA-controlled Sentinel-2 L2A BOA transfer; no CWC truth is assumed."""
from __future__ import annotations
import argparse, hashlib, json, sys, time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3]; E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src")); sys.path.insert(0,str(ROOT/"experiments/08_applicability_domain/src"))
import experiment as e
from paired_robustness import reconstruct_candidate,predict_candidate,load_ndmi_calibration,predict_ndmi
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
BANDS=("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
def inventory(root):
    root=Path(root); return sorted(str(p) for p in root.rglob("*") if p.is_file() and (p.name.lower() in {"manifest.safe","mtd_msil2a.xml"} or p.suffix.lower() in {".tif",".tiff"}))
def run(a):
    try: import rasterio
    except ImportError as ex: raise RuntimeError("Install rasterio in micromamba geo") from ex
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    from rasterio.windows import Window
    t=time.monotonic(); meta=json.loads(a.metadata.read_text())
    required=("product_id","sensing_time","platform","processing_baseline","quantification_value","offsets")
    missing=[k for k in required if k not in meta]
    if missing: raise ValueError(f"Metadata missing required fields: {missing}")
    if meta["platform"] not in ("S2A","S2B","S2C"): raise ValueError("platform must be S2A/B/C")
    if float(meta["quantification_value"])<=0 or any(b not in meta["offsets"] for b in BANDS): raise ValueError("Invalid quantification value or incomplete BOA offsets")
    src={b:rasterio.open(a.bands[b]) for b in BANDS}
    scl=rasterio.open(a.scl) if a.scl else None
    ref=src["B11"]; profile=ref.profile.copy(); profile.update(count=1,dtype="float32",nodata=-9999,compress="deflate")
    vrt={}
    for b,ds in src.items():
        vrt[b]=WarpedVRT(ds,crs=ref.crs,transform=ref.transform,width=ref.width,height=ref.height,resampling=Resampling.bilinear)
    sv=WarpedVRT(scl,crs=ref.crs,transform=ref.transform,width=ref.width,height=ref.height,resampling=Resampling.nearest) if scl else None
    cand=reconstruct_candidate(a.candidate); intercept,slope=load_ndmi_calibration(a.baseline)
    bundle=np.load(a.detector); train=bundle["train_features"]; scaler=StandardScaler(); scaler.mean_=bundle["mean"]; scaler.scale_=bundle["scale"]; scaler.var_=scaler.scale_**2; scaler.n_features_in_=len(scaler.mean_)
    nn=NearestNeighbors(n_neighbors=min(10,len(train))).fit(train); threshold=float(bundle["threshold"])
    out=Path(a.out); out.mkdir(parents=True,exist_ok=False)
    outputs={}
    for name in ("cwc","domain_score","ndmi","reason"):
        p=out/f"{name}.tif"; outputs[name]=rasterio.open(p,"w",**{**profile,"dtype":"uint16" if name=="reason" else "float32","nodata":65535 if name=="reason" else -9999})
    totals={"pixels":0,"accepted":0,"invalid":0,"cloud_masked":0}
    for _,window in ref.block_windows(1):
        bands=[]
        for b in BANDS:
            dn=vrt[b].read(1,window=window).astype("float32")
            rho=(dn+float(meta["offsets"][b]))/float(meta["quantification_value"])
            bands.append(rho)
        x=np.stack(bands,axis=-1); shape=x.shape[:2]; flat=x.reshape(-1,10)
        finite=np.isfinite(flat).all(axis=1); bad=(~finite)|(np.nanmin(np.where(np.isfinite(flat),flat,0),axis=1)<-0.1)|(np.nanmax(np.where(np.isfinite(flat),flat,0),axis=1)>1.2)
        cloud=np.zeros(len(flat),bool)
        if sv:
            q=sv.read(1,window=window).reshape(-1); cloud=np.isin(q,[0,1,3,8,9,10,11])
        valid=~(bad|cloud); safe=np.where(np.isfinite(flat),flat,0)
        score=np.full(len(flat),np.nan); pred=np.full(len(flat),np.nan); ndmi=np.full(len(flat),np.nan)
        if valid.any():
            ix=e.build_indices(safe[valid]); feat=np.column_stack([safe[valid],ix.to_numpy(float)])
            score[valid]=nn.kneighbors(scaler.transform(feat))[0][:,-1]
            accepted=valid&(score<=threshold)
            if accepted.any():
                pred[accepted]=predict_candidate(cand,safe[accepted])
                ndmi[accepted]=predict_ndmi(safe[accepted],intercept,slope)
        reason=np.zeros(len(flat),np.uint16); reason[bad]=1; reason[cloud]=2; reason[valid&(score>threshold)]=4
        totals["pixels"]+=len(flat); totals["accepted"]+=int(np.isfinite(pred).sum()); totals["invalid"]+=int(bad.sum()); totals["cloud_masked"]+=int(cloud.sum())
        for name,arr in (("cwc",pred),("domain_score",score),("ndmi",ndmi),("reason",reason.astype(float))):
            outputs[name].write(np.where(np.isfinite(arr),arr,65535 if name=="reason" else -9999).reshape(shape).astype("uint16" if name=="reason" else "float32"),1,window=window)
    for ds in outputs.values(): ds.close()
    for ds in [*src.values(),*vrt.values()]: ds.close()
    if sv: sv.close()
    result={"experiment":"09_real_sentinel2","status":"executed_real_satellite_no_ground_truth","metadata":meta,"band_order":list(BANDS),"analysis_grid":"native B11 20 m","resampling":"bilinear once to B11 grid; SCL nearest-neighbour","scaling":"BOA reflectance=(DN+BOA_ADD_OFFSET)/QUANTIFICATION_VALUE","platform_transfer_note":"Candidate discovered using S2A SRF; S2B/S2C results are exploratory and not sensor-invariant validation.","candidate_sha256":hashlib.sha256(a.candidate.read_bytes()).hexdigest(),"detector_sha256":hashlib.sha256(a.detector.read_bytes()).hexdigest(),"threshold":threshold,"counts":totals,"accepted_fraction":totals["accepted"]/max(1,totals["pixels"]),"elapsed_seconds":time.monotonic()-t,"limitations":["No CWC ground truth: no accuracy or crop-specific calibration claim.","SCL cloud/shadow/snow mask used when supplied; without SCL, cloud QA is incomplete.","No pixel-level viewing-angle correction; record geometry limitation in manifest.","No stem/sheath water; output represents frozen green-leaf canopy CWC model only."]}
    (out/"run_metadata.json").write_text(json.dumps(result,indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--bands-json",type=Path,required=True); p.add_argument("--metadata",type=Path,required=True); p.add_argument("--scl",type=Path); p.add_argument("--candidate",type=Path,default=E6/"outputs/main_s2a_20261219/symbolic_candidate.json"); p.add_argument("--baseline",type=Path,default=E6/"outputs/main_s2a_20261219/baseline_benchmark.csv"); p.add_argument("--detector",type=Path,required=True); p.add_argument("--out",type=Path,required=True); p.add_argument("--inventory",type=Path)
    a=p.parse_args()
    if a.inventory: print(json.dumps(inventory(a.inventory),indent=2)); return
    a.bands=json.loads(a.bands_json.read_text())
    if set(a.bands)!=set(BANDS): p.error(f"bands-json must contain exactly {BANDS}")
    run(a)
if __name__=="__main__": main()
