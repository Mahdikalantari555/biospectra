import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle7", CYC / "src/run_cycle7.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle7"] = rc; spec.loader.exec_module(rc)


def _ctx(rng):
    bases = {name: (rng.uniform(0.05, 0.3, 10), rng.normal(0, 0.05, (2, 10)))
             for name in rc.rc3.ENDMEMBERS}
    return dict(sur=rc.cl.MLP([15, 16, 10], rng), f_mu=np.zeros(15),
                f_sd=np.ones(15), y_mu=np.full(10, 0.2), y_sd=np.full(10, 0.1),
                bases=bases, lat_scale=np.full(6, 0.5),
                shadow_stats=(0.95, 0.03), haze_stats=(0.01, 0.02))


def test_real_recon_gradient_matches_finite_difference():
    """Self-target trick: raw_loss_grad = d(recon+prior loss)/d raw."""
    rng = np.random.default_rng(0)
    ctx = _ctx(rng)
    n = 6
    raw = rng.normal(0, 0.5, (n, rc.rc3.out_dim(rc.K)))
    X = rng.uniform(0.02, 0.4, (n, 10))
    geom = np.column_stack([np.full(n, 35.), np.full(n, 4.),
                            np.full(n, 150.), np.zeros(n)])
    par, fr, *_ = rc.rc3.decode_raw(raw, rc.K, ctx)
    graw, _, _, _ = rc.rc5.raw_loss_grad(
        raw, X, geom, par, fr, rc.rc3.derived(par, fr), rc.K, ctx,
        0.1, rc.W_LAT, np.ones(11), 1)
    eps = 1e-6
    for i, j in [(0, 0), (1, 4), (2, 11), (3, 15), (4, 21), (5, 22)]:
        rp, rm = raw.copy(), raw.copy()
        rp[i, j] += eps; rm[i, j] -= eps
        fd = (rc.recon_prior_loss(rp, X, geom, ctx)
              - rc.recon_prior_loss(rm, X, geom, ctx)) / (2 * eps)
        assert abs(fd - graw[i, j]) < 1e-7, (i, j, fd, graw[i, j])


def test_flag_weights_downweight_never_delete_mean_one():
    rng = np.random.default_rng(1)
    sigma = np.abs(rng.normal(0.15, 0.08, 3000)) + 0.005
    thr = np.quantile(sigma, [1 / 3, 2 / 3])
    w, fl = rc.flag_weights(sigma, thr)
    assert abs(w.mean() - 1.0) < 1e-12          # dose matched across arms
    assert (w > 0).all()                        # no pixel deleted
    assert set(np.unique(fl)) == {0, 1, 2}
    assert w[fl == 0].mean() > w[fl == 1].mean() > w[fl == 2].mean()


def test_dist_stats_flag_shares_cover_all():
    rng = np.random.default_rng(2)
    n = 500
    pr = dict(rec=rng.uniform(0, 0.4, (n, 10)), lat=rng.normal(size=(n, 6)),
              shadow=np.full(n, 0.95), haze=np.full(n, 0.01),
              fr=np.tile([0.7, 0.2, 0.05, 0.05], (n, 1)),
              der=rng.uniform(0, 1, (n, 3)))
    X = rng.uniform(0, 0.4, (n, 10))
    sig = np.abs(rng.normal(0.15, 0.05, n))
    thr = np.quantile(sig, [1 / 3, 2 / 3])
    st = rc.dist_stats(pr, X, sig, sig, thr, thr)
    assert st["n"] == n
    assert abs(st["flag_recon_good_share"]
               + st["flag_recon_uncertain_share"] - 2 / 3) < 0.02
