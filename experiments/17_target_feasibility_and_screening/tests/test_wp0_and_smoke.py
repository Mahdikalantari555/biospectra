from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

EXP_SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(EXP_SRC))

import common  # noqa: E402
import wp0_audit as wp0  # noqa: E402


def test_official_s2_srfs_load_and_preserve_order():
    srfs = common.load_all_s2_srfs()
    assert set(srfs.keys()) == {"S2A", "S2B", "S2C"}
    for plat, (srf, path, sha) in srfs.items():
        assert tuple(srf.keys()) == common.BANDS
        assert path.exists()
        assert len(sha) == 64


def test_strip_z_coords_handles_3d_polygon():
    geom3d = {"type": "Polygon", "coordinates": [[[48.2, 31.0, 12.5], [48.3, 31.0, 12.5], [48.3, 31.1, 12.5], [48.2, 31.0, 12.5]]]}
    geom2d = wp0._strip_z_coords(geom3d)
    assert len(geom2d["coordinates"][0][0]) == 2
    assert geom2d["coordinates"][0][0] == [48.2, 31.0]


def test_prosail_d_smoke_and_srf_convolution():
    srfs = common.load_all_s2_srfs()
    spec = common.ident.run_prosail_d_spectrum(common.NOMINAL, geometry=common.DEFAULT_GEOMETRY)
    assert spec.shape == (2101,)
    assert np.all(np.isfinite(spec)) and np.all((spec >= 0.0) & (spec <= 1.0))
    b_a = common.ident.convolve_spectra(common.WAVELENGTH_NM, spec, srfs["S2A"][0])
    b_b = common.ident.convolve_spectra(common.WAVELENGTH_NM, spec, srfs["S2B"][0])
    assert b_a.shape == (1, 10) and b_b.shape == (1, 10)
    assert np.max(np.abs(b_a - b_b)) < 0.05
