import importlib.util
from pathlib import Path
import numpy as np, pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src" / "synthetic_v3.py"
spec = importlib.util.spec_from_file_location("synthetic_v3", SRC)
sv = importlib.util.module_from_spec(spec); spec.loader.exec_module(sv)

def fake_scenes():
    return pd.DataFrame(dict(
        date=[f"2020-{m:02d}-15" for m in range(1, 13)],
        platform=["Sentinel-2A"] * 12, sun_elev=np.linspace(35, 65, 12),
        sun_az=np.linspace(140, 170, 12)))

def test_stage_params_in_ranges():
    df = sv.sample_v3(2000, np.random.default_rng(0), fake_scenes())
    for par, ranges in sv.STAGE_PAR.items():
        if par in ("LAI", "Cab"):  # flat arm may exceed stage range
            continue
        for s, (lo, hi) in zip(sv.STAGES, ranges):
            vals = df.loc[df.stage == s, par]
            assert vals.between(lo - 1e-9, hi + 1e-9).all(), (par, s)

def test_targets_definition():
    df = pd.DataFrame(dict(Cw=[0.02], Cab=[50.0], LAI=[3.0]))
    y = sv.targets(df)
    assert np.allclose(y[0], [0.02, 50.0, 0.6, 1.5, 3.0])

def test_observe_fractions_and_area_weighting():
    rng = np.random.default_rng(1)
    df = sv.sample_v3(500, rng, fake_scenes())
    x = np.full((500, 10), 0.3)
    pool = np.full((50, 10), 0.2)
    xo, y, frac = sv.observe(x, df, rng, pool, pool)
    assert np.allclose(frac["f_soil"] + frac["f_trash"] + frac["f_green"], 1)
    assert (frac["f_green"] > 0).all()
    pure = sv.targets(df)
    assert np.allclose(y[:, 2], pure[:, 2] * frac["f_green"])
    assert np.isfinite(xo).all() and (xo > 0).all()

def test_soil_fraction_falls_with_lai():
    rng = np.random.default_rng(2)
    df = sv.sample_v3(4000, rng, fake_scenes())
    pool = np.full((50, 10), 0.2)
    _, _, frac = sv.observe(np.full((4000, 10), 0.3), df, rng, pool, pool)
    lo = frac["f_soil"][df.LAI.to_numpy() < 0.7].mean()
    hi = frac["f_soil"][df.LAI.to_numpy() > 4].mean()
    assert lo > hi + 0.2
