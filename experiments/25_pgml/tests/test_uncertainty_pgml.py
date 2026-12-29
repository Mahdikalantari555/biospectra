import importlib.util
from pathlib import Path
import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src" / "uncertainty_pgml.py"
spec = importlib.util.spec_from_file_location("up", SRC)
up = importlib.util.module_from_spec(spec); spec.loader.exec_module(up)


def test_flag_tiers():
    assert list(up.flag_of(np.array([0.05, 0.12, 0.15, 0.18, 0.30]))) == [0, 0, 1, 1, 2]


def test_design_nonnegative_and_disagreement():
    feat = dict(sd_lut=np.array([0.1, 0.2]), dist=np.array([0.03, 0.20]),
                lut_pred=np.array([0.5, 0.5]))
    X = up.design(feat, np.array([0.5, 0.9]), np.array([0.01, 0.02]))
    assert (X >= 0).all()
    assert X[0, 1] == 0.0            # dist below DIST0 contributes nothing
    assert X[1, 3] > X[0, 3]        # disagreement term grows


def test_fit_coef_nonnegative_and_interval_contains_point():
    rng = np.random.default_rng(0)
    X = np.abs(rng.normal(size=(500, 5))); X[:, 4] = 1.0
    err = rng.normal(0, np.sqrt(X @ np.array([.5, .3, 1., .2, .001])))
    coef = up.fit_expected_rmse([(X, err)])
    assert (coef >= 0).all()
    feat = dict(q05=np.array([0.2]), q95=np.array([0.8]), dist=np.array([0.03]))
    lo, hi = up.interval(np.array([0.5]), feat, np.array([0.1]), 1.0, 0.5)
    assert lo[0] <= 0.5 <= hi[0]


def test_class_stats_shares_sum_to_one():
    err = np.array([0.01, -0.2, 0.3, 0.05])
    stats = up.class_stats(err, np.array([0, 1, 2, 0]))
    assert abs(sum(s["share"] for s in stats) - 1.0) < 1e-9
    assert stats[2]["rmse"] > stats[0]["rmse"]
