"""Compare TS band operator to independent trapezoidal workbook integration.

Usage: python docs/scientific_audit/scripts/check_srf.py /path/to/esbuild
Requires numpy and openpyxl. This checks internal consistency, not provenance.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np
from openpyxl import load_workbook

root = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory() as tmp:
    bundle = Path(tmp) / 'probe.mjs'
    subprocess.run([sys.argv[1], str(Path(__file__).with_name('srf_probe.ts')),
                    '--bundle', '--platform=node', '--format=esm', f'--outfile={bundle}'], check=True)
    actual = json.loads(subprocess.check_output(['node', str(bundle)], text=True))
wb = load_workbook(root / 'sugercaneRTM/tools/data/s2_srf_v4.xlsx', read_only=True, data_only=True)
rows = iter(wb['Spectral Responses (S2A)'].iter_rows(values_only=True))
header = next(rows)
ix = header.index('SR_WL')
rows = [r for r in rows if r[ix] is not None and 400 <= float(r[ix]) <= 2500]
w = np.array([float(r[ix]) for r in rows])
assert np.array_equal(w, np.arange(400, 2501)), 'unexpected wavelength grid'
spectra = {'constant': np.full(w.size, 0.37), 'ramp': 0.1 + 0.8*(w-400)/2100,
           'wavy': 0.4 + 0.2*np.sin(w/33)}
integ = np.trapezoid if hasattr(np, 'trapezoid') else np.trapz
max_error = 0.0
for band in actual['constant']:
    col = header.index('S2A_SR_AV_' + band)
    response = np.array([float(r[col] or 0) for r in rows])
    errors = []
    for name, spectrum in spectra.items():
        expected = integ(response * spectrum, w) / integ(response, w)
        errors.append(abs(actual[name][band] - expected))
    max_error = max(max_error, *errors)
    print(f'{band}: max error {max(errors):.9g}')
print(f'maximum error: {max_error:.9g}; tolerance 1e-5')
if max_error > 1e-5:
    raise SystemExit(1)
