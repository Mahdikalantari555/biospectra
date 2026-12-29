"""Fast unit tests for Exp34 helpers (no training, no scenes, no caches)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

EXP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "run_exp34", EXP / "src/run_exp34.py")
r34 = importlib.util.module_from_spec(spec)
sys.modules["run_exp34"] = r34
spec.loader.exec_module(r34)


def _fixture(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0.02, 0.5, (n, 10))
    Y = np.zeros((n, 6))
    Y[:, 2] = rng.uniform(0.1, 4, n)
    Y[:, 4] = rng.uniform(5, 60, n)
    Y[:, 5] = rng.uniform(0, 1, n)
    par = pd.DataFrame(dict(f_soil=Y[:, 5], stage=["growth"] * n,
                            Cab=np.full(n, 40.0), Cw=np.full(n, 0.015)))
    return x, Y, par


def test_physwet_edge_copies_same_rng_discipline():
    x, Y, par = _fixture()
    xo, Yo = r34.rb.edge_augment_copies(x, Y, par,
                                        np.random.default_rng(11), frac=.175)
    xp, Yp, info = r34.edge_augment_copies_physwet(
        x, Y, par, np.random.default_rng(11), frac=.175)
    assert xo.shape == xp.shape and np.array_equal(Yo, Yp)
    changed = np.abs(xo - xp).max(1) > 0
    # only wet-chosen rows change, and physical is never darker than old
    assert changed.sum() <= info["n_wet_rows"]
    assert (xp[changed] >= xo[changed] - 1e-12).all()
    assert np.array_equal(xo[~changed], xp[~changed])
    assert 0 < info["n_wet_rows"] < len(xo) // 5  # ~1/15 of copies


def test_physwet_edge_copies_identity_when_no_soil_visible():
    x, Y, par = _fixture()
    Y[:, 5] = 0.0
    par["f_soil"] = 0.0
    xo, _ = r34.rb.edge_augment_copies(x, Y, par,
                                       np.random.default_rng(12), frac=.175)
    xp, _, info = r34.edge_augment_copies_physwet(
        x, Y, par, np.random.default_rng(12), frac=.175)
    changed = np.abs(xo - xp).max(1) > 0
    # wet rows become the untouched source spectra: brighter in SWIR
    # than whole-spectrum darkening, never darker than old copies
    assert (xp >= xo - 1e-12).all()
    assert changed.sum() == info["n_wet_rows"]


def test_half_dose_is_exact_subset_with_mix():
    rng = np.random.default_rng(1)
    x = rng.uniform(0.02, 0.5, (5000, 10))
    Y = np.zeros((5000, 6)); Y[:, 5] = 0.3
    xd, Yd, man = r34.r33.band_dropout_copies(x, Y,
                                              np.random.default_rng(7))
    assert man == dict(n=2975, n_b11=1983, n_b5=992)
    xh, Yh, hm = r34.half_dose_copies(xd, Yd)
    assert hm["n"] == 1488 and hm["n_b11"] == 992 and hm["n_b5"] == 496
    assert np.array_equal(xh[:992], xd[:992])            # B11 subset
    assert np.array_equal(xh[992:], xd[1983:1983 + 496])  # B5 subset
    assert np.allclose(xh[:992, 8], 0.5 * (xh[:992, 7] + xh[:992, 9]))
    assert np.allclose(xh[992:, 3], 0.5 * (xh[992:, 2] + xh[992:, 4]))
