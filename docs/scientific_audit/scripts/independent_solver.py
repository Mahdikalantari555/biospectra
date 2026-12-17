#!/usr/bin/env python3
"""Compare prosail with separately maintained pypro4sail and stress inversion.

The models share published equations and may share ancestry; agreement is
numerical cross-implementation evidence, not independent physical validation.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, platform, subprocess, sys
from pathlib import Path
import numpy as np
import prosail
import scipy

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('audit_exp02',ROOT/'experiments/02_constrained_inversion/src/experiment.py')
exp=importlib.util.module_from_spec(spec); spec.loader.exec_module(exp)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference-root',type=Path,required=True)
    ap.add_argument('--srf',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--seed',type=int,default=73281);ap.add_argument('--samples',type=int,default=24)
    a=ap.parse_args()
    if a.out.exists():raise FileExistsError(a.out)
    sys.path.insert(0,str(a.reference_root))
    from pypro4sail import four_sail, prospect
    rng=np.random.default_rng(a.seed);srf=exp.load_srf(a.srf); records=[]
    maxima={'leaf_D_R_abs':0.,'leaf_D_T_abs':0.,'foursail_P5_abs':0.,'foursail_D_abs':0.}
    for i in range(a.samples):
        p={name:float(rng.uniform(lo,hi)) for name,(lo,hi) in exp.PARAMETER_RANGES.items()}
        p['LAI']=float(rng.uniform(.4,2.) if i<a.samples//2 else rng.uniform(4.,6.))
        angle=15. if i%2==0 else 5.
        soil=p['psoil']*prosail.spectral_lib.soil.rsoil1+(1-p['psoil'])*prosail.spectral_lib.soil.rsoil2
        lidf=four_sail.calc_lidf_campbell(p['lidfa'])
        def ref_canopy(r,t,tts=30.,rsoil=soil):
            return np.asarray(four_sail.foursail(p['LAI'],p['hspot'],lidf,tts,angle,35.,r,t,rsoil)[17])
        leaf5=prosail.run_prospect(p['N'],p['Cab'],8.,0.,p['Cw'],p['Cm'],prospect_version='5')
        leafd=prosail.run_prospect(p['N'],p['Cab'],8.,0.,p['Cw'],p['Cm'],ant=15.,prospect_version='D')
        refd=prospect.prospectd(p['N'],p['Cab'],8.,0.,p['Cw'],p['Cm'],15.)
        maxima['leaf_D_R_abs']=max(maxima['leaf_D_R_abs'],float(np.max(np.abs(leafd[1]-refd[1]))))
        maxima['leaf_D_T_abs']=max(maxima['leaf_D_T_abs'],float(np.max(np.abs(leafd[2]-refd[2]))))
        for key,leaf in [('foursail_P5_abs',leaf5),('foursail_D_abs',leafd)]:
            can=prosail.run_sail(leaf[1],leaf[2],p['LAI'],p['lidfa'],p['hspot'],30.,angle,35.,rsoil0=soil)
            maxima[key]=max(maxima[key],float(np.max(np.abs(can-ref_canopy(leaf[1],leaf[2])))))
        # Shifted independent implementation: D, anthocyanin 15, solar 40,
        # brightness 1.15, viewing 5/15 deg (inverse fixes nadir), 8% bare soil.
        soilshift=1.15*soil
        reflected=ref_canopy(refd[1],refd[2],tts=40.,rsoil=soilshift)
        spectrum=.92*reflected+.08*soilshift
        bands=exp.convolve_spectra(exp.WAVELENGTH_NM,spectrum,srf)[0]
        obs=bands+rng.normal(0.,.001,len(bands))
        fit=exp.invert_case(obs,srf,p,'C',noise_std=.001,prior_strength=.2,max_nfev=300)
        records.append({'regime':'open' if i<a.samples//2 else 'dense','success':fit['success'],
                        'cw_true':p['Cw'],'cw_est':fit['estimates']['Cw'],
                        'cab_true':p['Cab'],'cab_est':fit['estimates']['Cab'],'nfev':fit['nfev']})
    summaries={}
    for regime in ('open','dense'):
        rs=[r for r in records if r['regime']==regime]
        row={'n':len(rs),'successes':sum(r['success'] for r in rs)}
        for t in ('cw','cab'):
            y=np.array([r[t+'_true'] for r in rs]);z=np.array([r[t+'_est'] for r in rs]);d=z-y
            row[t]={'bias':float(d.mean()),'mae':float(np.abs(d).mean()),'rmse':float(np.sqrt(np.mean(d*d))),
                    'r2':float(1-np.sum(d*d)/np.sum((y-y.mean())**2))}
        summaries[regime]=row
    refsha=subprocess.check_output(['git','-C',str(a.reference_root),'rev-parse','HEAD'],text=True).strip()
    out={'reference':'https://github.com/hectornieto/pypro4sail','reference_commit':refsha,
         'seed':a.seed,'samples':a.samples,'srf_sha256':hashlib.sha256(a.srf.read_bytes()).hexdigest(),
         'versions':{'python':sys.version,'platform':platform.platform(),'prosail':prosail.__version__,
                     'numpy':np.__version__,'scipy':scipy.__version__},
         'max_abs_differences':maxima,'summaries':summaries,'records':records}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'max_abs_differences':maxima,'summaries':summaries},indent=2))

if __name__=='__main__':main()
