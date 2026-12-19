#!/usr/bin/env python3
"""Exploratory measured-leaf PROSPECT-5 fit on a local LOPEX93 mirror.

This is a leaf-level measured-data diagnostic, not independent Sentinel-2,
canopy, sugarcane or field validation. LOPEX informed model development.
Example: python .../lopex_leaf_check.py --dataset /tmp/lopexaudit/repo/lopex --out /tmp/lopex-results.json
"""
import argparse, hashlib, json, platform, subprocess, sys
from pathlib import Path
import numpy as np
import pandas as pd
import prosail
import scipy
from scipy.optimize import least_squares


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dataset',type=Path,required=True); ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    df=pd.read_csv(a.dataset/'metadata.csvy',comment='#')
    records=[]; excluded=[]
    for row in df.to_dict(orient='records'):
        obsid=row['observation_id']; path=a.dataset/'spectra'/f'{obsid}.csvy'
        if not path.is_file() or not np.isfinite(row['leaf_water_thickness']):
            excluded.append({'id':obsid,'reason':'missing spectrum or EWT'}); continue
        raw=path.read_text(encoding='utf8'); types=[]
        reading=False
        for line in raw.splitlines():
            if line == '#spectra_types:': reading=True; continue
            if reading and line.startswith('#- '): types.append(line[3:].strip()); continue
            if reading: break
        spec=pd.read_csv(path,comment='#'); wl=spec['wavelengths'].to_numpy(dtype=float)
        if len(types) != len(spec.columns)-1 or not {'R','T'}.issubset(types) or not np.array_equal(wl, np.arange(400,2501)):
            excluded.append({'id':obsid,'reason':'unsupported wavelength grid or spectra labels'});continue
        vals=spec.iloc[:,1:].to_numpy(dtype=float)
        r=np.mean(vals[:,np.array(types)=='R'],axis=1); t=np.mean(vals[:,np.array(types)=='T'],axis=1)
        mask=(wl>=400)&(wl<=2400)&np.isfinite(r)&np.isfinite(t)
        if mask.sum()!=2001:
            excluded.append({'id':obsid,'reason':'missing nonfinite spectra in analysis window'});continue
        # Broad non-sugarcane-specific bounds. Do not fix nuisance to known truth.
        low=np.array([0.8,0.,0.,.0001,.0001]); high=np.array([3.,100.,30.,.05,.03])
        x0=np.array([1.5,40.,8.,.015,.008])
        for kind in ('R_only','R_and_T'):
            def residual(x):
                _, pr,pt=prosail.run_prospect(x[0],x[1],x[2],0.,x[3],x[4],prospect_version='5')
                v=[pr[mask]-r[mask]]
                if kind=='R_and_T': v.append(pt[mask]-t[mask])
                return np.concatenate(v)
            fit=least_squares(residual,x0,bounds=(low,high),x_scale='jac',max_nfev=250)
            records.append({'id':obsid, 'kind':kind, 'success':bool(fit.success),'nfev':fit.nfev,
                            'truth_cw':float(row['leaf_water_thickness']), 'pred_cw':float(fit.x[3]),
                            'fit_rmse':float(np.sqrt(np.mean(fit.fun**2))),
                            'at_any_bound':bool(np.any(np.isclose(fit.x,low,atol=1e-6,rtol=0)|np.isclose(fit.x,high,atol=1e-6,rtol=0)))})
    summary={}
    for kind in ('R_only','R_and_T'):
        rs=[r for r in records if r['kind']==kind]; y=np.array([r['truth_cw'] for r in rs]); pred=np.array([r['pred_cw'] for r in rs]); d=pred-y
        summary[kind]={'n':len(rs),'successes':sum(r['success'] for r in rs), 'bound_count':sum(r['at_any_bound'] for r in rs),
                       'cw_bias_g_cm2':float(np.mean(d)),'cw_mae_g_cm2':float(np.mean(abs(d))),
                       'cw_rmse_g_cm2':float(np.sqrt(np.mean(d*d))),'cw_r2':float(1-np.sum(d*d)/np.sum((y-np.mean(y))**2)),
                       'mean_fit_rmse':float(np.mean([r['fit_rmse'] for r in rs]))}
    sha=hashlib.sha256((a.dataset/'metadata.csvy').read_bytes()).hexdigest()
    try: commit=subprocess.check_output(['git','-C',str(a.dataset),'rev-parse','HEAD'],text=True).strip()
    except (OSError,subprocess.CalledProcessError): commit='unknown'
    output={'source':'https://github.com/ashiklom/spectra_db/tree/'+commit+'/lopex',
            'source_commit':commit,'metadata_sha256':sha,'excluded':excluded,'summary':summary,'records':records,
            'versions':{'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'pandas':pd.__version__,'scipy':scipy.__version__,'prosail':prosail.__version__}}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary,indent=2)); print('excluded',len(excluded))

if __name__=='__main__': main()
