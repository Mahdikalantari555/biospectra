import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from gpr_benchmark import GPRModel, feats, rmse

def test_feats_shapes():
    x = np.random.default_rng(0).uniform(0.01, 0.5, (20, 10))
    assert feats(x, "spectra").shape == (20, 10)
    assert feats(x, "idx").shape == (20, 18)

def test_gpr_predict_sigma_positive():
    rng = np.random.default_rng(1)
    x = rng.uniform(0.01, 0.5, (300, 10))
    Y = np.column_stack([x[:, 6] * 2, x[:, 4] * 5])
    m = GPRModel("idx", 200, 0.0).fit(x, Y)
    mu, sd = m.predict(x[:10])
    assert mu.shape == (10, 2) and sd.shape == (10, 2)
    assert np.all(sd > 0) and np.all(np.isfinite(mu))

def test_rmse():
    assert abs(rmse(np.array([1.0, 2.0]), np.array([1.0, 4.0])) - np.sqrt(2)) < 1e-9
