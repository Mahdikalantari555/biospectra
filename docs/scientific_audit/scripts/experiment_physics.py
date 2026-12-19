#!/usr/bin/env python3
"""Audit forward invariants and v4/v5 band differences on experiments' model.

Uses the SAME prosail package for forward and decomposition: this is not an
independent implementation. Input SRFs are separately supplied converted CSVs.
"""
import argparse
import hashlib
import importlib.util
import json
import platform
import sys
from pathlib import Path
import numpy as np
import prosail
import scipy

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('audit_experiment02', ROOT/'experiments/02_constrained_inversion/src/experiment.py')
exp = importlib.util.module_from_spec(spec); spec.loader.exec_module(exp)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--v4-dir', type=Path, required=True)
    ap.add_argument('--v5-dir', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--seed', type=int, default=9813)
    ap.add_argument('--samples', type=int, default=48)
    a = ap.parse_args()
    if a.out.exists(): raise FileExistsError(a.out)
    rng = np.random.default_rng(a.seed)
    srfs = {version: {p: exp.load_srf(directory/f'srf_{p}_msi_v5.csv') for p in ('s2a','s2b','s2c')}
            for version, directory in [('v4',a.v4_dir),('v5',a.v5_dir)]}
    ranges = exp.PARAMETER_RANGES
    extrema = {'min_leaf_R':1., 'max_leaf_R':0., 'min_leaf_T':1., 'max_leaf_T':0.,
               'max_leaf_R_plus_T':0.,'min_canopy_R':1.,'max_canopy_R':0.,
               'max_decomposition_abs_error':0.,'max_bare_soil_abs_error':0.,
               'max_reciprocity_abs_error':0.}
    changes = {p: {b: [] for b in exp.BANDS} for p in ('s2a','s2b','s2c')}
    max_fisher_error = 0.
    jac_cond = []
    for _ in range(a.samples):
        p = {n:float(rng.uniform(lo,hi)) for n,(lo,hi) in ranges.items()}
        wave, r, t = prosail.run_prospect(p['N'],p['Cab'],8.,0.,p['Cw'],p['Cm'],prospect_version='5')
        canopy = exp.run_prosail(p)
        for name, v in [('min_leaf_R', r.min()), ('min_leaf_T',t.min()), ('min_canopy_R',canopy.min())]:
            extrema[name] = min(extrema[name],float(v))
        for name, v in [('max_leaf_R',r.max()),('max_leaf_T',t.max()), ('max_leaf_R_plus_T',(r+t).max()), ('max_canopy_R',canopy.max())]:
            extrema[name] = max(extrema[name],float(v))
        opts = dict(lai=p['LAI'],lidfa=p['lidfa'],hspot=p['hspot'],tts=30.,tto=0.,psi=0.,typelidf=2,factor='SDR',rsoil=1.,psoil=p['psoil'])
        decomposed = prosail.run_sail(r,t,**opts)
        soil = p['psoil']*prosail.spectral_lib.soil.rsoil1+(1-p['psoil'])*prosail.spectral_lib.soil.rsoil2
        zero = prosail.run_sail(r,t,**{**opts, 'lai':0.})
        rec1 = prosail.run_sail(r,t,**{**opts, 'tts':25., 'tto':40., 'psi':55.})
        rec2 = prosail.run_sail(r,t,**{**opts, 'tts':40., 'tto':25., 'psi':55.})
        for key, v in [('max_decomposition_abs_error',np.max(np.abs(canopy-decomposed))),('max_bare_soil_abs_error',np.max(np.abs(zero-soil))),('max_reciprocity_abs_error',np.max(np.abs(rec1-rec2)))]:
            extrema[key] = max(extrema[key],float(v))
        for sat in changes:
            v4 = srfs['v4'][sat]; v5 = srfs['v5'][sat]
            if list(v4) != list(v5): raise RuntimeError('inconsistent band order')
            d = exp.convolve_spectra(wave,canopy,v5)[0]-exp.convolve_spectra(wave,canopy,v4)[0]
            for band,x in zip(v4,d): changes[sat][band].append(float(x))
        theta=np.array([p[n] for n in exp.PARAMS]); jac=exp.scaled_jacobian(theta,srfs['v5']['s2a'],list(range(8)))
        diag=exp.jacobian_diagnostics(jac,.001); expected=np.linalg.eigvalsh(jac.T@jac/.001**2)
        max_fisher_error = max(max_fisher_error,float(np.max(np.abs(expected - np.array(diag['fisher_eigenvalues'])))))
        jac_cond.append(diag['condition_number'])
    # Explicit finite-sample invariant gates; tolerances are numerical, not field-accuracy limits.
    for key in ('min_leaf_R','min_leaf_T','min_canopy_R'):
        if not np.isfinite(extrema[key]) or extrema[key] < -1e-10:
            raise RuntimeError(f'{key} outside tested physical bound: {extrema[key]}')
    for key in ('max_leaf_R','max_leaf_T','max_leaf_R_plus_T','max_canopy_R'):
        if not np.isfinite(extrema[key]) or extrema[key] > 1 + 1e-10:
            raise RuntimeError(f'{key} outside tested physical bound: {extrema[key]}')
    for key in ('max_decomposition_abs_error','max_bare_soil_abs_error','max_reciprocity_abs_error'):
        if not np.isfinite(extrema[key]) or extrema[key] > 1e-10:
            raise RuntimeError(f'{key} exceeds numerical tolerance: {extrema[key]}')
    changes = {p:{band:{'mean_signed':float(np.mean(v)),'max_abs':float(np.max(np.abs(v)))} for band,v in bands.items()} for p,bands in changes.items()}
    output = {'seed':a.seed,'samples':a.samples,'python':sys.version,'platform':platform.platform(),
              'versions':{'prosail':prosail.__version__,'numpy':np.__version__,'scipy':scipy.__version__},
              'srf_files': {v:{p:hashlib.sha256((d/f'srf_{p}_msi_v5.csv').read_bytes()).hexdigest() for p in changes} for v,d in [('v4',a.v4_dir),('v5',a.v5_dir)]},
              'extrema':extrema,'fisher_eigenvalue_max_abs_error':max_fisher_error,
              'jacobian_condition_numbers':jac_cond,'srf_v5_minus_v4':changes}
    a.out.parent.mkdir(parents=True,exist_ok=True); a.out.write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    print(json.dumps(extrema,indent=2)); print('max Fisher diff',max_fisher_error)
    for sat in changes:
        print(sat, max((v['max_abs'],b) for b,v in changes[sat].items()))

if __name__ == '__main__': main()
