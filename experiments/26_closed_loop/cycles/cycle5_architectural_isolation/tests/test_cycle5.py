import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle5", CYC / "src/run_cycle5.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle5"] = rc; spec.loader.exec_module(rc)
rc3 = rc.rc3


def dummy(rng, n=4):
    bases = {}
    for name in rc3.ENDMEMBERS:
        q, _ = np.linalg.qr(rng.normal(size=(10, 10)))
        bases[name] = (np.full(10, 0.2), q.T)
    ctx = dict(sur=rc.cl.MLP([15, 16, 10], rng), f_mu=np.zeros(15),
               f_sd=np.ones(15), y_mu=np.zeros(10), y_sd=np.full(10, 0.1),
               bases=bases, lat_scale=np.array([.2, .05, .1, .03, .1, .03]),
               shadow_stats=(0.98, 0.033), haze_stats=(0.011, 0.018))
    raw = rng.normal(0, 0.7, (n, rc3.out_dim(2)))
    xb = rng.uniform(0.02, 0.5, (n, 10))
    geom = np.column_stack([rng.uniform(20, 50, n), rng.uniform(0, 8, n),
                            rng.uniform(90, 160, n), rng.integers(0, 2, n)])
    par_t = rc.LO + (rc.HI - rc.LO) * rng.uniform(0.2, 0.8, (n, 11))
    fr_t = rng.uniform(0.05, 0.6, (n, 4)); fr_t /= fr_t.sum(1, keepdims=True)
    y_t = rc3.derived(par_t, fr_t)[:, :2]
    return ctx, raw, xb, geom, par_t, fr_t, y_t


def test_selective_mask_blocks_named_params():
    rng = np.random.default_rng(1)
    ctx, raw, xb, geom, par_t, fr_t, y_t = dummy(rng)
    base, _, _, _ = rc.raw_loss_grad(raw, xb, geom, par_t, fr_t, y_t, 2, ctx,
                                     w_recon=0.0, w_lat=0.05)
    sel, _, _, dg = rc.raw_loss_grad(
        raw, xb, geom, par_t, fr_t, y_t, 2, ctx,
        w_recon=0.15, w_lat=0.05, par_mask=rc.SELECTIVE, route_fr=1)
    blocked = [1, 2, 3, 7, 8, 9, 10]   # Cab Car Cbrown lidfa hspot psoil rsoil
    opened = [0, 4, 5, 6]              # N Cw Cm LAI
    assert np.allclose(sel[:, blocked], base[:, blocked])
    assert not np.allclose(sel[:, opened], base[:, opened])
    assert not np.allclose(sel[:, 11:], base[:, 11:])  # fractions+latents train
    assert dg["grad_rms_cab_rec"] > 0  # recon grad exists, mask removes it


def test_frozen_latnet_isolation():
    rng = np.random.default_rng(2)
    ctx, raw, xb, geom, par_t, fr_t, y_t = dummy(rng, n=64)
    enc = rc.cl.MLP([18, 32, 23], rng)
    latnet = rc.cl.MLP([33, 32, 8], rng)
    w_before = [w.copy() for w in enc.W]
    data = (xb, par_t, fr_t, geom, rc3.derived(par_t, fr_t), np.arange(64))
    rc.train_latnet(latnet, enc, data, "cond", ctx, seed=3, epochs=2, bs=32)
    assert all(np.array_equal(a, b) for a, b in zip(enc.W, w_before))
    pr_frozen = rc.predict_frozen(enc, latnet, "cond", xb, geom, ctx)
    pr_enc = rc3.predict_all(enc, xb, geom, 2, ctx)
    # parameters/fractions/derived targets exactly the frozen encoder's
    assert np.allclose(pr_frozen["par"], pr_enc["par"])
    assert np.allclose(pr_frozen["fr"], pr_enc["fr"])
    assert np.allclose(pr_frozen["der"], pr_enc["der"])
    assert pr_frozen["rec"].shape == xb.shape
