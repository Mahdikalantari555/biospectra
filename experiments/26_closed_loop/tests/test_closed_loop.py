import importlib.util
from pathlib import Path
import numpy as np
spec = importlib.util.spec_from_file_location(
    "cl", Path(__file__).parent.parent/"src/closed_loop.py")
cl = importlib.util.module_from_spec(spec); spec.loader.exec_module(cl)

def test_derived_targets():
    par = np.array([[.02, 50., 3., 0, 0, 0, 0, 0]])
    fr = np.array([[.5, .4, .1]])
    d = cl.derived(par, fr)
    assert abs(d[0, 0]-10*.02*3*.5) < 1e-12
    assert abs(d[0, 1]-.01*50*3*.5) < 1e-12

def test_bounds_and_fractions():
    rng = np.random.default_rng(0)
    par, fr = cl.raw_to_state(rng.normal(0, 5, (100, 11)))
    assert (par >= cl.LO).all() and (par <= cl.HI).all()
    assert np.allclose(fr.sum(1), 1) and (fr >= 0).all()

def test_mlp_gradient_check():
    rng = np.random.default_rng(1)
    m = cl.MLP([4, 6, 3], rng); x = rng.normal(size=(5, 4)); t = rng.normal(size=(5, 3))
    def loss():
        return ((m.forward(x)-t)**2).mean()
    pred = m.forward(x); _, gW, gb = m.backward(2*(pred-t)/pred.size)
    eps = 1e-6; num = np.zeros_like(m.W[0])
    for i in range(4):
        for j in range(6):
            old = m.W[0][i, j]; m.W[0][i, j] = old+eps; lp = loss()
            m.W[0][i, j] = old-eps; lm = loss(); m.W[0][i, j] = old
            num[i, j] = (lp-lm)/(2*eps)
    assert np.allclose(num, gW[0], atol=1e-5)
