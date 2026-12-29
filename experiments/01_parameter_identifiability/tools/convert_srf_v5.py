#!/usr/bin/env python3
"""Convert the supplied v5 average response workbook to experiment SRF CSVs.

Output covers the PROSAIL 400–2500 nm grid, retains measured responses, and
fails rather than silently dropping nonzero response outside that grid. It does
not replace historical input files or choose an SRF version for real products.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import math

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
WORKBOOK = ROOT / 'data/sentinel2_srf/sentinel-2-spectral-response-functions-v5.xlsx'
BANDS = ('B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B8A', 'B11', 'B12')
PLATFORMS = ('S2A', 'S2B', 'S2C')


def read_platform(workbook, platform: str):
    sheet = workbook[f'Spectral Responses ({platform})']
    rows = iter(sheet.iter_rows(values_only=True))
    header = next(rows)
    wi = header.index('SR_WL')
    indices = [header.index(f'{platform}_SR_AV_{band}') for band in BANDS]
    by_wave = {}
    for row in rows:
        wave = row[wi]
        if wave is None:
            continue
        if not isinstance(wave, (float, int)) or not math.isfinite(wave) or int(wave) != wave:
            raise ValueError(f'{platform}: invalid wavelength {wave!r}')
        wave = int(wave)
        if wave in by_wave:
            raise ValueError(f'{platform}: duplicate wavelength {wave}')
        values = []
        for i, band in zip(indices, BANDS):
            value = row[i]
            if value is None or not isinstance(value, (float, int)) or not math.isfinite(value) or value < 0:
                raise ValueError(f'{platform} {band} {wave}: invalid response {value!r}')
            if not 400 <= wave <= 2500 and value != 0:
                raise ValueError(f'{platform} {band}: nonzero response outside 400–2500 nm')
            values.append(value)
        by_wave[wave] = values
    expected = set(range(400, 2501))
    if not expected.issubset(by_wave):
        raise ValueError(f'{platform}: missing PROSAIL wavelength samples')
    for i, band in enumerate(BANDS):
        if not any(by_wave[wave][i] > 0 for wave in expected):
            raise ValueError(f'{platform} {band}: zero response')
    return by_wave


def convert(workbook_path: Path, output_dir: Path, version: str = 'v5'):
    if version not in ('v4', 'v5'):
        raise ValueError(f'Unsupported SRF version label: {version!r}')
    if version not in workbook_path.name.lower():
        raise ValueError(
            f'Workbook filename {workbook_path.name!r} does not contain the '
            f'declared SRF version {version!r}; refusing to mislabel outputs')
    # Exclusive creation: never replace existing scientific inputs.
    paths = [output_dir / f'srf_{p.lower()}_msi_{version}.csv' for p in PLATFORMS]
    if any(p.exists() for p in paths):
        raise FileExistsError('Output already exists; use a new output directory')
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        platforms = {p: read_platform(workbook, p) for p in PLATFORMS}
    finally:
        workbook.close()
    output_dir.mkdir(parents=True, exist_ok=True)
    for platform, path in zip(PLATFORMS, paths):
        with path.open('x', newline='', encoding='utf-8') as handle:
            writer = csv.writer(handle, lineterminator='\n')
            writer.writerow(('band', 'wavelength_nm', 'response'))
            for i, band in enumerate(BANDS):
                for wave in range(400, 2501):
                    writer.writerow((band, wave, platforms[platform][wave][i]))
        print(f'{platform}: {path}')
    provenance = {
        'srf_version_label': version,
        'workbook': str(workbook_path),
        'workbook_sha256': hashlib.sha256(workbook_path.read_bytes()).hexdigest(),
        'outputs': [path.name for path in paths],
    }
    (output_dir / 'provenance.json').write_text(
        json.dumps(provenance, indent=2), encoding='utf-8')
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workbook', type=Path, default=WORKBOOK)
    parser.add_argument('--version', choices=('v4', 'v5'), default='v5',
                        help='declared SRF version; must match workbook filename')
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    convert(args.workbook, args.out_dir, version=args.version)


if __name__ == '__main__':
    main()
