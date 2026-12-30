import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle4", CYC / "src/run_cycle4.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle4"] = rc; spec.loader.exec_module(rc)
rc3 = rc.rc3


def dummy(rng):
    bases = {}
    for name in rc3.ENDMEMBERS:
        q, _ = np.linalg.qr(rng.normal(size=(10, 10)))
        bases[name] = (np.full(10, 0.2), q.T)
    ctx = dict(sur=rc.cl.MLP([15, 16, 10], rng), f_mu=np.zeros(15),
               f_sd=np.ones(15), y_mu=np.zeros(10), y_sd=np.full(10, 0.1),
               bases=bases, lat_scale=np.array([.2, .05, .1, .03, .1, .03]),
               shadow_stats=(0.98, 0.033), haze_stats=(0.011, 0.018))
    n, k = 4, 2
    raw = rng.normal(0, 0.7, (n, rc3.out_dim(k)))
    xb = rng.uniform(0.02, 0.5, (n, 10))
    geom = np.column_stack([rng.uniform(20, 50, n), rng.uniform(0, 8, n),
                            rng.uniform(90, 160, n), rng.integers(0, 2, n)])
    par_t = rc.LO + (rc.HI - rc.LO) * rng.uniform(0.2, 0.8, (n, 11))
    fr_t = rng.uniform(0.05, 0.6, (n, 4)); fr_t /= fr_t.sum(1, keepdims=True)
    y_t = rc3.derived(par_t, fr_t)[:, :2]
    return ctx, raw, xb, geom, par_t, fr_t, y_t, k


def test_full_routing_gradient_matches_numeric():
    rng = np.random.default_rng(1)
    ctx, raw, xb, geom, par_t, fr_t, y_t, k = dummy(rng)
    kw = dict(w_recon=0.5, w_lat=0.05, route_par=1, route_fr=1)

    def total(r):
        _, losses, _, _ = rc.raw_loss_grad(r, xb, geom, par_t, fr_t, y_t,
                                           k, ctx, **kw)
        return (losses["sup"] + losses["der"] + 0.5 * losses["recon"]
                + 0.05 * losses["lat_prior"])

    graw, _, _, _ = rc.raw_loss_grad(raw, xb, geom, par_t, fr_t, y_t,
                                     k, ctx, **kw)
    eps = 1e-6
    for i, j in [(0, 0), (1, 4), (2, 6), (0, 11), (3, 14), (1, 15), (2, 18),
                 (0, 20), (3, 21), (1, 22)]:
        rp = raw.copy(); rp[i, j] += eps
        rm = raw.copy(); rm[i, j] -= eps
        num = (total(rp) - total(rm)) / (2 * eps)
        assert abs(num - graw[i, j]) < 1e-5 + 1e-4 * abs(num), (i, j, num, graw[i, j])


def test_stop_routing_isolates_heads():
    rng = np.random.default_rng(2)
    ctx, raw, xb, geom, par_t, fr_t, y_t, k = dummy(rng)
    base, _, _, _ = rc.raw_loss_grad(raw, xb, geom, par_t, fr_t, y_t, k, ctx,
                                     w_recon=0.0, w_lat=0.05)
    stop_both, _, _, dg = rc.raw_loss_grad(
        raw, xb, geom, par_t, fr_t, y_t, k, ctx,
        w_recon=0.5, w_lat=0.05, route_par=0, route_fr=0)
    # param+fraction heads identical to no-recon; latents still trained
    assert np.allclose(stop_both[:, :15], base[:, :15])
    assert not np.allclose(stop_both[:, 15:], base[:, 15:])
    assert dg["grad_rms_par_rec"] > 0 and dg["grad_rms_fr_rec"] > 0
    stop_par, _, _, _ = rc.raw_loss_grad(
        raw, xb, geom, par_t, fr_t, y_t, k, ctx,
        w_recon=0.5, w_lat=0.05, route_par=0, route_fr=1)
    assert np.allclose(stop_par[:, :11], base[:, :11])
    assert not np.allclose(stop_par[:, 11:15], base[:, 11:15])
