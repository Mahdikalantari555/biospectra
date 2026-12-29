import importlib.util
from pathlib import Path
import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src" / "pixel_uncertainty.py"
spec = importlib.util.spec_from_file_location("pixel_uncertainty", SRC)
pu = importlib.util.module_from_spec(spec); spec.loader.exec_module(pu)

def test_weighted_quantile():
    vals = np.array([[0.0, 1.0, 2.0, 3.0]])
    w = np.array([[0.4, 0.3, 0.2, 0.1]])
    assert pu.weighted_quantile(vals, w, 0.05)[0] == 0.0
    assert pu.weighted_quantile(vals, w, 0.95)[0] == 3.0

def test_flag_tiers():
    rmse = np.array([0.05, 0.12, 0.15, 0.18, 0.30])
    assert pu.flag_of(rmse).tolist() == [0, 0, 1, 1, 2]

def test_expected_rmse_monotonic():
    coef = np.array([0.86, 0.35, 0.001])
    sd = np.array([0.02, 0.10, 0.20])
    dist = np.array([0.03, 0.10, 0.20])
    r = pu.expected_rmse(coef, sd, dist)
    assert np.all(np.diff(r) > 0)
    # distance below DIST0 adds no extra term
    r2 = pu.expected_rmse(coef, np.array([0.10, 0.10]), np.array([0.01, 0.05]))
    assert r2[0] == r2[1]
