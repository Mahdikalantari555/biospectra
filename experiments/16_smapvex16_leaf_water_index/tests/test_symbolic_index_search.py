"""Unit tests for symbolic_index_search.py (no network, fast)."""
from pathlib import Path
import sys
import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import symbolic_index_search as sis


def test_protected_ops_finite():
    x = np.array([-2.0, -1e-9, 0.0, 1e-9, 2.0])
    assert np.isfinite(sis._pdiv(x, np.array([0.0, 0.0, 1.0, 2.0, 0.0]))).all()
    assert np.isfinite(sis._psqrt(x)).all()
    assert np.isfinite(sis._plog(x)).all()
    assert np.isfinite(sis._sq(x)).all()


def test_program_to_python_expr_and_eval():
    expr = sis.program_to_python_expr("pdiv(sub(X4, X9), add(X4, X9))")
    assert "R['B6']" in expr and "R['B12']" in expr
    R = {b: np.full((3, 3), 0.2 + 0.01 * i) for i, b in enumerate(sis.BANDS)}
    out = sis.eval_expr_on_bands(expr, R)
    expected = (R["B6"] - R["B12"]) / (R["B6"] + R["B12"])
    assert np.allclose(out, expected)


def test_paired_cluster_bootstrap():
    rng = np.random.default_rng(0)
    y = rng.normal(0.5, 0.2, 30)
    pa = y + rng.normal(0.0, 0.05, 30)
    pb = y + rng.normal(0.0, 0.20, 30)
    g = np.repeat(np.arange(10), 3)
    res = sis.paired_cluster_bootstrap(y, pa, pb, g, n_boot=200, seed=1)
    assert res["ci95_high"] < 0.0
    assert res["p_better"] > 0.95
