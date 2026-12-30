import importlib.util, sys
from pathlib import Path
import numpy as np, pandas as pd

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle2", CYC / "src/run_cycle2.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)


def test_pca_projection_full_rank_exact():
    rng = np.random.default_rng(0)
    pool = rng.normal(0.2, 0.05, (200, 10))
    mu, comps, ev = rc.pca_basis(pool)
    rec, coef = rc.project(pool[:5], mu, comps, 10)
    assert np.allclose(rec, pool[:5], atol=1e-10)
    rec0, _ = rc.project(pool[:5], mu, comps, 0)
    assert np.allclose(rec0, mu)
    assert (np.diff(ev) <= 1e-12).all()


def test_observe_recorded_uses_recorded_fractions():
    rng = np.random.default_rng(1)
    n = 50
    p = pd.DataFrame(dict(
        f_green=np.full(n, 0.5), f_soil=np.full(n, 0.3),
        f_trash=np.full(n, 0.1), f_stem=np.full(n, 0.1),
        LAI=np.full(n, 2.0), tts=np.full(n, 30.0),
        dust=np.zeros(n, bool)))
    soil_pool = np.full((3, 10), 0.2); trash_pool = np.full((3, 10), 0.3)
    x, x_clean, draws = rc.observe_recorded(
        np.full((n, 10), 0.4), p, rng, soil_pool, trash_pool)
    assert x.shape == (n, 10) and (x > 0).all()
    assert draws["shadow"].shape == (n,) and draws["haze_amp"].shape == (n,)
    # dust flag False -> haze amp in the non-dust range
    assert draws["haze_amp"].max() <= 0.015
