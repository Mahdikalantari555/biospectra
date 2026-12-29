"""Fast unit tests for Exp33 helpers (no training, no scenes, no caches)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "run_exp33", EXP / "src/run_exp33.py")
r33 = importlib.util.module_from_spec(spec)
sys.modules["run_exp33"] = r33
spec.loader.exec_module(r33)


def _Y(n, fsoil):
    Y = np.zeros((n, 6)); Y[:, 2] = 2.0; Y[:, 4] = 40.0; Y[:, 5] = fsoil
    return Y


def test_physical_wet_proxy_identity_when_no_soil_visible():
    x = np.random.default_rng(0).uniform(0.02, 0.5, (50, 10))
    out, _ = r33.wet_physical_proxy(x, _Y(50, 0.0),
                                    np.random.default_rng(1), "train")
    assert np.array_equal(out, x)  # no 0.25 floor: dense canopy untouched


def test_physical_wet_proxy_never_darker_than_old_proxy():
    rng = np.random.default_rng(2)
    x = rng.uniform(0.02, 0.5, (200, 10))
    Y = _Y(200, rng.uniform(0, 1, 200))
    phys, _ = r33.wet_physical_proxy(x.copy(), Y.copy(),
                                     np.random.default_rng(3), "eval")
    old, _ = r33.mc.wet_soil(x.copy(), Y.copy(),
                             np.random.default_rng(3), "eval")
    assert (phys <= x + 1e-12).all()
    assert (phys >= old - 1e-12).all()   # same s draws, soil-share only


def test_multicrop_physwet_isolates_wet_third():
    rng = np.random.default_rng(4)
    x = rng.uniform(0.02, 0.5, (900, 10))
    Y = _Y(900, rng.uniform(0, 1, 900))
    xo, _, mo = r33.mc.multicrop_copies(x, Y, np.random.default_rng(5), 300)
    xp, _, mp_ = r33.multicrop_copies_physwet(
        x, Y, np.random.default_rng(5), 300)
    assert mo == mp_
    assert np.array_equal(xo[:200], xp[:200])      # flooded+senescence same
    assert not np.array_equal(xo[200:], xp[200:])  # wet third differs


def test_band_dropout_copies_definition():
    rng = np.random.default_rng(6)
    x = rng.uniform(0.02, 0.5, (300, 10)); Y = _Y(300, 0.3)
    xo, Yo, man = r33.band_dropout_copies(x, Y, np.random.default_rng(7), 90)
    assert man == dict(n=90, n_b11=60, n_b5=30)
    assert np.allclose(xo[:60, 8], 0.5 * (xo[:60, 7] + xo[:60, 9]))
    assert np.allclose(xo[60:, 3], 0.5 * (xo[60:, 2] + xo[60:, 4]))
    keep = [0, 1, 2, 4, 5, 6, 7, 9]
    assert np.isin(xo[:, keep], x[:, keep]).all()  # other bands from source


def _fake_d(n=60):
    rng = np.random.default_rng(8)
    return dict(pred=rng.normal(0.5, 0.1, (n, 6)),
                ens_sd=np.full((n, 6), 0.02),
                lut_pred=np.zeros((n, 5)), lut_sd=np.full((n, 5), 0.1),
                dist=np.full(n, 0.1), guard_amount=np.zeros(n),
                drop_max=np.linspace(0, 20, n),
                drop_b11=np.linspace(0, 15, n),
                Y=np.zeros((n, 6)))


def test_unc_features_cap_and_b11_exclusion():
    d = _fake_d()
    base = r33.unc_features_v(d, 0, cap=10.0, use_b11=True)
    cap3 = r33.unc_features_v(d, 0, cap=3.0, use_b11=True)
    nob11 = r33.unc_features_v(d, 0, cap=10.0, use_b11=False)
    assert base.shape[1] == 8 and nob11.shape[1] == 7
    assert base[:, 5].max() == 100.0 and cap3[:, 5].max() == 9.0
    assert (cap3 <= base).all()
    # base matches Exp31 unc_features exactly
    assert np.allclose(base, r33.r31.unc_features(d, 0, use_dropout=True))


def test_apply_unc_v_matches_exp31_for_base():
    d = _fake_d()
    u = dict(coef=[0.8, 0.4, 1.7, 0.0, 3.5, 0.001, 0.002, 0.002],
             alpha=1.0, beta=0.2, gamma=0.5, delta=0.25, eps_drop=0.05,
             cap=10.0, use_b11=True)
    r1, h1 = r33.apply_unc_v(d, 0, u)
    u31 = dict(u, use_dropout=True)
    r2, h2 = r33.r31.apply_unc(d, 0, u31)
    assert np.allclose(r1, r2) and np.allclose(h1, h2)
    # cap3 cannot widen rhat vs base with same coefficients; the interval
    # term min(drop,cap)/cap saturates earlier (refit chooses eps anew)
    r3, h3 = r33.apply_unc_v(d, 0, dict(u, cap=3.0))
    assert (r3 <= r1 + 1e-12).all()
    assert h3.max() < h1.max()
