import importlib.util
from pathlib import Path
import numpy as np
SRC = Path(__file__).resolve().parents[1] / "src" / "mlp_hybrid.py"
spec = importlib.util.spec_from_file_location("mlp_hybrid", SRC)
mh = importlib.util.module_from_spec(spec); spec.loader.exec_module(mh)

def test_indices_shape_and_ndvi():
    x = np.tile(np.array([.03,.06,.04,.10,.25,.30,.35,.36,.15,.08]), (3,1))
    F = mh.indices(x)
    assert F.shape == (3, 8)
    assert np.allclose(F[:,0], (0.35-0.04)/(0.35+0.04), atol=1e-4)

def test_build_features_shapes():
    x = np.random.default_rng(0).random((5,10))*.3
    lutF = np.random.default_rng(1).random((5,10))
    assert mh.build_features(x, lutF, "spectra").shape == (5,10)
    assert mh.build_features(x, lutF, "hybrid_full").shape == (5,28)
    assert mh.build_features(x, lutF, "lut_only").shape == (5,10)

def test_metrics_perfect():
    y = np.array([[0.5,1.0,2.0],[0.2,0.4,1.0]])
    m = mh.metrics(y, y)
    assert m["cwc"]["rmse"] == 0 and m["cwc"]["r2"] == 1

def test_weighted_quantile():
    v = np.array([[0.,1.,2.,3.]]); w = np.array([[.4,.3,.2,.1]])
    assert mh.weighted_quantile(v,w,.05)[0] == 0
    assert mh.weighted_quantile(v,w,.95)[0] == 3
