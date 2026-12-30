import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle3", CYC / "src/run_cycle3.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle3"] = rc; spec.loader.exec_module(rc)


def dummy_ctx(rng):
    bases = {}
    for name in rc.ENDMEMBERS:
        q, _ = np.linalg.qr(rng.normal(size=(10, 10)))
        bases[name] = (np.full(10, 0.2), q.T)
    return dict(sur=rc.cl.MLP([15, 16, 10], rng), f_mu=np.zeros(15),
                f_sd=np.ones(15), y_mu=np.zeros(10), y_sd=np.full(10, 0.1),
                bases=bases, lat_scale=np.array([.2, .05, .1, .03, .1, .03]),
                shadow_stats=(0.98, 0.033), haze_stats=(0.011, 0.018))


def test_decode_bounds_and_fractions():
    rng = np.random.default_rng(0); ctx = dummy_ctx(rng)
    for k in (1, 2):
        raw = rng.normal(0, 2, (20, rc.out_dim(k)))
        par, fr, ends, shadow, haze, lat = rc.decode_raw(raw, k, ctx)
        assert (par >= rc.LO).all() and (par <= rc.HI).all()
        assert np.allclose(fr.sum(1), 1.0)
        assert (shadow > 0.75).all() and (shadow < 1.0).all()
        assert (haze > 0).all() and (haze < 0.15).all()
        assert lat.shape == (20, 3 * k)


def test_raw_gradient_matches_numeric():
    rng = np.random.default_rng(1); ctx = dummy_ctx(rng)
    k, n = 2, 4
    raw = rng.normal(0, 0.7, (n, rc.out_dim(k)))
    xb = rng.uniform(0.02, 0.5, (n, 10))
    geom = np.column_stack([rng.uniform(20, 50, n), rng.uniform(0, 8, n),
                            rng.uniform(90, 160, n), rng.integers(0, 2, n)])
    par_t = rc.LO + (rc.HI - rc.LO) * rng.uniform(0.2, 0.8, (n, 11))
    fr_t = rng.uniform(0.05, 0.6, (n, 4)); fr_t /= fr_t.sum(1, keepdims=True)
    y_t = rc.derived(par_t, fr_t)[:, :2]
    lat_t = np.column_stack([rng.normal(size=(n, 6)),
                             rng.uniform(0.85, 1.0, n),
                             rng.uniform(0, 0.1, n)])
    kw = dict(w_recon=0.5, w_lat=0.05, lat_sup=1.0)

    def total(r):
        _, losses, _ = rc.raw_loss_grad(r, xb, geom, par_t, fr_t, y_t,
                                        lat_t, k, ctx, **kw)
        return (losses["sup"] + losses["der"] + kw["w_recon"] * losses["recon"]
                + kw["w_lat"] * losses["lat_prior"]
                + kw["lat_sup"] * losses["lat_sup"])

    graw, _, _ = rc.raw_loss_grad(raw, xb, geom, par_t, fr_t, y_t, lat_t,
                                  k, ctx, **kw)
    eps = 1e-6
    for i, j in [(0, 0), (1, 4), (2, 6), (0, 11), (3, 14), (1, 15), (2, 18),
                 (0, 20), (3, 21), (1, 22)]:
        rp = raw.copy(); rp[i, j] += eps
        rm = raw.copy(); rm[i, j] -= eps
        num = (total(rp) - total(rm)) / (2 * eps)
        assert abs(num - graw[i, j]) < 1e-5 + 1e-4 * abs(num), (i, j, num, graw[i, j])
