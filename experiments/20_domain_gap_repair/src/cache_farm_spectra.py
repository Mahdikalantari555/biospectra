#!/usr/bin/env python3
"""Cache farm-mean spectra + geometry for all 96 dates (same protocol as exp19)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path.home()/"workspace/RS/Thesis/biospectra/experiments/19_prior_constrained_inversion/src"))
# reuse loaders from run_real by importing its functions without main
import importlib.util
spec = importlib.util.spec_from_file_location("run_real", Path.home()/"workspace/RS/Thesis/biospectra/experiments/19_prior_constrained_inversion/src/run_real.py")
rr = importlib.util.module_from_spec(spec); spec.loader.exec_module(rr)
OUT = Path(__file__).resolve().parents[1]/"outputs"; OUT.mkdir(exist_ok=True)
scenes = sorted(p for p in rr.S2.iterdir() if p.name.startswith("sentinel_"))
rows=[]; ids_cache={}
for scene in scenes:
    mtl=json.load(open(scene/"MTL.json")); date=mtl["datetime"][:10]
    cube,scl,transform,crs = rr.load_scene(scene)
    key=(cube.shape[:2],str(crs))
    if key not in ids_cache: ids_cache[key]=rr.farm_ids(cube.shape[:2],transform,crs)
    ids,names=ids_cache[key]
    valid=np.isin(scl,[4,5]) & np.isfinite(cube).all(axis=-1)
    flat_ids=ids.ravel(); flat_cube=cube.reshape(-1,10); flat_valid=valid.ravel()
    sel=flat_valid & (flat_ids>0)
    farm_n=np.bincount(flat_ids[sel],minlength=len(names)+1)[1:]
    farm_spec=np.full((len(names),10),np.nan)
    # per-farm spectral sd for B8/B4 (heterogeneity) too
    for b in range(10):
        sums=np.bincount(flat_ids[sel],weights=flat_cube[sel,b],minlength=len(names)+1)[1:]
        ok=farm_n>=20; farm_spec[ok,b]=sums[ok]/farm_n[ok]
    ok=np.isfinite(farm_spec).all(axis=1)
    for i in np.where(ok)[0]:
        row=dict(date=date,scene=scene.name,farm=names[i],ogc=int(i),n_px=int(farm_n[i]),
                 sun_zenith=mtl.get("sun_zenith"),sun_azimuth=mtl.get("sun_azimuth"),
                 platform=mtl.get("platform"))
        for b,name in enumerate(rr.BANDS): row[name]=farm_spec[i,b]
        rows.append(row)
    print(date, ok.sum(), flush=True)
df=pd.DataFrame(rows).sort_values("scene").drop_duplicates(["date","farm"])
df.to_csv(OUT/"farm_spectra.csv",index=False)
print(df.shape, df.date.nunique(), df.farm.nunique())
print(df[["sun_zenith","sun_azimuth"]].describe())
