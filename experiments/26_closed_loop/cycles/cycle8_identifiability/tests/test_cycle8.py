import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle8", CYC / "src/run_cycle8.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle8"] = rc; spec.loader.exec_module(rc)


def _ctx(rng):
    bases = {name: (rng.uniform(0.05, 0.3, 10), rng.normal(0, 0.05, (2, 10)))
             for name in rc.rc3.ENDMEMBERS}
    return dict(sur=rc.cl.MLP([15, 16, 10], rng), f_mu=np.zeros(15),
                f_sd=np.ones(15), y_mu=np.full(10, 0.2), y_sd=np.full(10, 0.1),
                bases=bases, lat_scale=np.full(6, 0.5),
                shadow_stats=(0.95, 0.03), haze_stats=(0.01, 0.02))


def _state(rng, n=40):
    S = np.hstack([rng.uniform(rc.rc3.LO, rc.rc3.HI, (n, 11)),
                   np.tile([0.7, 0.2, 0.05, 0.05], (n, 1)),
                   rng.normal(size=(n, 6)),
                   np.full((n, 1), 0.95), np.full((n, 1), 0.01)])
    geom = np.column_stack([np.full(n, 35.), np.full(n, 4.),
                            np.full(n, 150.), np.zeros(n)])
    return S, geom


def test_jacobian_haze_column_is_haze_decay():
    """d spectrum / d haze(SD units) = HAZE_DECAY * sd_haze exactly."""
    rng = np.random.default_rng(0); ctx = _ctx(rng)
    S, geom = _state(rng)
    sd = np.ones(23); sd[22] = 0.02
    J = rc.jacobian(S, geom, ctx, sd)
    assert np.allclose(J[:, :, 22], rc.v3.HAZE_DECAY[None, :] * 0.02,
                       atol=1e-10)


def test_posterior_sd_never_exceeds_prior():
    rng = np.random.default_rng(1)
    J = rng.normal(0, 0.02, (30, 10, 23))
    cov = rc.posterior(J, 0.0058)
    assert (np.einsum("nii->ni", cov) <= 1.0 + 1e-9).all()
    assert (np.einsum("nii->ni", cov) > 0).all()


def test_absorption_residual_ratio_in_unit_interval():
    rng = np.random.default_rng(2)
    J = rng.normal(0, 0.02, (30, 10, 23))
    a = rc.absorption(J, 0.0058)
    assert a.shape == (30, 11) and (a >= 0).all() and (a <= 1.0 + 1e-9).all()
