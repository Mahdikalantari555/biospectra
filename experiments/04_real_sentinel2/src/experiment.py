"""Experiment 04: real Sentinel-2 L2A pixel-wise PROSAIL-D retrieval."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rasterio
from rasterio.enums import Resampling
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"shared"))
from retrieval_core import load_srf,invert_hierarchical,cwc_kg_m2,write_json,BANDS

def run(args):
    srf=load_srf(args.srf)
    geom=json.loads(args.geometry.read_text(encoding="utf-8"))
    required=("tts","tto","psi")
    if any(k not in geom for k in required): raise ValueError(f"geometry JSON must define {required}")
    with rasterio.open(args.reflectance) as src:
        if src.count!=10: raise ValueError(f"Expected 10 bands in order {BANDS}; got {src.count}")
        profile=src.profile.copy(); h,w=src.height,src.width
        if args.max_pixels and args.max_pixels>0:
            rng=np.random.default_rng(args.seed)
            valid=np.ones((h,w),bool)
            for _,win in src.block_windows(1):
                pass
            # Random, deterministic pilot sample; unselected pixels remain nodata.
            total=h*w; chosen=np.sort(rng.choice(total,min(args.max_pixels,total),replace=False))
            selected=np.zeros(total,bool); selected[chosen]=True; selected=selected.reshape(h,w)
        else: selected=np.ones((h,w),bool)
        cube=src.read(out_dtype="float32")
        nodata=src.nodata
        mask=np.all(np.isfinite(cube),axis=0)
        if nodata is not None: mask &= np.all(cube!=nodata,axis=0)
        # Input must already be BOA surface reflectance (unitless); do not apply offsets twice.
        mask &= np.all((cube>=-0.1)&(cube<=1.2),axis=0)
        mask &= selected
        out_arrays=np.full((5,h,w),np.nan,dtype=np.float32)
        coords=np.argwhere(mask)
        for count,(row,col) in enumerate(coords):
            obs=cube[:,row,col].astype(float)
            result=invert_hierarchical(obs,srf,geometry=geom,noise_sigma=args.noise_sigma,
                n_starts=args.starts,seed=args.seed+count,prior_scale=args.prior_scale)
            est=result["estimates"]; cw=est["cw"]; lai=est["lai"]
            out_arrays[:,row,col]=[cw,lai,cwc_kg_m2(cw,lai),
                result["uncertainty_local_se"].get("cw",np.nan),result["spectral_rmse"]]
            if args.progress_every and (count+1)%args.progress_every==0:
                print(f"Retrieved {count+1}/{len(coords)} pixels")
        profile.update(count=5,dtype="float32",nodata=-9999.0,compress="deflate",
                       descriptions=("Cw_cm","LAI","CWC_kg_m2","Cw_local_SE_cm","spectral_RMSE"))
        out=Path(args.out); out.mkdir(parents=True,exist_ok=False)
        output=out/"retrieval_maps.tif"
        with rasterio.open(output,"w",**profile) as dst:
            for i,name in enumerate(profile["descriptions"]):
                arr=out_arrays[i].copy(); arr[~np.isfinite(arr)]=-9999.0
                dst.write(arr, i+1); dst.set_band_description(i+1,name)
            dst.update_tags(experiment="04_real_sentinel2",target="PROSPECT-D Cw",
                input_reflectance="BOA surface reflectance, unitless; offsets must already be applied once",
                cwc_formula="Cw_cm * LAI * 10; leaf water only; excludes stem/sheath")
        # Quick-look maps, sampled cells only.
        names=("Cw (cm)","LAI","CWC (kg m-2)","Cw local SE (cm)","Spectral RMSE")
        for i,name in enumerate(names):
            fig,ax=plt.subplots(figsize=(7,5)); im=ax.imshow(out_arrays[i],interpolation="nearest")
            ax.set_title(name); ax.set_axis_off(); fig.colorbar(im,ax=ax,shrink=.75)
            fig.tight_layout(); fig.savefig(out/f"{i+1}_{name.split()[0].lower()}_map.png",dpi=150); plt.close(fig)
        meta={"experiment":"04_real_sentinel2","input":str(args.reflectance),
          "srf":str(args.srf),"bands":list(BANDS),"geometry":geom,
          "pixels_retrieved":int(len(coords)),"pixels_total":int(h*w),
          "pilot_max_pixels":int(args.max_pixels),"noise_sigma_absolute_reflectance":args.noise_sigma,
          "outputs":["retrieval_maps.tif","Cw/LAI/CWC/uncertainty/spectral-fit quicklook maps"],
          "validation_status":"No retrieval RMSE or accuracy claim without independent field EWT/CWC reference.",
          "limitations":["Input stack must be co-registered 20 m BOA reflectance in specified band order.",
            "Cloud/shadow/snow/saturation masking must be applied or supplied as a valid-data mask before this run.",
            "Geometry values must follow PROSAIL relative-azimuth convention.",
            "CWC assumes Cw in cm and one-sided LAI; excludes stems and sheaths.",
            "Local covariance SE is approximate and is not a calibrated posterior interval."]}
        write_json(out/"run_metadata.json",meta)
        print(json.dumps(meta,indent=2))

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reflectance",type=Path,required=True,help="10-band co-registered BOA reflectance GeoTIFF")
    p.add_argument("--srf",type=Path,required=True)
    p.add_argument("--geometry",type=Path,required=True,help="JSON with tts,tto,psi in degrees")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--max-pixels",type=int,default=1000,help="deterministic pilot cap; 0 means all valid pixels")
    p.add_argument("--starts",type=int,default=2)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--noise-sigma",type=float,default=.001)
    p.add_argument("--prior-scale",type=float,default=.35)
    p.add_argument("--progress-every",type=int,default=100)
    return p
if __name__=="__main__": run(parser().parse_args())
