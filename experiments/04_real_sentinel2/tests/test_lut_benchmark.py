from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src"))
from lut_benchmark import cwc_target, lut_predict


def test_cwc_target_uses_leaf_cw_and_lai():
    assert cwc_target({"cw": 0.02, "lai": 3.0}) == 0.6


def test_lut_nearest_neighbour_recovers_exact_training_rows():
    x = np.array([[0.0, 1.0], [2.0, 3.0], [4.0, 5.0]], dtype=np.float32)
    y = np.array([10.0, 20.0, 30.0], dtype=np.float32)
    prediction, distances, _, _ = lut_predict(x, y, x[[0, 2]])
    np.testing.assert_allclose(prediction, [10.0, 30.0])
    np.testing.assert_allclose(distances, [0.0, 0.0], atol=1e-6)
