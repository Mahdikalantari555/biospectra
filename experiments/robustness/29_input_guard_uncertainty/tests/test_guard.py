import importlib.util
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gd = load("guard", HERE.parents[1] / "src/guard.py")
mp = load("mp", REPO / "experiments/25_pgml/src/model_pgml.py")


def fake_train(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.uniform(0.05, 0.35, (n, 1))
    shape = np.array([.5, .7, .6, .8, 1.1, 1.25, 1.35, 1.35, 0.9, 0.6])
    return np.clip(base * shape + rng.normal(0, 0.005, (n, 10)), 0.01, 0.7)


def test_guard_bounds_extreme_and_nonfinite():
    p = gd.fit_guard(fake_train())
    x = np.array([[5.0, -1.0, np.nan, np.inf, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3],
                  [0.001] * 10, [2.0] * 10])
    xg, diag = gd.guard_spectra(x, p, return_diag=True)
    assert np.isfinite(xg).all()
    assert (xg >= p.lo).all() and (xg <= p.hi).all()
    assert diag["max_abs_change"].max() > 1.0  # diagnostic sees the abuse


def test_spike_repaired_neighbours_untouched():
    p = gd.fit_guard(fake_train())
    x = fake_train(50, seed=1)
    xs = x.copy(); xs[:, 3] += 0.30          # B5 spike
    xg, diag = gd.guard_spectra(xs, p, return_diag=True)
    assert (diag["n_repaired"] >= 1).mean() > 0.9
    # repaired B5 much closer to original than the spiked value
    assert np.median(np.abs(xg[:, 3] - x[:, 3])) < 0.05
    # good neighbours not dragged along
    assert np.median(np.abs(xg[:, 2] - x[:, 2])) < 0.02
    assert np.median(np.abs(xg[:, 4] - x[:, 4])) < 0.02


def test_clean_spectra_mostly_unchanged_and_idempotent():
    p = gd.fit_guard(fake_train())
    x = fake_train(2000, seed=2)
    xg, diag = gd.guard_spectra(x, p, return_diag=True)
    assert np.median(diag["max_abs_change"]) < 0.01
    xg2 = gd.guard_spectra(xg, p)
    assert np.max(np.abs(xg2 - xg)) < 0.02   # approx. idempotent


def test_index_guard_bounds_ratio_explosion():
    p = gd.fit_guard(fake_train())
    build = gd.guarded_build_features(p)
    x = fake_train(20, seed=3)
    x[:, 3] = 1e-6                            # B5 -> 0 explodes CIrededge raw
    raw = mp.build_features(np.clip(x, 1e-4, None), "idx")
    assert np.max(np.abs(raw)) > 100          # the Exp27 failure mode exists
    F = build(x, "idx")
    assert np.isfinite(F).all()
    assert (F[:, 10:] >= p.index_lo).all() and (F[:, 10:] <= p.index_hi).all()
    assert (F[:, :10] >= p.lo).all() and (F[:, :10] <= p.hi).all()


def test_guarded_indices_match_exp25_on_clean():
    x = fake_train(500, seed=4)
    assert np.allclose(gd.indices_guarded(x), mp.indices(x), atol=1e-3)


def test_two_band_spike_bounded():
    p = gd.fit_guard(fake_train())
    build = gd.guarded_build_features(p)
    x = fake_train(200, seed=5)
    x[:, 3] += 0.3; x[:, 8] -= 0.3
    F = build(x, "idx")
    assert np.isfinite(F).all() and np.max(np.abs(F)) < 10
