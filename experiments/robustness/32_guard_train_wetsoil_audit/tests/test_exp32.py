"""Fast unit tests for Exp32 helpers (no training, no scenes, no caches)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "run_exp32", EXP / "src/run_exp32.py")
r32 = importlib.util.module_from_spec(spec)
sys.modules["run_exp32"] = r32
spec.loader.exec_module(r32)


def test_physical_wet_identity_when_no_soil_visible():
    x = np.random.default_rng(0).uniform(0.02, 0.5, (50, 10))
    s = np.random.default_rng(1).uniform(0.5, 1.0, 50)
    out = r32.wet_soil_physical(x, s, np.zeros(50))
    assert np.array_equal(out, x)  # dense canopy: wet soil invisible


def test_physical_wet_bare_soil_full_darkening():
    x = np.full((3, 10), 0.4)
    out = r32.wet_soil_physical(x, np.ones(3), np.ones(3))
    assert np.allclose(out, 0.4 * r32.WET_VEC)
    # SWIR darkens far more than visible, as in Exp27 wet vector
    assert out[0, 9] < out[0, 8] < out[0, 0]


def test_physical_wet_between_clean_and_old_scenario():
    rng = np.random.default_rng(2)
    x = rng.uniform(0.02, 0.5, (200, 10))
    s = rng.uniform(0.5, 1.0, 200)
    f = rng.uniform(0, 0.8, 200)
    phys = r32.wet_soil_physical(x, s, f)
    old = r32.wet_soil_old(x, s)
    assert (phys <= x + 1e-12).all()       # never brightens
    assert (phys >= old - 1e-12).all()     # never darker than old scenario
    # monotone in f_soil
    phys2 = r32.wet_soil_physical(x, s, np.minimum(f + 0.1, 1.0))
    assert (phys2 <= phys + 1e-12).all()


def test_recover_wet_strength_reproduces_edge_suite():
    rng = np.random.default_rng(3)
    x = rng.uniform(0.02, 0.5, (300, 10))
    Y = np.zeros((300, 6)); Y[:, 2] = 2.0
    import pandas as pd
    par = pd.DataFrame(dict(stage=["peak"] * 300, Cab=np.full(300, 40.0),
                            Cw=np.full(300, 0.015)))
    suite = r32.rb.edge_suite(x, Y, par, np.random.default_rng(999))
    s = r32.recover_wet_strength(300, 999)
    rebuilt = r32.wet_soil_old(x, s)
    assert np.abs(rebuilt - suite["saturated_wet_soil"][0]).max() < 1e-12
    assert (s >= 0.5).all() and (s <= 1.0).all()


def test_tercile_masks_partition():
    v = np.arange(99.0)
    masks, cuts = r32.tercile_masks(v)
    total = sum(m.sum() for _, m in masks)
    assert total == 99
    assert cuts[0] < cuts[1]
    assert masks[0][1].sum() >= 32 and masks[2][1].sum() >= 32


def test_rhat_term_shares_nonnegative_and_bounded():
    n = 40
    d = dict(pred=np.zeros((n, 6)), ens_sd=np.full((n, 6), 0.01),
             lut_pred=np.zeros((n, 5)), lut_sd=np.full((n, 5), 0.1),
             dist=np.full(n, 0.1), guard_amount=np.zeros(n),
             drop_max=np.linspace(0, 5, n), drop_b11=np.zeros(n))
    coef = [0.8, 0.4, 1.7, 0.0, 3.5, 0.0, 0.002, 0.002]
    shares = r32.rhat_term_shares(d, coef)
    assert set(shares) == set(r32.UNC_TERM_NAMES)
    assert all(0.0 <= v <= 1.0 for v in shares.values())
    # lut_sd term dominates this synthetic design
    assert shares["lut_sd2"] == max(shares.values())
