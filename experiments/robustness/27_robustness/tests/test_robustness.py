import importlib.util
from pathlib import Path
import numpy as np, pandas as pd
spec = importlib.util.spec_from_file_location(
    "rb", Path(__file__).parents[1]/"src/robustness.py")
rb = importlib.util.module_from_spec(spec); spec.loader.exec_module(rb)

def fake(n=200):
    rng = np.random.default_rng(0)
    x = rng.uniform(.02, .4, (n, 10))
    Y = np.column_stack([rng.uniform(0,1,n), rng.uniform(0,2,n),
                         rng.uniform(0,5,n), rng.uniform(.005,.03,n),
                         rng.uniform(10,90,n), rng.uniform(0,.6,n)])
    par = pd.DataFrame(dict(stage=["peak"]*n, Cab=Y[:,4], Cw=Y[:,3]))
    return x, Y, par

def test_mix_scales_targets():
    x, Y, _ = fake()
    xm, Ym = rb.mix(x, Y, rb.SALT, np.full(len(x), .5))
    assert np.allclose(Ym[:,0], .5*Y[:,0])
    assert np.allclose(Ym[:,3], Y[:,3])

def test_suite_shapes_and_augment():
    x, Y, par = fake()
    S = rb.edge_suite(x, Y, par, np.random.default_rng(1))
    assert "extreme_dust" in S and len(S["clean"][0]) == len(x)
    xa, Ya = rb.edge_augment_copies(x, Y, par, np.random.default_rng(2))
    assert len(xa) == int(.35*len(x)) and np.isfinite(xa).all()
