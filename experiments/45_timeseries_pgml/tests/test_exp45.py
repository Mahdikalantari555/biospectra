import importlib.util, sys
from pathlib import Path
import numpy as np

p = Path(__file__).parents[1] / "src/run_exp45.py"
spec = importlib.util.spec_from_file_location("run_exp45", p)
m = importlib.util.module_from_spec(spec); sys.modules["run_exp45"] = m
spec.loader.exec_module(m)

def test_rts_constant_series():
    y = np.full(20, 0.5); r = np.full(20, 0.1); dt = np.full(19, 5.0)
    ms, sd, z = m.rts(y, r, dt, 0.05, robust_k=2.5)
    assert np.allclose(ms, 0.5, atol=1e-9) and (sd > 0).all()

def test_rts_reduces_noise():
    rng = np.random.default_rng(0)
    truth = np.linspace(0.1, 0.8, 50)
    y = truth + rng.normal(0, 0.12, 50)
    ms, _, _ = m.rts(y, np.full(50, 0.12), np.full(49, 5.0), 0.03, robust_k=2.5)
    assert np.sqrt(np.mean((ms - truth) ** 2)) < np.sqrt(np.mean((y - truth) ** 2))

def test_phases_bare_is_rest():
    ndvi = np.full((2, 30), 0.1)
    ph = m.phases_from_ndvi(ndvi, np.full(29, 10.0))
    assert (ph == 0).all()
