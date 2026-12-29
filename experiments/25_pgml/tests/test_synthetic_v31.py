import importlib.util
from pathlib import Path
import numpy as np, pandas as pd

spec = importlib.util.spec_from_file_location(
    "synthetic_v31",
    Path.home() / "workspace/RS/Thesis/biospectra/experiments/25_pgml/src/synthetic_v31.py")
s31 = importlib.util.module_from_spec(spec); spec.loader.exec_module(s31)

def _df(n=20000, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(dict(
        LAI=rng.uniform(0.05, 6.5, n),
        stage=rng.choice(s31.v3.STAGES, n)))

def test_fractions_nonnegative_and_bounded():
    for stem in (False, True):
        f_soil, f_trash, f_stem, f_green = s31.sample_fractions(
            _df(), np.random.default_rng(1), stem=stem)
        assert (f_soil >= 0).all() and (f_trash >= 0).all() and (f_stem >= 0).all()
        assert (f_soil + f_trash + f_stem <= 0.90 + 1e-9).all()
        assert (f_green >= 0.10 - 1e-9).all()
        assert np.allclose(f_soil + f_trash + f_stem + f_green, 1.0)

def test_bare_low_lai_no_negative_trash_regression():
    # Exp21 bug: f_soil>0.85 made cap 0.85-f_soil negative (5.2% rows)
    df = pd.DataFrame(dict(LAI=np.full(5000, 0.05), stage=["bare"] * 5000))
    _, f_trash, _, f_green = s31.sample_fractions(df, np.random.default_rng(2),
                                                  stem=True)
    assert (f_trash >= 0).all() and (f_green >= 0.10 - 1e-9).all()
