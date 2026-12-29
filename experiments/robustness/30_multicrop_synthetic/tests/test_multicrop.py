import importlib.util
from pathlib import Path
import numpy as np

spec = importlib.util.spec_from_file_location(
    "mc", Path(__file__).parents[1] / "src/multicrop.py")
mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)

def fake(n=300):
    rng = np.random.default_rng(0)
    x = rng.uniform(.02, .4, (n, 10))
    lai = rng.uniform(.5, 4, n); cw = rng.uniform(.01, .03, n)
    cab = rng.uniform(30, 80, n)
    Y = np.column_stack([10 * cw * lai, .01 * cab * lai, lai, cw, cab,
                         rng.uniform(0, .5, n)])
    return x, Y

def test_flooded_area_weighted_leaf_kept():
    x, Y = fake()
    xo, Yo = mc.flooded(x, Y, np.random.default_rng(1))
    ratio = Yo[:, 0] / Y[:, 0]
    assert np.all((ratio >= .39) & (ratio <= .96))          # 1-f, f<=.60
    assert np.allclose(Yo[:, 0] / Y[:, 0], Yo[:, 2] / Y[:, 2])
    assert np.allclose(Yo[:, 3], Y[:, 3]) and np.allclose(Yo[:, 4], Y[:, 4])
    assert np.all(Yo[:, 5] >= Y[:, 5]) and np.isfinite(xo).all()

def test_senescence_identities_and_direction():
    x, Y = fake()
    xo, Yo = mc.senescence(x, Y, np.random.default_rng(2))
    assert np.allclose(Yo[:, 0], 10 * Yo[:, 3] * Yo[:, 2])  # CWC identity
    assert np.allclose(Yo[:, 1], .01 * Yo[:, 4] * Yo[:, 2])
    assert np.all(Yo[:, 4] < Y[:, 4])                       # Cab drops
    assert np.median(xo[:, 2] / x[:, 2]) > 1.05             # red up
    assert np.median(xo[:, 6] / x[:, 6]) < 0.95             # NIR down

def test_wet_soil_targets_kept_swir_darkens_most():
    x, Y = fake()
    xo, Yo = mc.wet_soil(x, Y, np.random.default_rng(3))
    assert np.allclose(Yo, Y)
    assert np.median(xo[:, 8] / x[:, 8]) < np.median(xo[:, 6] / x[:, 6])

def test_multicrop_copies_count_and_finite():
    x, Y = fake(900)
    xo, Yo, manifest = mc.multicrop_copies(x, Y, np.random.default_rng(4), 300)
    assert len(xo) == 300 and np.isfinite(xo).all() and np.isfinite(Yo).all()
    assert sum(m["n"] for m in manifest) == 300
