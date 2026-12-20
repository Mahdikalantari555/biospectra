"""Experiment 09: QA-controlled Sentinel-2 L2A transfer without ground-truth CWC."""
from __future__ import annotations
import argparse, hashlib, json, sys, time
from contextlib import ExitStack
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3]
E6=ROOT/"experiments/06_water_index_discovery"
sys.path.insert(0,str(E6/"src")); sys.path.insert(0,str(ROOT/"experiments/shared"))
import experiment as e
from paired_robustness import reconstruct_candidate,predict_candidate,load_ndmi_calibration,predict_ndmi
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

BANDS=("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
SCL_NODATA_OR_SATURATED=(0,1)
SCL_CLOUD_OR_DARK=(2,3,8,9,10,11)
SCL_CLOUD_CORE=(3,8,9,10,11)
REASON={"accepted":0,"invalid_or_nodata":1,"scl_cloud_shadow_snow":2,"cloud_edge_buffer":3,"ood_abstention":4}

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""): h.update(chunk)
    return h.hexdigest()
def inventory(root):
    root=Path(root)
    if not root.exists(): raise FileNotFoundError(root)
    return sorted(str(p) for p in root.rglob("*") if p.is_file() and
        (p.name.lower() in {"manifest.safe","mtd_msil2a.xml"} or p.suffix.lower() in {".tif",".tiff",".jp2"}))
def _validate_metadata(meta):
    required=("product_id","sensing_time","platform","processing_baseline","quantification_value","offsets")
    missing=[k for k in required if k not in meta]
    if missing: raise ValueError(f"Metadata missing required fields: {missing}")
    if meta["platform"] not in ("S2A","S2B","S2C"): raise ValueError("platform must be S2A/S2B/S2C")
    q=float(meta["quantification_value"])
    if not np.isfinite(q) or q<=0: raise ValueError("quantification_value must be finite and positive")
    offsets=meta["offsets"]
    if not isinstance(offsets,dict) or any(b not in offsets for b in BANDS): raise ValueError("offsets must contain all ten bands")
    for band in BANDS:
        if not np.isfinite(float(offsets[band])): raise ValueError(f"Non-finite BOA offset for {band}")
    return q
def run(a):
    try: import rasterio
    except ImportError as ex: raise RuntimeError("Install rasterio in micromamba geo") from ex
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    from rasterio.windows import Window
    from scipy.ndimage import binary_dilation
    t0=time.monotonic(); meta=json.loads(a.metadata.read_text(encoding="utf-8")); quant=_validate_metadata(meta)
    if set(a.bands)!=set(BANDS): raise ValueError(f"bands mapping must contain exactly {BANDS}")
    for band,path in a.bands.items():
        if not Path(path).is_file(): raise FileNotFoundError(f"{band}: {path}")
    if a.scl and not a.scl.is_file(): raise FileNotFoundError(a.scl)
    candidate_path=a.candidate; baseline_path=a.baseline; detector_path=a.detector
    if not candidate_path.is_file() or not baseline_path.is_file() or not detector_path.is_file():
        raise FileNotFoundError("Frozen candidate, baseline and Experiment 08 detector bundle are required")
    srf_path=a.srf or ROOT/f"experiments/shared/sentinel2_srf_v5/srf_v5_{meta['platform'].lower()}_msi.csv"
    if not srf_path.is_file(): raise FileNotFoundError(f"Platform SRF not found: {srf_path}")
    bundle=np.load(detector_path,allow_pickle=False)
    if "bundle_version" not in bundle or str(bundle["bundle_version"].item())!="1.0": raise ValueError("Unsupported or unversioned Experiment 08 detector bundle")
    if "feature_schema_version" not in bundle or str(bundle["feature_schema_version"].item())!="s2_l2a_10band_8index_v1": raise ValueError("Unsupported detector feature schema version")
    expected_candidate=str(bundle["candidate_sha256"].item())
    expected_baseline=str(bundle["baseline_sha256"].item())
    expected_srf=str(bundle["srf_sha256"].item()) if "srf_sha256" in bundle else None
    if sha256(candidate_path)!=expected_candidate: raise ValueError("Detector bundle candidate hash does not match the supplied frozen candidate")
    if sha256(baseline_path)!=expected_baseline: raise ValueError("Detector bundle NDMI calibration hash does not match the supplied baseline")
    selected_srf_hash=sha256(srf_path)
    if meta["platform"]=="S2A" and expected_srf and selected_srf_hash!=expected_srf:
        raise ValueError("S2A scene SRF does not match the SRF used to train the Experiment 08 detector")
    train=np.asarray(bundle["train_features"],float); mean=np.asarray(bundle["mean"],float); scale=np.asarray(bundle["scale"],float)
    threshold=float(bundle["threshold"])
    expected_features=[f"R_{b}" for b in BANDS]+list(e.build_indices(np.full((1,10),0.2)).columns)
    if "feature_names" not in bundle or list(bundle["feature_names"].astype(str))!=expected_features:
        raise ValueError("Detector bundle feature schema does not match the Experiment 09 band/index contract")
    if "detector_name" not in bundle or str(bundle["detector_name"].item())!="knn_10":
        raise ValueError("Experiment 09 requires the frozen kNN detector bundle")
    if train.ndim!=2 or train.shape[1]!=len(expected_features) or train.shape[1]!=len(mean) or len(mean)!=len(scale) or not np.isfinite(train).all() or not np.isfinite(mean).all() or not np.isfinite(scale).all() or np.any(scale<=0) or not np.isfinite(threshold):
        raise ValueError("Invalid detector bundle feature/scaler dimensions or threshold")
    scaler=StandardScaler(); scaler.mean_=mean; scaler.scale_=scale; scaler.var_=scale**2; scaler.n_features_in_=len(mean)
    nn=NearestNeighbors(n_neighbors=min(10,len(train))).fit(train)
    cand=reconstruct_candidate(candidate_path); intercept,slope=load_ndmi_calibration(baseline_path)
    out=Path(a.out).resolve(); out.mkdir(parents=True,exist_ok=False)
    counts={"pixels":0,"accepted":0,"invalid_or_nodata":0,"scl_masked":0,"cloud_edge_buffered":0,"ood_abstained":0}
    cwc_min=np.inf; cwc_max=-np.inf
    source_checksums={}
    with ExitStack() as stack:
        src={b:stack.enter_context(rasterio.open(a.bands[b])) for b in BANDS}
        ref=src["B11"]
        if ref.crs is None: raise ValueError("B11 reference grid has no CRS")
        grid_meta={"crs":str(ref.crs),"transform":list(ref.transform),"width":ref.width,"height":ref.height,"resolution_m":20}
        if abs(abs(ref.transform.a)-20)>0.05 or abs(abs(ref.transform.e)-20)>0.05:
            raise ValueError(f"B11 analysis grid must be 20 m; got {ref.res}")
        profile=ref.profile.copy()
        profile.update(driver="GTiff",count=1,dtype="float32",nodata=-9999.0,compress="deflate",predictor=3,tiled=True,blockxsize=256,blockysize=256)
        vrt={}
        for band,ds in src.items():
            # Sentinel-2 L2A reserves DN=0 for NO_DATA. Set this explicitly
            # before interpolation: checking for zero only after warping lets
            # bilinear resampling blend zero-valued source pixels into valid
            # reflectance and hides contaminated destination pixels.
            if ds.nodata not in (None, 0, 0.0):
                raise ValueError(f"{band}: unexpected source nodata {ds.nodata}; Sentinel-2 L2A DN=0 must be the sole nodata value")
            vrt[band]=stack.enter_context(WarpedVRT(ds,crs=ref.crs,transform=ref.transform,
                width=ref.width,height=ref.height,resampling=Resampling.bilinear,
                src_nodata=0,nodata=np.nan,dtype="float32"))
        sv=None
        if a.scl:
            scl_src=stack.enter_context(rasterio.open(a.scl))
            sv=stack.enter_context(WarpedVRT(scl_src,crs=ref.crs,transform=ref.transform,
                width=ref.width,height=ref.height,resampling=Resampling.nearest,
                src_nodata=scl_src.nodata,nodata=0))
        out_profiles={
            "cwc":{**profile,"dtype":"float32","nodata":-9999.0},
            "domain_score":{**profile,"dtype":"float32","nodata":-9999.0},
            "ndmi":{**profile,"dtype":"float32","nodata":-9999.0},
            "reason":{**profile,"dtype":"uint8","nodata":255,"predictor":2},
            "accepted":{**profile,"dtype":"uint8","nodata":255,"predictor":2},
        }
        outputs={name:stack.enter_context(rasterio.open(out/f"{name}.tif","w",**prof)) for name,prof in out_profiles.items()}
        for name,ds in outputs.items():
            ds.update_tags(product_id=str(meta["product_id"]),sensing_time=str(meta["sensing_time"]),
                experiment="09_real_sentinel2",candidate_sha256=sha256(candidate_path),
                units={"cwc":"kg m-2","domain_score":"standardized kNN distance","ndmi":"dimensionless",
                       "reason":"categorical code","accepted":"boolean"}[name])
        outputs["reason"].update_tags(reason_codes=json.dumps(REASON))
        for _,window in ref.block_windows(1):
            bands=[]; invalid=np.zeros((int(window.height),int(window.width)),bool)
            for band in BANDS:
                arr=vrt[band].read(1,window=window,masked=True).astype("float32")
                mask=np.ma.getmaskarray(arr)
                dn=np.asarray(arr.filled(np.nan),dtype="float32")
                rho=(dn+float(meta["offsets"][band]))/quant
                invalid|=mask|(~np.isfinite(rho))|(dn==0)  # Sentinel-2 L2A DN=0 is NO_DATA even if the raster driver omits nodata metadata.
                bands.append(rho)
            cube=np.stack(bands,axis=-1); shape=cube.shape[:2]; flat=cube.reshape(-1,10)
            finite=np.isfinite(flat).all(axis=1)
            bad=invalid.reshape(-1)|(~finite)
            safe_for_range=np.where(np.isfinite(flat),flat,0)
            bad|=(safe_for_range.min(axis=1)<-0.1)|(safe_for_range.max(axis=1)>1.2)
            scl_mask=np.zeros(len(flat),bool); edge_mask=np.zeros(len(flat),bool)
            if sv is not None:
                scl=sv.read(1,window=window).reshape(-1)
                scl_mask=np.isin(scl,SCL_NODATA_OR_SATURATED+SCL_CLOUD_OR_DARK)
                if a.cloud_buffer_pixels>0:
                    # Halo prevents cloud dilation seams at raster block boundaries.
                    row0=int(window.row_off); col0=int(window.col_off)
                    row1=row0+int(window.height); col1=col0+int(window.width)
                    r0=max(0,row0-a.cloud_buffer_pixels); c0=max(0,col0-a.cloud_buffer_pixels)
                    r1=min(ref.height,row1+a.cloud_buffer_pixels); c1=min(ref.width,col1+a.cloud_buffer_pixels)
                    halo=Window(c0,r0,c1-c0,r1-r0)
                    halo_scl=sv.read(1,window=halo)
                    halo_core=np.isin(halo_scl,SCL_CLOUD_CORE)
                    buffered=binary_dilation(halo_core,iterations=a.cloud_buffer_pixels)
                    local=buffered[row0-r0:row1-r0,col0-c0:col1-c0]
                    edge_mask=local.reshape(-1)&(~np.isin(scl,SCL_CLOUD_CORE))
            valid=~(bad|scl_mask|edge_mask)
            score=np.full(len(flat),np.nan); prediction=np.full(len(flat),np.nan); ndmi=np.full(len(flat),np.nan)
            if valid.any():
                reflectance=flat[valid]
                idx=e.build_indices(reflectance)
                feat=np.column_stack([reflectance,idx.to_numpy(float)])
                feat_scaled=scaler.transform(feat)
                local_score=nn.kneighbors(feat_scaled)[0][:,-1]
                score[valid]=local_score
                accepted_local=local_score<=threshold
                valid_indices=np.flatnonzero(valid)
                accepted_indices=valid_indices[accepted_local]
                if len(accepted_indices):
                    prediction[accepted_indices]=predict_candidate(cand,flat[accepted_indices])
                    ndmi[accepted_indices]=predict_ndmi(flat[accepted_indices],intercept,slope)
            reason=np.full(len(flat),REASON["accepted"],dtype=np.uint8)
            reason[bad]=REASON["invalid_or_nodata"]
            reason[scl_mask]=REASON["scl_cloud_shadow_snow"]
            reason[edge_mask]=REASON["cloud_edge_buffer"]
            reason[valid&(score>threshold)]=REASON["ood_abstention"]
            accepted=np.isfinite(prediction)
            accepted_output=np.where(valid,accepted.astype(np.uint8),255).astype(np.uint8)
            reason[~accepted&(reason==0)]=REASON["ood_abstention"]
            counts["pixels"]+=len(flat); counts["accepted"]+=int(accepted.sum())
            # QA counts follow the final reason raster's precedence and are mutually exclusive.
            counts["invalid_or_nodata"]+=int((reason==REASON["invalid_or_nodata"]).sum())
            counts["scl_masked"]+=int((reason==REASON["scl_cloud_shadow_snow"]).sum())
            counts["cloud_edge_buffered"]+=int((reason==REASON["cloud_edge_buffer"]).sum())
            counts["ood_abstained"]+=int((reason==REASON["ood_abstention"]).sum())
            if accepted.any():
                cwc_min=min(cwc_min,float(np.min(prediction[accepted])))
                cwc_max=max(cwc_max,float(np.max(prediction[accepted])))
            arrays={"cwc":prediction,"domain_score":score,"ndmi":ndmi,
                "reason":reason.astype(float),"accepted":accepted_output.astype(float)}
            for name,arr in arrays.items():
                nodata=255 if name=="reason" else (-9999.0 if name!="accepted" else 255)
                values=np.where(np.isfinite(arr),arr,nodata).reshape(shape)
                dtype="uint8" if name in ("reason","accepted") else "float32"
                outputs[name].write(values.astype(dtype),1,window=window)
    geometry_keys=("mean_sun_zenith_angle","mean_sun_azimuth_angle","mean_viewing_incidence_angles","viewing_geometry","tile_id","utm_zone")
    geometry={k:meta[k] for k in geometry_keys if k in meta}
    input_files={**{b:str(Path(p).resolve()) for b,p in a.bands.items()}}
    if a.scl: input_files["SCL"]=str(Path(a.scl).resolve())
    if not a.skip_input_hashes:
        source_checksums={k:sha256(v) for k,v in input_files.items()}
    result={"experiment":"09_real_sentinel2","status":"real_satellite_transfer_no_ground_truth",
        "metadata":meta,"geometry_provenance":geometry,"geometry_correction_applied":False,
        "band_order":list(BANDS),"analysis_grid":{"reference_band":"B11",**grid_meta},
        "resampling":{"reflectance":"bilinear once to B11 grid","SCL":"nearest neighbour",
            "cloud_edge_buffer_pixels":a.cloud_buffer_pixels},
        "scaling":"BOA reflectance=(DN+BOA_ADD_OFFSET)/QUANTIFICATION_VALUE",
        "srf":{"path":str(srf_path),"sha256":selected_srf_hash,"detector_training_sha256":expected_srf,
            "platform":meta["platform"],"candidate_discovery_platform":"S2A"},
        "candidate_sha256":sha256(candidate_path),"baseline_sha256":sha256(baseline_path),
        "detector_sha256":sha256(detector_path),"detector_threshold":threshold,
        "input_files":input_files,"input_sha256":source_checksums,
        "reason_codes":REASON,"counts":counts,"accepted_fraction":counts["accepted"]/max(1,counts["pixels"]),
        "accepted_cwc_min_kg_m2":None if not np.isfinite(cwc_min) else cwc_min,
        "accepted_cwc_max_kg_m2":None if not np.isfinite(cwc_max) else cwc_max,
        "scl_available":a.scl is not None,"elapsed_seconds":time.monotonic()-t0,
        "limitations":["No CWC ground truth: no accuracy or crop-specific calibration claim.",
        "Without SCL, cloud/shadow/snow QA is incomplete.","No pixel-level viewing-angle correction; supplied geometry is provenance only.",
        "S2B/S2C use platform SRF provenance but the frozen candidate was discovered with S2A; transfer remains exploratory.",
        "No stem/sheath water; output represents frozen green-leaf canopy CWC model only.",
        "Negative or otherwise implausible predictions are not silently clipped; inspect the output range."]}
    (out/"run_metadata.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bands-json",type=Path); p.add_argument("--metadata",type=Path); p.add_argument("--scl",type=Path)
    p.add_argument("--candidate",type=Path,default=E6/"outputs/main_s2a_20261219/symbolic_candidate.json")
    p.add_argument("--baseline",type=Path,default=E6/"outputs/main_s2a_20261219/baseline_benchmark.csv")
    p.add_argument("--detector",type=Path,required=False); p.add_argument("--srf",type=Path)
    p.add_argument("--cloud-buffer-pixels",type=int,default=2); p.add_argument("--skip-input-hashes",action="store_true")
    p.add_argument("--out",type=Path); p.add_argument("--inventory",type=Path)
    a=p.parse_args()
    if a.inventory:
        print(json.dumps(inventory(a.inventory),indent=2)); return
    if not a.bands_json or not a.metadata or not a.detector or not a.out: p.error("--bands-json, --metadata, --detector and --out are required unless --inventory is used")
    if a.cloud_buffer_pixels<0: p.error("--cloud-buffer-pixels must be >=0")
    a.bands=json.loads(a.bands_json.read_text(encoding="utf-8"))
    print(json.dumps(run(a),indent=2))
if __name__=="__main__": main()
