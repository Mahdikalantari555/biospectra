#!/usr/bin/env python3
"""Reproduce a rank-deficient 2-parameter interval counterexample in exp 02."""
import importlib.util
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('audit_exp02',root/'experiments/02_constrained_inversion/src/experiment.py')
e=importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
# All 10 bands see only one linear combination; infinitely many solutions.
e.forward_bands=lambda p,srf: np.full(10,.2+p['Cw']+.001*p['Cab'])
truth=dict(e.DEFAULT_FIXED); truth.update(Cw=.020,Cab=35.)
result=e.invert_case(e.forward_bands(truth,{}),{},truth,'A',noise_std=.001)
print('true Cw/Cab:',truth['Cw'],truth['Cab'])
print('success:',result['success'],'estimates:',result['estimates'])
print('condition:',result['cond_jti'],'reported intervals:',result['ci'])
assert result['success'] and result['ci']['Cw']['se'] == 0
assert not result['covered']['Cw']
print('Counterexample confirmed: zero-width interval despite non-identifiability.')
