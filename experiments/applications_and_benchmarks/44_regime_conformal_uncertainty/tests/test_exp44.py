import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src" / "run_exp44.py"
spec = importlib.util.spec_from_file_location("run_exp44", SRC)
m = importlib.util.module_from_spec(spec)
sys.modules["run_exp44"] = m
spec.loader.exec_module(m)


def test_conformal_q_finite_sample():
    s = np.arange(1, 101, dtype=float)
    # ceil((100+1)*0.9)=91st smallest
    assert m.conformal_q(s) == 91.0


def test_regimes_observable_and_complete():
    df = pd.DataFrame(dict(
        flag=[0, 1, 2], ndvi=[0.1, 0.5, 0.8],
        swir_ratio=[0.9, 0.3, 0.7], drop_b11=[0.5, 3.0, 0.2]))
    exp_swir = pd.Series({0: 0.9, 1: 0.7, 2: 0.6, 3: 0.5})
    out = m.add_regimes(df, exp_swir)
    assert out.wet_proxy.tolist() == [1, 0, 2]  # normal, wet, dry
    assert out.drop_suspected.tolist() == [0, 1, 0]
    assert out.cell.notna().all() and len(out) == 3  # no row dropped


def test_mondrian_shrinkage_and_no_masking():
    rng = np.random.default_rng(0)
    n = 4000
    cal = pd.DataFrame(dict(
        flag=rng.integers(0, 3, n), ndvi=rng.uniform(0, 0.9, n),
        swir_ratio=rng.uniform(0.3, 1.1, n),
        drop_b11=rng.uniform(0, 3, n),
        err=np.abs(rng.normal(0, 0.15, n)),
        half=np.full(n, 0.2), rhat=np.full(n, 0.13)))
    cal["score"] = cal.err / cal.half
    exp_swir = pd.Series({0: 0.9, 1: 0.7, 2: 0.6, 3: 0.5})
    cal = m.add_regimes(cal, exp_swir)
    fit = m.fit_mondrian(cal)
    out = m.apply_mondrian(cal, fit)
    assert len(out) == n
    assert np.isfinite(out.half_new).all()
    assert set(out.flag_new.unique()) <= {0, 1, 2}
    # multipliers stay in a sane band under shrinkage
    assert out.mult_half.between(0.2, 3.0).all()
