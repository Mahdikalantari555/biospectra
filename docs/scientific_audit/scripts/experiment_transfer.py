#!/usr/bin/env python3
"""Paired structural-mismatch audit of experiments 01/02, not field validation.

Example: python docs/scientific_audit/scripts/experiment_transfer.py \
    --srf /tmp/biospectra-srf-v5/srf_s2a_msi_v5.csv --out /tmp/transfer.json

Truth: independent uniform draws stratified by LAI. Comparison: original
PROSPECT-5/FourSAIL versus PROSPECT-D with anthocyanin, changed illumination,
soil brightness and a soil mixture. Both use the SAME prosail implementation,
so this is a structural-configuration test, not an independent solver.
"""
from __future__ import annotations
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
P = ROOT / 'experiments/02_constrained_inversion/src/experiment.py'
spec = importlib.util.spec_from_file_location('audit_exp02', P)
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bands_truth(p, srf, variant):
    kw = dict(n=p['N'], cab=p['Cab'], car=8., cbrown=0., cw=p['Cw'], cm=p['Cm'],
              lai=p['LAI'], lidfa=p['lidfa'], hspot=p['hspot'], tto=0., psi=0.,
              typelidf=2, rsoil=1., psoil=p['psoil'], factor='SDR', alpha=40.)
    if variant == 'same':
        spectrum = exp.run_prosail(p)
    else:
        kw.update(prospect_version='D', ant=15., tts=40., rsoil=1.15)
        spectrum = np.asarray(prosail.run_prosail(**kw))
        bare = np.asarray(prosail.run_prosail(**{**kw, 'lai': 0.}))
        spectrum = 0.92 * spectrum + 0.08 * bare
    return exp.convolve_spectra(exp.WAVELENGTH_NM, spectrum, srf)[0]


def wilson(success, n):
    z = 1.959963984540054
    p = success / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n))/den
    width = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return [float(center-width), float(center+width)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--srf', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--per-regime', type=int, default=20)
    parser.add_argument('--seed', type=int, default=21597)
    args = parser.parse_args()
    if args.per_regime < 8:
        parser.error('--per-regime must be at least 8')
    if args.out.exists():
        raise FileExistsError(args.out)
    rng = np.random.default_rng(args.seed)
    srf = exp.load_srf(args.srf)
    records = []
    cases = [('A_oracle_lai', 'A', None), ('C_strong', 'C', 0.05),
             ('C_medium', 'C', 0.20), ('C_weak', 'C', 1.00), ('E_no_prior', 'E', None)]
    jacobians = []
    for regime, lai_bounds in [('open', (0.4, 2.0)), ('dense', (4.0, 6.0))]:
        for i in range(args.per_regime):
            truth = {name: float(rng.uniform(low, high)) for name, (low, high) in exp.PARAMETER_RANGES.items()}
            truth['LAI'] = float(rng.uniform(*lai_bounds))
            error = rng.normal(size=len(srf))
            theta = np.array([truth[name] for name in exp.PARAMS])
            j = exp.scaled_jacobian(theta, srf, list(range(len(exp.PARAMS))))
            diagnostic = exp.jacobian_diagnostics(j, 0.001)
            jacobians.append({'regime': regime, 'index': i, 'rank': diagnostic['scaled_jacobian_rank'],
                              'condition_number': diagnostic['condition_number'],
                              'singular_values': diagnostic['singular_values']})
            for variant in ('same', 'shifted'):
                y = bands_truth(truth, srf, variant)
                for sigma in (0.001, 0.005):
                    obs = y + sigma * error
                    for label, case, strength in cases:
                        result = exp.invert_case(obs, srf, truth, case, noise_std=sigma,
                                                 prior_strength=strength, max_nfev=300)
                        records.append({'regime': regime, 'index': i, 'variant': variant,
                                        'sigma': sigma, 'case': label, 'success': result['success'],
                                        'nfev': result['nfev'], 'cw_true': truth['Cw'],
                                        'cw_est': result['estimates']['Cw'],
                                        'cab_true': truth['Cab'], 'cab_est': result['estimates']['Cab'],
                                        'cw_covered95': result['covered']['Cw'],
                                        'cab_covered95': result['covered']['Cab'],
                                        'cw_ci_width': result['ci']['Cw']['hi'] - result['ci']['Cw']['lo'],
                                        'cab_ci_width': result['ci']['Cab']['hi'] - result['ci']['Cab']['lo']})
            print(f'{regime}: {i+1}/{args.per_regime}', flush=True)
    summaries = []
    for regime in ('open', 'dense'):
        for variant in ('same', 'shifted'):
            for sigma in (0.001, 0.005):
                for label, _, _ in cases:
                    rs = [r for r in records if (r['regime'],r['variant'],r['sigma'],r['case']) == (regime,variant,sigma,label)]
                    row = {'regime':regime, 'variant':variant, 'sigma':sigma, 'case':label,
                           'n':len(rs), 'successes':sum(r['success'] for r in rs)}
                    for target in ('cw','cab'):
                        truth = np.array([r[target+'_true'] for r in rs]); est = np.array([r[target+'_est'] for r in rs])
                        delta=est-truth; hits=sum(r[target+'_covered95'] for r in rs)
                        # Experiment 02 returns 95% Wald intervals; derive an
                        # additional 90% normal interval from the same SE. These
                        # are diagnostics, not claimed calibrated intervals.
                        widths = np.array([r[target+'_ci_width'] for r in rs])
                        hits90 = int(np.sum(np.abs(delta) <= widths * 1.6448536269514722 / (2 * 1.96)))
                        row[target] = {'bias':float(delta.mean()), 'mae':float(np.abs(delta).mean()),
                                       'rmse':float(np.sqrt(np.mean(delta**2))),
                                       'r2':float(1-np.sum(delta**2)/np.sum((truth-truth.mean())**2)),
                                       'coverage95':hits/len(rs), 'coverage_hits':hits,
                                       'coverage_wilson95':wilson(hits,len(rs)),
                                       'coverage90':hits90/len(rs), 'coverage90_hits':hits90,
                                       'coverage90_wilson95':wilson(hits90,len(rs)),
                                       'mean_interval_width':float(np.mean(widths))}
                    summaries.append(row)
    result = {'purpose':__doc__, 'seed':args.seed, 'per_regime':args.per_regime,
              'source_srf_sha256':digest(args.srf), 'experiment01_sha256':digest(ROOT/'experiments/01_parameter_identifiability/src/experiment.py'),
              'experiment02_sha256':digest(P), 'python':sys.version, 'platform':platform.platform(),
              'versions':{'numpy':np.__version__, 'scipy':scipy.__version__, 'prosail':prosail.__version__},
              'bands_order':list(srf), 'records':records, 'summaries':summaries, 'jacobians':jacobians}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(f'wrote {args.out}',flush=True)


if __name__ == '__main__':
    main()
